from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator
from datetime import date
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import httpx
import pytest
from pymongo.errors import ConnectionFailure

os.environ.setdefault("MONGODB_URI", "mongodb://localhost:27017")
os.environ.setdefault("MONGODB_DATABASE", "beyond_xi_test")

from app.core.config import Settings
from app.data.parquet_catalog import ParquetCacheError
from app.main import create_app
from app.services.overview import get_overview

PLAYER_ID_1 = "player-1"
PLAYER_ID_2 = "player-2"
PLAYER_ID_3 = "player-3"


def _player(player_id: str, source_names: list[str]) -> dict[str, Any]:
    return {
        "_id": f"internal-{player_id}",
        "player_id": player_id,
        "source_names": source_names,
    }


def _match(
    format: str,
    match_id: str,
    date: str,
    *,
    team_names: list[str] | None = None,
    venue: str | None = "Venue",
) -> dict[str, Any]:
    return {
        "_id": f"internal-{format}-{match_id}",
        "format": format,
        "match_id": match_id,
        "match_type": format.upper(),
        "data_version": "1.3.0",
        "revision": 1,
        "source_filename": f"{match_id}.json",
        "created": "2024-01-01",
        "dates": [date, date],
        "team_names": team_names or ["Team A", "Team B"],
        "gender": "male",
        "venue": venue,
        "venue_id": f"venue-{match_id}",
        "city": None,
        "balls_per_over": 6,
        "overs": 50 if format != "test" else None,
        "match_type_number": 1,
        "innings_count": 2,
        "missing_annotations_json": None,
    }


def _statistic(
    source_table: str,
    *,
    player_id: str = PLAYER_ID_1,
    format: str = "all",
    super_over: bool = False,
    batting_runs: int | None = 100,
    bowling_wickets: int | None = 5,
) -> dict[str, Any]:
    return {
        "player_id": player_id,
        "source_table": source_table,
        "format": format,
        "super_over": super_over,
        "batting_runs": batting_runs,
        "bowling_wickets": bowling_wickets,
        "_id": f"internal-{source_table}-{player_id}-{format}-{super_over}",
    }


class FakeSeries:
    def __init__(self, values: list[Any]) -> None:
        self.values = values

    def dropna(self) -> FakeSeries:
        return FakeSeries([v for v in self.values if v is not None])

    def __iter__(self):
        return iter(self.values)


class FakeFrame:
    def __init__(self, formats: list[str], dates: list[list[str]]) -> None:
        self._formats = formats
        self.dates = dates

    def __len__(self) -> int:
        return len(self.dates)

    def __getitem__(self, key: str):
        if key == "format":
            return FakeSeries(self._formats)
        if key == "dates":
            return self.dates
        raise KeyError(key)


class FakeCatalog:
    def __init__(
        self,
        snapshot_id: str,
        matches_rows: int,
        formats: list[str] | None = None,
        dates: list[list[str]] | None = None,
        latest_end: date | None = None,
    ) -> None:
        self._snapshot_id = snapshot_id
        self._matches_rows = matches_rows
        self._formats = formats or []
        self._dates = dates or []
        self._latest_end = latest_end

    def snapshot_metadata(self) -> SimpleNamespace:
        return SimpleNamespace(
            snapshot_id=self._snapshot_id,
            row_counts={"matches": self._matches_rows},
        )

    def get_matches(self) -> FakeFrame | None:
        if not self._formats:
            return None
        return FakeFrame(self._formats, self._dates)

    def latest_match_end_date(self) -> date | None:
        return self._latest_end


class FakeResult:
    def __init__(self, documents: list[dict[str, Any]]) -> None:
        self.documents = list(documents)

    def __aiter__(self) -> AsyncIterator[dict[str, Any]]:
        async def iterate() -> AsyncIterator[dict[str, Any]]:
            for document in self.documents:
                yield document

        return iterate()

    async def to_list(self, length: int | None = None) -> list[dict[str, Any]]:
        documents = self.documents if length is None else self.documents[:length]
        return list(documents)


def _field_value(document: dict[str, Any], field: str) -> Any:
    if field == "dates.0":
        dates = document.get("dates")
        return dates[0] if isinstance(dates, list) and dates else None
    return document.get(field)


def _matches(document: dict[str, Any], query: dict[str, Any]) -> bool:
    for field, expected in query.items():
        actual = _field_value(document, field)
        if isinstance(expected, dict):
            if "$in" in expected and actual not in expected["$in"]:
                return False
            if "$ne" in expected and actual == expected["$ne"]:
                return False
            if "$gte" in expected and (actual is None or actual < expected["$gte"]):
                return False
            if "$lte" in expected and (actual is None or actual > expected["$lte"]):
                return False
        elif actual != expected:
            return False
    return True


class FakeCursor:
    def __init__(self, documents: list[dict[str, Any]]) -> None:
        self.documents = list(documents)
        self.sort_fields: list[tuple[str, int]] = []
        self.limit_count: int | None = None

    def sort(self, fields: list[tuple[str, int]]) -> FakeCursor:
        self.sort_fields = fields
        for field, direction in reversed(fields):
            self.documents.sort(
                key=lambda document: (
                    _field_value(document, field) is None,
                    _field_value(document, field),
                ),
                reverse=direction < 0,
            )
        return self

    def limit(self, count: int) -> FakeCursor:
        self.limit_count = count
        self.documents = self.documents[:count]
        return self

    def __aiter__(self) -> AsyncIterator[dict[str, Any]]:
        async def iterate() -> AsyncIterator[dict[str, Any]]:
            for document in self.documents:
                yield document

        return iterate()

    async def to_list(self, length: int | None = None) -> list[dict[str, Any]]:
        documents = self.documents if length is None else self.documents[:length]
        return list(documents)


class FakeCollection:
    def __init__(self, documents: list[dict[str, Any]]) -> None:
        self.documents = list(documents)
        self.find_error: Exception | None = None
        self.count_error: Exception | None = None
        self.aggregate_error: Exception | None = None
        self.find_queries: list[dict[str, Any]] = []
        self.count_queries: list[dict[str, Any]] = []
        self.aggregate_pipelines: list[list[dict[str, Any]]] = []
        self.distinct_calls: list[str] = []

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
        matched = [d for d in self.documents if _matches(d, query)]
        return FakeCursor(
            [
                {k: v for k, v in d.items() if projection.get(k, False) is True}
                for d in matched
            ]
        )

    async def find_one(
        self,
        query: dict[str, Any],
        projection: dict[str, bool],
    ) -> dict[str, Any] | None:
        if self.find_error is not None:
            raise self.find_error
        for document in self.documents:
            if _matches(document, query):
                return {
                    k: v
                    for k, v in document.items()
                    if projection.get(k, False) is True
                }
        return None

    async def distinct(self, key: str) -> list[Any]:
        self.distinct_calls.append(key)
        return sorted(
            {document.get(key) for document in self.documents if document.get(key) is not None}
        )

    async def aggregate(self, pipeline: list[dict[str, Any]]) -> FakeResult:
        self.aggregate_pipelines.append(pipeline)
        if self.aggregate_error is not None:
            raise self.aggregate_error
        documents = list(self.documents)
        for stage in pipeline:
            if "$match" in stage:
                documents = [d for d in documents if _matches(d, stage["$match"])]
            elif "$group" in stage:
                documents = self._group(documents, stage["$group"])
            elif "$sort" in stage:
                documents = self._sort(documents, stage["$sort"])
            elif "$limit" in stage:
                documents = documents[: stage["$limit"]]
        return FakeResult(documents)

    def _group(
        self, documents: list[dict[str, Any]], spec: dict[str, Any]
    ) -> list[dict[str, Any]]:
        id_expr = spec.get("_id")
        groups: dict[Any, list[dict[str, Any]]] = {}
        for document in documents:
            if id_expr is None:
                key: Any = None
            elif isinstance(id_expr, str) and id_expr.startswith("$"):
                key = document.get(id_expr[1:])
            else:
                key = id_expr
            groups.setdefault(key, []).append(document)
        result: list[dict[str, Any]] = []
        for key, group_documents in groups.items():
            out: dict[str, Any] = {"_id": key}
            for field, acc in spec.items():
                if field == "_id":
                    continue
                if isinstance(acc, dict) and "$sum" in acc:
                    operand = acc["$sum"]
                    if operand == 1:
                        out[field] = len(group_documents)
                    else:
                        field_name = (
                            operand[1:]
                            if isinstance(operand, str) and operand.startswith("$")
                            else None
                        )
                        total = 0
                        for group_document in group_documents:
                            value = (
                                group_document.get(field_name)
                                if field_name
                                else operand
                            )
                            if isinstance(value, (int, float)):
                                total += value
                        out[field] = total
            result.append(out)
        return result

    def _sort(
        self, documents: list[dict[str, Any]], spec: dict[str, Any]
    ) -> list[dict[str, Any]]:
        for field, direction in reversed(list(spec.items())):
            documents.sort(
                key=lambda document: (
                    document.get(field) is None,
                    document.get(field),
                ),
                reverse=direction < 0,
            )
        return documents


class FakeDatabase:
    def __init__(
        self,
        players: list[dict[str, Any]],
        matches: list[dict[str, Any]],
        player_statistics: list[dict[str, Any]],
    ) -> None:
        self.collections = {
            "players": FakeCollection(players),
            "matches": FakeCollection(matches),
            "player_statistics": FakeCollection(player_statistics),
        }

    def __getitem__(self, name: str) -> FakeCollection:
        return self.collections[name]


def _database() -> FakeDatabase:
    return FakeDatabase(
        players=[
            _player(PLAYER_ID_1, ["Player One"]),
            _player(PLAYER_ID_2, ["Player Two"]),
            _player(PLAYER_ID_3, []),
        ],
        matches=[
            _match("test", "m1", "2024-01-01"),
            _match("odi", "m2", "2024-02-01"),
            _match("t20i", "m3", "2024-03-01"),
        ],
        player_statistics=[
            _statistic("player_career_statistics", player_id=PLAYER_ID_1, format="all", batting_runs=800, bowling_wickets=20),
            _statistic("player_career_statistics", player_id=PLAYER_ID_2, format="all", batting_runs=500, bowling_wickets=None),
            _statistic("player_career_statistics", player_id=PLAYER_ID_3, format="all", batting_runs=None, bowling_wickets=5),
            # Super-over record must be excluded from career totals.
            _statistic(
                "player_career_statistics",
                player_id=PLAYER_ID_1,
                format="all",
                super_over=True,
                batting_runs=50,
                bowling_wickets=2,
            ),
            # Format-specific records must not be double counted.
            _statistic(
                "player_career_statistics",
                player_id=PLAYER_ID_1,
                format="odi",
                batting_runs=300,
                bowling_wickets=10,
            ),
        ],
    )


def _raise_catalog_error() -> Any:
    raise ParquetCacheError("catalog not initialized")


def _request(
    database: FakeDatabase,
    monkeypatch_parquet: bool = True,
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
        if monkeypatch_parquet:
            patcher = patch(
                "app.services.overview.get_parquet_catalog", _raise_catalog_error
            )
            patcher.start()
        try:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=application),
                base_url="http://test",
            ) as client:
                return await client.get("/api/v1/overview")
        finally:
            if monkeypatch_parquet:
                patcher.stop()

    return asyncio.run(send_request())


# ------------------------------------------------------------------ metric correctness


def test_overview_returns_verified_metrics() -> None:
    response = _request(_database())
    assert response.status_code == 200
    body = response.json()

    assert body["summary"] == {
        "total_players": 3,
        "total_matches": 3,
        "total_runs": 1300,
        "total_wickets": 25,
    }
    assert body["format_distribution"] == [
        {"format": "test", "matches": 1},
        {"format": "odi", "matches": 1},
        {"format": "t20i", "matches": 1},
    ]
    assert body["top_scorers"] == [
        {"player_id": PLAYER_ID_1, "name": "Player One", "runs": 800},
        {"player_id": PLAYER_ID_2, "name": "Player Two", "runs": 500},
    ]
    assert body["top_wicket_takers"] == [
        {"player_id": PLAYER_ID_1, "name": "Player One", "wickets": 20},
        {"player_id": PLAYER_ID_3, "name": None, "wickets": 5},
    ]
    assert len(body["recent_matches"]) == 3
    assert [m["match_id"] for m in body["recent_matches"]] == ["m3", "m2", "m1"]
    assert body["dataset_coverage"]["mongodb"] == {
        "matches": 3,
        "players": 3,
    }
    assert body["dataset_coverage"]["parquet"] is None
    assert body["dataset_coverage"]["unique_match_count"] == 3


def test_overview_response_schema_matches_contract() -> None:
    response = _request(_database())
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "summary",
        "format_distribution",
        "top_scorers",
        "top_wicket_takers",
        "recent_matches",
        "dataset_coverage",
    }
    assert set(body["summary"]) == {
        "total_players",
        "total_matches",
        "total_runs",
        "total_wickets",
    }
    for entry in body["format_distribution"]:
        assert set(entry) == {"format", "matches"}
        assert entry["format"] in {"test", "odi", "t20i"}
    for scorer in body["top_scorers"]:
        assert set(scorer) == {"player_id", "name", "runs"}
    for taker in body["top_wicket_takers"]:
        assert set(taker) == {"player_id", "name", "wickets"}
    for match in body["recent_matches"]:
        assert set(match) == {"format", "match_id", "dates", "team_names", "venue"}
    assert set(body["dataset_coverage"]) == {
        "mongodb",
        "parquet",
        "unique_match_count",
    }


# ------------------------------------------------------------------ data correctness


def test_empty_collections_return_zeros_and_empty_lists() -> None:
    database = FakeDatabase([], [], [])
    response = _request(database)
    assert response.status_code == 200
    body = response.json()
    assert body["summary"] == {
        "total_players": 0,
        "total_matches": 0,
        "total_runs": None,
        "total_wickets": None,
    }
    assert body["format_distribution"] == [
        {"format": "test", "matches": 0},
        {"format": "odi", "matches": 0},
        {"format": "t20i", "matches": 0},
    ]
    assert body["top_scorers"] == []
    assert body["top_wicket_takers"] == []
    assert body["recent_matches"] == []
    assert body["dataset_coverage"]["mongodb"] == {"matches": 0, "players": 0}
    assert body["dataset_coverage"]["parquet"] is None
    assert body["dataset_coverage"]["unique_match_count"] == 0


def test_super_over_and_format_specific_records_are_excluded() -> None:
    database = FakeDatabase(
        players=[_player(PLAYER_ID_1, ["Player One"])],
        matches=[_match("odi", "m1", "2024-01-01")],
        player_statistics=[
            _statistic("player_career_statistics", player_id=PLAYER_ID_1, format="all", batting_runs=100, bowling_wickets=10),
            # Super-over career record must not add to totals.
            _statistic(
                "player_career_statistics",
                player_id=PLAYER_ID_1,
                format="all",
                super_over=True,
                batting_runs=1000,
                bowling_wickets=50,
            ),
            # Format-specific career record must not be double counted.
            _statistic(
                "player_career_statistics",
                player_id=PLAYER_ID_1,
                format="test",
                batting_runs=999,
                bowling_wickets=99,
            ),
        ],
    )
    response = _request(database)
    assert response.status_code == 200
    body = response.json()
    assert body["summary"]["total_runs"] == 100
    assert body["summary"]["total_wickets"] == 10
    assert body["top_scorers"] == [
        {"player_id": PLAYER_ID_1, "name": "Player One", "runs": 100}
    ]
    assert body["top_wicket_takers"] == [
        {"player_id": PLAYER_ID_1, "name": "Player One", "wickets": 10}
    ]


def test_null_statistics_are_handled() -> None:
    database = FakeDatabase(
        players=[_player(PLAYER_ID_1, ["Player One"])],
        matches=[_match("odi", "m1", "2024-01-01")],
        player_statistics=[
            _statistic(
                "player_career_statistics",
                player_id=PLAYER_ID_1,
                format="all",
                batting_runs=None,
                bowling_wickets=None,
            ),
        ],
    )
    response = _request(database)
    assert response.status_code == 200
    body = response.json()
    assert body["summary"]["total_runs"] == 0
    assert body["summary"]["total_wickets"] == 0
    assert body["top_scorers"] == []
    assert body["top_wicket_takers"] == []


def test_no_career_records_reports_totals_as_none() -> None:
    database = FakeDatabase(
        players=[_player(PLAYER_ID_1, ["Player One"])],
        matches=[_match("odi", "m1", "2024-01-01")],
        player_statistics=[],
    )
    response = _request(database)
    assert response.status_code == 200
    body = response.json()
    assert body["summary"]["total_runs"] is None
    assert body["summary"]["total_wickets"] is None


def test_deterministic_tie_breaking_by_player_id() -> None:
    database = FakeDatabase(
        players=[
            _player("player-z", ["Zed"]),
            _player("player-a", ["Amy"]),
        ],
        matches=[_match("odi", "m1", "2024-01-01")],
        player_statistics=[
            _statistic("player_career_statistics", player_id="player-z", format="all", batting_runs=100, bowling_wickets=0),
            _statistic("player_career_statistics", player_id="player-a", format="all", batting_runs=100, bowling_wickets=0),
        ],
    )
    response = _request(database)
    assert response.status_code == 200
    body = response.json()
    assert [s["player_id"] for s in body["top_scorers"]] == ["player-a", "player-z"]
    assert [s["runs"] for s in body["top_scorers"]] == [100, 100]


def test_missing_player_names_reported_as_none() -> None:
    database = FakeDatabase(
        players=[_player(PLAYER_ID_3, [])],
        matches=[_match("odi", "m1", "2024-01-01")],
        player_statistics=[
            _statistic("player_career_statistics", player_id=PLAYER_ID_3, format="all", batting_runs=42, bowling_wickets=1),
        ],
    )
    response = _request(database)
    assert response.status_code == 200
    body = response.json()
    assert body["top_scorers"] == [
        {"player_id": PLAYER_ID_3, "name": None, "runs": 42}
    ]


def test_duplicate_match_ids_do_not_inflate_unique_match_count() -> None:
    database = FakeDatabase(
        players=[],
        matches=[
            _match("odi", "m1", "2024-01-01"),
            _match("odi", "m1", "2024-01-02"),  # duplicate match_id
            _match("t20i", "m2", "2024-02-01"),
        ],
        player_statistics=[],
    )
    response = _request(database)
    assert response.status_code == 200
    body = response.json()
    assert body["summary"]["total_matches"] == 3
    assert body["format_distribution"] == [
        {"format": "test", "matches": 0},
        {"format": "odi", "matches": 2},
        {"format": "t20i", "matches": 1},
    ]
    # unique_match_count deduplicates match_id across formats/documents.
    assert body["dataset_coverage"]["unique_match_count"] == 2


def test_different_format_counts() -> None:
    database = FakeDatabase(
        players=[],
        matches=[
            _match("test", "m1", "2024-01-01"),
            _match("test", "m2", "2024-01-02"),
            _match("odi", "m3", "2024-02-01"),
            _match("odi", "m4", "2024-02-02"),
            _match("odi", "m5", "2024-02-03"),
            _match("t20i", "m6", "2024-03-01"),
        ],
        player_statistics=[],
    )
    response = _request(database)
    assert response.status_code == 200
    body = response.json()
    assert body["format_distribution"] == [
        {"format": "test", "matches": 2},
        {"format": "odi", "matches": 3},
        {"format": "t20i", "matches": 1},
    ]


# ------------------------------------------------------------------ service-level parquet coverage


def test_parquet_coverage_populated_when_catalog_available() -> None:
    database = FakeDatabase(
        [_player(PLAYER_ID_1, ["Player One"])],
        [_match("odi", "m1", "2024-01-01")],
        [],
    )
    catalog = FakeCatalog(
        snapshot_id="abc123",
        matches_rows=7193,
        formats=["test", "odi", "odi", "t20i"],
        dates=[["2001-12-19"], ["2026-12-02"]],
        latest_end=date(2026, 12, 2),
    )
    response = asyncio.run(get_overview(database, catalog=catalog))
    assert response.dataset_coverage.parquet is not None
    parquet = response.dataset_coverage.parquet
    assert parquet.snapshot_id == "abc123"
    assert parquet.matches_rows == 7193
    assert parquet.players_rows is None
    assert parquet.format_counts == {"test": 1, "odi": 2, "t20i": 1}
    assert parquet.date_range == {"earliest": "2001-12-19", "latest": "2026-12-02"}
    assert parquet.formats_available == ["test", "odi", "t20i"]
    assert response.dataset_coverage.mongodb.matches == 1
    assert response.dataset_coverage.unique_match_count == 1


def test_parquet_coverage_none_when_catalog_unavailable() -> None:
    with patch("app.services.overview.get_parquet_catalog", _raise_catalog_error):
        database = _database()
        response = asyncio.run(get_overview(database))
        assert response.dataset_coverage.parquet is None


# ------------------------------------------------------------------ API correctness


def test_overview_endpoint_returns_200() -> None:
    response = _request(_database())
    assert response.status_code == 200


def test_overview_empty_state_returns_200() -> None:
    response = _request(FakeDatabase([], [], []))
    assert response.status_code == 200
    assert response.json()["summary"]["total_matches"] == 0


def test_overview_database_error_returns_503() -> None:
    database = _database()
    database.collections["matches"].count_error = ConnectionFailure(
        "mongodb://private-user:private-password@private-host"
    )
    response = _request(database)
    assert response.status_code == 503
    assert response.json() == {"detail": "Overview data unavailable"}
    assert "private-password" not in response.text


def test_openapi_contains_overview_endpoint() -> None:
    application = create_app(
        Settings(
            mongodb_uri="mongodb://localhost:27017",
            mongodb_database="beyond_xi_test",
            beyond_xi_env="test",
        )
    )
    paths = application.openapi()["paths"]
    assert "get" in paths["/api/v1/overview"]


# ------------------------------------------------------------------ service called with repository aggregation paths


def test_service_uses_aggregation_for_totals_and_top_performers() -> None:
    database = _database()
    response = asyncio.run(get_overview(database))
    stats = database.collections["player_statistics"]
    assert any(
        stage.get("$match", {}).get("source_table") == "player_career_statistics"
        and stage.get("$match", {}).get("format") == "all"
        and stage.get("$match", {}).get("super_over") is False
        for pipeline in stats.aggregate_pipelines
        for stage in pipeline
        if "$match" in stage
    )
    assert response.summary.total_runs == 1300
    assert response.summary.total_wickets == 25
