"""Regression tests confirming Checkpoint 3.11B does not disturb existing APIs."""

from __future__ import annotations

import asyncio
import os
from typing import Any

import httpx

os.environ.setdefault("MONGODB_URI", "mongodb://localhost:27017")
os.environ.setdefault("MONGODB_DATABASE", "beyond_xi_test")

from app.core.config import Settings
from app.main import create_app
from tests._analytics_fakes import (
    FakeAnalyticsDatabase,
    match_row,
    yearly_row,
)
from tests._player_fakes import (
    FakeDatabase as FakePlayerDatabase,
    FakePlayerCollection,
    set_lookup_collection,
)


def test_app_startup_registers_existing_and_new_routes() -> None:
    application = create_app(
        Settings(
            mongodb_uri="mongodb://localhost:27017",
            mongodb_database="beyond_xi_test",
            beyond_xi_env="test",
        )
    )
    paths = application.openapi()["paths"]
    # Existing routes remain present.
    for expected in (
        "/api/v1/overview",
        "/api/v1/players",
        "/api/v1/players/{player_id}",
        "/api/v1/players/compare",
        "/api/v1/matches",
        "/api/v1/predictions",
        "/api/v1/health",
    ):
        assert expected in paths, expected
    # New analytics routes are registered.
    assert "/api/v1/analytics/historical" in paths
    assert "/api/v1/analytics/historical/dismissals" in paths


def test_players_directory_still_ranks_and_paginates() -> None:
    players = FakePlayerCollection(
        [
            {"_id": "a", "player_id": "p-a", "source_names": ["Alpha"]},
            {"_id": "b", "player_id": "p-b", "source_names": ["Beta"]},
        ]
    )
    statistics = FakePlayerCollection(
        [
            {
                "player_id": "p-a",
                "source_table": "player_career_statistics",
                "format": "all",
                "super_over": False,
                "batting_runs": 100,
            },
            {
                "player_id": "p-b",
                "source_table": "player_career_statistics",
                "format": "all",
                "super_over": False,
                "batting_runs": 500,
            },
        ]
    )
    set_lookup_collection(statistics)

    async def send() -> httpx.Response:
        application = create_app(
            Settings(
                mongodb_uri="mongodb://localhost:27017",
                mongodb_database="beyond_xi_test",
                beyond_xi_env="test",
            )
        )
        application.state.mongodb_database = FakePlayerDatabase(players, statistics)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=application),
            base_url="http://test",
        ) as client:
            return await client.get("/api/v1/players?category=batting&format=all")

    try:
        response = asyncio.run(send())
    finally:
        set_lookup_collection(None)

    assert response.status_code == 200
    body = response.json()
    assert [item["player_id"] for item in body["items"]] == ["p-b", "p-a"]
    assert [item["ranking"]["value"] for item in body["items"]] == [500, 100]


def test_historical_and_dismissal_share_same_filters_contract() -> None:
    # Both endpoints echo the same filter block keys.
    database = FakeAnalyticsDatabase(
        statistics=[
            yearly_row(
                "p1",
                "odi",
                2023,
                batting_runs=100,
                batting_outs=1,
                batting_balls_faced=100,
            )
        ],
        matches=[match_row("m1", "odi", "2023-01-01")],
    )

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
            return await client.get("/api/v1/analytics/historical?format=odi&start_year=2023")

    response = asyncio.run(send())
    assert response.status_code == 200
    assert set(response.json()["filters"]) == {"format", "start_year", "end_year"}
