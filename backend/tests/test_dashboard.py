"""Dedicated tests for Checkpoint 5E: personal dashboard backend.

Covers ``GET /api/v1/users/me/dashboard``: authentication, account summary,
owner-scoped personal counts, expired/anonymous prediction exclusion, format
distribution, recent-activity ordering and limits, cross-user isolation, empty
states, missing player metadata, response-schema safety, and regression of the
existing Favorites / Saved Comparisons / Prediction History endpoints.

Uses the existing FastAPI lifespan + real MongoDB conventions of
``test_saved_comparisons.py``: every test runs against a fresh isolated test
database that is dropped afterwards.
"""

from __future__ import annotations

import asyncio
import os
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from bson import ObjectId
from pymongo import AsyncMongoClient

os.environ.setdefault("MONGODB_URI", "mongodb://localhost:27017")
os.environ.setdefault("MONGODB_DATABASE", "beyond_xi_test")

from app.core.config import Settings
from app.core.security import create_access_token
from app.main import create_app
from app.schemas.dashboard import DashboardResponse

DB_NAME = "beyond_xi_dashboard_api_test"
MONGO_URI = "mongodb://localhost:27017"
BASE = "/api/v1/users/me/dashboard"
PREDICTION_DATE = "2026-12-10"

FAVORITES_BASE = "/api/v1/users/me/favorites"
PREDICTIONS_BASE = "/api/v1/users/me/predictions"
COMPARISONS_BASE = "/api/v1/users/me/comparisons"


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


async def _create_indexes() -> None:
    """Mirror the production indexes that make duplicate handling behave the
    same way against the test database."""
    client = AsyncMongoClient(MONGO_URI)
    try:
        database = client[DB_NAME]
        await database["favorites"].create_index(
            [("user_id", 1), ("player_id", 1)], unique=True
        )
        await database["favorites"].create_index([("user_id", 1), ("created_at", 1)])
        await database["comparisons"].create_index(
            [("user_id", 1), ("signature", 1)], unique=True
        )
        await database["comparisons"].create_index([("user_id", 1), ("created_at", 1)])
        await database["predictions"].create_index(
            [("prediction_id", 1)], unique=True
        )
        await database["predictions"].create_index(
            [("user_id", 1), ("generated_at", -1)]
        )
        await database["players"].create_index([("player_id", 1)], unique=True)
    finally:
        await client.close()


@pytest.fixture(autouse=True)
def _isolated_db():
    asyncio.run(_reset())
    asyncio.run(_create_indexes())
    yield
    asyncio.run(_reset())


async def _seed_user(
    *,
    uid: str | None = None,
    full_name: str = "Dashboard User",
    role: str = "user",
    created_at: datetime | None = None,
) -> tuple[str, dict, str]:
    """Seed a user and return ``(user_id, user_doc, access_token)``."""
    uid = uid or str(ObjectId())
    created_at = created_at or datetime.now(timezone.utc)
    user_doc = {
        "_id": ObjectId(uid),
        "full_name": full_name,
        "email": f"{uid}@x.com",
        "role": role,
        "created_at": created_at,
        "password_hash": "$2b$12$realhashshouldneverleak",
    }
    client = AsyncMongoClient(MONGO_URI)
    try:
        await client[DB_NAME]["users"].insert_one(user_doc)
    finally:
        await client.close()
    token, _ = create_access_token(
        user_id=uid, role=role, settings=_settings()
    )
    return uid, user_doc, token


async def _seed_player(player_id: str, name: str | None = "Batter One") -> None:
    client = AsyncMongoClient(MONGO_URI)
    try:
        await client[DB_NAME]["players"].insert_one(
            {
                "player_id": player_id,
                "source_names": [name] if name else [],
            }
        )
    finally:
        await client.close()


def _prediction_doc(
    prediction_id: str,
    *,
    user_id=ObjectId(),
    fmt: str = "test",
    generated_at: datetime | None = None,
    expires_at: datetime | None = None,
    player_id: str = "player-1",
    predicted_runs: float = 34.6,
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
        "predicted_runs": predicted_runs,
        "generated_at": generated_at,
        "expires_at": expires_at,
        # Internal fields that must never leak through the dashboard contract.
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


def _favorite_doc(
    player_id: str,
    *,
    user_id=ObjectId(),
    created_at: datetime | None = None,
) -> dict:
    return {
        "user_id": user_id,
        "player_id": player_id,
        "created_at": created_at or datetime.now(timezone.utc),
    }


def _comparison_doc(
    comparison_id: ObjectId | None = None,
    *,
    user_id=ObjectId(),
    player_ids: list[str] | None = None,
    fmt: str = "all",
    created_at: datetime | None = None,
    label: str | None = None,
    signature: str | None = None,
) -> dict:
    created_at = created_at or datetime.now(timezone.utc)
    player_ids = player_ids or ["player-1", "player-2"]
    document: dict = {
        "user_id": user_id,
        "format": fmt,
        "player_ids": list(player_ids),
        "signature": signature or str(ObjectId()),
        "created_at": created_at,
        "updated_at": created_at,
    }
    if label is not None:
        document["label"] = label
    if comparison_id is not None:
        document["_id"] = comparison_id
    return document


async def _insert(collection: str, docs: list[dict]) -> None:
    if not docs:
        return
    client = AsyncMongoClient(MONGO_URI)
    try:
        await client[DB_NAME][collection].insert_many(docs)
    finally:
        await client.close()


async def _count(collection: str) -> int:
    client = AsyncMongoClient(MONGO_URI)
    try:
        return await client[DB_NAME][collection].count_documents({})
    finally:
        await client.close()


def _client(token: str | None = None):
    """Async callable performing one request against a freshly started app."""

    async def run(method: str, path: str, **kwargs):
        application = create_app(_settings())
        async with application.router.lifespan_context(application):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=application),
                base_url="http://test",
            ) as client:
                headers = (
                    {"Authorization": f"Bearer {token}"} if token else {}
                )
                return await client.request(
                    method, path, headers=headers, **kwargs
                )

    return run


# ---------------------------------------------------------------------------
# 1. Authentication
# ---------------------------------------------------------------------------


def test_dashboard_requires_authentication():
    async def run():
        response = await _client()("GET", BASE)
        assert response.status_code == 401

    asyncio.run(run())


def test_dashboard_rejects_invalid_token():
    async def run():
        response = await _client("not-a-real-token")("GET", BASE)
        assert response.status_code == 401

    asyncio.run(run())


def test_dashboard_ignores_client_supplied_user_id():
    """A ``user_id`` query parameter can never redirect the dashboard."""
    async def run():
        uid, _doc, token = await _seed_user(full_name="Real Owner")
        other_uid, _other, _t = await _seed_user(full_name="Other Owner")
        await _insert(
            "favorites",
            [
                _favorite_doc("p1", user_id=ObjectId(uid)),
                _favorite_doc("p2", user_id=ObjectId(other_uid)),
                _favorite_doc("p3", user_id=ObjectId(other_uid)),
            ],
        )
        response = await _client(token)(
            "GET", f"{BASE}?user_id={other_uid}"
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["account"]["full_name"] == "Real Owner"
        # Only the token owner's single favorite is counted.
        assert body["personal_summary"]["total_favorites"] == 1
        assert [
            f["player_id"] for f in body["recent_activity"]["recent_favorites"]
        ] == ["p1"]

    asyncio.run(run())


# ---------------------------------------------------------------------------
# 2. Account summary
# ---------------------------------------------------------------------------


def test_dashboard_account_information():
    async def run():
        created_at = datetime(2025, 3, 4, 5, 6, 7, tzinfo=timezone.utc)
        _uid, _doc, token = await _seed_user(
            full_name="Ada Bowler",
            role="admin",
            created_at=created_at,
        )
        response = await _client(token)("GET", BASE)
        assert response.status_code == 200, response.text
        account = response.json()["account"]
        assert account["full_name"] == "Ada Bowler"
        assert account["email"].endswith("@x.com")
        assert account["role"] == "admin"
        assert account["created_at"].startswith("2025-03-04T05:06:07")

    asyncio.run(run())


# ---------------------------------------------------------------------------
# 3. Personal counts
# ---------------------------------------------------------------------------


def test_dashboard_personal_counts():
    async def run():
        uid, _doc, token = await _seed_user()
        owner = ObjectId(uid)
        now = datetime.now(timezone.utc)
        await _insert(
            "predictions",
            [
                _prediction_doc("p-1", user_id=owner, fmt="test", generated_at=now),
                _prediction_doc(
                    "p-2", user_id=owner, fmt="odi", generated_at=now - timedelta(minutes=1)
                ),
            ],
        )
        await _insert(
            "favorites",
            [
                _favorite_doc("f1", user_id=owner, created_at=now),
                _favorite_doc("f2", user_id=owner, created_at=now - timedelta(minutes=1)),
                _favorite_doc("f3", user_id=owner, created_at=now - timedelta(minutes=2)),
            ],
        )
        await _insert(
            "comparisons",
            [
                _comparison_doc(user_id=owner, created_at=now),
                _comparison_doc(user_id=owner, created_at=now - timedelta(minutes=1)),
            ],
        )
        body = (await _client(token)("GET", BASE)).json()
        summary = body["personal_summary"]
        assert summary["total_active_predictions"] == 2
        assert summary["total_favorites"] == 3
        assert summary["total_saved_comparisons"] == 2

    asyncio.run(run())


# ---------------------------------------------------------------------------
# 4. Expired predictions excluded
# ---------------------------------------------------------------------------


def test_dashboard_prediction_counts_exclude_expired():
    async def run():
        uid, _doc, token = await _seed_user()
        owner = ObjectId(uid)
        now = datetime.now(timezone.utc)
        await _insert(
            "predictions",
            [
                _prediction_doc(
                    "active-1",
                    user_id=owner,
                    fmt="test",
                    generated_at=now,
                    expires_at=now + timedelta(days=90),
                ),
                # Expired but physically present (TTL deletion is async).
                _prediction_doc(
                    "expired-1",
                    user_id=owner,
                    fmt="test",
                    generated_at=now - timedelta(days=100),
                    expires_at=now - timedelta(days=10),
                ),
            ],
        )
        body = (await _client(token)("GET", BASE)).json()
        assert body["personal_summary"]["total_active_predictions"] == 1
        assert body["prediction_format_distribution"] == {
            "test": 1,
            "odi": 0,
            "t20i": 0,
        }
        recent_ids = [
            item["prediction_id"]
            for item in body["recent_activity"]["recent_predictions"]
        ]
        assert recent_ids == ["active-1"]
        # The expired document really is still stored.
        assert await _count("predictions") == 2

    asyncio.run(run())


# ---------------------------------------------------------------------------
# 5. Anonymous predictions excluded
# ---------------------------------------------------------------------------


def test_dashboard_excludes_anonymous_predictions():
    async def run():
        uid, _doc, token = await _seed_user()
        owner = ObjectId(uid)
        now = datetime.now(timezone.utc)
        await _insert(
            "predictions",
            [
                _prediction_doc("mine", user_id=owner, fmt="test", generated_at=now),
                _prediction_doc("anon-1", user_id=None, fmt="odi", generated_at=now),
                _prediction_doc(
                    "anon-2", user_id=None, fmt="t20i", generated_at=now - timedelta(minutes=1)
                ),
            ],
        )
        body = (await _client(token)("GET", BASE)).json()
        assert body["personal_summary"]["total_active_predictions"] == 1
        assert body["prediction_format_distribution"] == {
            "test": 1,
            "odi": 0,
            "t20i": 0,
        }
        assert [
            item["prediction_id"]
            for item in body["recent_activity"]["recent_predictions"]
        ] == ["mine"]

    asyncio.run(run())


# ---------------------------------------------------------------------------
# 6. Format distribution
# ---------------------------------------------------------------------------


def test_dashboard_prediction_format_distribution():
    async def run():
        uid, _doc, token = await _seed_user()
        owner = ObjectId(uid)
        now = datetime.now(timezone.utc)
        await _insert(
            "predictions",
            [
                _prediction_doc("t1", user_id=owner, fmt="test", generated_at=now),
                _prediction_doc(
                    "t2", user_id=owner, fmt="test", generated_at=now - timedelta(minutes=1)
                ),
                _prediction_doc(
                    "o1", user_id=owner, fmt="odi", generated_at=now - timedelta(minutes=2)
                ),
                _prediction_doc(
                    "o2", user_id=owner, fmt="odi", generated_at=now - timedelta(minutes=3)
                ),
                _prediction_doc(
                    "o3", user_id=owner, fmt="odi", generated_at=now - timedelta(minutes=4)
                ),
                _prediction_doc(
                    "x1", user_id=owner, fmt="t20i", generated_at=now - timedelta(minutes=5)
                ),
            ],
        )
        body = (await _client(token)("GET", BASE)).json()
        assert body["prediction_format_distribution"] == {
            "test": 2,
            "odi": 3,
            "t20i": 1,
        }
        assert body["personal_summary"]["total_active_predictions"] == 6

    asyncio.run(run())


# ---------------------------------------------------------------------------
# 7. Favorites count is user scoped
# ---------------------------------------------------------------------------


def test_dashboard_favorites_count_is_user_scoped():
    async def run():
        uid, _doc, token = await _seed_user()
        other_uid, _other, _t = await _seed_user()
        now = datetime.now(timezone.utc)
        await _insert(
            "favorites",
            [
                _favorite_doc("mine-1", user_id=ObjectId(uid), created_at=now),
                _favorite_doc(
                    "mine-2",
                    user_id=ObjectId(uid),
                    created_at=now - timedelta(minutes=1),
                ),
                _favorite_doc("theirs-1", user_id=ObjectId(other_uid), created_at=now),
            ],
        )
        body = (await _client(token)("GET", BASE)).json()
        assert body["personal_summary"]["total_favorites"] == 2
        assert [
            item["player_id"]
            for item in body["recent_activity"]["recent_favorites"]
        ] == ["mine-1", "mine-2"]

    asyncio.run(run())


# ---------------------------------------------------------------------------
# 8. Saved comparison count is user scoped
# ---------------------------------------------------------------------------


def test_dashboard_comparison_count_is_user_scoped():
    async def run():
        uid, _doc, token = await _seed_user()
        other_uid, _other, _t = await _seed_user()
        now = datetime.now(timezone.utc)
        await _insert(
            "comparisons",
            [
                _comparison_doc(user_id=ObjectId(uid), created_at=now, label="mine"),
                _comparison_doc(
                    user_id=ObjectId(other_uid), created_at=now, label="theirs"
                ),
                _comparison_doc(
                    user_id=ObjectId(other_uid),
                    created_at=now - timedelta(minutes=1),
                    label="theirs-2",
                ),
            ],
        )
        body = (await _client(token)("GET", BASE)).json()
        assert body["personal_summary"]["total_saved_comparisons"] == 1
        comparisons = body["recent_activity"]["recent_comparisons"]
        assert [item["label"] for item in comparisons] == ["mine"]

    asyncio.run(run())


# ---------------------------------------------------------------------------
# 9-11. Recent activity ordering
# ---------------------------------------------------------------------------


def test_dashboard_recent_predictions_newest_first():
    async def run():
        uid, _doc, token = await _seed_user()
        owner = ObjectId(uid)
        await _seed_player("player-1", "Batter One")
        base = datetime.now(timezone.utc)
        await _insert(
            "predictions",
            [
                _prediction_doc(
                    "old", user_id=owner, generated_at=base - timedelta(minutes=3)
                ),
                _prediction_doc(
                    "mid", user_id=owner, generated_at=base - timedelta(minutes=2)
                ),
                _prediction_doc("new", user_id=owner, generated_at=base),
            ],
        )
        items = (await _client(token)("GET", BASE)).json()["recent_activity"][
            "recent_predictions"
        ]
        assert [item["prediction_id"] for item in items] == ["new", "mid", "old"]
        assert all(item["player_name"] == "Batter One" for item in items)

    asyncio.run(run())


def test_dashboard_recent_favorites_newest_first():
    async def run():
        uid, _doc, token = await _seed_user()
        owner = ObjectId(uid)
        base = datetime.now(timezone.utc)
        await _insert(
            "favorites",
            [
                _favorite_doc("p-old", user_id=owner, created_at=base - timedelta(minutes=2)),
                _favorite_doc("p-mid", user_id=owner, created_at=base - timedelta(minutes=1)),
                _favorite_doc("p-new", user_id=owner, created_at=base),
            ],
        )
        items = (await _client(token)("GET", BASE)).json()["recent_activity"][
            "recent_favorites"
        ]
        assert [item["player_id"] for item in items] == ["p-new", "p-mid", "p-old"]

    asyncio.run(run())


def test_dashboard_recent_comparisons_newest_first():
    async def run():
        uid, _doc, token = await _seed_user()
        owner = ObjectId(uid)
        base = datetime.now(timezone.utc)
        await _insert(
            "comparisons",
            [
                _comparison_doc(user_id=owner, created_at=base - timedelta(minutes=2), label="old"),
                _comparison_doc(user_id=owner, created_at=base - timedelta(minutes=1), label="mid"),
                _comparison_doc(user_id=owner, created_at=base, label="new"),
            ],
        )
        items = (await _client(token)("GET", BASE)).json()["recent_activity"][
            "recent_comparisons"
        ]
        assert [item["label"] for item in items] == ["new", "mid", "old"]

    asyncio.run(run())


# ---------------------------------------------------------------------------
# 12. Recent activity limited to five per category
# ---------------------------------------------------------------------------


def test_dashboard_recent_activity_limited_to_five():
    async def run():
        uid, _doc, token = await _seed_user()
        owner = ObjectId(uid)
        base = datetime.now(timezone.utc)
        await _seed_player("player-1", "Batter One")
        await _seed_player("player-2", "Batter Two")

        await _insert(
            "predictions",
            [
                _prediction_doc(
                    f"pred-{i}",
                    user_id=owner,
                    generated_at=base - timedelta(minutes=i),
                )
                for i in range(9)
            ],
        )
        await _insert(
            "favorites",
            [
                _favorite_doc(
                    f"fav-{i}",
                    user_id=owner,
                    created_at=base - timedelta(minutes=i),
                )
                for i in range(9)
            ],
        )
        await _insert(
            "comparisons",
            [
                _comparison_doc(
                    user_id=owner,
                    created_at=base - timedelta(minutes=i),
                    label=f"cmp-{i}",
                )
                for i in range(9)
            ],
        )

        body = (await _client(token)("GET", BASE)).json()
        activity = body["recent_activity"]
        assert len(activity["recent_predictions"]) == 5
        assert len(activity["recent_favorites"]) == 5
        assert len(activity["recent_comparisons"]) == 5
        # ...and they are the five newest, not an arbitrary subset.
        assert [p["prediction_id"] for p in activity["recent_predictions"]] == [
            "pred-0",
            "pred-1",
            "pred-2",
            "pred-3",
            "pred-4",
        ]
        assert [f["player_id"] for f in activity["recent_favorites"]] == [
            "fav-0",
            "fav-1",
            "fav-2",
            "fav-3",
            "fav-4",
        ]
        assert [c["label"] for c in activity["recent_comparisons"]] == [
            "cmp-0",
            "cmp-1",
            "cmp-2",
            "cmp-3",
            "cmp-4",
        ]
        # Counts still reflect the full history, not just the recent slice.
        assert body["personal_summary"]["total_active_predictions"] == 9
        assert body["personal_summary"]["total_favorites"] == 9
        assert body["personal_summary"]["total_saved_comparisons"] == 9

    asyncio.run(run())


# ---------------------------------------------------------------------------
# 13. Cross-user isolation
# ---------------------------------------------------------------------------


def test_dashboard_cross_user_isolation():
    async def run():
        u1, _d1, t1 = await _seed_user()
        u2, _d2, t2 = await _seed_user()
        owner1, owner2 = ObjectId(u1), ObjectId(u2)
        now = datetime.now(timezone.utc)
        await _seed_player("player-1", "Batter One")
        await _seed_player("player-2", "Batter Two")

        await _insert(
            "predictions",
            [
                _prediction_doc("u1-pred", user_id=owner1, generated_at=now),
                _prediction_doc("u2-pred", user_id=owner2, generated_at=now),
            ],
        )
        await _insert(
            "favorites",
            [
                _favorite_doc("u1-fav", user_id=owner1, created_at=now),
                _favorite_doc("u2-fav", user_id=owner2, created_at=now),
            ],
        )
        await _insert(
            "comparisons",
            [
                _comparison_doc(user_id=owner1, created_at=now, label="u1-cmp"),
                _comparison_doc(user_id=owner2, created_at=now, label="u2-cmp"),
            ],
        )

        body1 = (await _client(t1)("GET", BASE)).json()
        body2 = (await _client(t2)("GET", BASE)).json()

        assert body1["personal_summary"]["total_active_predictions"] == 1
        assert body2["personal_summary"]["total_active_predictions"] == 1
        assert [p["prediction_id"] for p in body1["recent_activity"]["recent_predictions"]] == ["u1-pred"]
        assert [p["prediction_id"] for p in body2["recent_activity"]["recent_predictions"]] == ["u2-pred"]
        assert [f["player_id"] for f in body1["recent_activity"]["recent_favorites"]] == ["u1-fav"]
        assert [f["player_id"] for f in body2["recent_activity"]["recent_favorites"]] == ["u2-fav"]
        assert [c["label"] for c in body1["recent_activity"]["recent_comparisons"]] == ["u1-cmp"]
        assert [c["label"] for c in body2["recent_activity"]["recent_comparisons"]] == ["u2-cmp"]
        # No user identifier of the other account appears anywhere.
        assert u2 not in str(body1)
        assert u1 not in str(body2)

    asyncio.run(run())


# ---------------------------------------------------------------------------
# 14. Empty dashboard
# ---------------------------------------------------------------------------


def test_dashboard_empty_response():
    async def run():
        _uid, _doc, token = await _seed_user()
        response = await _client(token)("GET", BASE)
        assert response.status_code == 200, response.text
        body = response.json()

        assert body["personal_summary"] == {
            "total_active_predictions": 0,
            "total_favorites": 0,
            "total_saved_comparisons": 0,
        }
        assert body["prediction_format_distribution"] == {
            "test": 0,
            "odi": 0,
            "t20i": 0,
        }
        assert body["recent_activity"] == {
            "recent_predictions": [],
            "recent_favorites": [],
            "recent_comparisons": [],
        }

    asyncio.run(run())


# ---------------------------------------------------------------------------
# 15. Missing player metadata
# ---------------------------------------------------------------------------


def test_dashboard_missing_player_metadata_is_graceful():
    async def run():
        uid, _doc, token = await _seed_user()
        owner = ObjectId(uid)
        now = datetime.now(timezone.utc)
        # No player records seeded at all, and one favorite/player id that
        # has a player record with an empty source_names list.
        await _seed_player("unnamed", name=None)
        await _insert(
            "predictions",
            [_prediction_doc("ghost-pred", user_id=owner, player_id="ghost-player", generated_at=now)],
        )
        await _insert(
            "favorites",
            [
                _favorite_doc("ghost-player", user_id=owner, created_at=now),
                _favorite_doc("unnamed", user_id=owner, created_at=now - timedelta(minutes=1)),
            ],
        )
        await _insert(
            "comparisons",
            [_comparison_doc(user_id=owner, player_ids=["ghost-player", "unnamed"], created_at=now)],
        )

        response = await _client(token)("GET", BASE)
        assert response.status_code == 200, response.text
        activity = response.json()["recent_activity"]

        prediction = activity["recent_predictions"][0]
        assert prediction["player_id"] == "ghost-player"
        assert prediction["player_name"] is None

        favorites = {f["player_id"]: f for f in activity["recent_favorites"]}
        assert favorites["ghost-player"]["player_name"] is None
        assert favorites["unnamed"]["player_name"] is None

        comparison = activity["recent_comparisons"][0]
        assert [p["player_id"] for p in comparison["players"]] == [
            "ghost-player",
            "unnamed",
        ]
        assert [p["name"] for p in comparison["players"]] == [None, None]

    asyncio.run(run())


# ---------------------------------------------------------------------------
# 16. Response schema safety
# ---------------------------------------------------------------------------


def test_dashboard_response_schema_safety():
    async def run():
        uid, _doc, token = await _seed_user()
        owner = ObjectId(uid)
        now = datetime.now(timezone.utc)
        await _seed_player("player-1", "Batter One")
        await _insert(
            "predictions",
            [_prediction_doc("visible", user_id=owner, generated_at=now)],
        )
        await _insert(
            "favorites", [_favorite_doc("player-1", user_id=owner, created_at=now)]
        )
        await _insert(
            "comparisons",
            [_comparison_doc(user_id=owner, created_at=now, label="mine")],
        )

        response = await _client(token)("GET", BASE)
        assert response.status_code == 200, response.text
        body = response.json()

        assert set(body.keys()) == {
            "account",
            "personal_summary",
            "prediction_format_distribution",
            "recent_activity",
        }
        assert set(body["account"].keys()) == {
            "full_name",
            "email",
            "role",
            "created_at",
        }
        assert set(body["personal_summary"].keys()) == {
            "total_active_predictions",
            "total_favorites",
            "total_saved_comparisons",
        }
        assert set(body["prediction_format_distribution"].keys()) == {
            "test",
            "odi",
            "t20i",
        }
        assert set(body["recent_activity"].keys()) == {
            "recent_predictions",
            "recent_favorites",
            "recent_comparisons",
        }
        assert set(body["recent_activity"]["recent_favorites"][0].keys()) == {
            "player_id",
            "player_name",
            "created_at",
        }
        assert set(body["recent_activity"]["recent_predictions"][0].keys()) == {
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
        # Existing saved-comparison contract, unchanged.
        assert set(body["recent_activity"]["recent_comparisons"][0].keys()) == {
            "id",
            "format",
            "player_ids",
            "players",
            "label",
            "created_at",
            "updated_at",
        }

        raw = response.text
        for forbidden in (
            '"_id"',
            '"user_id"',
            '"password_hash"',
            '"artifact_sha256"',
            '"preprocessing_artifact_sha256"',
            '"feature_schema_sha256"',
            '"source_snapshot_id"',
            '"explanation"',
            '"model_type"',
            '"model_version"',
            '"signature"',
        ):
            assert forbidden not in raw, forbidden

        # The payload also round-trips through the typed schema.
        parsed = DashboardResponse.model_validate(body)
        assert parsed.personal_summary.total_active_predictions == 1

    asyncio.run(run())


# ---------------------------------------------------------------------------
# 17. Existing endpoints remain unchanged
# ---------------------------------------------------------------------------


def test_existing_favorites_comparisons_history_endpoints_unchanged():
    async def run():
        uid, _doc, token = await _seed_user()
        owner = ObjectId(uid)
        now = datetime.now(timezone.utc)
        await _seed_player("player-1", "Batter One")
        await _seed_player("player-2", "Batter Two")
        # Player statistics are required by the comparison service when a
        # comparison is created through the public endpoint.
        for player_id in ("player-1", "player-2"):
            await _insert(
                "player_statistics",
                [
                    {
                        "player_id": player_id,
                        "source_table": "player_career_statistics",
                        "format": "all",
                        "super_over": False,
                        "matches": 10,
                        "batting_runs": 500,
                    }
                ],
            )
        await _insert(
            "predictions",
            [_prediction_doc("hist-1", user_id=owner, generated_at=now)],
        )

        request = _client(token)

        # Favorites: create, list, delete.
        created = await request("POST", f"{FAVORITES_BASE}/player-1")
        assert created.status_code == 201, created.text
        listed = await request("GET", FAVORITES_BASE)
        assert listed.status_code == 200
        assert [item["player_id"] for item in listed.json()] == ["player-1"]
        voided = await request("DELETE", f"{FAVORITES_BASE}/player-1")
        assert voided.status_code == 204

        # Saved comparisons: create, list, delete.
        created_cmp = await request(
            "POST",
            COMPARISONS_BASE,
            json={"format": "all", "player_ids": ["player-1", "player-2"], "label": "pair"},
        )
        assert created_cmp.status_code == 201, created_cmp.text
        comparison_id = created_cmp.json()["id"]
        listed_cmp = await request("GET", COMPARISONS_BASE)
        assert listed_cmp.status_code == 200
        assert [c["label"] for c in listed_cmp.json()["items"]] == ["pair"]
        deleted_cmp = await request("DELETE", f"{COMPARISONS_BASE}/{comparison_id}")
        assert deleted_cmp.status_code == 204

        # Prediction history: paginated response with dashboard-compatible summary.
        history = await request("GET", f"{PREDICTIONS_BASE}?page=1&page_size=20")
        assert history.status_code == 200, history.text
        history_body = history.json()
        assert [item["prediction_id"] for item in history_body["items"]] == ["hist-1"]
        assert history_body["total"] == 1
        assert history_body["summary"]["active_predictions"] == 1
        assert history_body["summary"]["format_distribution"] == {"test": 1}
        assert [p["prediction_id"] for p in history_body["summary"]["recent_predictions"]] == ["hist-1"]

    asyncio.run(run())
