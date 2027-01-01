from __future__ import annotations

import asyncio

from pymongo import AsyncMongoClient

import pytest

from scripts.init_mongodb import run_initialization
from app.core.config import Settings

TEST_DB = "beyond_xi_favorites_index_test"


async def _drop_db() -> None:
    client = AsyncMongoClient("mongodb://localhost:27017/")
    try:
        await client.drop_database("beyond_xi")
    finally:
        await client.close()


@pytest.fixture(autouse=True)
def _isolated_db():
    asyncio.run(_drop_db())
    yield
    asyncio.run(_drop_db())


def _settings() -> Settings:
    return Settings(
        mongodb_uri="mongodb://localhost:27017",
        mongodb_database="beyond_xi",
        beyond_xi_env="test",
    )


def test_unique_compound_index() -> None:
    import asyncio

    async def _run() -> None:
        settings = _settings()
        import unittest.mock as m

        with m.patch("app.db.mongodb.AsyncMongoClient", lambda *a, **k: AsyncMongoClient("mongodb://localhost:27017/")):
            assert await run_initialization(settings) == 0
        client = AsyncMongoClient("mongodb://localhost:27017/")
        try:
            idx = [i async for i in await client["beyond_xi"]["favorites"].list_indexes()]
            assert any(list(i["key"].items()) == [("user_id", 1), ("player_id", 1)] for i in idx)
            unique = [i for i in idx if list(i["key"].items()) == [("user_id", 1), ("player_id", 1)]][0]
            assert unique.get("unique") is True
        finally:
            await client.close()

    asyncio.run(_run())


def test_user_created_at_index() -> None:
    import asyncio

    async def _run() -> None:
        settings = _settings()
        import unittest.mock as m

        with m.patch("app.db.mongodb.AsyncMongoClient", lambda *a, **k: AsyncMongoClient("mongodb://localhost:27017/")):
            assert await run_initialization(settings) == 0
        client = AsyncMongoClient("mongodb://localhost:27017/")
        try:
            idx = [i async for i in await client["beyond_xi"]["favorites"].list_indexes()]
            assert any(list(i["key"].items()) == [("user_id", 1), ("created_at", 1)] for i in idx)
        finally:
            await client.close()

    asyncio.run(_run())


def test_repeated_init_safe() -> None:
    import asyncio

    async def _run() -> None:
        settings = _settings()
        import unittest.mock as m

        with m.patch("app.db.mongodb.AsyncMongoClient", lambda *a, **k: AsyncMongoClient("mongodb://localhost:27017/")):
            assert await run_initialization(settings) == 0
            assert await run_initialization(settings) == 0

    asyncio.run(_run())


def test_duplicate_insert_rejected() -> None:
    import asyncio

    async def _run() -> None:
        client = AsyncMongoClient("mongodb://localhost:27017/")
        db = client["beyond_xi"]
        await db["favorites"].create_index([("user_id", 1), ("player_id", 1)], unique=True)
        await db["favorites"].insert_one({"user_id": "u1", "player_id": "p1"})
        raised = False
        try:
            await db["favorites"].insert_one({"user_id": "u1", "player_id": "p1"})
        except Exception:
            raised = True
        assert raised
        await client.close()

    asyncio.run(_run())


def test_different_users_same_player() -> None:
    import asyncio

    async def _run() -> None:
        client = AsyncMongoClient("mongodb://localhost:27017/")
        db = client["beyond_xi"]
        await db["favorites"].create_index([("user_id", 1), ("player_id", 1)], unique=True)
        await db["favorites"].insert_one({"user_id": "u1", "player_id": "p1"})
        await db["favorites"].insert_one({"user_id": "u2", "player_id": "p1"})
        count = await db["favorites"].count_documents({"player_id": "p1"})
        assert count == 2
        await client.close()

    asyncio.run(_run())
