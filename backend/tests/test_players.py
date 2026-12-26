from __future__ import annotations

import asyncio
import os
from typing import Any

import httpx
import pytest
from pymongo.errors import ConnectionFailure

os.environ.setdefault("MONGODB_URI", "mongodb://localhost:27017")
os.environ.setdefault("MONGODB_DATABASE", "beyond_xi_test")

from app.core.config import Settings
from app.main import create_app
from tests._player_fakes import (
    FakeDatabase,
    FakePlayerCollection,
    set_lookup_collection,
)


def _player(
    player_id: str,
    source_names: list[str],
    **profile: Any,
) -> dict[str, Any]:
    return {
        "_id": f"internal-{player_id}",
        "player_id": player_id,
        "source_names": source_names,
        "source_snapshot": "import-metadata",
        **profile,
    }


def _career(
    player_id: str,
    *,
    batting_runs: int | None = None,
    bowling_wickets: int | None = None,
    matches: int | None = 10,
    batting_average: float | None = None,
) -> dict[str, Any]:
    return {
        "player_id": player_id,
        "source_table": "player_career_statistics",
        "format": "all",
        "super_over": False,
        "matches": matches,
        "batting_runs": batting_runs,
        "batting_average": batting_average,
        "bowling_wickets": bowling_wickets,
    }


def _format_stats(
    player_id: str,
    format_filter: str,
    *,
    batting_runs: int | None = None,
    bowling_wickets: int | None = None,
    super_over: bool = False,
) -> dict[str, Any]:
    return {
        "player_id": player_id,
        "source_table": "player_format_statistics",
        "format": format_filter,
        "super_over": super_over,
        "matches": 5,
        "batting_runs": batting_runs,
        "bowling_wickets": bowling_wickets,
    }


def _request(
    database: FakeDatabase,
    method: str,
    path: str,
) -> httpx.Response:
    set_lookup_collection(database.statistics)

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

    try:
        return asyncio.run(send_request())
    finally:
        set_lookup_collection(None)


# ---------------------------------------------------------------------------
# Directory basics (preserved behaviour)
# ---------------------------------------------------------------------------


def test_player_directory_returns_profile_fields_and_ranking_metadata() -> None:
    players = FakePlayerCollection(
        [
            _player(
                "player-a",
                ["Ari"],
                country="India",
                date_of_birth="1988-11-05",
                playing_role="Batter",
                batting_style="Right-hand bat",
                bowling_style="Right-arm medium",
                profile_source="en.wikipedia.org",
                profile_source_id="Virat Kohli (cricketer)",
                profile_verified_at="2026-12-22T00:00:00+00:00",
            ),
            _player("player-b", ["Bea"]),
        ]
    )
    statistics = FakePlayerCollection([_career("player-a", batting_runs=100)])
    response = _request(
        FakeDatabase(players, statistics),
        "GET",
        "/api/v1/players?limit=2&offset=0",
    )

    assert response.status_code == 200
    body = response.json()
    assert [item["player_id"] for item in body["items"]] == ["player-a", "player-b"]
    first = body["items"][0]
    assert first["country"] == "India"
    assert first["date_of_birth"] == "1988-11-05"
    assert first["playing_role"] == "Batter"
    assert first["batting_style"] == "Right-hand bat"
    assert first["bowling_style"] == "Right-arm medium"
    assert first["profile_source"] == "en.wikipedia.org"
    assert first["profile_verified_at"] == "2026-12-22T00:00:00+00:00"
    assert first["rank"] == 1
    assert first["ranking"] == {"metric": "runs", "value": 100}
    assert body["total_items"] == 2
    assert body["category"] == "batting"
    assert body["format"] == "all"
    assert body["sort_by"] == "runs"
    assert body["sort_order"] == "desc"


def test_missing_profile_fields_are_null_not_fabricated() -> None:
    players = FakePlayerCollection([_player("player-a", ["Ari"])])
    statistics = FakePlayerCollection([])
    response = _request(FakeDatabase(players, statistics), "GET", "/api/v1/players")

    assert response.status_code == 200
    item = response.json()["items"][0]
    assert item["country"] is None
    assert item["date_of_birth"] is None
    assert item["playing_role"] is None
    assert item["batting_style"] is None
    assert item["bowling_style"] is None
    assert item["photo_url"] is None
    assert item["photo_source"] is None
    assert item["photo_source_url"] is None
    assert item["photo_license"] is None
    assert item["photo_license_url"] is None
    assert item["photo_attribution"] is None
    assert item["photo_description"] is None
    assert item["photo_verified_at"] is None
    assert item["ranking"] == {"metric": "runs", "value": None}


def test_player_search_matches_case_insensitive_alias_substrings() -> None:
    players = FakePlayerCollection(
        [
            _player("player-1", ["Alpha Name"]),
            _player("player-2", ["Alias Example", "Second Spelling"]),
            _player("player-3", ["No Match"]),
        ]
    )
    response = _request(
        FakeDatabase(players, FakePlayerCollection([])),
        "GET",
        "/api/v1/players?q=ALIAS",
    )

    assert response.status_code == 200
    assert [item["player_id"] for item in response.json()["items"]] == ["player-2"]
    assert response.json()["total_items"] == 1


def test_player_search_escapes_regex_metacharacters() -> None:
    players = FakePlayerCollection(
        [_player("player-1", ["A.B"]), _player("player-2", ["AxB"])]
    )
    response = _request(
        FakeDatabase(players, FakePlayerCollection([])),
        "GET",
        "/api/v1/players?q=A.B",
    )

    assert response.status_code == 200
    assert [item["player_id"] for item in response.json()["items"]] == ["player-1"]


def test_player_detail_returns_verified_photo_fields_and_nulls() -> None:
    photo_url = (
        "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/"
        "Sample_cricketer_2023.jpg/320px-Sample_cricketer_2023.jpg"
    )
    players = FakePlayerCollection(
        [
            _player(
                "with-photo",
                ["Photo Player"],
                photo_url=photo_url,
                photo_source="commons.wikimedia.org",
                photo_source_url=(
                    "https://commons.wikimedia.org/wiki/File:Sample_cricketer_2023.jpg"
                ),
                photo_license="CC BY-SA 4.0",
                photo_license_url="https://creativecommons.org/licenses/by-sa/4.0",
                photo_attribution="Example User",
                photo_description="Sample cricketer in 2023",
                photo_verified_at="2026-12-26T00:00:00+00:00",
            ),
            _player("no-photo", ["Plain Player"]),
        ]
    )
    database = FakeDatabase(players, FakePlayerCollection([]))

    with_photo = _request(database, "GET", "/api/v1/players/with-photo")
    assert with_photo.status_code == 200
    body = with_photo.json()
    assert body["photo_url"] == photo_url
    assert body["photo_source"] == "commons.wikimedia.org"
    assert body["photo_source_url"].startswith("https://commons.wikimedia.org/wiki/File:")
    assert body["photo_license"] == "CC BY-SA 4.0"
    assert body["photo_license_url"] == "https://creativecommons.org/licenses/by-sa/4.0"
    assert body["photo_attribution"] == "Example User"
    assert body["photo_description"] == "Sample cricketer in 2023"
    assert body["photo_verified_at"] == "2026-12-26T00:00:00+00:00"

    without_photo = _request(database, "GET", "/api/v1/players/no-photo")
    assert without_photo.status_code == 200
    body = without_photo.json()
    for field in (
        "photo_url",
        "photo_source",
        "photo_source_url",
        "photo_license",
        "photo_license_url",
        "photo_attribution",
        "photo_description",
        "photo_verified_at",
    ):
        assert body[field] is None


def test_player_directory_includes_photo_url_when_verified() -> None:
    photo_url = (
        "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/"
        "Sample_cricketer_2023.jpg/320px-Sample_cricketer_2023.jpg"
    )
    players = FakePlayerCollection(
        [
            _player("player-photo", ["Photo Player"], photo_url=photo_url),
            _player("player-plain", ["Plain Player"]),
        ]
    )
    response = _request(
        FakeDatabase(players, FakePlayerCollection([])),
        "GET",
        "/api/v1/players?limit=2",
    )

    assert response.status_code == 200
    by_id = {item["player_id"]: item for item in response.json()["items"]}
    assert by_id["player-photo"]["photo_url"] == photo_url
    assert by_id["player-plain"]["photo_url"] is None


def test_player_detail_uses_exact_id_and_returns_profile_fields() -> None:
    players = FakePlayerCollection(
        [
            _player("exact-id-1", ["Shared Name"]),
            _player(
                "exact-id-2",
                ["Shared Name", "Another Spelling"],
                country="Australia",
                date_of_birth="1989-06-02",
                playing_role="Batter",
                batting_style="Right-hand bat",
                bowling_style="Right-arm leg break",
            ),
        ]
    )
    response = _request(
        FakeDatabase(players, FakePlayerCollection([])),
        "GET",
        "/api/v1/players/exact-id-2",
    )

    assert response.status_code == 200
    body = response.json()
    assert body["player_id"] == "exact-id-2"
    assert body["source_names"] == ["Shared Name", "Another Spelling"]
    assert body["country"] == "Australia"
    assert body["date_of_birth"] == "1989-06-02"
    assert body["playing_role"] == "Batter"
    assert body["batting_style"] == "Right-hand bat"
    assert body["bowling_style"] == "Right-arm leg break"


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
        application.state.mongodb_database = FakeDatabase(
            FakePlayerCollection([]), FakePlayerCollection([])
        )
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=application),
            base_url="http://test",
        ) as client:
            return await asyncio.gather(
                client.get("/api/v1/players?limit=0"),
                client.get("/api/v1/players?limit=101"),
                client.get("/api/v1/players?offset=-1"),
                client.get(f"/api/v1/players?q={'x' * 101}"),
                client.get("/api/v1/players?format=ipl"),
                client.get("/api/v1/players?category=fielding"),
                client.get("/api/v1/players?sort_order=sideways"),
                client.get("/api/v1/players?category=batting&sort_by=wickets"),
                client.get("/api/v1/players?category=bowling&sort_by=runs"),
                client.get("/api/v1/players?sort_by=wibble"),
            )

    responses = asyncio.run(send_invalid_requests())

    assert [response.status_code for response in responses] == [422] * 10


def test_player_directory_database_failure_returns_safe_503() -> None:
    players = FakePlayerCollection([_player("player-1", ["Name"])])
    players.aggregate_error = ConnectionFailure(
        "failure includes mongodb://private-user:private-password@host"
    )

    response = _request(FakeDatabase(players), "GET", "/api/v1/players")

    assert response.status_code == 503
    assert response.json() == {"detail": "Player data unavailable"}
    assert "private-password" not in response.text


def test_player_detail_database_failure_returns_safe_503() -> None:
    players = FakePlayerCollection([])
    players.find_one_error = ConnectionFailure(
        "failure includes mongodb://private-user:private-password@host"
    )

    response = _request(
        FakeDatabase(players),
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
    parameter_names = {
        parameter["name"]
        for parameter in paths["/api/v1/players"]["get"]["parameters"]
    }
    assert {"q", "category", "format", "sort_by", "sort_order", "limit", "offset"} <= parameter_names


# ---------------------------------------------------------------------------
# Statistics-based ranking
# ---------------------------------------------------------------------------


def test_batting_ranks_by_career_runs_descending() -> None:
    players = FakePlayerCollection(
        [
            _player("p-low", ["Low"]),
            _player("p-high", ["High"]),
            _player("p-mid", ["Mid"]),
        ]
    )
    statistics = FakePlayerCollection(
        [
            _career("p-low", batting_runs=10),
            _career("p-high", batting_runs=500),
            _career("p-mid", batting_runs=200),
        ]
    )
    response = _request(
        FakeDatabase(players, statistics),
        "GET",
        "/api/v1/players?category=batting&format=all",
    )

    assert response.status_code == 200
    body = response.json()
    assert [item["player_id"] for item in body["items"]] == [
        "p-high",
        "p-mid",
        "p-low",
    ]
    assert [item["rank"] for item in body["items"]] == [1, 2, 3]
    assert [item["ranking"]["value"] for item in body["items"]] == [500, 200, 10]
    assert body["sort_by"] == "runs"


def test_bowling_ranks_by_career_wickets_descending() -> None:
    players = FakePlayerCollection(
        [_player("p-a", ["A"]), _player("p-b", ["B"]), _player("p-c", ["C"])]
    )
    statistics = FakePlayerCollection(
        [
            _career("p-a", bowling_wickets=20, batting_runs=900),
            _career("p-b", bowling_wickets=300, batting_runs=10),
            _career("p-c", bowling_wickets=100, batting_runs=50),
        ]
    )
    response = _request(
        FakeDatabase(players, statistics),
        "GET",
        "/api/v1/players?category=bowling",
    )

    assert response.status_code == 200
    body = response.json()
    assert [item["player_id"] for item in body["items"]] == ["p-b", "p-c", "p-a"]
    assert [item["ranking"]["value"] for item in body["items"]] == [300, 100, 20]
    assert body["sort_by"] == "wickets"


def test_format_specific_rankings_use_format_statistics_not_career() -> None:
    players = FakePlayerCollection(
        [
            _player("p-odi", ["Odi"]),
            _player("p-test", ["Test"]),
            _player("p-t20", ["Twenty"]),
        ]
    )
    statistics = FakePlayerCollection(
        [
            # Career aggregates deliberately disagree with format values.
            _career("p-odi", batting_runs=1, bowling_wickets=1),
            _career("p-test", batting_runs=2, bowling_wickets=2),
            _career("p-t20", batting_runs=3, bowling_wickets=3),
            # ODI: batting 1000/100/500 and wickets 1/500/50.
            _format_stats("p-odi", "odi", batting_runs=1000, bowling_wickets=1),
            _format_stats("p-test", "odi", batting_runs=100, bowling_wickets=500),
            _format_stats("p-t20", "odi", batting_runs=500, bowling_wickets=50),
            # Test: batting 1/100/50 and wickets 1/500/50.
            _format_stats("p-odi", "test", batting_runs=1, bowling_wickets=1),
            _format_stats("p-test", "test", batting_runs=100, bowling_wickets=500),
            _format_stats("p-t20", "test", batting_runs=50, bowling_wickets=50),
            # T20I: batting 100/50/500 and wickets 1/500/50.
            _format_stats("p-odi", "t20i", batting_runs=100, bowling_wickets=1),
            _format_stats("p-test", "t20i", batting_runs=50, bowling_wickets=500),
            _format_stats("p-t20", "t20i", batting_runs=500, bowling_wickets=50),
        ]
    )

    odi_batting = _request(
        FakeDatabase(players, statistics),
        "GET",
        "/api/v1/players?category=batting&format=odi",
    ).json()
    assert [item["player_id"] for item in odi_batting["items"]] == [
        "p-odi",
        "p-t20",
        "p-test",
    ]
    assert [item["ranking"]["value"] for item in odi_batting["items"]] == [
        1000,
        500,
        100,
    ]

    test_bowling = _request(
        FakeDatabase(players, statistics),
        "GET",
        "/api/v1/players?category=bowling&format=test",
    ).json()
    assert [item["player_id"] for item in test_bowling["items"]] == [
        "p-test",
        "p-t20",
        "p-odi",
    ]
    assert [item["ranking"]["value"] for item in test_bowling["items"]] == [
        500,
        50,
        1,
    ]

    t20i_batting = _request(
        FakeDatabase(players, statistics),
        "GET",
        "/api/v1/players?category=batting&format=t20i",
    ).json()
    assert [item["player_id"] for item in t20i_batting["items"]] == [
        "p-t20",
        "p-odi",
        "p-test",
    ]


def test_super_over_statistics_are_excluded_from_rankings() -> None:
    players = FakePlayerCollection(
        [_player("p-real", ["Real"]), _player("p-super", ["Super"])]
    )
    statistics = FakePlayerCollection(
        [
            _format_stats("p-real", "odi", batting_runs=100, super_over=False),
            _format_stats("p-super", "odi", batting_runs=999, super_over=True),
        ]
    )
    body = _request(
        FakeDatabase(players, statistics),
        "GET",
        "/api/v1/players?category=batting&format=odi",
    ).json()

    # The super-over record must not count: p-real keeps its real value and
    # p-super has no qualifying record (null rather than the super-over 999).
    by_id = {item["player_id"]: item for item in body["items"]}
    assert by_id["p-real"]["ranking"]["value"] == 100
    assert by_id["p-super"]["ranking"]["value"] is None
    assert [item["player_id"] for item in body["items"]] == ["p-real", "p-super"]


def test_players_without_statistics_rank_behind_players_with_statistics() -> None:
    players = FakePlayerCollection(
        [
            _player("p-null", ["Null"]),
            _player("p-none", ["None"]),
            _player("p-zero", ["Zero"]),
            _player("p-coverage", ["Coverage"]),
        ]
    )
    statistics = FakePlayerCollection(
        [
            _career("p-zero", batting_runs=0),
            _career("p-coverage", batting_runs=50),
            _career("p-null", batting_runs=None),  # explicit null metric
        ]
    )
    body = _request(FakeDatabase(players, statistics), "GET", "/api/v1/players").json()

    assert [item["player_id"] for item in body["items"]] == [
        "p-coverage",
        "p-zero",
        "p-none",
        "p-null",
    ]
    values = {item["player_id"]: item["ranking"]["value"] for item in body["items"]}
    assert values["p-null"] is None
    assert values["p-none"] is None
    assert "p-zero" in values and values["p-zero"] == 0


def test_equal_statistics_break_ties_by_player_id_ascending() -> None:
    players = FakePlayerCollection(
        [_player("p-c", ["C"]), _player("p-a", ["A"]), _player("p-b", ["B"])]
    )
    statistics = FakePlayerCollection(
        [
            _career("p-c", batting_runs=100),
            _career("p-a", batting_runs=100),
            _career("p-b", batting_runs=100),
        ]
    )
    body = _request(FakeDatabase(players, statistics), "GET", "/api/v1/players").json()

    assert [item["player_id"] for item in body["items"]] == ["p-a", "p-b", "p-c"]
    assert [item["rank"] for item in body["items"]] == [1, 2, 3]


def test_pagination_applies_after_sorting_and_keeps_stable_global_ranks() -> None:
    players = FakePlayerCollection(
        [_player(f"p-{index}", [f"Player {index}"]) for index in range(1, 6)]
    )
    runs = {"p-1": 50, "p-2": 400, "p-3": 200, "p-4": 300, "p-5": 100}
    statistics = FakePlayerCollection(
        [_career(player_id, batting_runs=value) for player_id, value in runs.items()]
    )

    page_one = _request(
        FakeDatabase(players, statistics),
        "GET",
        "/api/v1/players?category=batting&limit=2&offset=0",
    ).json()
    page_two = _request(
        FakeDatabase(players, statistics),
        "GET",
        "/api/v1/players?category=batting&limit=2&offset=2",
    ).json()
    page_three = _request(
        FakeDatabase(players, statistics),
        "GET",
        "/api/v1/players?category=batting&limit=2&offset=4",
    ).json()

    assert [item["player_id"] for item in page_one["items"]] == ["p-2", "p-4"]
    assert [item["rank"] for item in page_one["items"]] == [1, 2]
    assert [item["player_id"] for item in page_two["items"]] == ["p-3", "p-5"]
    assert [item["rank"] for item in page_two["items"]] == [3, 4]
    assert [item["player_id"] for item in page_three["items"]] == ["p-1"]
    assert [item["rank"] for item in page_three["items"]] == [5]
    assert page_one["total_items"] == 5


def test_search_combined_with_ranking_filters_then_sorts_by_metric() -> None:
    players = FakePlayerCollection(
        [
            _player("p-kohli-a", ["Virat Kohli"]),
            _player("p-kohli-b", ["Pawan Kohli"]),
            _player("p-other", ["Someone Else"]),
        ]
    )
    statistics = FakePlayerCollection(
        [
            _career("p-kohli-a", batting_runs=100),
            _career("p-kohli-b", batting_runs=200),
            _career("p-other", batting_runs=99999),
        ]
    )
    body = _request(
        FakeDatabase(players, statistics),
        "GET",
        "/api/v1/players?q=Kohli&category=batting",
    ).json()

    assert [item["player_id"] for item in body["items"]] == [
        "p-kohli-b",
        "p-kohli-a",
    ]
    assert body["total_items"] == 2
    assert [item["rank"] for item in body["items"]] == [1, 2]


def test_sort_order_asc_reverses_primary_metric_with_tie_break_unchanged() -> None:
    players = FakePlayerCollection(
        [_player("p-b", ["B"]), _player("p-a", ["A"]), _player("p-c", ["C"])]
    )
    statistics = FakePlayerCollection(
        [
            _career("p-b", batting_runs=100),
            _career("p-a", batting_runs=100),
            _career("p-c", batting_runs=300),
        ]
    )
    body = _request(
        FakeDatabase(players, statistics),
        "GET",
        "/api/v1/players?category=batting&sort_order=asc",
    ).json()

    assert [item["player_id"] for item in body["items"]] == ["p-a", "p-b", "p-c"]
    assert body["sort_order"] == "asc"


def test_alternative_sort_metrics_are_supported() -> None:
    players = FakePlayerCollection(
        [_player("p-1", ["One"]), _player("p-2", ["Two"])]
    )
    statistics = FakePlayerCollection(
        [
            _career("p-1", batting_runs=100, batting_average=20.0),
            _career("p-2", batting_runs=500, batting_average=60.0),
        ]
    )
    body = _request(
        FakeDatabase(players, statistics),
        "GET",
        "/api/v1/players?category=batting&sort_by=average",
    ).json()

    assert body["sort_by"] == "average"
    assert [item["player_id"] for item in body["items"]] == ["p-2", "p-1"]
    assert [item["ranking"] for item in body["items"]] == [
        {"metric": "average", "value": 60.0},
        {"metric": "average", "value": 20.0},
    ]


def test_pipeline_sorts_before_skip_and_limit() -> None:
    players = FakePlayerCollection(
        [_player("p-1", ["One"]), _player("p-2", ["Two"])]
    )
    statistics = FakePlayerCollection(
        [_career("p-1", batting_runs=1), _career("p-2", batting_runs=2)]
    )
    database = FakeDatabase(players, statistics)
    _request(database, "GET", "/api/v1/players?limit=1&offset=1")

    pipeline = players.aggregate_pipelines[0]
    stage_names = [next(iter(stage)) for stage in pipeline]
    assert stage_names == ["$match", "$lookup", "$addFields", "$sort", "$facet"]
    facet = pipeline[-1]["$facet"]
    assert [next(iter(stage)) for stage in facet["page"]] == [
        "$skip",
        "$limit",
        "$project",
    ]
