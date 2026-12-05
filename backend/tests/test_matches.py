from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
from pymongo.errors import ConnectionFailure

os.environ.setdefault("MONGODB_URI", "mongodb://localhost:27017")
os.environ.setdefault("MONGODB_DATABASE", "beyond_xi_test")

from app.core.config import Settings
from app.main import create_app


class FakeCursor:
    def __init__(self, documents: list[dict[str, Any]]) -> None:
        self.documents = documents
        self.sort_fields: list[tuple[str, int]] = []
        self.skip_count = 0
        self.limit_count: int | None = None

    def sort(self, fields: list[tuple[str, int]]) -> FakeCursor:
        self.sort_fields = fields
        for field, direction in reversed(fields):
            self.documents.sort(
                key=lambda document: (
                    _field_value(document, field) is not None,
                    _field_value(document, field),
                ),
                reverse=direction < 0,
            )
        return self

    def skip(self, count: int) -> FakeCursor:
        self.skip_count = count
        return self

    def limit(self, count: int) -> FakeCursor:
        self.limit_count = count
        return self

    def __aiter__(self) -> AsyncIterator[dict[str, Any]]:
        async def iterate() -> AsyncIterator[dict[str, Any]]:
            documents = self.documents[self.skip_count :]
            if self.limit_count is not None:
                documents = documents[: self.limit_count]
            for document in documents:
                yield document

        return iterate()


class FakeMatchCollection:
    def __init__(self, documents: list[dict[str, Any]]) -> None:
        self.documents = documents
        self.find_error: Exception | None = None
        self.find_one_error: Exception | None = None
        self.count_error: Exception | None = None
        self.find_queries: list[dict[str, Any]] = []
        self.find_projections: list[dict[str, bool]] = []
        self.find_one_queries: list[dict[str, Any]] = []
        self.find_one_projections: list[dict[str, bool]] = []
        self.count_queries: list[dict[str, Any]] = []
        self.last_cursor: FakeCursor | None = None

    async def count_documents(self, query: dict[str, Any]) -> int:
        if self.count_error is not None:
            raise self.count_error
        self.count_queries.append(query)
        return sum(_matches(document, query) for document in self.documents)

    def find(
        self,
        query: dict[str, Any],
        projection: dict[str, bool],
    ) -> FakeCursor:
        if self.find_error is not None:
            raise self.find_error
        self.find_queries.append(query)
        self.find_projections.append(projection)
        documents = [
            _project(document, projection)
            for document in self.documents
            if _matches(document, query)
        ]
        self.last_cursor = FakeCursor(documents)
        return self.last_cursor

    async def find_one(
        self,
        query: dict[str, Any],
        projection: dict[str, bool],
    ) -> dict[str, Any] | None:
        if self.find_one_error is not None:
            raise self.find_one_error
        self.find_one_queries.append(query)
        self.find_one_projections.append(projection)
        for document in self.documents:
            if _matches(document, query):
                return _project(document, projection)
        return None


class FakeDatabase:
    def __init__(self, collection: FakeMatchCollection) -> None:
        self.collection = collection

    def __getitem__(self, name: str) -> FakeMatchCollection:
        assert name == "matches"
        return self.collection


def _field_value(document: dict[str, Any], field: str) -> Any:
    if field == "dates.0":
        dates = document.get("dates")
        return dates[0] if dates else None
    return document.get(field)


def _matches(document: dict[str, Any], query: dict[str, Any]) -> bool:
    for field, expected in query.items():
        actual = _field_value(document, field)
        if isinstance(expected, dict):
            if "$gte" in expected and (actual is None or actual < expected["$gte"]):
                return False
            if "$lte" in expected and (actual is None or actual > expected["$lte"]):
                return False
        elif field == "team_names":
            if expected not in (actual or []):
                return False
        elif actual != expected:
            return False
    return True


def _project(
    document: dict[str, Any],
    projection: dict[str, bool],
) -> dict[str, Any]:
    return {
        key: value
        for key, value in document.items()
        if key != "_id" and projection.get(key, False)
    }


def _request(
    database: FakeDatabase,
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
            return await client.get(path)

    return asyncio.run(send_request())


def _match(
    format: str,
    match_id: str,
    start_date: str,
    *,
    team_names: list[str] | None = None,
    venue: str | None = "Ground",
    venue_id: str | None = "venue-1",
) -> dict[str, Any]:
    return {
        "_id": f"internal-{format}-{match_id}",
        "format": format,
        "match_id": match_id,
        "match_type": format.upper(),
        "data_version": "1.3.0",
        "revision": 2,
        "source_filename": f"{match_id}.json",
        "created": "2024-01-01",
        "dates": [start_date, start_date],
        "team_names": team_names or ["Team A", "Team B"],
        "gender": "male",
        "venue": venue,
        "venue_id": venue_id,
        "city": None,
        "balls_per_over": 6,
        "overs": 50 if format != "test" else None,
        "match_type_number": 1,
        "innings_count": 2,
        "missing_annotations_json": None,
        "source_snapshot": "internal-snapshot",
        "refreshed_at": "internal-refresh",
        "source_info_json": "internal source info",
        "source_meta_json": "internal source metadata",
    }


def test_match_listing_paginates_in_chronological_order_and_projects_public_fields() -> None:
    collection = FakeMatchCollection(
        [
            _match("t20i", "same-id", "2020-03-01"),
            _match("odi", "old-id", "2020-03-01", venue=None, venue_id=None),
            _match("odi", "middle-id", "2021-05-01"),
            _match("test", "latest-id", "2022-08-01"),
        ]
    )

    response = _request(
        FakeDatabase(collection),
        "/api/v1/matches?limit=2&offset=1",
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_items"] == 4
    assert body["limit"] == 2
    assert body["offset"] == 1
    assert [(item["format"], item["match_id"]) for item in body["items"]] == [
        ("odi", "middle-id"),
        ("odi", "old-id"),
    ]
    assert body["items"][1]["venue"] is None
    assert body["items"][1]["venue_id"] is None
    assert "_id" not in body["items"][0]
    assert "source_snapshot" not in body["items"][0]
    assert "refreshed_at" not in body["items"][0]
    assert "source_info_json" not in body["items"][0]
    assert "source_meta_json" not in body["items"][0]
    assert collection.find_queries == [{}]
    assert collection.last_cursor is not None
    assert collection.last_cursor.sort_fields == [
        ("dates.0", -1),
        ("format", 1),
        ("match_id", 1),
    ]
    assert collection.last_cursor.skip_count == 1
    assert collection.last_cursor.limit_count == 2


def test_match_listing_applies_filters_and_date_sort() -> None:
    collection = FakeMatchCollection(
        [
            _match("odi", "older", "2023-01-01"),
            _match("odi", "newer", "2024-06-01"),
            _match("odi", "wrong-venue", "2024-07-01", venue_id="venue-2"),
            _match("test", "wrong-format", "2023-04-01"),
        ]
    )

    response = _request(
        FakeDatabase(collection),
        "/api/v1/matches?format=odi&team=Team%20A&venue_id=venue-1"
        "&start_date=2023-01-01&end_date=2024-12-31"
        "&sort_by=start_date&sort_order=asc&limit=1",
    )

    assert response.status_code == 200
    assert response.json()["total_items"] == 2
    assert [item["match_id"] for item in response.json()["items"]] == ["older"]
    assert collection.find_queries == [
        {
            "format": "odi",
            "team_names": "Team A",
            "venue_id": "venue-1",
            "dates.0": {"$gte": "2023-01-01", "$lte": "2024-12-31"},
        }
    ]
    assert collection.count_queries == collection.find_queries
    assert collection.last_cursor is not None
    assert collection.last_cursor.sort_fields == [
        ("dates.0", 1),
        ("format", 1),
        ("match_id", 1),
    ]


def test_match_listing_can_sort_by_match_id_descending() -> None:
    collection = FakeMatchCollection(
        [
            _match("odi", "match-a", "2024-01-01"),
            _match("test", "match-z", "2023-01-01"),
            _match("t20i", "match-b", "2022-01-01"),
        ]
    )

    response = _request(
        FakeDatabase(collection),
        "/api/v1/matches?sort_by=match_id&sort_order=desc",
    )

    assert response.status_code == 200
    assert [item["match_id"] for item in response.json()["items"]] == [
        "match-z",
        "match-b",
        "match-a",
    ]
    assert collection.last_cursor is not None
    assert collection.last_cursor.sort_fields == [
        ("match_id", -1),
        ("format", 1),
    ]


def test_match_listing_with_no_results_returns_empty_items() -> None:
    response = _request(
        FakeDatabase(FakeMatchCollection([])),
        "/api/v1/matches?format=test",
    )

    assert response.status_code == 200
    assert response.json() == {
        "items": [],
        "total_items": 0,
        "limit": 20,
        "offset": 0,
    }


def test_match_detail_uses_composite_identity_and_preserves_source_nulls() -> None:
    collection = FakeMatchCollection(
        [
            _match("odi", "shared-id", "2024-05-01", venue="ODI Ground"),
            _match(
                "test",
                "shared-id",
                "2024-05-01",
                venue=None,
                venue_id=None,
            ),
        ]
    )

    response = _request(
        FakeDatabase(collection),
        "/api/v1/matches/test/shared-id",
    )

    assert response.status_code == 200
    body = response.json()
    assert body["format"] == "test"
    assert body["match_id"] == "shared-id"
    assert body["venue"] is None
    assert body["venue_id"] is None
    assert body["city"] is None
    assert body["dates"] == ["2024-05-01", "2024-05-01"]
    assert body["team_names"] == ["Team A", "Team B"]
    assert collection.find_one_queries == [
        {"format": "test", "match_id": "shared-id"}
    ]
    assert "_id" not in body
    assert "source_snapshot" not in body
    assert "refreshed_at" not in body


def test_unknown_composite_match_identity_returns_404() -> None:
    collection = FakeMatchCollection(
        [_match("odi", "shared-id", "2024-05-01")]
    )

    response = _request(
        FakeDatabase(collection),
        "/api/v1/matches/test/shared-id",
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Match not found"}
    assert collection.find_one_queries == [
        {"format": "test", "match_id": "shared-id"}
    ]


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/matches?format=all",
        "/api/v1/matches?team=",
        "/api/v1/matches?venue_id=",
        "/api/v1/matches?start_date=2024-02-30",
        "/api/v1/matches?start_date=2024-02-01&end_date=2024-01-01",
        "/api/v1/matches?limit=0",
        "/api/v1/matches?limit=101",
        "/api/v1/matches?offset=-1",
        "/api/v1/matches?sort_by=venue",
        "/api/v1/matches?sort_order=up",
        "/api/v1/matches/invalid/match-id",
    ],
)
def test_match_endpoints_reject_invalid_parameters(path: str) -> None:
    response = _request(FakeDatabase(FakeMatchCollection([])), path)

    assert response.status_code == 422


def test_match_listing_database_failure_returns_safe_503() -> None:
    collection = FakeMatchCollection([])
    collection.count_error = ConnectionFailure(
        "mongodb://private-user:private-password@private-host"
    )

    response = _request(FakeDatabase(collection), "/api/v1/matches")

    assert response.status_code == 503
    assert response.json() == {"detail": "Match data unavailable"}
    assert "private-password" not in response.text


def test_match_detail_database_failure_returns_safe_503() -> None:
    collection = FakeMatchCollection([])
    collection.find_one_error = ConnectionFailure(
        "mongodb://private-user:private-password@private-host"
    )

    response = _request(
        FakeDatabase(collection),
        "/api/v1/matches/odi/match-id",
    )

    assert response.status_code == 503
    assert response.json() == {"detail": "Match data unavailable"}
    assert "private-password" not in response.text


def test_openapi_contains_match_endpoints_and_query_parameters() -> None:
    application = create_app(
        Settings(
            mongodb_uri="mongodb://localhost:27017",
            mongodb_database="beyond_xi_test",
            beyond_xi_env="test",
        )
    )

    paths = application.openapi()["paths"]

    assert "get" in paths["/api/v1/matches"]
    assert "get" in paths["/api/v1/matches/{format}/{match_id}"]
    query_names = {
        parameter["name"]
        for parameter in paths["/api/v1/matches"]["get"]["parameters"]
    }
    assert query_names == {
        "format",
        "team",
        "venue_id",
        "start_date",
        "end_date",
        "limit",
        "offset",
        "sort_by",
        "sort_order",
    }
