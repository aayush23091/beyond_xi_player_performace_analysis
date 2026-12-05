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
from app.schemas.player_statistics import PlayerStatisticsRecord

PLAYER_ID = "cricsheet-player-1"
STATISTICS_BASE_PATH = f"/api/v1/players/{PLAYER_ID}/statistics"
STATISTICS_OPENAPI_PATH = "/api/v1/players/{player_id}/statistics"


class FakeCursor:
    def __init__(self, documents: list[dict[str, Any]]) -> None:
        self.documents = documents

    def sort(self, fields: list[tuple[str, int]]) -> FakeCursor:
        for field, direction in reversed(fields):
            self.documents.sort(
                key=lambda document: (
                    document.get(field) is not None,
                    document.get(field),
                ),
                reverse=direction < 0,
            )
        return self

    def __aiter__(self) -> AsyncIterator[dict[str, Any]]:
        async def iterate() -> AsyncIterator[dict[str, Any]]:
            for document in self.documents:
                yield document

        return iterate()


class FakeCollection:
    def __init__(self, documents: list[dict[str, Any]]) -> None:
        self.documents = documents
        self.find_error: Exception | None = None
        self.find_one_error: Exception | None = None
        self.find_queries: list[dict[str, Any]] = []
        self.find_projections: list[dict[str, bool]] = []

    async def find_one(
        self,
        query: dict[str, Any],
        projection: dict[str, bool],
    ) -> dict[str, Any] | None:
        if self.find_one_error is not None:
            raise self.find_one_error
        for document in self.documents:
            if all(document.get(field) == value for field, value in query.items()):
                return {
                    field: value
                    for field, value in document.items()
                    if projection.get(field, True)
                }
        return None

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
            {
                field: value
                for field, value in document.items()
                if projection.get(field, True)
            }
            for document in self.documents
            if all(document.get(field) == value for field, value in query.items())
        ]
        return FakeCursor(documents)


class FakeDatabase:
    def __init__(
        self,
        players: list[dict[str, Any]],
        statistics: list[dict[str, Any]],
    ) -> None:
        self.collections = {
            "players": FakeCollection(players),
            "player_statistics": FakeCollection(statistics),
        }

    def __getitem__(self, name: str) -> FakeCollection:
        return self.collections[name]


def _statistic(
    source_table: str,
    *,
    player_id: str = PLAYER_ID,
    format: str = "odi",
    year: int | None = None,
    opposition: str | None = None,
    venue_id: str | None = None,
    venue: str | None = None,
    super_over: bool = False,
    matches: int | None = 1,
    batting_runs: int | None = 10,
    batting_runs_complete: bool | None = True,
) -> dict[str, Any]:
    document = {field: None for field in PlayerStatisticsRecord.model_fields}
    document.update(
        {
            "player_id": player_id,
            "format": format,
            "year": year,
            "opposition": opposition,
            "venue_id": venue_id,
            "venue": venue,
            "super_over": super_over,
            "matches": matches,
            "batting_runs": batting_runs,
            "batting_runs_complete": batting_runs_complete,
            "_id": f"internal-{source_table}-{player_id}-{format}-{year}",
            "source_table": source_table,
            "source_snapshot": "fixture-snapshot",
            "refreshed_at": "fixture-metadata",
        }
    )
    return document


def _database() -> FakeDatabase:
    return FakeDatabase(
        players=[{"_id": "internal-player-id", "player_id": PLAYER_ID}],
        statistics=[
            _statistic(
                "player_career_statistics",
                format="all",
                matches=10,
                batting_runs=80,
            ),
            _statistic(
                "player_career_statistics",
                format="all",
                super_over=True,
                matches=2,
                batting_runs=4,
            ),
            _statistic(
                "player_format_statistics",
                format="odi",
                matches=6,
                batting_runs=None,
                batting_runs_complete=False,
            ),
            _statistic(
                "player_format_statistics",
                format="t20i",
                matches=4,
                batting_runs=25,
            ),
            _statistic(
                "player_yearly_statistics",
                format="odi",
                year=2021,
            ),
            _statistic(
                "player_yearly_statistics",
                format="odi",
                year=2019,
                super_over=True,
            ),
            _statistic(
                "player_yearly_statistics",
                format="odi",
                year=2019,
            ),
            _statistic(
                "player_yearly_statistics",
                format="t20i",
                year=2020,
            ),
            _statistic(
                "player_opposition_statistics",
                format="odi",
                opposition=None,
                batting_runs=None,
                batting_runs_complete=False,
            ),
            _statistic(
                "player_opposition_statistics",
                format="odi",
                opposition=None,
                super_over=True,
            ),
            _statistic(
                "player_opposition_statistics",
                format="odi",
                opposition="Team B",
            ),
            _statistic(
                "player_opposition_statistics",
                format="t20i",
                opposition="Team C",
            ),
            _statistic(
                "player_venue_statistics",
                format="odi",
                venue_id=None,
                venue=None,
            ),
            _statistic(
                "player_venue_statistics",
                format="odi",
                venue_id=None,
                venue=None,
                super_over=True,
            ),
            _statistic(
                "player_venue_statistics",
                format="odi",
                venue_id="venue-1",
                venue="Ground One",
            ),
            _statistic(
                "player_venue_statistics",
                format="t20i",
                venue_id="venue-2",
                venue="Ground Two",
            ),
        ],
    )


def _request(database: FakeDatabase, path: str) -> httpx.Response:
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


def test_career_statistics_and_format_specific_scope() -> None:
    database = _database()

    career = _request(database, STATISTICS_BASE_PATH)
    assert career.status_code == 200
    career_body = career.json()
    assert career_body["scope"] == "career"
    assert career_body["format_filter"] is None
    assert [row["format"] for row in career_body["items"]] == ["all", "all"]
    assert [row["super_over"] for row in career_body["items"]] == [False, True]
    assert career_body["items"][0]["batting_runs"] == 80

    format_specific = _request(database, f"{STATISTICS_BASE_PATH}?format=odi")
    assert format_specific.status_code == 200
    format_body = format_specific.json()
    assert format_body["scope"] == "format"
    assert format_body["format_filter"] == "odi"
    assert len(format_body["items"]) == 1
    assert format_body["items"][0]["format"] == "odi"
    assert format_body["items"][0]["batting_runs"] is None
    assert format_body["items"][0]["batting_runs_complete"] is False


def test_yearly_statistics_are_chronological_and_filterable() -> None:
    database = _database()

    all_formats = _request(database, f"{STATISTICS_BASE_PATH}/yearly")
    assert all_formats.status_code == 200
    all_body = all_formats.json()
    assert [row["year"] for row in all_body["items"]] == [2019, 2019, 2020, 2021]
    assert [row["super_over"] for row in all_body["items"][:2]] == [False, True]

    filtered = _request(database, f"{STATISTICS_BASE_PATH}/yearly?format=odi")
    assert filtered.status_code == 200
    assert filtered.json()["format_filter"] == "odi"
    assert {row["format"] for row in filtered.json()["items"]} == {"odi"}


def test_opposition_statistics_preserve_null_dimensions_and_super_over() -> None:
    database = _database()

    all_formats = _request(database, f"{STATISTICS_BASE_PATH}/opposition")
    assert all_formats.status_code == 200
    all_rows = all_formats.json()["items"]
    assert any(row["opposition"] is None for row in all_rows)
    assert sum(row["opposition"] is None for row in all_rows) == 2
    assert {row["super_over"] for row in all_rows if row["opposition"] is None} == {
        False,
        True,
    }

    filtered = _request(database, f"{STATISTICS_BASE_PATH}/opposition?format=odi")
    assert filtered.status_code == 200
    assert filtered.json()["format_filter"] == "odi"
    assert {row["format"] for row in filtered.json()["items"]} == {"odi"}


def test_venue_statistics_preserve_null_dimensions_and_filter() -> None:
    database = _database()

    all_formats = _request(database, f"{STATISTICS_BASE_PATH}/venue")
    assert all_formats.status_code == 200
    all_rows = all_formats.json()["items"]
    null_venues = [
        row for row in all_rows if row["venue_id"] is None and row["venue"] is None
    ]
    assert len(null_venues) == 2
    assert {row["super_over"] for row in null_venues} == {False, True}

    filtered = _request(database, f"{STATISTICS_BASE_PATH}/venue?format=odi")
    assert filtered.status_code == 200
    assert filtered.json()["format_filter"] == "odi"
    assert {row["format"] for row in filtered.json()["items"]} == {"odi"}


def test_every_statistics_endpoint_accepts_each_supported_format() -> None:
    endpoints = ("", "/yearly", "/opposition", "/venue")
    for endpoint in endpoints:
        for format_value in ("test", "odi", "t20i"):
            response = _request(
                _database(),
                f"{STATISTICS_BASE_PATH}{endpoint}?format={format_value}",
            )

            assert response.status_code == 200
            body = response.json()
            assert body["format_filter"] == format_value
            assert all(
                row["format"] == format_value
                for row in body["items"]
            )


def test_existing_player_without_statistics_returns_empty_items() -> None:
    database = FakeDatabase(
        players=[{"player_id": PLAYER_ID}],
        statistics=[],
    )

    response = _request(database, STATISTICS_BASE_PATH)

    assert response.status_code == 200
    assert response.json() == {
        "player_id": PLAYER_ID,
        "scope": "career",
        "format_filter": None,
        "items": [],
    }


def test_unknown_player_returns_404_even_if_statistics_match_id() -> None:
    database = _database()
    database.collections["players"].documents = []

    response = _request(database, STATISTICS_BASE_PATH)

    assert response.status_code == 404
    assert response.json() == {"detail": "Player not found"}
    assert database.collections["player_statistics"].find_queries == []


@pytest.mark.parametrize(
    "endpoint",
    ["", "/yearly", "/opposition", "/venue"],
)
def test_all_statistics_endpoints_reject_invalid_format(endpoint: str) -> None:
    response = _request(
        _database(),
        f"{STATISTICS_BASE_PATH}{endpoint}?format=all",
    )

    assert response.status_code == 422


def test_player_and_statistics_database_failures_return_safe_503() -> None:
    statistics_failure = _database()
    statistics_failure.collections["player_statistics"].find_error = ConnectionFailure(
        "private database connection detail"
    )
    stats_response = _request(statistics_failure, STATISTICS_BASE_PATH)
    assert stats_response.status_code == 503
    assert stats_response.json() == {"detail": "Player statistics unavailable"}
    assert "private database" not in stats_response.text

    player_failure = _database()
    player_failure.collections["players"].find_one_error = ConnectionFailure(
        "private database connection detail"
    )
    player_response = _request(player_failure, STATISTICS_BASE_PATH)
    assert player_response.status_code == 503
    assert player_response.json() == {"detail": "Player statistics unavailable"}
    assert "private database" not in player_response.text


def test_statistics_queries_use_player_and_source_table_filters_and_safe_projection() -> None:
    database = _database()

    response = _request(database, f"{STATISTICS_BASE_PATH}/yearly?format=odi")

    assert response.status_code == 200
    collection = database.collections["player_statistics"]
    assert collection.find_queries == [
        {
            "source_table": "player_yearly_statistics",
            "player_id": PLAYER_ID,
            "format": "odi",
        }
    ]
    assert collection.find_projections == [
        {
            "_id": False,
            "source_table": False,
            "source_snapshot": False,
            "refreshed_at": False,
        }
    ]
    assert "_id" not in response.json()["items"][0]
    assert "source_snapshot" not in response.json()["items"][0]


def test_openapi_contains_all_player_statistics_endpoints() -> None:
    application = create_app(
        Settings(
            mongodb_uri="mongodb://localhost:27017",
            mongodb_database="beyond_xi_test",
            beyond_xi_env="test",
        )
    )

    paths = application.openapi()["paths"]

    assert "get" in paths[STATISTICS_OPENAPI_PATH]
    assert "get" in paths[f"{STATISTICS_OPENAPI_PATH}/yearly"]
    assert "get" in paths[f"{STATISTICS_OPENAPI_PATH}/opposition"]
    assert "get" in paths[f"{STATISTICS_OPENAPI_PATH}/venue"]

