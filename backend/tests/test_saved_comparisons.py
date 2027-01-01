from __future__ import annotations

import asyncio
import os
from datetime import datetime, timezone

import httpx
import pytest
from bson import ObjectId
from pymongo import AsyncMongoClient

os.environ.setdefault("MONGODB_URI", "mongodb://localhost:27017")
os.environ.setdefault("MONGODB_DATABASE", "beyond_xi_test")

from app.core.config import Settings
from app.core.security import create_access_token
from app.main import create_app

DB_NAME = "beyond_xi_saved_comparisons_api_test"
MONGO_URI = "mongodb://localhost:27017"
BASE = "/api/v1/users/me/comparisons"

PLAYER_A = "ba607b88"
PLAYER_B = "014da3d8"
PLAYER_C = "player-c"
PLAYER_D = "player-d"
PLAYER_E = "player-e"
ALL_PLAYERS = [PLAYER_A, PLAYER_B, PLAYER_C, PLAYER_D, PLAYER_E]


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


async def _create_comparison_indexes() -> None:
    """Mirror the production index definitions so duplicate-key races behave
    the same way here as against the live database."""
    client = AsyncMongoClient(MONGO_URI)
    try:
        collection = client[DB_NAME]["comparisons"]
        await collection.create_index(
            [("user_id", 1), ("signature", 1)],
            unique=True,
        )
        await collection.create_index([("user_id", 1), ("created_at", 1)])
    finally:
        await client.close()


@pytest.fixture(autouse=True)
def _isolated_db():
    asyncio.run(_reset())
    asyncio.run(_create_comparison_indexes())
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
                "full_name": "U",
                "email": f"{uid}@x.com",
                "role": "user",
                "created_at": datetime.now(timezone.utc),
            }
        )
    finally:
        await client.close()
    token, _ = create_access_token(
        user_id=uid,
        role="user",
        settings=_settings(),
    )
    return uid, token


async def _seed_players(player_ids: list[str] | None = None) -> None:
    player_ids = player_ids or ALL_PLAYERS
    client = AsyncMongoClient(MONGO_URI)
    try:
        database = client[DB_NAME]
        for player_id in player_ids:
            await database["players"].insert_one(
                {
                    "player_id": player_id,
                    "source_names": [f"Name {player_id}"],
                }
            )
            await database["player_statistics"].insert_one(
                {
                    "player_id": player_id,
                    "source_table": "player_career_statistics",
                    "format": "all",
                    "super_over": False,
                    "matches": 10,
                    "batting_runs": 500,
                }
            )
            await database["player_statistics"].insert_one(
                {
                    "player_id": player_id,
                    "source_table": "player_format_statistics",
                    "format": "odi",
                    "super_over": False,
                    "matches": 5,
                    "batting_runs": 200,
                }
            )
    finally:
        await client.close()


def _client(token: str | None = None):
    """Return an async callable that performs one request against a freshly
    started application (real lifespan) and its test database."""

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


async def _count_comparisons(**query) -> int:
    client = AsyncMongoClient(MONGO_URI)
    try:
        return await client[DB_NAME]["comparisons"].count_documents(query)
    finally:
        await client.close()


# --- Authentication -------------------------------------------------------


def test_authentication_required_for_all_endpoints():
    async def run():
        request = _client()
        for method, path, kwargs in [
            ("GET", BASE, {}),
            (
                "POST",
                BASE,
                {"json": {"format": "all", "player_ids": [PLAYER_A, PLAYER_B]}},
            ),
            ("DELETE", f"{BASE}/{ObjectId()}", {}),
        ]:
            response = await request(method, path, **kwargs)
            assert response.status_code in (401, 403), (
                method,
                path,
                response.status_code,
            )

    asyncio.run(run())


def test_authentication_rejects_invalid_token():
    async def run():
        request = _client("not-a-real-token")
        response = await request("GET", BASE)
        assert response.status_code == 401

    asyncio.run(run())


# --- Save + retrieve ------------------------------------------------------


def test_save_and_retrieve_two_player_comparison():
    async def run():
        uid, token = await _seed_user()
        await _seed_players()
        request = _client(token)

        response = await request(
            "POST",
            BASE,
            json={
                "format": "odi",
                "player_ids": [PLAYER_B, PLAYER_A],
                "label": "Opening pair",
            },
        )
        assert response.status_code == 201, response.text
        body = response.json()
        assert body["format"] == "odi"
        # Selection order is preserved: Player A and Player B are distinct roles.
        assert body["player_ids"] == [PLAYER_B, PLAYER_A]
        assert [p["player_id"] for p in body["players"]] == [
            PLAYER_B,
            PLAYER_A,
        ]
        assert [p["name"] for p in body["players"]] == [
            f"Name {PLAYER_B}",
            f"Name {PLAYER_A}",
        ]
        assert body["label"] == "Opening pair"
        assert ObjectId(body["id"])

        listing = await request("GET", BASE)
        assert listing.status_code == 200
        payload = listing.json()
        assert payload["total"] == 1
        assert payload["items"][0]["id"] == body["id"]
        assert payload["items"][0]["player_ids"] == [PLAYER_B, PLAYER_A]

        # The stored document is owner-scoped with the authenticated ObjectId.
        client = AsyncMongoClient(MONGO_URI)
        try:
            stored = await client[DB_NAME]["comparisons"].find_one(
                {"_id": ObjectId(body["id"])}
            )
        finally:
            await client.close()
        assert stored is not None
        assert stored["user_id"] == ObjectId(uid)
        assert stored["player_ids"] == [PLAYER_B, PLAYER_A]
        assert isinstance(stored["signature"], str)
        assert isinstance(stored["created_at"], datetime)
        assert isinstance(stored["updated_at"], datetime)

    asyncio.run(run())


def test_save_five_player_comparison():
    async def run():
        _uid, token = await _seed_user()
        await _seed_players()
        request = _client(token)
        response = await request(
            "POST",
            BASE,
            json={"format": "all", "player_ids": ALL_PLAYERS},
        )
        assert response.status_code == 201, response.text
        body = response.json()
        assert body["player_ids"] == ALL_PLAYERS
        assert len(body["players"]) == 5
        assert body["label"] is None

    asyncio.run(run())


def test_default_format_is_all():
    async def run():
        _uid, token = await _seed_user()
        await _seed_players()
        request = _client(token)
        response = await request(
            "POST", BASE, json={"player_ids": [PLAYER_A, PLAYER_B]}
        )
        assert response.status_code == 201, response.text
        assert response.json()["format"] == "all"

    asyncio.run(run())


def test_list_is_newest_first():
    async def run():
        _uid, token = await _seed_user()
        await _seed_players()
        request = _client(token)
        first = await request(
            "POST", BASE, json={"player_ids": [PLAYER_A, PLAYER_B]}
        )
        second = await request(
            "POST", BASE, json={"player_ids": [PLAYER_C, PLAYER_D]}
        )
        assert first.status_code == 201 and second.status_code == 201
        listing = await request("GET", BASE)
        ids = [item["id"] for item in listing.json()["items"]]
        assert ids == [second.json()["id"], first.json()["id"]]

    asyncio.run(run())


# --- Validation -----------------------------------------------------------


def test_one_player_id_is_rejected():
    async def run():
        _uid, token = await _seed_user()
        await _seed_players()
        request = _client(token)
        response = await request(
            "POST", BASE, json={"player_ids": [PLAYER_A]}
        )
        assert response.status_code == 422
        assert await _count_comparisons() == 0

    asyncio.run(run())


def test_six_player_ids_are_rejected():
    async def run():
        _uid, token = await _seed_user()
        await _seed_players()
        request = _client(token)
        ids = ALL_PLAYERS + ["player-f"]
        response = await request("POST", BASE, json={"player_ids": ids})
        assert response.status_code == 422
        assert await _count_comparisons() == 0

    asyncio.run(run())


def test_duplicate_player_ids_are_rejected():
    async def run():
        _uid, token = await _seed_user()
        await _seed_players()
        request = _client(token)
        response = await request(
            "POST", BASE, json={"player_ids": [PLAYER_A, PLAYER_A]}
        )
        assert response.status_code == 422
        assert await _count_comparisons() == 0

    asyncio.run(run())


def test_invalid_format_is_rejected():
    async def run():
        _uid, token = await _seed_user()
        await _seed_players()
        request = _client(token)
        response = await request(
            "POST",
            BASE,
            json={
                "format": "first-class",
                "player_ids": [PLAYER_A, PLAYER_B],
            },
        )
        assert response.status_code == 422
        assert await _count_comparisons() == 0

    asyncio.run(run())


def test_uppercase_format_is_rejected():
    async def run():
        _uid, token = await _seed_user()
        await _seed_players()
        request = _client(token)
        response = await request(
            "POST",
            BASE,
            json={"format": "ODI", "player_ids": [PLAYER_A, PLAYER_B]},
        )
        assert response.status_code == 422

    asyncio.run(run())


def test_nonexistent_player_is_rejected():
    async def run():
        _uid, token = await _seed_user()
        await _seed_players()
        request = _client(token)
        response = await request(
            "POST",
            BASE,
            json={"player_ids": [PLAYER_A, "ghost-player"]},
        )
        assert response.status_code == 404
        assert "ghost-player" in response.json()["detail"][
            "missing_player_ids"
        ]
        assert await _count_comparisons() == 0

    asyncio.run(run())


def test_blank_player_id_is_rejected():
    async def run():
        _uid, token = await _seed_user()
        await _seed_players()
        request = _client(token)
        response = await request(
            "POST", BASE, json={"player_ids": [PLAYER_A, "   "]}
        )
        assert response.status_code == 422

    asyncio.run(run())


def test_overlong_label_is_rejected():
    async def run():
        _uid, token = await _seed_user()
        await _seed_players()
        request = _client(token)
        response = await request(
            "POST",
            BASE,
            json={
                "player_ids": [PLAYER_A, PLAYER_B],
                "label": "x" * 500,
            },
        )
        assert response.status_code == 422

    asyncio.run(run())


# --- Ownership injection --------------------------------------------------


def test_client_supplied_user_id_is_rejected():
    async def run():
        _uid, token = await _seed_user()
        other = str(ObjectId())
        await _seed_players()
        request = _client(token)
        response = await request(
            "POST",
            BASE,
            json={
                "user_id": other,
                "player_ids": [PLAYER_A, PLAYER_B],
            },
        )
        assert response.status_code == 422
        assert await _count_comparisons() == 0

    asyncio.run(run())


def test_ownership_comes_from_authenticated_identity_only():
    async def run():
        uid, token = await _seed_user()
        other_uid, other_token = await _seed_user()
        await _seed_players()
        request = _client(token)
        await request(
            "POST", BASE, json={"player_ids": [PLAYER_A, PLAYER_B]}
        )
        # The other user cannot see it, and the stored owner is the token's user.
        assert (await _client(other_token)("GET", BASE)).json()["total"] == 0
        client = AsyncMongoClient(MONGO_URI)
        try:
            owners = [
                doc["user_id"]
                async for doc in client[DB_NAME]["comparisons"].find({})
            ]
        finally:
            await client.close()
        assert owners == [ObjectId(uid)]
        assert ObjectId(other_uid) not in owners

    asyncio.run(run())


# --- Duplicate handling ---------------------------------------------------


def test_duplicate_save_is_idempotent():
    async def run():
        _uid, token = await _seed_user()
        await _seed_players()
        request = _client(token)
        payload = {"format": "t20i", "player_ids": [PLAYER_A, PLAYER_B]}
        first = await request("POST", BASE, json=payload)
        second = await request("POST", BASE, json=payload)
        assert first.status_code == 201
        assert second.status_code == 201
        assert first.json()["id"] == second.json()["id"]
        assert first.json()["created_at"] == second.json()["created_at"]
        assert await _count_comparisons() == 1

    asyncio.run(run())


def test_reversed_selection_is_a_distinct_comparison():
    async def run():
        _uid, token = await _seed_user()
        await _seed_players()
        request = _client(token)
        forward = await request(
            "POST", BASE, json={"player_ids": [PLAYER_A, PLAYER_B]}
        )
        reverse = await request(
            "POST", BASE, json={"player_ids": [PLAYER_B, PLAYER_A]}
        )
        assert forward.status_code == 201 and reverse.status_code == 201
        assert forward.json()["id"] != reverse.json()["id"]
        assert await _count_comparisons() == 2

    asyncio.run(run())


def test_different_formats_are_distinct_comparisons():
    async def run():
        _uid, token = await _seed_user()
        await _seed_players()
        request = _client(token)
        all_formats = await request(
            "POST",
            BASE,
            json={"format": "all", "player_ids": [PLAYER_A, PLAYER_B]},
        )
        odi = await request(
            "POST",
            BASE,
            json={"format": "odi", "player_ids": [PLAYER_A, PLAYER_B]},
        )
        assert all_formats.status_code == 201 and odi.status_code == 201
        assert all_formats.json()["id"] != odi.json()["id"]
        assert await _count_comparisons() == 2

    asyncio.run(run())


def test_concurrent_duplicate_submissions_store_one_row():
    async def run():
        _uid, token = await _seed_user()
        await _seed_players()
        payload = {"format": "odi", "player_ids": [PLAYER_A, PLAYER_B]}

        async def submit():
            return await _client(token)("POST", BASE, json=payload)

        responses = await asyncio.gather(*[submit() for _ in range(6)])
        assert all(r.status_code == 201 for r in responses), [
            r.text for r in responses
        ]
        ids = {r.json()["id"] for r in responses}
        assert len(ids) == 1
        assert await _count_comparisons() == 1

    asyncio.run(run())


# --- Isolation and deletion -----------------------------------------------


def test_cross_user_list_isolation():
    async def run():
        _uid1, token1 = await _seed_user()
        _uid2, token2 = await _seed_user()
        await _seed_players()
        await _client(token1)(
            "POST", BASE, json={"player_ids": [PLAYER_A, PLAYER_B]}
        )
        response = await _client(token2)("GET", BASE)
        assert response.status_code == 200
        assert response.json() == {"items": [], "total": 0}

    asyncio.run(run())


def test_identical_comparison_is_stored_per_user():
    async def run():
        _uid1, token1 = await _seed_user()
        _uid2, token2 = await _seed_user()
        await _seed_players()
        payload = {"player_ids": [PLAYER_A, PLAYER_B]}
        first = await _client(token1)("POST", BASE, json=payload)
        second = await _client(token2)("POST", BASE, json=payload)
        assert first.status_code == 201 and second.status_code == 201
        assert first.json()["id"] != second.json()["id"]
        assert await _count_comparisons() == 2

    asyncio.run(run())


def test_cross_user_delete_is_protected():
    async def run():
        _uid1, token1 = await _seed_user()
        _uid2, token2 = await _seed_user()
        await _seed_players()
        created = await _client(token1)(
            "POST", BASE, json={"player_ids": [PLAYER_A, PLAYER_B]}
        )
        comparison_id = created.json()["id"]
        response = await _client(token2)(
            "DELETE", f"{BASE}/{comparison_id}"
        )
        assert response.status_code == 404
        assert await _count_comparisons() == 1

    asyncio.run(run())


def test_successful_delete():
    async def run():
        _uid, token = await _seed_user()
        await _seed_players()
        created = await _client(token)(
            "POST", BASE, json={"player_ids": [PLAYER_A, PLAYER_B]}
        )
        comparison_id = created.json()["id"]
        response = await _client(token)(
            "DELETE", f"{BASE}/{comparison_id}"
        )
        assert response.status_code == 204
        assert response.content == b""
        assert await _count_comparisons() == 0

    asyncio.run(run())


def test_delete_nonexistent_comparison_returns_404():
    async def run():
        _uid, token = await _seed_user()
        response = await _client(token)(
            "DELETE", f"{BASE}/{ObjectId()}"
        )
        assert response.status_code == 404

    asyncio.run(run())


def test_delete_malformed_comparison_id_returns_404():
    async def run():
        _uid, token = await _seed_user()
        for bad_id in ["not-an-object-id", "123", "zzzzzzzzzzzz"]:
            response = await _client(token)(
                "DELETE", f"{BASE}/{bad_id}"
            )
            assert response.status_code == 404, bad_id

    asyncio.run(run())


def test_delete_twice_second_is_404():
    async def run():
        _uid, token = await _seed_user()
        await _seed_players()
        created = await _client(token)(
            "POST", BASE, json={"player_ids": [PLAYER_A, PLAYER_B]}
        )
        comparison_id = created.json()["id"]
        request = _client(token)
        assert (
            await request("DELETE", f"{BASE}/{comparison_id}")
        ).status_code == 204
        assert (
            await request("DELETE", f"{BASE}/{comparison_id}")
        ).status_code == 404

    asyncio.run(run())


# --- Empty / degraded reads ----------------------------------------------


def test_empty_saved_comparison_list():
    async def run():
        _uid, token = await _seed_user()
        response = await _client(token)("GET", BASE)
        assert response.status_code == 200
        assert response.json() == {"items": [], "total": 0}

    asyncio.run(run())


def test_missing_player_metadata_is_handled_gracefully():
    async def run():
        uid, token = await _seed_user()
        await _seed_players()
        created = await _client(token)(
            "POST", BASE, json={"player_ids": [PLAYER_A, PLAYER_B]}
        )
        # The players collection entry disappears after the comparison
        # was saved (for example a re-import).
        client = AsyncMongoClient(MONGO_URI)
        try:
            await client[DB_NAME]["players"].delete_many({})
        finally:
            await client.close()
        response = await _client(token)("GET", BASE)
        assert response.status_code == 200
        item = response.json()["items"][0]
        assert item["id"] == created.json()["id"]
        assert item["player_ids"] == [PLAYER_A, PLAYER_B]
        assert item["players"] == [
            {"player_id": PLAYER_A, "name": None},
            {"player_id": PLAYER_B, "name": None},
        ]

    asyncio.run(run())


def test_only_one_of_two_players_missing_metadata():
    async def run():
        uid, token = await _seed_user()
        await _seed_players()
        await _client(token)(
            "POST", BASE, json={"player_ids": [PLAYER_A, PLAYER_B]}
        )
        client = AsyncMongoClient(MONGO_URI)
        try:
            await client[DB_NAME]["players"].delete_one(
                {"player_id": PLAYER_B}
            )
        finally:
            await client.close()
        item = (await _client(token)("GET", BASE)).json()["items"][0]
        assert item["players"] == [
            {"player_id": PLAYER_A, "name": f"Name {PLAYER_A}"},
            {"player_id": PLAYER_B, "name": None},
        ]

    asyncio.run(run())


def test_player_display_name_missing_is_null():
    async def run():
        _uid, token = await _seed_user()
        await _seed_players()
        client = AsyncMongoClient(MONGO_URI)
        try:
            await client[DB_NAME]["players"].update_one(
                {"player_id": PLAYER_A},
                {"$set": {"source_names": []}},
            )
        finally:
            await client.close()
        await _client(token)(
            "POST", BASE, json={"player_ids": [PLAYER_A, PLAYER_B]}
        )
        item = (await _client(token)("GET", BASE)).json()["items"][0]
        assert item["players"][0] == {"player_id": PLAYER_A, "name": None}

    asyncio.run(run())


# --- Response schema safety ----------------------------------------------


def test_response_schema_has_no_internal_fields():
    async def run():
        _uid, token = await _seed_user()
        await _seed_players()
        await _client(token)(
            "POST",
            BASE,
            json={"player_ids": [PLAYER_A, PLAYER_B], "label": " Mine "},
        )
        listing = await _client(token)("GET", BASE)
        body = listing.json()
        assert set(body.keys()) == {"items", "total"}
        item = body["items"][0]
        assert set(item.keys()) == {
            "id",
            "format",
            "player_ids",
            "players",
            "label",
            "created_at",
            "updated_at",
        }
        assert item["label"] == "Mine"
        serialized = listing.text
        # Internal field *names* must never appear as JSON keys. (The
        # substring "_id" legitimately occurs inside "player_id".)
        for forbidden in (
            "_id",
            "user_id",
            "signature",
            "password",
            "password_hash",
            "created_at_internal",
        ):
            assert f'"{forbidden}":' not in serialized
        assert "password" not in serialized

    asyncio.run(run())


def test_created_response_has_no_internal_fields():
    async def run():
        _uid, token = await _seed_user()
        await _seed_players()
        response = await _client(token)(
            "POST", BASE, json={"player_ids": [PLAYER_A, PLAYER_B]}
        )
        item = response.json()
        assert set(item.keys()) == {
            "id",
            "format",
            "player_ids",
            "players",
            "label",
            "created_at",
            "updated_at",
        }
        assert '"signature":' not in response.text
        assert '"user_id":' not in response.text
        assert '"_id":' not in response.text

    asyncio.run(run())


def test_saved_comparison_can_still_be_opened_publicly():
    """The saved comparison remains valid for the public comparison API.

    This is the reason the save path reuses the existing comparison service
    for validation: anything that can be saved can also be re-compared.
    """

    async def run():
        _uid, token = await _seed_user()
        await _seed_players()
        created = await _client(token)(
            "POST",
            BASE,
            json={"format": "odi", "player_ids": [PLAYER_B, PLAYER_A]},
        )
        assert created.status_code == 201
        public = await _client()(
            "GET",
            "/api/v1/players/compare",
            params=[
                ("player_ids", PLAYER_B),
                ("player_ids", PLAYER_A),
                ("format", "odi"),
            ],
        )
        assert public.status_code == 200
        assert [p["player_id"] for p in public.json()["players"]] == [
            PLAYER_B,
            PLAYER_A,
        ]

    asyncio.run(run())


# --- Index definitions and idempotent initialization ----------------------


def test_index_definitions_and_repeated_initialization():
    """The shared initializer creates both comparison indexes and is safe to
    run repeatedly without creating duplicates."""
    from scripts.init_mongodb import run_initialization

    async def run():
        application_settings = Settings(
            mongodb_uri=MONGO_URI,
            mongodb_database="beyond_xi",
            beyond_xi_env="test",
        )
        await _reset()
        client = AsyncMongoClient(MONGO_URI)
        try:
            await client.drop_database("beyond_xi")
        finally:
            await client.close()
        try:
            assert await run_initialization(application_settings) == 0
            assert await run_initialization(application_settings) == 0

            client = AsyncMongoClient(MONGO_URI)
            try:
                database = client["beyond_xi"]
                assert "comparisons" in await database.list_collection_names()
                indexes = [
                    index
                    async for index in await database[
                        "comparisons"
                    ].list_indexes()
                ]
            finally:
                await client.close()

            by_key = {tuple(index["key"].items()): index for index in indexes}
            unique_index = by_key[
                (("user_id", 1), ("signature", 1))
            ]
            assert unique_index.get("unique") is True
            assert (("user_id", 1), ("created_at", 1)) in by_key
            # ``_id_`` plus exactly the two declared indexes, even after the
            # initializer ran twice.
            assert len(indexes) == 3
        finally:
            client = AsyncMongoClient(MONGO_URI)
            try:
                await client.drop_database("beyond_xi")
            finally:
                await client.close()

    asyncio.run(run())


def test_signature_is_deterministic_and_order_sensitive():
    from app.services.saved_comparisons import comparison_signature

    first = comparison_signature("odi", [PLAYER_A, PLAYER_B])
    second = comparison_signature("odi", [PLAYER_A, PLAYER_B])
    assert first == second
    assert comparison_signature("odi", [PLAYER_B, PLAYER_A]) != first
    assert comparison_signature("t20i", [PLAYER_A, PLAYER_B]) != first
