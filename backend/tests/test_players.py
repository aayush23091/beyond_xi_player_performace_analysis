from __future__ import annotations

import asyncio
import os
import re
from collections.abc import AsyncIterator
from typing import Any

import httpx
from pymongo.errors import ConnectionFailure

os.environ.setdefault("MONGODB_URI", "mongodb://localhost:27017")
os.environ.setdefault("MONGODB_DATABASE", "beyond_xi_test")

from app.core.config import Settings
from app.main import create_app


class FakeCursor:
    def __init__(self, documents: list[dict[str, Any]]) -> None:
        self.documents = documents

    def sort(self, field: str, direction: int) -> FakeCursor:
        self.documents.sort(key=lambda document: document[field], reverse=direction < 0)
        return self

    def skip(self, count: int) -> FakeCursor:
        self.documents = self.documents[count:]
        return self

    def limit(self, count: int) -> FakeCursor:
        self.documents = self.documents[:count]
        return self

    def __aiter__(self) -> AsyncIterator[dict[str, Any]]:
        async def iterate() -> AsyncIterator[dict[str, Any]]:
            for document in self.documents:
                yield document

        return iterate()


class FakePlayerCollection:
    def __init__(self, documents: list[dict[str, Any]]) -> None:
        self.documents = documents
        self.find_error: Exception | None = None
        self.find_one_error: Exception | None = None
        self.count_error: Exception | None = None
        self.find_query: dict[str, Any] | None = None
        self.find_projection: dict[str, bool] | None = None

    async def count_documents(self, query: dict[str, Any]) -> int:
        if self.count_error is not None:
            raise self.count_error
        return len([document for document in self.documents if _matches(document, query)])

    def find(
        self,
        query: dict[str, Any],
        projection: dict[str, bool],
    ) -> FakeCursor:
        if self.find_error is not None:
            raise self.find_error
        self.find_query = query
        self.find_projection = projection
        matches = [
            {
                key: value
                for key, value in document.items()
                if key != "_id" and projection.get(key, False)
            }
            for document in self.documents
            if _matches(document, query)
        ]
        return FakeCursor(matches)

    async def find_one(
        self,
        query: dict[str, Any],
        projection: dict[str, bool],
    ) -> dict[str, Any] | None:
        if self.find_one_error is not None:
            raise self.find_one_error
        for document in self.documents:
            if _matches(document, query):
                return {
                    key: value
                    for key, value in document.items()
                    if key != "_id" and projection.get(key, False)
                }
        return None


class FakeDatabase:
    def __init__(self, collection: FakePlayerCollection) -> None:
        self.collection = collection

    def __getitem__(self, name: str) -> FakePlayerCollection:
        assert name == "players"
        return self.collection


def _matches(document: dict[str, Any], query: dict[str, Any]) -> bool:
    if not query:
        return True
    if "source_names" in query:
        pattern = query["source_names"]["$regex"]
        flags = re.IGNORECASE if query["source_names"].get("$options") == "i" else 0
        return any(re.search(pattern, name, flags) for name in document["source_names"])
    return all(document.get(field) == value for field, value in query.items())


def _request(
    database: FakeDatabase,
    method: str,
    path: str,
) -> httpx.Response:
    async def send_request() -> httpx.Response:
        application = create_app(
            Settings(
                mongodb_uri="mongodb://localhost:27017",
                mongodb_database="beyond_xi_test",
                beyond_xi_env="test",
            )
        )
        application.state.mongodb_database = database
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=application),
            base_url="http://test",
        ) as client:
            return await client.request(method, path)

    return asyncio.run(send_request())


def _player(
    player_id: str,
    source_names: list[str],
) -> dict[str, Any]:
    return {
        "_id": f"internal-{player_id}",
        "player_id": player_id,
        "source_names": source_names,
        "source_snapshot": "import-metadata",
    }


def test_player_directory_paginates_in_deterministic_order() -> None:
    collection = FakePlayerCollection(
        [
            _player("player-z", ["Zed"]),
            _player("player-a", ["Ari"]),
            _player("player-m", ["Mina"]),
        ]
    )

    response = _request(
        FakeDatabase(collection),
        "GET",
        "/api/v1/players?limit=2&offset=1",
    )

    assert response.status_code == 200
    assert response.json() == {
        "items": [
            {"player_id": "player-m", "source_names": ["Mina"]},
            {"player_id": "player-z", "source_names": ["Zed"]},
        ],
        "total_items": 3,
        "limit": 2,
        "offset": 1,
    }
    assert collection.find_projection == {
        "_id": False,
        "player_id": True,
        "source_names": True,
    }


def test_player_search_matches_case_insensitive_alias_substrings() -> None:
    collection = FakePlayerCollection(
        [
            _player("player-1", ["Alpha Name"]),
            _player("player-2", ["Alias Example", "Second Spelling"]),
            _player("player-3", ["No Match"]),
        ]
    )

    response = _request(
        FakeDatabase(collection),
        "GET",
        "/api/v1/players?q=ALIAS",
    )

    assert response.status_code == 200
    assert response.json()["items"] == [
        {"player_id": "player-2", "source_names": ["Alias Example", "Second Spelling"]}
    ]
    assert response.json()["total_items"] == 1
    assert collection.find_query == {
        "source_names": {"$regex": "ALIAS", "$options": "i"}
    }


def test_player_search_escapes_regex_metacharacters() -> None:
    collection = FakePlayerCollection(
        [_player("player-1", ["A.B"]), _player("player-2", ["AxB"])]
    )

    response = _request(FakeDatabase(collection), "GET", "/api/v1/players?q=A.B")

    assert response.status_code == 200
    assert [item["player_id"] for item in response.json()["items"]] == ["player-1"]
    assert collection.find_query == {
        "source_names": {"$regex": "A\\.B", "$options": "i"}
    }


def test_player_detail_uses_exact_id_and_preserves_aliases() -> None:
    collection = FakePlayerCollection(
        [
            _player("exact-id-1", ["Shared Name"]),
            _player("exact-id-2", ["Shared Name", "Another Spelling"]),
        ]
    )

    response = _request(
        FakeDatabase(collection),
        "GET",
        "/api/v1/players/exact-id-2",
    )

    assert response.status_code == 200
    assert response.json() == {
        "player_id": "exact-id-2",
        "source_names": ["Shared Name", "Another Spelling"],
    }


def test_unknown_player_returns_404() -> None:
    response = _request(
        FakeDatabase(FakePlayerCollection([_player("known-id", ["Known"])])),
        "GET",
        "/api/v1/players/unknown-id",
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Player not found"}


def test_player_directory_rejects_invalid_parameters() -> None:
    async def send_invalid_requests() -> list[httpx.Response]:
        application = create_app(
            Settings(
                mongodb_uri="mongodb://localhost:27017",
                mongodb_database="beyond_xi_test",
                beyond_xi_env="test",
            )
        )
        application.state.mongodb_database = FakeDatabase(FakePlayerCollection([]))
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=application),
            base_url="http://test",
        ) as client:
            return await asyncio.gather(
                client.get("/api/v1/players?limit=0"),
                client.get("/api/v1/players?limit=101"),
                client.get("/api/v1/players?offset=-1"),
                client.get(f"/api/v1/players?q={'x' * 101}"),
            )

    responses = asyncio.run(send_invalid_requests())

    assert [response.status_code for response in responses] == [422, 422, 422, 422]


def test_player_directory_database_failure_returns_safe_503() -> None:
    collection = FakePlayerCollection([_player("player-1", ["Name"])])
    collection.count_error = ConnectionFailure(
        "failure includes mongodb://private-user:private-password@host"
    )

    response = _request(FakeDatabase(collection), "GET", "/api/v1/players")

    assert response.status_code == 503
    assert response.json() == {"detail": "Player data unavailable"}
    assert "private-password" not in response.text


def test_player_detail_database_failure_returns_safe_503() -> None:
    collection = FakePlayerCollection([])
    collection.find_one_error = ConnectionFailure(
        "failure includes mongodb://private-user:private-password@host"
    )

    response = _request(
        FakeDatabase(collection),
        "GET",
        "/api/v1/players/player-1",
    )

    assert response.status_code == 503
    assert response.json() == {"detail": "Player data unavailable"}
    assert "private-password" not in response.text


def test_openapi_contains_both_player_endpoints() -> None:
    application = create_app(
        Settings(
            mongodb_uri="mongodb://localhost:27017",
            mongodb_database="beyond_xi_test",
            beyond_xi_env="test",
        )
    )

    paths = application.openapi()["paths"]

    assert "get" in paths["/api/v1/players"]
    assert "get" in paths["/api/v1/players/{player_id}"]
