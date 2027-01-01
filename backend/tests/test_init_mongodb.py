from __future__ import annotations

import asyncio
import logging
from typing import Any
from unittest.mock import patch

import pytest
from pydantic import ValidationError
from pymongo.errors import ConnectionFailure

from app.core.config import Settings
from scripts.init_mongodb import COLLECTION_NAMES, run_initialization


class FakeCollection:
    def __init__(self) -> None:
        self.indexes: dict[
            tuple[tuple[tuple[str, int], ...], tuple[tuple[str, Any], ...]],
            None,
        ] = {}

    async def create_index(
        self,
        keys: list[tuple[str, int]],
        **options: Any,
    ) -> str:
        index_key = (tuple(keys), tuple(sorted(options.items())))
        self.indexes[index_key] = None
        return str(index_key)


class FakeDatabase:
    def __init__(self) -> None:
        self.collection_names: set[str] = set()
        self.collections: dict[str, FakeCollection] = {}
        self.created_collections: list[str] = []
        self.list_error: Exception | None = None

    async def list_collection_names(self) -> list[str]:
        if self.list_error is not None:
            raise self.list_error
        return list(self.collection_names)

    async def create_collection(self, name: str) -> FakeCollection:
        self.collection_names.add(name)
        self.created_collections.append(name)
        return self.collections.setdefault(name, FakeCollection())

    def __getitem__(self, name: str) -> FakeCollection:
        return self.collections.setdefault(name, FakeCollection())


class FakeMongoClient:
    def __init__(self, database: FakeDatabase) -> None:
        self.database = database
        self.closed = False

    def __getitem__(self, name: str) -> FakeDatabase:
        assert name == "beyond_xi"
        return self.database

    async def close(self) -> None:
        self.closed = True


def test_initialization_is_idempotent_and_creates_requested_indexes() -> None:
    database = FakeDatabase()
    client = FakeMongoClient(database)
    settings = Settings(
        mongodb_uri="mongodb://localhost:27017",
        mongodb_database="beyond_xi",
        beyond_xi_env="test",
    )

    with patch("app.db.mongodb.AsyncMongoClient", return_value=client):
        assert asyncio.run(run_initialization(settings)) == 0
        assert asyncio.run(run_initialization(settings)) == 0

    assert database.created_collections == list(COLLECTION_NAMES)
    assert len(database.collection_names) == 8
    assert len(database["users"].indexes) == 1
    assert next(iter(database["users"].indexes))[0] == (("email", 1),)
    assert next(iter(database["users"].indexes))[1] == (("unique", True),)
    assert len(database["players"].indexes) == 1
    assert next(iter(database["players"].indexes))[0] == (("player_id", 1),)
    assert next(iter(database["players"].indexes))[1] == (("unique", True),)
    assert len(database["matches"].indexes) == 1
    assert next(iter(database["matches"].indexes))[0] == (
        ("format", 1),
        ("match_id", 1),
    )
    assert next(iter(database["matches"].indexes))[1] == (("unique", True),)
    assert len(database["player_statistics"].indexes) == 1
    assert next(iter(database["player_statistics"].indexes))[0] == (
        ("player_id", 1),
        ("format", 1),
    )
    assert next(iter(database["player_statistics"].indexes))[1] == ()
    assert len(database["predictions"].indexes) == 5
    prediction_indexes = {
        keys: dict(options)
        for keys, options in database["predictions"].indexes
    }
    assert prediction_indexes[(("generated_at", 1),)] == {}
    assert prediction_indexes[(("expires_at", 1),)] == {
        "expireAfterSeconds": 0,
        "name": "expires_at_ttl",
    }
    assert prediction_indexes[(("player_id", 1), ("format", 1))] == {}
    # Owner-scoped prediction history indexes.
    assert prediction_indexes[(("user_id", 1), ("generated_at", -1))] == {}
    assert prediction_indexes[
        (("user_id", 1), ("format", 1), ("generated_at", -1))
    ] == {}
    assert len(database["model_metadata"].indexes) == 1
    assert next(iter(database["model_metadata"].indexes))[0] == (
        ("format", 1),
        ("model_version", 1),
    )
    assert next(iter(database["model_metadata"].indexes))[1] == (
        ("unique", True),
    )
    comparison_indexes = {
        keys: dict(options)
        for keys, options in database["comparisons"].indexes
    }
    assert comparison_indexes[
        (("user_id", 1), ("signature", 1))
    ] == {"unique": True}
    assert comparison_indexes[(("user_id", 1), ("created_at", 1))] == {}
    assert client.closed is True


def test_initialization_failure_closes_client_without_logging_connection_details(
    caplog: Any,
) -> None:
    database = FakeDatabase()
    database.list_error = ConnectionFailure(
        "mongodb://private-user:private-password@host"
    )
    client = FakeMongoClient(database)
    settings = Settings(
        mongodb_uri="mongodb://localhost:27017",
        mongodb_database="beyond_xi",
        beyond_xi_env="test",
    )

    with patch("app.db.mongodb.AsyncMongoClient", return_value=client):
        with caplog.at_level(logging.ERROR):
            result = asyncio.run(run_initialization(settings))

    assert result == 1
    assert client.closed is True
    assert "private-password" not in caplog.text


def test_settings_validation_failure_logs_safe_field_details(caplog: Any) -> None:
    with patch.dict("os.environ", {}, clear=True):
        with pytest.raises(ValidationError) as validation_error:
            Settings(_env_file=None)

    with (
        patch(
            "scripts.init_mongodb.Settings",
            side_effect=validation_error.value,
        ),
        patch("scripts.init_mongodb.initialize_mongodb") as initialize_mock,
        caplog.at_level(logging.ERROR),
    ):
        result = asyncio.run(run_initialization())

    assert result == 1
    initialize_mock.assert_not_called()
    assert "mongodb_uri" in caplog.text
    assert "mongodb_database" in caplog.text
    assert "Field required (missing)" in caplog.text
    assert "input_value" not in caplog.text
