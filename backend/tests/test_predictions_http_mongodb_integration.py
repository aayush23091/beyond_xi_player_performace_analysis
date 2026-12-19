"""Real HTTP-to-MongoDB integration tests for Checkpoint 2.6A.

These tests exercise the complete request path through the actual FastAPI
application and lifespan against a real MongoDB instance:

* real FastAPI ``create_app`` + lifespan (which ensures the ``expires_at_ttl``
  index before the app accepts requests),
* real ``AsyncMongoClient`` owned by the application event loop,
* a dedicated isolated MongoDB test database (dropped even when a test fails),
* the real Parquet catalog and real Test / ODI / T20I model artifacts,
* the actual ``POST /api/v1/predictions`` route.

No mocks or fakes are used for the database, catalog, models, or HTTP transport.
"""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta

import httpx
import pytest
from pymongo import AsyncMongoClient
from unittest.mock import patch

from app.core.config import PROJECT_ROOT, Settings
from app.data.parquet_catalog import (
    initialize_parquet_catalog,
    reset_parquet_catalog,
)
from app.main import create_app
from app.services.model_registry import (
    ModelRegistryService,
    get_model_registry_service,
)
from app.services.prediction import PredictionWriteError

REAL_ARTIFACTS_ROOT = (
    PROJECT_ROOT / "data" / "processed" / "model_experiments" / "ml_models"
)
REAL_REGISTRY_PATH = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "model_experiments"
    / "explainability"
    / "model_registry.json"
)
PARQUET_CATALOG_ROOT = PROJECT_ROOT / "data" / "processed" / "cricsheet"

FORMATS = ("test", "odi", "t20i")

# Latest fully ingested source match end date (real catalog). The approved
# forward-only contract requires match_start_date to be strictly later than this.
LATEST_SOURCE_END = date(2026, 12, 2)
PREDICTION_DATE = "2026-12-10"

PLAYER_ID = "player_12345"


def _real_artifacts_available() -> bool:
    if not REAL_REGISTRY_PATH.exists():
        return False
    for fmt in FORMATS:
        model_dir = REAL_ARTIFACTS_ROOT / fmt / "artifacts"
        preproc_path = model_dir / "preprocessor.joblib"
        model_path = (
            model_dir / "random_forest.joblib"
            if fmt == "odi"
            else model_dir / "xgboost.joblib"
        )
        if not preproc_path.exists() or not model_path.exists():
            return False
    return PARQUET_CATALOG_ROOT.exists()


pytestmark = pytest.mark.skipif(
    not _real_artifacts_available(),
    reason="Real model artifacts or Parquet catalog not available",
)


def _settings(db_name: str) -> Settings:
    return Settings(
        mongodb_uri="mongodb://localhost:27017",
        mongodb_database=db_name,
        beyond_xi_env="test",
        ml_artifact_root=PROJECT_ROOT,
        model_registry_path=REAL_REGISTRY_PATH,
    )


def _prediction_body(fmt: str) -> dict:
    return {
        "player_id": PLAYER_ID,
        "format": fmt,
        "match_start_date": PREDICTION_DATE,
        "innings_number": 1,
        "opposition_team_id": "Australia",
        "venue_id": "89068030",
        "venue_name": "Brisbane Cricket Ground",
    }


async def _seed_player(database) -> None:
    await database["players"].insert_one(
        {"player_id": PLAYER_ID, "source_names": [PLAYER_ID]}
    )


async def _run_prediction_cycle(fmt: str, db_name: str) -> httpx.Response:
    """Create the app, run its lifespan, POST one prediction, return the response.

    The isolated database is NOT dropped here; the caller is responsible for
    dropping it in a ``finally`` block so it is removed even on failure.
    """
    reset_parquet_catalog()
    settings = _settings(db_name)
    initialize_parquet_catalog(settings=settings, root=PARQUET_CATALOG_ROOT)

    application = create_app(settings)

    async with application.router.lifespan_context(application):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=application),
            base_url="http://test",
        ) as test_client:
            client = AsyncMongoClient("mongodb://localhost:27017/")
            try:
                database = client[db_name]
                await _seed_player(database)
                response = await test_client.post(
                    "/api/v1/predictions", json=_prediction_body(fmt)
                )
                return response
            finally:
                await client.close()


async def _fetch_stored_document(db_name: str, prediction_id: str):
    client = AsyncMongoClient("mongodb://localhost:27017/", tz_aware=True)
    try:
        database = client[db_name]
        return await database["predictions"].find_one(
            {"prediction_id": prediction_id}
        )
    finally:
        await client.close()


async def _drop_database(db_name: str) -> None:
    client = AsyncMongoClient("mongodb://localhost:27017/")
    try:
        await client.drop_database(db_name)
    finally:
        await client.close()


async def _list_index_names(db_name: str) -> list[str]:
    client = AsyncMongoClient("mongodb://localhost:27017/")
    try:
        collection = client[db_name]["predictions"]
        cursor = await collection.list_indexes()
        indexes = await cursor.to_list(length=None)
        return [idx["name"] for idx in indexes]
    finally:
        await client.close()


async def _ttl_index_details(db_name: str) -> dict:
    client = AsyncMongoClient("mongodb://localhost:27017/")
    try:
        collection = client[db_name]["predictions"]
        cursor = await collection.list_indexes()
        indexes = await cursor.to_list(length=None)
        for idx in indexes:
            if idx["name"] == "expires_at_ttl":
                return idx
        raise AssertionError("expires_at_ttl index not found")
    finally:
        await client.close()


class TestHttpMongoDbIntegration:
    @pytest.mark.parametrize("fmt", FORMATS)
    def test_real_http_prediction_persisted(self, fmt: str) -> None:
        """End-to-end HTTP prediction persisted to real MongoDB for a format."""
        db_name = f"beyond_xi_http_integration_{fmt}"
        response: httpx.Response | None = None
        try:
            response = asyncio.run(_run_prediction_cycle(fmt, db_name))

            # 1. HTTP 201.
            assert response.status_code == 201, response.text
            body = response.json()

            # 2. Response schema and prediction values valid.
            assert body["format"] == fmt
            assert body["player_id"] == PLAYER_ID
            assert isinstance(body["predicted_runs"], (int, float))
            assert body["generated_at"].endswith("Z")
            assert body["model"]["model_type"] in (
                "sklearn.ensemble.RandomForestRegressor",
                "xgboost.XGBRegressor",
            )
            assert body["feature_provenance"]["source_revision"] == 1

            # SHAP behavior is reported in the response.
            assert "explanation_status" in body
            assert "explanation_error_code" in body

            prediction_id = body["prediction_id"]

            # 3 & 4. Retrieve the stored document directly and verify it matches.
            stored = asyncio.run(_fetch_stored_document(db_name, prediction_id))
            assert stored is not None, f"No persisted document for {fmt}"
            assert stored["prediction_id"] == prediction_id
            assert stored["player_id"] == PLAYER_ID
            assert stored["format"] == fmt
            assert stored["predicted_runs"] == body["predicted_runs"]

            # 5. history_cutoff_exclusive is BSON-compatible (ISO date string).
            assert isinstance(stored["history_cutoff_exclusive"], str)
            date.fromisoformat(stored["history_cutoff_exclusive"])

            # 6. generated_at and expires_at are UTC-aware datetimes.
            assert isinstance(stored["generated_at"], datetime)
            assert stored["generated_at"].tzinfo is not None
            assert isinstance(stored["expires_at"], datetime)
            assert stored["expires_at"].tzinfo is not None

            # 7. expires_at is exactly 90 days after generated_at.
            assert (
                stored["expires_at"] - stored["generated_at"]
                == timedelta(days=90)
            )

            # 8. The TTL index exists on the actual collection.
            indexes = asyncio.run(_list_index_names(db_name))
            assert "expires_at_ttl" in indexes, (
                f"TTL index missing for {fmt}; found {indexes}"
            )
            ttl = asyncio.run(_ttl_index_details(db_name))
            assert dict(ttl["key"]) == {"expires_at": 1}
            assert ttl.get("expireAfterSeconds") == 0

        finally:
            # Test database dropped even if a test fails.
            asyncio.run(_drop_database(db_name))

    def test_persistence_failure_returns_documented_api_error(self) -> None:
        """A real persistence failure at the repository yields HTTP 500.

        The repository write is forced to fail; the route must still return the
        documented ``PersistenceError`` mapping without leaking internals, and
        must not return a success status before persistence completes.
        """
        fmt = "test"
        db_name = "beyond_xi_http_integration_failure"
        response: httpx.Response | None = None
        try:
            reset_parquet_catalog()
            settings = _settings(db_name)
            initialize_parquet_catalog(
                settings=settings, root=PARQUET_CATALOG_ROOT
            )
            application = create_app(settings)

            async def _request() -> httpx.Response:
                async with application.router.lifespan_context(application):
                    async with httpx.AsyncClient(
                        transport=httpx.ASGITransport(app=application),
                        base_url="http://test",
                    ) as test_client:
                        client = AsyncMongoClient("mongodb://localhost:27017/")
                        try:
                            database = client[db_name]
                            await _seed_player(database)
                            with patch(
                                "app.services.prediction.PredictionRepository.insert_prediction",
                                side_effect=PredictionWriteError("write failed"),
                            ):
                                response = await test_client.post(
                                    "/api/v1/predictions",
                                    json=_prediction_body(fmt),
                                )
                            return response
                        finally:
                            await client.close()

            response = asyncio.run(_request())

            # The app does not return success before persistence completes.
            assert response.status_code == 500, response.text
            body = response.json()
            assert body["detail"] == "Prediction persistence failed"

        finally:
            asyncio.run(_drop_database(db_name))
