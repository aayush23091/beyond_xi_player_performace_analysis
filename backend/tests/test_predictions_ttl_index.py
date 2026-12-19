"""Tests for the prediction TTL index initialization (Checkpoint 2.6A).

Verifies that the ``expires_at_ttl`` index on ``expires_at`` with
``expireAfterSeconds=0`` is created reliably, is idempotent, never creates
duplicate indexes, and normalizes any legacy differently-named TTL index.

Uses a real MongoDB instance with an isolated test database that is dropped
after every test.
"""

from __future__ import annotations

import asyncio

from pymongo import AsyncMongoClient
from pymongo.errors import OperationFailure

import pytest

from app.repositories.predictions import ensure_predictions_ttl_index

TEST_DB = "beyond_xi_ttl_index_test"


async def _drop_db() -> None:
    client = AsyncMongoClient("mongodb://localhost:27017/")
    try:
        await client.drop_database(TEST_DB)
    finally:
        await client.close()


async def _index_details() -> list[dict]:
    client = AsyncMongoClient("mongodb://localhost:27017/")
    try:
        collection = client[TEST_DB]["predictions"]
        cursor = await collection.list_indexes()
        return await cursor.to_list(length=None)
    finally:
        await client.close()


def _ttl_indexes(indexes: list[dict]) -> list[dict]:
    return [
        idx
        for idx in indexes
        if dict(idx.get("key", {})).get("expires_at") == 1
        and idx.get("expireAfterSeconds") == 0
    ]


@pytest.fixture(autouse=True)
def _isolated_db():
    """Fresh isolated predictions collection per test, dropped afterwards."""
    import asyncio

    async def _setup() -> None:
        client = AsyncMongoClient("mongodb://localhost:27017/")
        try:
            await client.drop_database(TEST_DB)
        finally:
            await client.close()

    asyncio.run(_setup())
    yield
    asyncio.run(_drop_db())


def test_ttl_index_created_on_empty_collection() -> None:
    import asyncio

    async def _run() -> None:
        client = AsyncMongoClient("mongodb://localhost:27017/")
        try:
            await ensure_predictions_ttl_index(client[TEST_DB])
            indexes = await _index_details()
            ttl = _ttl_indexes(indexes)
            assert len(ttl) == 1
            assert ttl[0]["name"] == "expires_at_ttl"
            assert dict(ttl[0]["key"]) == {"expires_at": 1}
            assert ttl[0].get("expireAfterSeconds") == 0
        finally:
            await client.close()

    asyncio.run(_run())


def test_ttl_index_creation_is_idempotent() -> None:
    import asyncio

    async def _run() -> None:
        client = AsyncMongoClient("mongodb://localhost:27017/")
        db = client[TEST_DB]
        await ensure_predictions_ttl_index(db)
        first = await _index_details()
        await ensure_predictions_ttl_index(db)
        second = await _index_details()
        assert len(first) == len(second), "duplicate index created on re-run"
        assert len(_ttl_indexes(second)) == 1
        await client.close()

    asyncio.run(_run())


def test_ttl_index_normalizes_legacy_named_index() -> None:
    import asyncio

    async def _run() -> None:
        client = AsyncMongoClient("mongodb://localhost:27017/")
        db = client[TEST_DB]
        collection = db["predictions"]
        # Pre-create a legacy TTL index under a different name.
        await collection.create_index(
            [("expires_at", 1)], name="expires_at_1", expireAfterSeconds=0
        )
        await ensure_predictions_ttl_index(db)
        indexes = await _index_details()
        names = {idx["name"] for idx in indexes}
        assert "expires_at_ttl" in names
        assert "expires_at_1" not in names
        ttl = _ttl_indexes(indexes)
        assert len(ttl) == 1
        assert ttl[0]["name"] == "expires_at_ttl"
        await client.close()

    asyncio.run(_run())


def test_ensure_indexes_also_creates_expires_at_ttl() -> None:
    """The repository ``ensure_indexes`` (used by tests) names the TTL index correctly."""
    from app.repositories.predictions import ensure_indexes

    import asyncio

    async def _run() -> None:
        client = AsyncMongoClient("mongodb://localhost:27017/")
        db = client[TEST_DB]
        await ensure_indexes(db)
        indexes = await _index_details()
        names = {idx["name"] for idx in indexes}
        assert "expires_at_ttl" in names
        ttl = _ttl_indexes(indexes)
        assert len(ttl) == 1
        assert ttl[0]["name"] == "expires_at_ttl"
        assert ttl[0].get("expireAfterSeconds") == 0
        await client.close()

    asyncio.run(_run())
