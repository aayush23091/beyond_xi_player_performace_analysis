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
from app.schemas.player_comparison import PlayerComparisonResponse

PLAYER_ID_A = "ba607b88"
PLAYER_ID_B = "014da3d8"
PLAYER_ID_C = "unknown-player"
COMPARE_BASE_PATH = "/api/v1/players/compare"
COMPARE_OPENAPI_PATH = "/api/v1/players/compare"


def _matches(document: dict[str, Any], query: dict[str, Any]) -> bool:
    for field, value in query.items():
        document_value = document.get(field)
        if isinstance(value, dict) and "$in" in value:
            if document_value not in value["$in"]:
                return False
        elif document_value != value:
            return False
    return True


class FakeCursor:
    def __init__(self, documents: list[dict[str, Any]]) -> None:
        self.documents = list(documents)
        self.find_error: Exception | None = None
        self.find_queries: list[dict[str, Any]] = []
        self.find_projections: list[dict[str, bool]] = []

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
        self.documents = list(documents)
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
            if _matches(document, query):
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
            if _matches(document, query)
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
    player_id: str = PLAYER_ID_A,
    format: str = "odi",
    super_over: bool = False,
    matches: int | None = 1,
    batting_runs: int | None = 10,
    batting_average: float | None = 50.0,
    batting_strike_rate: float | None = 100.0,
    batting_innings: int | None = 1,
    batting_outs: int | None = 1,
    batting_balls_faced: int | None = 10,
    batting_highest_score: int | None = 10,
    batting_hundreds: int | None = 0,
    batting_fifties: int | None = 0,
    batting_fours: int | None = 1,
    batting_sixes: int | None = 0,
    bowling_innings: int | None = 1,
    bowling_legal_balls: int | None = 12,
    bowling_runs_conceded: int | None = 30,
    bowling_wickets: int | None = 1,
    bowling_average: float | None = 30.0,
    bowling_economy_rate: float | None = 7.5,
    bowling_strike_rate: float | None = 12.0,
    fielding_catches: int | None = 2,
    fielding_run_outs: int | None = 0,
    fielding_stumpings: int | None = 0,
    batting_runs_complete: bool | None = True,
    batting_balls_faced_complete: bool | None = True,
    batting_boundaries_complete: bool | None = True,
    bowling_legal_balls_complete: bool | None = True,
    bowling_runs_conceded_complete: bool | None = True,
    bowling_wickets_complete: bool | None = True,
) -> dict[str, Any]:
    document = {
        "player_id": player_id,
        "source_table": source_table,
        "format": format,
        "super_over": super_over,
        "matches": matches,
        "batting_innings": batting_innings,
        "batting_runs": batting_runs,
        "batting_runs_complete": batting_runs_complete,
        "batting_outs": batting_outs,
        "batting_average": batting_average,
        "batting_balls_faced": batting_balls_faced,
        "batting_balls_faced_complete": batting_balls_faced_complete,
        "batting_strike_rate": batting_strike_rate,
        "batting_highest_score": batting_highest_score,
        "batting_hundreds": batting_hundreds,
        "batting_fifties": batting_fifties,
        "batting_fours": batting_fours,
        "batting_sixes": batting_sixes,
        "batting_boundaries_complete": batting_boundaries_complete,
        "bowling_innings": bowling_innings,
        "bowling_legal_balls": bowling_legal_balls,
        "bowling_legal_balls_complete": bowling_legal_balls_complete,
        "bowling_runs_conceded": bowling_runs_conceded,
        "bowling_runs_conceded_complete": bowling_runs_conceded_complete,
        "bowling_wickets": bowling_wickets,
        "bowling_wickets_complete": bowling_wickets_complete,
        "bowling_average": bowling_average,
        "bowling_economy_rate": bowling_economy_rate,
        "bowling_strike_rate": bowling_strike_rate,
        "fielding_catches": fielding_catches,
        "fielding_run_outs": fielding_run_outs,
        "fielding_stumpings": fielding_stumpings,
        "_id": f"internal-{source_table}-{player_id}-{format}",
        "source_snapshot": "fixture-snapshot",
        "refreshed_at": "fixture-metadata",
        "opposition": None,
        "venue": None,
        "venue_id": None,
        "year": None,
    }
    return document


def _database(
    players: list[dict[str, Any]] | None = None,
    statistics: list[dict[str, Any]] | None = None,
) -> FakeDatabase:
    if players is None:
        players = [
            {"_id": "internal-a", "player_id": PLAYER_ID_A, "source_names": ["V Kohli"]},
            {"_id": "internal-b", "player_id": PLAYER_ID_B, "source_names": ["Paras Singh"]},
        ]
    if statistics is None:
        statistics = [
            _statistic("player_career_statistics", player_id=PLAYER_ID_A, format="all", matches=549, batting_runs=28266),
            _statistic("player_format_statistics", player_id=PLAYER_ID_A, format="odi", matches=313, batting_runs=15073, bowling_wickets=5),
            _statistic("player_career_statistics", player_id=PLAYER_ID_B, format="all", matches=3, batting_runs=0, batting_average=None, batting_strike_rate=None, bowling_wickets=2, bowling_average=33.5),
            _statistic("player_format_statistics", player_id=PLAYER_ID_B, format="odi", matches=0, batting_runs=0, batting_average=None, batting_strike_rate=None, bowling_wickets=0),
        ]
    return FakeDatabase(players, statistics)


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


def _ids_query(player_ids: list[str]) -> str:
    return "&".join(f"player_ids={pid}" for pid in player_ids)


# --- Request validation ---

def test_two_player_ids_returns_200() -> None:
    response = _request(_database(), f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, PLAYER_ID_B])}")
    assert response.status_code == 200
    assert response.json()["format"] == "all"
    assert [p["player_id"] for p in response.json()["players"]] == [PLAYER_ID_A, PLAYER_ID_B]


def test_five_player_ids_returns_200() -> None:
    players = [
        {"_id": f"internal-{i}", "player_id": f"player-{i}", "source_names": [f"Name {i}"]}
        for i in range(5)
    ]
    statistics = [
        _statistic("player_career_statistics", player_id=f"player-{i}", format="all") for i in range(5)
    ]
    response = _request(
        _database(players, statistics),
        f"{COMPARE_BASE_PATH}?{_ids_query([f'player-{i}' for i in range(5)])}",
    )
    assert response.status_code == 200
    assert len(response.json()["players"]) == 5


def test_one_player_id_returns_422() -> None:
    response = _request(_database(), f"{COMPARE_BASE_PATH}?player_ids={PLAYER_ID_A}")
    assert response.status_code == 422


def test_more_than_five_ids_returns_422() -> None:
    ids = [f"player-{i}" for i in range(6)]
    players = [
        {"_id": f"internal-{i}", "player_id": pid, "source_names": [f"Name {i}"]}
        for i, pid in enumerate(ids)
    ]
    statistics = [
        _statistic("player_career_statistics", player_id=pid, format="all") for pid in ids
    ]
    response = _request(
        _database(players, statistics),
        f"{COMPARE_BASE_PATH}?{_ids_query(ids)}",
    )
    assert response.status_code == 422


def test_duplicate_ids_returns_422() -> None:
    response = _request(
        _database(),
        f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, PLAYER_ID_A])}",
    )
    assert response.status_code == 422


def test_empty_id_returns_422() -> None:
    response = _request(_database(), f"{COMPARE_BASE_PATH}?player_ids=&player_ids={PLAYER_ID_B}")
    assert response.status_code == 422


def test_whitespace_id_returns_422() -> None:
    response = _request(
        _database(),
        f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, '   '])}",
    )
    assert response.status_code == 422


def test_invalid_format_returns_422() -> None:
    response = _request(
        _database(),
        f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, PLAYER_ID_B])}&format=first-class",
    )
    assert response.status_code == 422


def test_uppercase_format_returns_422_matching_api_convention() -> None:
    response = _request(
        _database(),
        f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, PLAYER_ID_B])}&format=ODI",
    )
    assert response.status_code == 422


def test_default_format_is_all() -> None:
    response = _request(_database(), f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, PLAYER_ID_B])}")
    assert response.status_code == 200
    assert response.json()["format"] == "all"


def test_repeated_query_parameter_parsing() -> None:
    response = _request(
        _database(),
        f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_B, PLAYER_ID_A])}&format=odi",
    )
    assert response.status_code == 200
    body = response.json()
    assert body["format"] == "odi"
    assert [p["player_id"] for p in body["players"]] == [PLAYER_ID_B, PLAYER_ID_A]


# --- Metric correctness ---

def test_batting_statistics_are_returned() -> None:
    response = _request(
        _database(),
        f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, PLAYER_ID_B])}&format=odi",
    )
    assert response.status_code == 200
    body = response.json()
    a = next(p for p in body["players"] if p["player_id"] == PLAYER_ID_A)
    assert a["batting"]["matches"] == 313
    assert a["batting"]["runs"] == 15073
    assert a["batting"]["average"] is not None


def test_bowling_statistics_are_returned() -> None:
    response = _request(
        _database(),
        f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, PLAYER_ID_B])}&format=odi",
    )
    assert response.status_code == 200
    body = response.json()
    a = next(p for p in body["players"] if p["player_id"] == PLAYER_ID_A)
    assert a["bowling"]["wickets"] == 5
    assert a["bowling"]["average"] is not None


def test_fielding_statistics_are_returned() -> None:
    response = _request(
        _database(),
        f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, PLAYER_ID_B])}&format=odi",
    )
    assert response.status_code == 200
    body = response.json()
    a = next(p for p in body["players"] if p["player_id"] == PLAYER_ID_A)
    assert a["fielding"]["catches"] == 2


def test_career_comparison_uses_career_table() -> None:
    database = _database()
    response = _request(
        database,
        f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, PLAYER_ID_B])}&format=all",
    )
    assert response.status_code == 200
    collection = database.collections["player_statistics"]
    assert collection.find_queries == [
        {
            "source_table": "player_career_statistics",
            "player_id": {"$in": [PLAYER_ID_A, PLAYER_ID_B]},
            "super_over": False,
            "format": "all",
        }
    ]


def test_format_comparison_uses_format_table() -> None:
    database = _database()
    response = _request(
        database,
        f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, PLAYER_ID_B])}&format=odi",
    )
    assert response.status_code == 200
    collection = database.collections["player_statistics"]
    assert collection.find_queries == [
        {
            "source_table": "player_format_statistics",
            "player_id": {"$in": [PLAYER_ID_A, PLAYER_ID_B]},
            "super_over": False,
            "format": "odi",
        }
    ]


def test_null_averages_and_strike_rates_preserved() -> None:
    response = _request(
        _database(),
        f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, PLAYER_ID_B])}&format=odi",
    )
    assert response.status_code == 200
    body = response.json()
    b = next(p for p in body["players"] if p["player_id"] == PLAYER_ID_B)
    assert b["batting"]["average"] is None
    assert b["batting"]["strike_rate"] is None


def test_zero_wickets_distinguished_from_unavailable() -> None:
    response = _request(
        _database(),
        f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, PLAYER_ID_B])}&format=odi",
    )
    assert response.status_code == 200
    body = response.json()
    b = next(p for p in body["players"] if p["player_id"] == PLAYER_ID_B)
    assert b["bowling"]["wickets"] == 0


def test_super_over_records_excluded() -> None:
    players = [
        {"_id": "internal-a", "player_id": PLAYER_ID_A, "source_names": ["V Kohli"]},
        {"_id": "internal-b", "player_id": PLAYER_ID_B, "source_names": ["Paras Singh"]},
    ]
    statistics = [
        _statistic("player_career_statistics", player_id=PLAYER_ID_A, format="all", super_over=False, batting_runs=100),
        _statistic("player_career_statistics", player_id=PLAYER_ID_A, format="all", super_over=True, batting_runs=999),
    ]
    response = _request(
        _database(players, statistics),
        f"{COMPARE_BASE_PATH}?player_ids={PLAYER_ID_A}&player_ids={PLAYER_ID_B}",
    )
    # PLAYER_ID_B has no stats; PLAYER_ID_A should get the non-super-over record.
    assert response.status_code == 200
    body = response.json()
    a = next(p for p in body["players"] if p["player_id"] == PLAYER_ID_A)
    assert a["batting"]["runs"] == 100
    b = next(p for p in body["players"] if p["player_id"] == PLAYER_ID_B)
    assert b["batting"]["runs"] is None


def test_career_aggregate_not_double_counted_with_format_records() -> None:
    # format=all queries only the career table, not format tables.
    database = _database()
    response = _request(
        database,
        f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, PLAYER_ID_B])}&format=all",
    )
    assert response.status_code == 200
    collection = database.collections["player_statistics"]
    source_tables = {q["source_table"] for q in collection.find_queries}
    assert source_tables == {"player_career_statistics"}


def test_incomplete_records_return_null_metrics() -> None:
    players = [
        {"_id": "internal-a", "player_id": PLAYER_ID_A, "source_names": ["V Kohli"]},
        {"_id": "internal-b", "player_id": PLAYER_ID_B, "source_names": ["Paras Singh"]},
    ]
    statistics = [
        _statistic(
            "player_career_statistics",
            player_id=PLAYER_ID_A,
            format="all",
            batting_runs=None,
            batting_average=None,
            batting_strike_rate=None,
            bowling_wickets=None,
            bowling_average=None,
            bowling_economy_rate=None,
        )
    ]
    response = _request(
        _database(players, statistics),
        f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, PLAYER_ID_B])}",
    )
    assert response.status_code == 200
    body = response.json()
    a = next(p for p in body["players"] if p["player_id"] == PLAYER_ID_A)
    assert a["batting"]["runs"] is None
    assert a["bowling"]["wickets"] is None
    assert a["batting"]["average"] is None
    assert a["batting"]["strike_rate"] is None
    assert a["bowling"]["average"] is None
    assert a["bowling"]["economy"] is None


# --- Player identity ---

def test_valid_canonical_player_ids_returned() -> None:
    response = _request(_database(), f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, PLAYER_ID_B])}")
    assert response.status_code == 200
    ids = [p["player_id"] for p in response.json()["players"]]
    assert ids == [PLAYER_ID_A, PLAYER_ID_B]


def test_unknown_player_ids_return_404() -> None:
    response = _request(
        _database(),
        f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, PLAYER_ID_C])}",
    )
    assert response.status_code == 404
    body = response.json()
    assert PLAYER_ID_C in body["detail"]["missing_player_ids"]


def test_missing_statistics_player_still_returned() -> None:
    # PLAYER_ID_B exists but has no odi record in this db.
    players = [
        {"_id": "internal-a", "player_id": PLAYER_ID_A, "source_names": ["V Kohli"]},
        {"_id": "internal-b", "player_id": PLAYER_ID_B, "source_names": ["Paras Singh"]},
    ]
    statistics = [
        _statistic("player_format_statistics", player_id=PLAYER_ID_A, format="odi"),
    ]
    response = _request(
        _database(players, statistics),
        f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, PLAYER_ID_B])}&format=odi",
    )
    assert response.status_code == 200
    body = response.json()
    b = next(p for p in body["players"] if p["player_id"] == PLAYER_ID_B)
    assert b["player_id"] == PLAYER_ID_B
    assert b["name"] == "Paras Singh"
    assert b["batting"]["matches"] is None
    assert b["bowling"]["wickets"] is None


def test_missing_display_name_returned_as_null() -> None:
    players = [
        {"_id": "internal-a", "player_id": PLAYER_ID_A, "source_names": []},
        {"_id": "internal-b", "player_id": PLAYER_ID_B, "source_names": ["Paras Singh"]},
    ]
    response = _request(
        _database(players, []),
        f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, PLAYER_ID_B])}",
    )
    assert response.status_code == 200
    body = response.json()
    a = next(p for p in body["players"] if p["player_id"] == PLAYER_ID_A)
    assert a["name"] is None


def test_requested_ordering_preserved() -> None:
    response = _request(
        _database(),
        f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_B, PLAYER_ID_A])}",
    )
    assert response.status_code == 200
    ids = [p["player_id"] for p in response.json()["players"]]
    assert ids == [PLAYER_ID_B, PLAYER_ID_A]


def test_no_silent_player_omission() -> None:
    response = _request(
        _database(),
        f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, PLAYER_ID_B])}",
    )
    assert response.status_code == 200
    assert len(response.json()["players"]) == 2


# --- API behaviour ---

def test_response_schema_matches_contract() -> None:
    response = _request(_database(), f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, PLAYER_ID_B])}")
    assert response.status_code == 200
    body = response.json()
    assert set(body.keys()) == {"format", "players"}
    entry = body["players"][0]
    assert set(entry.keys()) == {
        "player_id", "name", "batting", "bowling", "fielding", "completeness",
    }
    assert set(entry["batting"].keys()) == {
        "matches", "innings", "runs", "outs", "average", "balls_faced",
        "strike_rate", "highest_score", "hundreds", "fifties", "fours", "sixes",
    }
    assert set(entry["bowling"].keys()) == {
        "matches", "innings", "balls_bowled", "runs_conceded", "wickets",
        "average", "economy", "strike_rate",
    }
    assert set(entry["fielding"].keys()) == {"catches", "run_outs", "stumpings"}
    assert set(entry["completeness"].keys()) == {
        "batting_runs_complete", "batting_balls_faced_complete",
        "batting_boundaries_complete", "bowling_legal_balls_complete",
        "bowling_runs_conceded_complete", "bowling_wickets_complete",
    }


def test_database_error_returns_503() -> None:
    database = _database()
    database.collections["players"].find_error = ConnectionFailure("private detail")
    response = _request(database, f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, PLAYER_ID_B])}")
    assert response.status_code == 503
    assert response.json() == {"detail": "Player comparison data unavailable"}
    assert "private" not in response.text


def test_deterministic_response() -> None:
    first = _request(_database(), f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, PLAYER_ID_B])}")
    second = _request(_database(), f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, PLAYER_ID_B])}")
    assert first.json() == second.json()


def test_openapi_contains_compare_endpoint() -> None:
    application = create_app(
        Settings(
            mongodb_uri="mongodb://localhost:27017",
            mongodb_database="beyond_xi_test",
            beyond_xi_env="test",
        )
    )
    paths = application.openapi()["paths"]
    assert "get" in paths[COMPARE_OPENAPI_PATH]


# --- Additional format coverage ---

def test_test_format_comparison_uses_format_table() -> None:
    database = _database()
    response = _request(
        database,
        f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, PLAYER_ID_B])}&format=test",
    )
    assert response.status_code == 200
    body = response.json()
    assert body["format"] == "test"
    collection = database.collections["player_statistics"]
    assert collection.find_queries == [
        {
            "source_table": "player_format_statistics",
            "player_id": {"$in": [PLAYER_ID_A, PLAYER_ID_B]},
            "super_over": False,
            "format": "test",
        }
    ]


def test_t20i_format_comparison_uses_format_table() -> None:
    database = _database()
    response = _request(
        database,
        f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, PLAYER_ID_B])}&format=t20i",
    )
    assert response.status_code == 200
    body = response.json()
    assert body["format"] == "t20i"
    collection = database.collections["player_statistics"]
    assert collection.find_queries == [
        {
            "source_table": "player_format_statistics",
            "player_id": {"$in": [PLAYER_ID_A, PLAYER_ID_B]},
            "super_over": False,
            "format": "t20i",
        }
    ]


def test_format_comparison_uses_format_specific_values() -> None:
    players = [
        {"_id": "internal-a", "player_id": PLAYER_ID_A, "source_names": ["V Kohli"]},
        {"_id": "internal-b", "player_id": PLAYER_ID_B, "source_names": ["Paras Singh"]},
    ]
    statistics = [
        _statistic("player_career_statistics", player_id=PLAYER_ID_A, format="all", batting_runs=999),
        _statistic("player_format_statistics", player_id=PLAYER_ID_A, format="test", batting_runs=9230, matches=121),
        _statistic("player_format_statistics", player_id=PLAYER_ID_A, format="t20i", batting_runs=3963, matches=115),
    ]
    database = _database(players, statistics)
    response = _request(
        database,
        f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, PLAYER_ID_B])}&format=test",
    )
    assert response.status_code == 200
    a = next(p for p in response.json()["players"] if p["player_id"] == PLAYER_ID_A)
    assert a["batting"]["runs"] == 9230
    assert a["batting"]["matches"] == 121


# --- Completeness metadata ---

def test_completeness_flags_returned_from_record() -> None:
    players = [
        {"_id": "internal-a", "player_id": PLAYER_ID_A, "source_names": ["V Kohli"]},
        {"_id": "internal-b", "player_id": PLAYER_ID_B, "source_names": ["Paras Singh"]},
    ]
    statistics = [
        _statistic(
            "player_career_statistics",
            player_id=PLAYER_ID_A,
            format="all",
            batting_runs_complete=False,
            batting_balls_faced_complete=False,
            batting_boundaries_complete=False,
            bowling_legal_balls_complete=False,
            bowling_runs_conceded_complete=False,
            bowling_wickets_complete=False,
        ),
    ]
    response = _request(
        _database(players, statistics),
        f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, PLAYER_ID_B])}",
    )
    assert response.status_code == 200
    body = response.json()
    a = next(p for p in body["players"] if p["player_id"] == PLAYER_ID_A)
    assert a["completeness"]["batting_runs_complete"] is False
    assert a["completeness"]["bowling_wickets_complete"] is False


def test_missing_statistics_completeness_is_null() -> None:
    response = _request(
        _database(),
        f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, PLAYER_ID_B])}&format=t20i",
    )
    assert response.status_code == 200
    body = response.json()
    for entry in body["players"]:
        for value in entry["completeness"].values():
            assert value is None


def test_zero_batting_runs_with_complete_true_preserved() -> None:
    players = [
        {"_id": "internal-a", "player_id": PLAYER_ID_A, "source_names": ["V Kohli"]},
        {"_id": "internal-b", "player_id": PLAYER_ID_B, "source_names": ["Paras Singh"]},
    ]
    statistics = [
        _statistic(
            "player_career_statistics",
            player_id=PLAYER_ID_B,
            format="all",
            batting_runs=0,
            batting_average=None,
            batting_strike_rate=None,
            batting_runs_complete=True,
        ),
    ]
    response = _request(
        _database(players, statistics),
        f"{COMPARE_BASE_PATH}?{_ids_query([PLAYER_ID_A, PLAYER_ID_B])}",
    )
    assert response.status_code == 200
    b = next(p for p in response.json()["players"] if p["player_id"] == PLAYER_ID_B)
    assert b["batting"]["runs"] == 0
    assert b["batting"]["average"] is None
    assert b["batting"]["strike_rate"] is None
    assert b["completeness"]["batting_runs_complete"] is True


# --- Service-level validation ---

def test_service_validates_minimum_player_count() -> None:
    from app.services.player_comparison import ComparisonValidationError, compare_players

    database = _database()
    with pytest.raises(ComparisonValidationError):
        asyncio.run(compare_players(database, [PLAYER_ID_A], "all"))


def test_service_validates_maximum_player_count() -> None:
    from app.services.player_comparison import ComparisonValidationError, compare_players

    database = _database()
    with pytest.raises(ComparisonValidationError):
        asyncio.run(compare_players(database, [f"p-{i}" for i in range(6)], "all"))


def test_service_validates_duplicate_ids() -> None:
    from app.services.player_comparison import ComparisonValidationError, compare_players

    database = _database()
    with pytest.raises(ComparisonValidationError):
        asyncio.run(compare_players(database, [PLAYER_ID_A, PLAYER_ID_A], "all"))


def test_service_validates_whitespace_ids() -> None:
    from app.services.player_comparison import ComparisonValidationError, compare_players

    database = _database()
    with pytest.raises(ComparisonValidationError):
        asyncio.run(compare_players(database, [PLAYER_ID_A, "   "], "all"))


def test_service_validates_format() -> None:
    from app.services.player_comparison import ComparisonValidationError, compare_players

    database = _database()
    with pytest.raises(ComparisonValidationError):
        asyncio.run(compare_players(database, [PLAYER_ID_A, PLAYER_ID_B], "first-class"))


def test_service_preserves_requested_order() -> None:
    from app.services.player_comparison import compare_players

    database = _database()
    response = asyncio.run(
        compare_players(database, [PLAYER_ID_B, PLAYER_ID_A], "all")
    )
    assert [p.player_id for p in response.players] == [PLAYER_ID_B, PLAYER_ID_A]


def test_service_uses_two_batched_queries() -> None:
    from app.services.player_comparison import compare_players

    database = _database()
    asyncio.run(compare_players(database, [PLAYER_ID_A, PLAYER_ID_B], "odi"))
    assert len(database.collections["players"].find_queries) == 1
    assert len(database.collections["player_statistics"].find_queries) == 1
