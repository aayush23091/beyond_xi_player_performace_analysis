"""Real MongoDB integration tests for Checkpoint 2.6A (H2).

These tests exercise the complete prediction pipeline with real model
artifacts and a real MongoDB instance (localhost:27017), verifying that
prediction documents are persisted correctly with BSON-encodable fields,
an ``expires_at`` retention timestamp, and the 90-day TTL index.

An isolated test database is created and dropped for every test so the
tests are hermetic and do not interfere with other environments.
"""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from pymongo import AsyncMongoClient

from app.core.config import PROJECT_ROOT, Settings
from app.data.parquet_catalog import ParquetCatalog
from app.data.model_loader import initialize_model_registry, shutdown_model_registry
from app.repositories.predictions import (
    PredictionRepository,
    PredictionWriteError,
    ensure_indexes,
    insert_prediction,
)
from app.services.explanation import (
    SHAPExplanationService,
    get_explanation_service,
    reset_explanation_service,
)
from app.services.model_registry import ModelRegistryService
from app.services.prediction import PredictionService
from app.services.prediction_features import (
    PredictionContext,
    PredictionFeatureBuilder,
)


# ---------------------------------------------------------------------------
# Real-artifact availability (same gate as test_real_artifact_integration.py)
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# Shared fixtures (read-only, class-scoped)
# ---------------------------------------------------------------------------

class TestPredictionsMongoDBIntegration:
    """End-to-end prediction persistence against real MongoDB."""

    @pytest.fixture(scope="class")
    def settings(self) -> Settings:
        return Settings(
            mongodb_uri="mongodb://localhost:27017",
            mongodb_database="beyond_xi",
            beyond_xi_env="test",
            ml_artifact_root=PROJECT_ROOT,
            model_registry_path=REAL_REGISTRY_PATH,
        )

    @pytest.fixture(scope="class")
    def model_service(self, settings: Settings) -> ModelRegistryService:
        service = ModelRegistryService()
        service.initialize(settings)
        yield service
        service.shutdown()

    @pytest.fixture(scope="class")
    def parquet_catalog(self) -> ParquetCatalog:
        catalog = ParquetCatalog(PARQUET_CATALOG_ROOT)
        catalog.load()
        yield catalog

    @pytest.fixture(scope="class")
    def explanation_service(self) -> SHAPExplanationService:
        reset_explanation_service()
        service = SHAPExplanationService()
        yield service
        reset_explanation_service()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _make_context(self, fmt: str) -> PredictionContext:
        return PredictionContext(
            player_id="89068030",
            format=fmt,
            match_start_date=date(2024, 1, 15),
            innings_number=1,
            opposition_team_id="Australia",
            venue_id="89068030",
            venue_name="Brisbane Cricket Ground",
        )

    async def _persist_and_verify(
        self,
        fmt: str,
        catalog: ParquetCatalog,
        model_service: ModelRegistryService,
        explanation_service: SHAPExplanationService,
        db_name: str,
    ) -> None:
        """Run one full predict+persist cycle against a real MongoDB database."""
        client = AsyncMongoClient("mongodb://localhost:27017/", tz_aware=True)
        try:
            database = client[db_name]
            # H1: create the TTL index that enforces 90-day retention.
            await ensure_indexes(database)
            repository = PredictionRepository(database)
            service = PredictionService(
                catalog, model_service, repository, explanation_service
            )

            context = self._make_context(fmt)
            result = await service.predict(context)

            # Read back the persisted document from MongoDB.
            collection = database["predictions"]
            stored = await collection.find_one({"prediction_id": result.prediction_id})
            assert stored is not None, f"No document found for {fmt} prediction"
            assert stored["prediction_id"] == result.prediction_id
            assert stored["player_id"] == result.player_id
            assert stored["format"] == fmt
            assert stored["predicted_runs"] == result.predicted_runs

            # C2: history_cutoff_exclusive is a BSON-compatible ISO date string.
            assert isinstance(stored["history_cutoff_exclusive"], str)
            date.fromisoformat(stored["history_cutoff_exclusive"])

            # H1: generated_at and expires_at are present, timezone-aware UTC,
            # and expires_at is exactly RETENTION_DAYS after generated_at.
            assert isinstance(stored["generated_at"], datetime)
            assert stored["generated_at"].tzinfo is not None
            assert isinstance(stored["expires_at"], datetime)
            assert stored["expires_at"].tzinfo is not None
            assert (
                stored["expires_at"] - stored["generated_at"]
                == timedelta(days=90)
            )

            # The TTL index must exist on expires_at.
            cursor = await collection.list_indexes()
            indexes = await cursor.to_list(length=None)
            index_names = {idx["name"] for idx in indexes}
            assert "expires_at_ttl" in index_names, (
                f"TTL index missing for {fmt}; found {index_names}"
            )

        finally:
            await client.drop_database(db_name)
            await client.close()

    # ------------------------------------------------------------------
    # Tests
    # ------------------------------------------------------------------

    def test_predict_and_persist_all_formats(
        self,
        model_service: ModelRegistryService,
        parquet_catalog: ParquetCatalog,
        explanation_service: SHAPExplanationService,
    ) -> None:
        """Persist a real prediction for each format and verify the document."""
        for fmt in FORMATS:
            db_name = f"beyond_xi_test_predictions_{fmt}"
            asyncio.run(
                self._persist_and_verify(
                    fmt,
                    parquet_catalog,
                    model_service,
                    explanation_service,
                    db_name,
                )
            )

    def test_insert_prediction_rejects_non_bson_document(
        self,
        model_service: ModelRegistryService,
        parquet_catalog: ParquetCatalog,
    ) -> None:
        """A document containing a date object must fail BSON serialization."""

        async def _run() -> None:
            client = AsyncMongoClient("mongodb://localhost:27017/", tz_aware=True)
            try:
                database = client["beyond_xi_test_predictions_bson"]
                bad_document = {
                    "prediction_id": "bad-doc",
                    "player_id": "89068030",
                    "format": "test",
                    # date objects are NOT BSON-encodable -> InvalidDocument.
                    "history_cutoff_exclusive": date(2020, 2, 15),
                }

                with pytest.raises(PredictionWriteError):
                    await insert_prediction(database, bad_document)

                # Confirm nothing was inserted.
                count = await database["predictions"].count_documents(
                    {"prediction_id": "bad-doc"}
                )
                assert count == 0
            finally:
                await client.drop_database("beyond_xi_test_predictions_bson")
                await client.close()

        asyncio.run(_run())
