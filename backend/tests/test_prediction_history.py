"""Dedicated tests for Checkpoint 5D: prediction ownership + history API.

Covers optional authentication on ``POST /api/v1/predictions`` (anonymous vs
authenticated ownership) and the authenticated ``GET /api/v1/users/me/predictions``
history endpoint (owner scoping, ordering, pagination, format filter, expiry,
missing player metadata, response safety, dashboard summary).

Uses the existing FastAPI lifespan + real MongoDB conventions of
``test_saved_comparisons.py``: each test runs against a fresh isolated test
database that is dropped afterwards.
"""

from __future__ import annotations

import asyncio
import os
from datetime import date, datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import numpy as np
import pytest
from bson import ObjectId
from pymongo import AsyncMongoClient

os.environ.setdefault("MONGODB_URI", "mongodb://localhost:27017")
os.environ.setdefault("MONGODB_DATABASE", "beyond_xi_test")

from app.core.config import Settings
from app.core.security import create_access_token
from app.data.parquet_catalog import (
    initialize_parquet_catalog,
    reset_parquet_catalog,
)
from app.main import create_app
from app.repositories.predictions import (
    PredictionRepository,
    parse_user_object_id,
)

DB_NAME = "beyond_xi_prediction_history_api_test"
MONGO_URI = "mongodb://localhost:27017"
BASE = "/api/v1/users/me/predictions"
PLAYER_ID = "player-hist-1"
PREDICTION_DATE = "2026-12-10"


def _settings() -> Settings:
    return Settings(
        mongodb_uri=MONGO_URI,
        mongodb_database=DB_NAME,
        beyond_xi_env="test",
        jwt_secret_key="test-secret-at-least-thirty-two-chars!",
        jwt_algorithm="HS256",
        access_token_expire_minutes=30,
    )


async def _reset() -> None:
    client = AsyncMongoClient(MONGO_URI)
    try:
        await client.drop_database(DB_NAME)
    finally:
        await client.close()


@pytest.fixture(autouse=True)
def _isolated_db():
    asyncio.run(_reset())
    yield
    asyncio.run(_reset())


async def _seed_user(uid: str | None = None) -> tuple[str, str]:
    """Seed a user and return ``(user_id, access_token)``."""
    uid = uid or str(ObjectId())
    client = AsyncMongoClient(MONGO_URI)
    try:
        await client[DB_NAME]["users"].insert_one(
            {
                "_id": ObjectId(uid),
                "full_name": "History User",
                "email": f"{uid}@x.com",
                "role": "user",
                "created_at": datetime.now(timezone.utc),
                "password_hash": "not-exposed",
            }
        )
    finally:
        await client.close()
    token, _ = create_access_token(
        user_id=uid, role="user", settings=_settings()
    )
    return uid, token


async def _seed_player(player_id: str = PLAYER_ID, name: str | None = "Batter One") -> None:
    client = AsyncMongoClient(MONGO_URI)
    try:
        doc = {"player_id": player_id, "source_names": [name] if name else []}
        await client[DB_NAME]["players"].insert_one(doc)
    finally:
        await client.close()


def _prediction_doc(
    prediction_id: str,
    *,
    user_id=ObjectId(),
    fmt: str = "test",
    generated_at: datetime | None = None,
    expires_at: datetime | None = None,
    player_id: str = PLAYER_ID,
) -> dict:
    generated_at = generated_at or datetime.now(timezone.utc)
    expires_at = expires_at or generated_at + timedelta(days=90)
    return {
        "prediction_id": prediction_id,
        "user_id": user_id,
        "player_id": player_id,
        "format": fmt,
        "match_start_date": PREDICTION_DATE,
        "innings_number": 1,
        "opposition_team_id": "Australia",
        "venue_id": "89068030",
        "venue_name": "Brisbane Cricket Ground",
        "predicted_runs": 34.6,
        "generated_at": generated_at,
        "expires_at": expires_at,
        # Internal fields that must never leak through the history contract.
        "model_type": "xgboost.XGBRegressor",
        "model_version": "2026-12-04",
        "artifact_sha256": "f" * 64,
        "preprocessing_artifact_sha256": "e" * 64,
        "feature_schema_version": "prediction_features.v1",
        "feature_schema_sha256": "d" * 64,
        "source_snapshot_id": "snapshot-1",
        "history_cutoff_exclusive": "2026-12-02",
        "builder_version": "prediction_features.v1",
        "history_innings_considered": 12,
        "explanation_status": "available",
        "explanation_error_code": None,
        "explanation": {"method": "shap_tree", "contributions": []},
    }


async def _insert_predictions(docs: list[dict]) -> None:
    client = AsyncMongoClient(MONGO_URI)
    try:
        if docs:
            await client[DB_NAME]["predictions"].insert_many(docs)
    finally:
        await client.close()


async def _history_docs_for(user_id: ObjectId) -> list[dict]:
    client = AsyncMongoClient(MONGO_URI, tz_aware=True)
    try:
        cursor = client[DB_NAME]["predictions"].find({"user_id": user_id})
        return [doc async for doc in cursor]
    finally:
        await client.close()


def _client(token: str | None = None, headers: dict | None = None):
    async def run(
        method: str,
        path: str,
        *,
        extra_headers: dict | None = None,
        **kwargs,
    ):
        application = create_app(_settings())
        async with application.router.lifespan_context(application):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=application),
                base_url="http://test",
            ) as client:
                merged: dict[str, str] = {}
                if token:
                    merged["Authorization"] = f"Bearer {token}"
                if headers:
                    merged.update(headers)
                if extra_headers:
                    merged.update(extra_headers)
                return await client.request(method, path, headers=merged, **kwargs)

    return run


# ---------------------------------------------------------------------------
# Prediction creation: ownership (unit-level against the route function)
# ---------------------------------------------------------------------------


class _CapturingResult:
    prediction_id = "00000000-0000-0000-0000-000000000001"
    player_id = PLAYER_ID
    format = "test"
    predicted_runs = 34.6
    generated_at = datetime.now(timezone.utc)
    model_type = "xgboost.XGBRegressor"
    model_version = "2026-12-04"
    artifact_sha256 = "a" * 64
    feature_schema_version = "prediction_features.v1"
    history_cutoff_exclusive = date(2026, 12, 2)
    history_innings_considered = 12
    explanation_status = "unavailable"
    explanation_error_code = None
    explanation = None


def _post_prediction(database, *, current_user, body: dict | None = None):
    """Call the route's POST handler directly with injected dependencies.

    The ML pipeline (catalog/model registry/service) is stubbed at the exact
    seams the route uses so only the route's ownership wiring is exercised.
    """
    from app.api.routes import predictions as route

    payload = body or {
        "player_id": PLAYER_ID,
        "format": "test",
        "match_start_date": PREDICTION_DATE,
        "innings_number": 1,
    }

    captured: dict = {}

    class _FakeService:
        def __init__(self, *args, **kwargs):
            pass

        def validate_forward_only(self, context):
            return None

        async def predict(self, context, user_id=None):
            captured["user_id"] = user_id
            return _CapturingResult()

    async def _run():
        with patch.object(route, "get_parquet_catalog", return_value=object()), \
                patch.object(route, "get_model_registry_service", return_value=object()), \
                patch.object(route, "PredictionService", _FakeService), \
                patch.object(route, "get_player", AsyncMock(return_value={"player_id": PLAYER_ID})):
            return await route.create_prediction(
                route.PredictionRequest(**payload),
                database=database,
                current_user=current_user,
            )

    result = asyncio.run(_run())
    return result, captured


def test_anonymous_prediction_passes_no_owner():
    user, captured = _post_prediction(object(), current_user=None)
    assert user.prediction_id == _CapturingResult.prediction_id
    assert captured["user_id"] is None


def test_authenticated_prediction_passes_token_user_object_id():
    owner = ObjectId()
    user, captured = _post_prediction(object(), current_user={"_id": owner})
    assert user.prediction_id == _CapturingResult.prediction_id
    assert captured["user_id"] == owner
    assert isinstance(captured["user_id"], ObjectId)


def test_client_supplied_user_id_is_ignored_by_route():
    """A ``user_id`` in the body can never override the token identity."""
    owner = ObjectId()
    attacker = ObjectId()
    body = {
        "player_id": PLAYER_ID,
        "format": "test",
        "match_start_date": PREDICTION_DATE,
        "innings_number": 1,
        "user_id": str(attacker),
    }
    _user, captured = _post_prediction(
        object(), current_user={"_id": owner}, body=body
    )
    assert captured["user_id"] == owner
    assert captured["user_id"] != attacker


def test_prediction_service_persists_structured_document_with_owner():
    """``PredictionService`` forwards ``user_id`` into the persisted doc."""
    from tests.test_prediction_service import (
        build_ten_innings_sample,
        load_catalog,
        make_mock_model_service,
        standard_context,
    )
    from app.services.prediction import PredictionService

    tables = build_ten_innings_sample("test")
    catalog, root = load_catalog(tables, "test")
    try:
        repository = MagicMock(spec=PredictionRepository)
        repository.insert_prediction = AsyncMock()
        service = PredictionService(
            catalog, make_mock_model_service(["test"]), repository
        )
        owner = ObjectId()

        owner_doc = service.build_prediction(standard_context("test"), user_id=owner)[1]
        assert owner_doc["user_id"] == owner
        assert isinstance(owner_doc["user_id"], ObjectId)

        anon_doc = service.build_prediction(standard_context("test"))[1]
        assert anon_doc["user_id"] is None

        # Persistence through ``predict`` still writes the owned document.
        generated = asyncio.run(
            service.predict(standard_context("test"), user_id=owner)
        )
        assert generated.prediction_id
        inserted = repository.insert_prediction.call_args.args[0]
        assert inserted["user_id"] == owner
    finally:
        import shutil

        shutil.rmtree(root, ignore_errors=True)


# ---------------------------------------------------------------------------
# History endpoint: authentication
# ---------------------------------------------------------------------------


def test_history_requires_authentication():
    async def run():
        request = _client()
        response = await request("GET", BASE)
        assert response.status_code == 401

    asyncio.run(run())


def test_history_rejects_invalid_token():
    async def run():
        request = _client("not-a-real-token")
        response = await request("GET", BASE)
        assert response.status_code == 401

    asyncio.run(run())


# ---------------------------------------------------------------------------
# History endpoint: ownership, ordering, pagination, filter, expiry
# ---------------------------------------------------------------------------


def test_history_returns_only_own_predictions():
    async def run():
        uid, token = await _seed_user()
        other_id, _ = await _seed_user()
        owner = ObjectId(uid)
        other = ObjectId(other_id)
        await _seed_player()
        now = datetime.now(timezone.utc)
        await _insert_predictions(
            [
                _prediction_doc("mine-1", user_id=owner, generated_at=now),
                _prediction_doc("other-1", user_id=other, generated_at=now),
                _prediction_doc("anon-1", user_id=None, generated_at=now),
            ]
        )
        request = _client(token)
        response = await request("GET", BASE)
        assert response.status_code == 200, response.text
        body = response.json()
        ids = [item["prediction_id"] for item in body["items"]]
        assert ids == ["mine-1"]
        assert body["total"] == 1

    asyncio.run(run())


def test_history_cross_user_isolation():
    async def run():
        u1, t1 = await _seed_user()
        u2, t2 = await _seed_user()
        await _seed_player()
        now = datetime.now(timezone.utc)
        await _insert_predictions(
            [
                _prediction_doc("u1-only", user_id=ObjectId(u1), generated_at=now),
                _prediction_doc("u2-only", user_id=ObjectId(u2), generated_at=now),
            ]
        )
        r1 = await _client(t1)("GET", BASE)
        r2 = await _client(t2)("GET", BASE)
        assert [i["prediction_id"] for i in r1.json()["items"]] == ["u1-only"]
        assert [i["prediction_id"] for i in r2.json()["items"]] == ["u2-only"]

    asyncio.run(run())


def test_history_newest_first_ordering():
    async def run():
        uid, token = await _seed_user()
        await _seed_player()
        base = datetime.now(timezone.utc)
        await _insert_predictions(
            [
                _prediction_doc("old", user_id=ObjectId(uid), generated_at=base - timedelta(minutes=3)),
                _prediction_doc("mid", user_id=ObjectId(uid), generated_at=base - timedelta(minutes=2)),
                _prediction_doc("new", user_id=ObjectId(uid), generated_at=base - timedelta(minutes=1)),
            ]
        )
        response = await _client(token)("GET", BASE)
        ids = [item["prediction_id"] for item in response.json()["items"]]
        assert ids == ["new", "mid", "old"]

    asyncio.run(run())


def test_history_pagination():
    async def run():
        uid, token = await _seed_user()
        await _seed_player()
        base = datetime.now(timezone.utc)
        docs = [
            _prediction_doc(
                f"p-{i}", user_id=ObjectId(uid), generated_at=base - timedelta(minutes=i)
            )
            for i in range(7)
        ]
        await _insert_predictions(docs)
        request = _client(token)

        first = (await request("GET", f"{BASE}?page=1&page_size=3")).json()
        second = (await request("GET", f"{BASE}?page=2&page_size=3")).json()
        third = (await request("GET", f"{BASE}?page=3&page_size=3")).json()

        assert first["total"] == 7
        assert first["page"] == 1
        assert first["page_size"] == 3
        assert first["total_pages"] == 3
        assert len(first["items"]) == 3
        assert len(second["items"]) == 3
        assert len(third["items"]) == 1
        assert [i["prediction_id"] for i in first["items"]] == ["p-0", "p-1", "p-2"]
        assert [i["prediction_id"] for i in second["items"]] == ["p-3", "p-4", "p-5"]
        assert [i["prediction_id"] for i in third["items"]] == ["p-6"]

    asyncio.run(run())


def test_history_format_filter():
    async def run():
        uid, token = await _seed_user()
        await _seed_player()
        now = datetime.now(timezone.utc)
        await _insert_predictions(
            [
                _prediction_doc("test-1", user_id=ObjectId(uid), fmt="test", generated_at=now),
                _prediction_doc("odi-1", user_id=ObjectId(uid), fmt="odi", generated_at=now - timedelta(minutes=1)),
                _prediction_doc("t20i-1", user_id=ObjectId(uid), fmt="t20i", generated_at=now - timedelta(minutes=2)),
            ]
        )
        request = _client(token)

        all_resp = (await request("GET", f"{BASE}?format=all")).json()
        assert {i["format"] for i in all_resp["items"]} == {"test", "odi", "t20i"}

        odi_resp = (await request("GET", f"{BASE}?format=odi")).json()
        assert [i["prediction_id"] for i in odi_resp["items"]] == ["odi-1"]
        assert odi_resp["total"] == 1

        t20_resp = (await request("GET", f"{BASE}?format=t20i")).json()
        assert [i["prediction_id"] for i in t20_resp["items"]] == ["t20i-1"]

        test_resp = (await request("GET", f"{BASE}?format=test")).json()
        assert [i["prediction_id"] for i in test_resp["items"]] == ["test-1"]

    asyncio.run(run())


def test_history_excludes_expired_predictions():
    async def run():
        uid, token = await _seed_user()
        await _seed_player()
        now = datetime.now(timezone.utc)
        await _insert_predictions(
            [
                # Still active: expires on April 1 (well in the future).
                _prediction_doc(
                    "active-1",
                    user_id=ObjectId(uid),
                    generated_at=now,
                    expires_at=now + timedelta(days=90),
                ),
                # Already expired but still physically present because TTL deletion
                # is asynchronous. Must be excluded explicitly.
                _prediction_doc(
                    "expired-1",
                    user_id=ObjectId(uid),
                    generated_at=now - timedelta(days=100),
                    expires_at=now - timedelta(days=10),
                ),
            ]
        )
        response = await _client(token)("GET", BASE)
        body = response.json()
        ids = [item["prediction_id"] for item in body["items"]]
        assert ids == ["active-1"]
        assert body["total"] == 1
        # The expired doc is physically still in Mongo, proving the filter is
        # not relying on TTL deletion.
        stored = await _history_docs_for(ObjectId(uid))
        assert len(stored) == 2

    asyncio.run(run())


def test_history_missing_player_metadata_is_graceful():
    async def run():
        uid, token = await _seed_user()
        # No player record seeded at all.
        await _insert_predictions([_prediction_doc("ghost", user_id=ObjectId(uid))])
        response = await _client(token)("GET", BASE)
        assert response.status_code == 200, response.text
        item = response.json()["items"][0]
        assert item["prediction_id"] == "ghost"
        assert item["player_id"] == PLAYER_ID
        assert item["player_name"] is None

    asyncio.run(run())


def test_history_empty():
    async def run():
        _uid, token = await _seed_user()
        response = await _client(token)("GET", BASE)
        assert response.status_code == 200
        body = response.json()
        assert body["items"] == []
        assert body["total"] == 0
        assert body["total_pages"] == 0
        assert body["summary"]["active_predictions"] == 0
        assert body["summary"]["format_distribution"] == {}
        assert body["summary"]["recent_predictions"] == []

    asyncio.run(run())


def test_history_response_schema_excludes_internal_fields():
    async def run():
        uid, token = await _seed_user()
        await _seed_player()
        await _insert_predictions([_prediction_doc("visible", user_id=ObjectId(uid))])
        response = await _client(token)("GET", BASE)
        assert response.status_code == 200

        expected_keys = {
            "prediction_id",
            "player_id",
            "player_name",
            "format",
            "match_start_date",
            "innings_number",
            "opposition_team_id",
            "venue_id",
            "venue_name",
            "predicted_runs",
            "generated_at",
            "expires_at",
        }
        item = response.json()["items"][0]
        assert set(item.keys()) == expected_keys

        raw = response.text
        for forbidden in (
            "_id",
            "user_id",
            "artifact_sha256",
            "preprocessing_artifact_sha256",
            "feature_schema_sha256",
            "source_snapshot_id",
            "explanation",
            "password_hash",
            "model_type",
            "model_version",
        ):
            assert f'"{forbidden}"' not in raw, forbidden

    asyncio.run(run())


def test_history_dashboard_summary():
    async def run():
        uid, token = await _seed_user()
        await _seed_player()
        now = datetime.now(timezone.utc)
        await _insert_predictions(
            [
                _prediction_doc("a", user_id=ObjectId(uid), fmt="test", generated_at=now),
                _prediction_doc("b", user_id=ObjectId(uid), fmt="odi", generated_at=now - timedelta(minutes=1)),
                _prediction_doc("c", user_id=ObjectId(uid), fmt="odi", generated_at=now - timedelta(minutes=2)),
                _prediction_doc("d", user_id=ObjectId(uid), fmt="t20i", generated_at=now - timedelta(minutes=3)),
                _prediction_doc(
                    "e",
                    user_id=ObjectId(uid),
                    fmt="test",
                    generated_at=now - timedelta(days=100),
                    expires_at=now - timedelta(days=10),
                ),
            ]
        )
        body = (await _client(token)("GET", f"{BASE}?page_size=2")).json()
        summary = body["summary"]
        # Counts active only: the expired record is excluded from active counts
        # and from the format distribution.
        assert summary["active_predictions"] == 4
        assert summary["format_distribution"] == {"test": 1, "odi": 2, "t20i": 1}
        # Recent predictions are newest-first and limited.
        recent_ids = [i["prediction_id"] for i in summary["recent_predictions"]]
        assert recent_ids[0] == "a"
        assert len(recent_ids) <= 5
        assert "e" not in recent_ids

    asyncio.run(run())


# ---------------------------------------------------------------------------
# Repository helper: owner normalization
# ---------------------------------------------------------------------------


def test_parse_user_object_id_handles_objectid_and_strings():
    oid = ObjectId()
    assert parse_user_object_id(oid) == oid
    assert parse_user_object_id(str(oid)) == oid
    assert parse_user_object_id("legacy-string-id") == "legacy-string-id"
