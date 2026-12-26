"""Focused tests for GET /api/v1/analytics/historical (Checkpoint 3.11B)."""

from __future__ import annotations

import asyncio
import os
from datetime import date
from typing import Any

import httpx
import pytest
from pymongo.errors import ConnectionFailure

os.environ.setdefault("MONGODB_URI", "mongodb://localhost:27017")
os.environ.setdefault("MONGODB_DATABASE", "beyond_xi_test")

from app.core.config import Settings
from app.main import create_app
from app.services.analytics_historical import get_historical_trends
from tests._analytics_fakes import (
    FakeAnalyticsDatabase,
    match_row,
    yearly_row,
)

PATH = "/api/v1/analytics/historical"


def _request(
    database: FakeAnalyticsDatabase,
    query: str = "",
) -> httpx.Response:
    async def send() -> httpx.Response:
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
            return await client.get(f"{PATH}{query}")

    return asyncio.run(send())


def _database() -> FakeAnalyticsDatabase:
    # Two players, two years, three formats, plus a super-over record.
    statistics = [
        yearly_row(
            "p1",
            "odi",
            2023,
            matches=3,
            batting_runs=120,
            batting_outs=4,
            batting_balls_faced=150,
            bowling_runs_conceded=80,
            bowling_wickets=2,
            bowling_legal_balls=120,
        ),
        yearly_row(
            "p2",
            "odi",
            2023,
            matches=2,
            batting_runs=60,
            batting_outs=2,
            batting_balls_faced=90,
            bowling_runs_conceded=40,
            bowling_wickets=1,
            bowling_legal_balls=60,
        ),
        yearly_row(
            "p1",
            "test",
            2023,
            matches=1,
            batting_runs=200,
            batting_outs=2,
            batting_balls_faced=300,
            bowling_runs_conceded=90,
            bowling_wickets=3,
            bowling_legal_balls=180,
        ),
        yearly_row(
            "p1",
            "odi",
            2024,
            matches=5,
            batting_runs=300,
            batting_outs=10,
            batting_balls_faced=360,
            bowling_runs_conceded=200,
            bowling_wickets=8,
            bowling_legal_balls=300,
        ),
        # Super-over record must be excluded from every aggregate.
        yearly_row(
            "p1",
            "odi",
            2023,
            super_over=True,
            matches=1,
            batting_runs=50,
            batting_outs=1,
            batting_balls_faced=10,
            bowling_runs_conceded=10,
            bowling_wickets=1,
            bowling_legal_balls=6,
        ),
    ]
    matches = [
        match_row("m1", "odi", "2023-01-01"),
        match_row("m2", "odi", "2023-02-01"),
        match_row("m3", "odi", "2023-03-01"),
        match_row("t1", "test", "2023-01-01"),
        match_row("m4", "odi", "2024-01-01"),
        match_row("m5", "odi", "2024-02-01"),
    ]
    return FakeAnalyticsDatabase(statistics=statistics, matches=matches)


# ------------------------------------------------------------------ basics


def test_response_shape_matches_contract() -> None:
    response = _request(_database(), "?format=all")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"filters", "coverage", "points"}
    assert set(body["filters"]) == {"format", "start_year", "end_year"}
    assert set(body["coverage"]) == {
        "coverage_start_year",
        "coverage_end_year",
        "first_year",
        "last_year",
        "as_of",
        "coverage_end_partial",
        "partial_years",
    }
    assert body["points"], "expected at least one point"
    assert set(body["points"][0]) == {
        "year",
        "format",
        "matches",
        "runs",
        "wickets",
        "batting_average",
        "batting_strike_rate",
        "bowling_average",
        "bowling_economy_rate",
        "bowling_strike_rate",
        "partial",
    }
    assert body["filters"]["format"] == "all"


def test_empty_database_returns_empty_series_with_null_coverage() -> None:
    response = _request(FakeAnalyticsDatabase(), "?format=all")
    assert response.status_code == 200
    body = response.json()
    assert body["points"] == []
    assert body["coverage"]["coverage_start_year"] is None
    assert body["coverage"]["coverage_end_year"] is None
    assert body["coverage"]["first_year"] is None
    assert body["coverage"]["last_year"] is None


# ------------------------------------------------------------------ metric correctness


def test_ratios_are_computed_from_summed_totals_not_averaged() -> None:
    # p1 ODI 2023: 120 runs / 4 outs = 30 avg; p2: 60/2 = 30 avg.
    # Combined ratio must be 180 / 6 = 30, and a weighted check differs when
    # players have unequal totals: use 2023 ODI only.
    response = _request(_database(), "?format=odi&start_year=2023&end_year=2023")
    assert response.status_code == 200
    point = response.json()["points"][0]

    assert point["year"] == 2023
    assert point["format"] == "odi"
    assert point["runs"] == 180
    assert point["wickets"] == 3
    assert point["batting_average"] == pytest.approx(180 / 6)
    assert point["batting_strike_rate"] == pytest.approx(100 * 180 / 240)
    assert point["bowling_average"] == pytest.approx(120 / 3)
    assert point["bowling_economy_rate"] == pytest.approx(6 * 120 / 180)
    assert point["bowling_strike_rate"] == pytest.approx(180 / 3)


def test_combined_all_is_weighted_aggregate_not_average_of_formats() -> None:
    response = _request(_database(), "?format=all&start_year=2023&end_year=2023")
    point = response.json()["points"][0]

    # 2023 all: batting runs 180 + 200 = 380; outs 6 + 2 = 8; balls 240 + 300 = 540
    assert point["runs"] == 380
    assert point["wickets"] == 6
    assert point["batting_average"] == pytest.approx(380 / 8)
    assert point["batting_strike_rate"] == pytest.approx(100 * 380 / 540)
    # bowling runs conceded 120 + 90 = 210, legal balls 180 + 180 = 360, wickets 6
    assert point["bowling_average"] == pytest.approx(210 / 6)
    assert point["bowling_economy_rate"] == pytest.approx(6 * 210 / 360)
    assert point["bowling_strike_rate"] == pytest.approx(360 / 6)


def test_super_over_records_are_excluded() -> None:
    response = _request(_database(), "?format=odi&start_year=2023&end_year=2023")
    point = response.json()["points"][0]
    # Super-over row would add 50 runs / 1 out / 10 balls; must not be present.
    assert point["runs"] == 180
    assert point["batting_average"] == pytest.approx(180 / 6)
    assert point["batting_strike_rate"] == pytest.approx(100 * 180 / 240)


def test_zero_denominators_return_null_not_zero() -> None:
    database = FakeAnalyticsDatabase(
        statistics=[
            yearly_row(
                "p1",
                "odi",
                2023,
                batting_runs=0,
                batting_outs=0,
                batting_balls_faced=0,
                bowling_runs_conceded=0,
                bowling_wickets=0,
                bowling_legal_balls=0,
            ),
        ],
        matches=[match_row("m1", "odi", "2023-01-01")],
    )
    point = _request(database, "?format=odi").json()["points"][0]
    assert point["runs"] == 0
    assert point["wickets"] == 0
    assert point["batting_average"] is None
    assert point["batting_strike_rate"] is None
    assert point["bowling_average"] is None
    assert point["bowling_economy_rate"] is None
    assert point["bowling_strike_rate"] is None


def test_incomplete_source_values_preserve_null_ratios() -> None:
    database = FakeAnalyticsDatabase(
        statistics=[
            yearly_row(
                "p1",
                "odi",
                2023,
                batting_runs=100,
                batting_outs=2,
                batting_balls_faced=100,
                batting_balls_faced_complete=False,
                bowling_runs_conceded=50,
                bowling_runs_conceded_complete=False,
                bowling_wickets=2,
                bowling_legal_balls=60,
            ),
        ],
        matches=[match_row("m1", "odi", "2023-01-01")],
    )
    point = _request(database, "?format=odi").json()["points"][0]
    # Batting average only needs complete runs and a non-zero out total.
    assert point["batting_average"] == pytest.approx(50.0)
    # Strike rate needs complete balls faced -> null, never partial.
    assert point["batting_strike_rate"] is None
    # Bowling average and economy need complete runs conceded -> null.
    assert point["bowling_average"] is None
    assert point["bowling_economy_rate"] is None
    # Bowling strike rate only needs legal balls and wickets, both complete.
    assert point["bowling_strike_rate"] == pytest.approx(30.0)


# ------------------------------------------------------------------ format filtering


@pytest.mark.parametrize("format_name", ["test", "odi", "t20i"])
def test_format_filter_returns_only_that_format(format_name: str) -> None:
    statistics = [
        yearly_row(f"p-{fmt}", fmt, 2023, batting_runs=100, batting_outs=1, batting_balls_faced=100)
        for fmt in ("test", "odi", "t20i")
    ]
    database = FakeAnalyticsDatabase(
        statistics=statistics,
        matches=[match_row("m1", format_name, "2023-01-01")],
    )
    body = _request(database, f"?format={format_name}").json()
    assert {point["format"] for point in body["points"]} == {format_name}
    assert body["points"][0]["runs"] == 100


def test_t20i_format_is_supported() -> None:
    database = FakeAnalyticsDatabase(
        statistics=[
            yearly_row("p1", "t20i", 2023, batting_runs=150, batting_outs=5, batting_balls_faced=120)
        ],
        matches=[match_row("m1", "t20i", "2023-01-01")],
    )
    body = _request(database, "?format=t20i").json()
    assert body["filters"]["format"] == "t20i"
    point = body["points"][0]
    assert point["format"] == "t20i"
    assert point["runs"] == 150
    assert point["batting_average"] == pytest.approx(30.0)


# ------------------------------------------------------------------ year filters / validation


def test_year_filters_restrict_points_inclusively() -> None:
    body = _request(_database(), "?format=odi&start_year=2024&end_year=2024").json()
    assert [point["year"] for point in body["points"]] == [2024]
    assert body["filters"]["start_year"] == 2024
    assert body["filters"]["end_year"] == 2024

    body = _request(_database(), "?format=odi&start_year=2023&end_year=2023").json()
    assert [point["year"] for point in body["points"]] == [2023]


def test_out_of_coverage_year_range_returns_empty_points_with_actual_coverage() -> None:
    body = _request(_database(), "?format=odi&start_year=1990&end_year=1995").json()
    assert body["points"] == []
    # Actual dataset coverage is still reported, not the requested years.
    assert body["coverage"]["coverage_start_year"] == 2023
    assert body["coverage"]["coverage_end_year"] == 2024
    assert body["coverage"]["first_year"] is None


def test_start_year_greater_than_end_year_returns_422() -> None:
    response = _request(_database(), "?format=odi&start_year=2024&end_year=2020")
    assert response.status_code == 422


@pytest.mark.parametrize(
    "query",
    [
        "?format=ipl",
        "?format=",
        "?start_year=abc",
        "?end_year=20xx",
    ],
)
def test_invalid_format_or_year_returns_422(query: str) -> None:
    response = _request(_database(), query)
    assert response.status_code == 422


def test_invalid_year_bounds_return_422() -> None:
    assert _request(_database(), "?start_year=99&end_year=2024").status_code == 422
    assert _request(_database(), "?start_year=2024&end_year=99999").status_code == 422


# ------------------------------------------------------------------ match counting


def test_matches_are_distinct_match_ids_not_summed_player_matches() -> None:
    database = FakeAnalyticsDatabase(
        statistics=[
            yearly_row("p1", "odi", 2024, matches=5, batting_runs=100, batting_outs=1, batting_balls_faced=100),
            yearly_row("p2", "odi", 2024, matches=5, batting_runs=100, batting_outs=1, batting_balls_faced=100),
            yearly_row("p3", "odi", 2024, matches=5, batting_runs=100, batting_outs=1, batting_balls_faced=100),
        ],
        matches=[
            match_row("m1", "odi", "2024-01-01"),
            match_row("m2", "odi", "2024-02-01"),
            match_row("m3", "odi", "2024-03-01"),
        ],
    )
    point = _request(database, "?format=odi&start_year=2024&end_year=2024").json()["points"][0]
    # Three distinct matches, not 3 players x 5 matches = 15.
    assert point["matches"] == 3


def test_duplicate_match_ids_in_matches_count_once() -> None:
    database = FakeAnalyticsDatabase(
        statistics=[yearly_row("p1", "odi", 2024, batting_runs=100, batting_outs=1, batting_balls_faced=100)],
        matches=[
            match_row("m1", "odi", "2024-01-01"),
            match_row("m1", "odi", "2024-01-01"),
        ],
    )
    point = _request(database, "?format=odi").json()["points"][0]
    assert point["matches"] == 1


def test_match_year_uses_first_date_element() -> None:
    database = FakeAnalyticsDatabase(
        statistics=[yearly_row("p1", "odi", 2024, batting_runs=100, batting_outs=1, batting_balls_faced=100)],
        matches=[match_row("m1", "odi", "2023-12-31", dates=["2023-12-31", "2024-01-02"])],
    )
    point = _request(database, "?format=odi&start_year=2024&end_year=2024").json()["points"][0]
    # The match starts in 2023, so it does not count toward 2024.
    assert point["matches"] == 0


# ------------------------------------------------------------------ partial year


def test_latest_year_is_flagged_partial_and_earlier_years_are_not() -> None:
    database = FakeAnalyticsDatabase(
        statistics=[
            yearly_row("p1", "odi", 2024, batting_runs=100, batting_outs=1, batting_balls_faced=100),
            yearly_row("p1", "odi", 2026, batting_runs=100, batting_outs=1, batting_balls_faced=100),
        ],
        matches=[
            match_row("m1", "odi", "2024-01-01"),
            match_row("m2", "odi", "2026-01-01"),
        ],
    )
    body = _request(database, "?format=odi").json()
    by_year = {point["year"]: point for point in body["points"]}
    assert by_year[2024]["partial"] is False
    assert by_year[2026]["partial"] is True
    assert body["coverage"]["coverage_end_partial"] is True
    assert body["coverage"]["coverage_end_year"] == 2026
    assert 2026 in body["coverage"]["partial_years"]
    assert 2024 not in body["coverage"]["partial_years"]


def test_fully_elapsed_coverage_is_not_flagged_partial() -> None:
    database = FakeAnalyticsDatabase(
        statistics=[
            yearly_row("p1", "odi", 2020, batting_runs=100, batting_outs=1, batting_balls_faced=100),
            yearly_row("p1", "odi", 2021, batting_runs=100, batting_outs=1, batting_balls_faced=100),
        ],
        matches=[match_row("m1", "odi", "2020-01-01"), match_row("m2", "odi", "2021-01-01")],
    )
    body = asyncio.run(
        get_historical_trends(
            database,  # type: ignore[arg-type]
            format_filter="odi",
            start_year=None,
            end_year=None,
            today=date(2022, 6, 1),
        )
    ).model_dump()
    assert body["coverage"]["coverage_end_partial"] is False
    assert body["coverage"]["partial_years"] == []
    assert all(point["partial"] is False for point in body["points"])


# ------------------------------------------------------------------ errors


def test_database_failure_returns_safe_503() -> None:
    database = FakeAnalyticsDatabase()
    database.player_statistics.aggregate_error = ConnectionFailure(
        "failure includes mongodb://private-user:private-password@host"
    )
    response = _request(database, "?format=all")
    assert response.status_code == 503
    assert response.json() == {"detail": "Historical analytics data unavailable"}
    assert "private-password" not in response.text


def test_openapi_contains_analytics_endpoints() -> None:
    application = create_app(
        Settings(
            mongodb_uri="mongodb://localhost:27017",
            mongodb_database="beyond_xi_test",
            beyond_xi_env="test",
        )
    )
    paths = application.openapi()["paths"]
    assert "get" in paths["/api/v1/analytics/historical"]
    assert "get" in paths["/api/v1/analytics/historical/dismissals"]
    parameters = {
        parameter["name"]
        for parameter in paths["/api/v1/analytics/historical"]["get"]["parameters"]
    }
    assert {"format", "start_year", "end_year"} <= parameters
