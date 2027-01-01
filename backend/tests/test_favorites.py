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

DB_NAME = "beyond_xi_favorites_api_test"
MONGO_URI = "mongodb://localhost:27017"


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
    await client.drop_database(DB_NAME)
    await client.close()


async def _create_favorites_index() -> None:
    client = AsyncMongoClient(MONGO_URI)
    await client[DB_NAME]["favorites"].create_index(
        [("user_id", 1), ("player_id", 1)],
        unique=True,
    )
    await client.close()


@pytest.fixture(autouse=True)
def _isolated_db():
    asyncio.run(_reset())
    asyncio.run(_create_favorites_index())
    yield
    asyncio.run(_reset())


async def _seed_user(uid: str) -> tuple[str, dict]:
    client = AsyncMongoClient(MONGO_URI)
    db = client[DB_NAME]
    user_doc = {"_id": ObjectId(uid), "full_name": "U", "email": f"{uid}@x.com", "role": "user", "created_at": datetime.now(timezone.utc)}
    await db["users"].insert_one(user_doc)
    settings = _settings()
    token, _ = create_access_token(user_id=uid, role="user", settings=settings)
    await client.close()
    return token, user_doc


async def _seed_player(pid: str) -> None:
    client = AsyncMongoClient(MONGO_URI)
    db = client[DB_NAME]
    await db["players"].insert_one({"player_id": pid, "source_names": [pid]})
    await client.close()


def _client(settings, token=None):
    async def run(method, path, **kw):
        app = create_app(settings)
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://test",
            ) as c:
                headers = {"Authorization": f"Bearer {token}"} if token else {}
                return await c.request(method, path, headers=headers, **kw)
    return run


def test_auth_required():
    settings = _settings()
    async def run():
        request = _client(settings)
        for method, path in [
            ("GET", "/api/v1/users/me/favorites"),
            ("POST", "/api/v1/users/me/favorites/p1"),
            ("DELETE", "/api/v1/users/me/favorites/p1"),
        ]:
            response = await request(method, path)
            assert response.status_code in (401, 403), (
                method,
                path,
                response.status_code,
            )
    asyncio.run(run())


def test_post_and_persisted():
    async def run():
        uid = str(ObjectId())
        token, _ = await _seed_user(uid)
        await _seed_player("p1")
        settings = _settings()
        request = _client(settings, token)
        response = await request("POST", "/api/v1/users/me/favorites/p1")
        assert response.status_code == 201, response.text
        assert response.json()["player_id"] == "p1"
        client = AsyncMongoClient(MONGO_URI)
        doc = await client[DB_NAME]["favorites"].find_one({"user_id": ObjectId(uid), "player_id": "p1"})
        assert doc is not None
        await client.close()
    asyncio.run(run())


def test_get_newest_first():
    async def run():
        uid = str(ObjectId())
        token, _ = await _seed_user(uid)
        await _seed_player("p1"); await _seed_player("p2")
        settings = _settings()
        request = _client(settings, token)
        await request("POST", "/api/v1/users/me/favorites/p1")
        await request("POST", "/api/v1/users/me/favorites/p2")
        response = await request("GET", "/api/v1/users/me/favorites")
        assert response.status_code == 200
        ids = [doc["player_id"] for doc in response.json()]
        assert ids == ["p2", "p1"]
    asyncio.run(run())


def test_duplicate_post_idempotent():
    async def run():
        uid = str(ObjectId())
        token, _ = await _seed_user(uid)
        await _seed_player("p1")
        settings = _settings()
        request = _client(settings, token)
        first = await request("POST", "/api/v1/users/me/favorites/p1")
        second = await request("POST", "/api/v1/users/me/favorites/p1")
        assert first.status_code == 201
        assert second.status_code == 201
        assert first.json()["created_at"] == second.json()["created_at"]
        client = AsyncMongoClient(MONGO_URI)
        count = await client[DB_NAME]["favorites"].count_documents(
            {"user_id": ObjectId(uid), "player_id": "p1"}
        )
        await client.close()
        assert count == 1
    asyncio.run(run())


def test_cross_user_isolation():
    async def run():
        u1 = str(ObjectId()); u2 = str(ObjectId())
        t1, _ = await _seed_user(u1); t2, _ = await _seed_user(u2)
        await _seed_player("p1")
        settings = _settings()
        request_user_1 = _client(settings, t1)
        request_user_2 = _client(settings, t2)
        await request_user_1("POST", "/api/v1/users/me/favorites/p1")
        response = await request_user_2("GET", "/api/v1/users/me/favorites")
        assert response.json() == []
    asyncio.run(run())


def test_cross_user_delete_protection():
    async def run():
        u1 = str(ObjectId()); u2 = str(ObjectId())
        t1, _ = await _seed_user(u1); t2, _ = await _seed_user(u2)
        await _seed_player("p1")
        settings = _settings()
        request_user_1 = _client(settings, t1)
        request_user_2 = _client(settings, t2)
        await request_user_1("POST", "/api/v1/users/me/favorites/p1")
        response = await request_user_2("DELETE", "/api/v1/users/me/favorites/p1")
        assert response.status_code == 404
    asyncio.run(run())


def test_delete_success_and_nonexistent():
    async def run():
        uid = str(ObjectId())
        token, _ = await _seed_user(uid)
        await _seed_player("p1")
        settings = _settings()
        request = _client(settings, token)
        await request("POST", "/api/v1/users/me/favorites/p1")
        response = await request("DELETE", "/api/v1/users/me/favorites/p1")
        assert response.status_code == 204
        second = await request("DELETE", "/api/v1/users/me/favorites/p1")
        assert second.status_code == 404
    asyncio.run(run())


def test_invalid_and_nonexistent_player():
    async def run():
        uid = str(ObjectId())
        token, _ = await _seed_user(uid)
        settings = _settings()
        request = _client(settings, token)
        response = await request("POST", "/api/v1/users/me/favorites/NOPE")
        assert response.status_code == 404
    asyncio.run(run())


def test_empty_favorites():
    async def run():
        uid = str(ObjectId())
        token, _ = await _seed_user(uid)
        settings = _settings()
        request = _client(settings, token)
        response = await request("GET", "/api/v1/users/me/favorites")
        assert response.status_code == 200
        assert response.json() == []
    asyncio.run(run())


def test_missing_player_record_metadata():
    async def run():
        uid = str(ObjectId())
        token, _ = await _seed_user(uid)
        # seed favorite directly without player record
        client = AsyncMongoClient(MONGO_URI)
        db = client[DB_NAME]
        await db["favorites"].insert_one({"user_id": ObjectId(uid), "player_id": "ghost", "created_at": datetime.now(timezone.utc)})
        await client.close()
        settings = _settings()
        request = _client(settings, token)
        response = await request("GET", "/api/v1/users/me/favorites")
        assert response.status_code == 200
        item = response.json()[0]
        assert item["player"] is None
        assert "_id" not in item and "user_id" not in item
    asyncio.run(run())


def test_response_schema_no_internals():
    async def run():
        uid = str(ObjectId())
        token, _ = await _seed_user(uid)
        await _seed_player("p1")
        settings = _settings()
        request = _client(settings, token)
        await request("POST", "/api/v1/users/me/favorites/p1")
        response = await request("GET", "/api/v1/users/me/favorites")
        assert response.status_code == 200
        for item in response.json():
            assert "_id" not in item
            assert "user_id" not in item
            assert set(item.keys()) <= {"player_id", "created_at", "player"}
    asyncio.run(run())
