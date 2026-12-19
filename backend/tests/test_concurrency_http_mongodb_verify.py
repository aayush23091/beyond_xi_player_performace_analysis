"""Temporary read-only verification: concurrent real HTTP-to-MongoDB predictions.

This test exercises simultaneous POST /api/v1/predictions requests against:

* the real FastAPI application (create_app) and its lifespan,
* the real AsyncMongoClient owned by the application event loop,
* an isolated MongoDB test database (dropped even on failure),
* the real Parquet catalog and real Test / ODI / T20I model artifacts.

No application code is modified. This file is a verification aid only.
"""

from __future__ import annotations

import asyncio
import socket
from typing import Any
from unittest.mock import patch

import httpx
import pytest
from pymongo import AsyncMongoClient

from app.core.config import PROJECT_ROOT, Settings
from app.data.parquet_catalog import initialize_parquet_catalog, reset_parquet_catalog
from app.main import create_app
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
REQUESTS_PER_FORMAT = 3
TOTAL_REQUESTS = len(FORMATS) * REQUESTS_PER_FORMAT  # 9 concurrent POSTs

PLAYER_ID = "player_12345"
PREDICTION_DATE = "2026-12-10"
MONGODB_URI = "mongodb://localhost:27017/"


def _mongodb_reachable() -> bool:
    sock = socket.socket()
    sock.settimeout(2.0)
    try:
        return sock.connect_ex(("localhost", 27017)) == 0
    finally:
        sock.close()


def _real_artifacts_available() -> bool:
    if not REAL_REGISTRY_PATH.exists() or not PARQUET_CATALOG_ROOT.exists():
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
    return True


pytestmark = pytest.mark.skipif(
    not (_real_artifacts_available() and _mongodb_reachable()),
    reason="Real model artifacts, Parquet catalog, or localhost MongoDB not available",
)


def _settings(db_name: str) -> Settings:
    return Settings(
        mongodb_uri=MONGODB_URI,
        mongodb_database=db_name,
        beyond_xi_env="test",
        ml_artifact_root=PROJECT_ROOT,
        model_registry_path=REAL_REGISTRY_PATH,
    )


def _prediction_body(fmt: str) -> dict[str, Any]:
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


async def _fire_requests(client, formats):
    async def post_one(fmt: str):
        try:
            response = await client.post(
                "/api/v1/predictions", json=_prediction_body(fmt)
            )
            return response.status_code, response.json()
        except BaseException as exc:  # noqa: BLE001 - surface every failure
            return None, exc

    return await asyncio.gather(*(post_one(fmt) for fmt in formats))


async def _run_concurrent_cycle(db_name: str, fail_persistence: bool = False) -> dict[str, Any]:
    """Fire TOTAL_REQUESTS concurrent POSTs against one app + one isolated DB."""
    settings = _settings(db_name)
    reset_parquet_catalog()
    initialize_parquet_catalog(settings=settings, root=PARQUET_CATALOG_ROOT)

    app = create_app(settings)
    formats = [fmt for fmt in FORMATS for _ in range(REQUESTS_PER_FORMAT)]

    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
            timeout=120.0,
        ) as client:
            seed_client = AsyncMongoClient(MONGODB_URI)
            try:
                await _seed_player(seed_client[db_name])
            finally:
                await seed_client.close()

            if fail_persistence:
                with patch(
                    "app.services.prediction.PredictionRepository.insert_prediction",
                    side_effect=PredictionWriteError("write failed"),
                ):
                    outcomes = await _fire_requests(client, formats)
            else:
                outcomes = await _fire_requests(client, formats)

    mongo = AsyncMongoClient(MONGODB_URI, tz_aware=True)
    try:
        database = mongo[db_name]
        collection = database["predictions"]
        summary: dict[str, Any] = {"db_name": db_name, "outcomes": outcomes}
        ok = [body for status, body in outcomes if not isinstance(body, BaseException) and status == 201]
        summary["ok_count"] = len(ok)
        summary["statuses"] = [status for status, _ in outcomes]
        summary["errors"] = [body for _, body in outcomes if isinstance(body, BaseException)]
        summary["non_201"] = [
            (status, body.get("detail") if isinstance(body, dict) else body)
            for status, body in outcomes
            if not isinstance(body, BaseException) and status != 201
        ]

        stored_by_id: dict[str, Any] = {}
        for body in ok:
            pid = body["prediction_id"]
            stored = await collection.find_one({"prediction_id": pid})
            stored_by_id[pid] = stored
        summary["stored_by_id"] = stored_by_id
        summary["collection_count"] = await collection.count_documents({})
        summary["distinct_ids"] = len(await collection.distinct("prediction_id"))
    finally:
        await mongo.drop_database(db_name)
        summary["db_dropped"] = db_name not in await mongo.list_database_names()
        await mongo.close()

    return summary


@pytest.mark.asyncio
async def test_concurrent_real_http_predictions_persisted_once() -> None:
    """9 concurrent POSTs (3 per format) against real MongoDB; each persisted exactly once."""
    db_name = "beyond_xi_verify_concurrent_http_mongo"
    summary = await _run_concurrent_cycle(db_name)

    assert summary["db_dropped"] is True, f"Database {db_name} still exists after test"
    assert not summary["errors"], f"Unexpected exceptions during concurrent POSTs: {summary['errors']}"
    assert not summary["non_201"], f"Non-201 responses: {summary['non_201']}"
    assert summary["ok_count"] == TOTAL_REQUESTS, (
        f"Expected {TOTAL_REQUESTS} successful predictions, got {summary['ok_count']}"
    )
    assert all(s == 201 for s in summary["statuses"]), summary["statuses"]

    outcomes = summary["outcomes"]
    bodies = [body for _, body in outcomes if not isinstance(body, BaseException)]
    prediction_ids = [b["prediction_id"] for b in bodies]
    assert len(set(prediction_ids)) == TOTAL_REQUESTS, "Duplicate prediction_ids in responses"

    formats_seen = [b["format"] for b in bodies]
    assert {f: formats_seen.count(f) for f in FORMATS} == {f: REQUESTS_PER_FORMAT for f in FORMATS}

    stored = summary["stored_by_id"]
    assert len(stored) == TOTAL_REQUESTS, (
        f"Expected {TOTAL_REQUESTS} persisted docs, found {len(stored)}"
    )
    for pid in prediction_ids:
        assert pid in stored, f"No persisted document for response id {pid}"
        doc = stored[pid]
        assert doc is not None
        body = next(b for b in bodies if b["prediction_id"] == pid)
        assert doc["prediction_id"] == pid
        assert doc["player_id"] == PLAYER_ID
        assert doc["format"] == body["format"]
        assert doc["predicted_runs"] == body["predicted_runs"]

    assert summary["collection_count"] == TOTAL_REQUESTS, (
        f"Expected {TOTAL_REQUESTS} total docs, found {summary['collection_count']}"
    )
    assert summary["distinct_ids"] == TOTAL_REQUESTS, (
        f"Expected {TOTAL_REQUESTS} distinct ids, found {summary['distinct_ids']}"
    )

    # No corrupted prediction or SHAP results.
    for b in bodies:
        assert isinstance(b["predicted_runs"], (int, float))
        doc = stored[b["prediction_id"]]
        assert doc["predicted_runs"] == b["predicted_runs"]
        assert b["explanation_status"] in ("available", "unavailable")
        if b.get("explanation") is not None:
            explanation = b["explanation"]
            assert explanation["method"] == "shap_tree"
            assert explanation["output_scale"] == "predicted_runs"
            assert isinstance(explanation["expected_value"], (int, float))
            assert isinstance(explanation["additivity_residual"], (int, float))
            contributions = explanation["contributions"]
            assert len(contributions) > 0
            shap_sum = 0.0
            for c in contributions:
                assert isinstance(c["feature"], str) and c["feature"]
                assert isinstance(c["feature_value"], (int, float))
                assert isinstance(c["shap_value"], (int, float))
                shap_sum += c["shap_value"]
            reconstructed = explanation["expected_value"] + shap_sum
            assert abs(reconstructed - b["predicted_runs"]) < 1.0, (
                f"SHAP reconstruction mismatch: {reconstructed} vs {b['predicted_runs']}"
            )
            assert doc["explanation_status"] == b["explanation_status"]


@pytest.mark.asyncio
async def test_concurrent_persistence_failure_still_cleans_database() -> None:
    """Concurrent requests with forced persistence failure: no partial docs, DB dropped."""
    db_name = "beyond_xi_verify_concurrent_failure_cleanup"
    summary = await _run_concurrent_cycle(db_name, fail_persistence=True)

    assert summary["db_dropped"] is True, f"Database {db_name} still exists after test"
    # Persistence failed for every request -> no successful predictions.
    assert summary["ok_count"] == 0, summary["ok_count"]
    assert summary["collection_count"] == 0, (
        f"Partial documents persisted despite failure: {summary['collection_count']}"
    )
    assert summary["distinct_ids"] == 0
