from __future__ import annotations

import asyncio
from datetime import date
from typing import Any

import pytest

from app.services.player_profile import (
    PlayerProfileMetadata,
    calculate_age,
    extract_infobox_fields,
    is_cricket_infobox,
    normalize_batting_style,
    normalize_bowling_style,
    normalize_country,
    normalize_playing_role,
    parse_birth_date,
    profile_from_infobox,
)
from scripts.enrich_player_profiles import (
    apply_metadata,
    build_metadata,
    merge_profile,
)


# ---------------------------------------------------------------------------
# Infobox parsing and normalization
# ---------------------------------------------------------------------------


def test_parse_birth_date_handles_template_and_text_formats() -> None:
    assert parse_birth_date("{{Birth date and age|1988|11|5|df=y}}") == "1988-11-05"
    assert parse_birth_date("{{Birth date|1988|11|5|df=yes}}") == "1988-11-05"
    assert parse_birth_date("{{birth_date|1988|11|5}}") == "1988-11-05"
    assert parse_birth_date("5 November 1988") == "1988-11-05"
    assert parse_birth_date("November 5, 1988") == "1988-11-05"
    assert parse_birth_date("1988-11-05") == "1988-11-05"
    assert parse_birth_date("{{Birth date and age|1994|10|17|df=y}}") == "1994-10-17"


def test_parse_birth_date_supports_multiline_templates() -> None:
    assert (
        parse_birth_date("{{Birth date and age|1994\n|10|17|df=yes}}")
        == "1994-10-17"
    )


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "   ",
        "unknown",
        "{{Birth date and age|1988|13|40}}",
        "2099-01-01",
        "32 February 1990",
        "{{Birth date and age||11|5}}",
    ],
)
def test_parse_birth_date_returns_none_for_missing_or_invalid_values(
    value: str | None,
) -> None:
    assert parse_birth_date(value) is None


def test_calculate_age_handles_birthday_boundaries() -> None:
    dob = "1988-11-05"
    assert calculate_age(dob, date(2026, 11, 4)) == 37
    assert calculate_age(dob, date(2026, 11, 5)) == 38
    assert calculate_age(dob, date(2026, 11, 6)) == 38
    assert calculate_age("2000-02-29", date(2026, 2, 28)) == 25
    assert calculate_age("2000-02-29", date(2026, 3, 1)) == 26


def test_calculate_age_handles_missing_and_invalid_dates() -> None:
    assert calculate_age(None) is None
    assert calculate_age("") is None
    assert calculate_age("not-a-date") is None
    # A future birth date must never produce a negative age.
    assert calculate_age("2099-01-01", date(2026, 12, 22)) is None


def test_normalizers_collapse_wikipedia_variants() -> None:
    assert normalize_country("India") == "India"
    assert normalize_country("[[Australia national cricket team|Australia]]") == "Australia"
    assert normalize_country("  ") is None
    assert normalize_batting_style("Right-handed") == "Right-hand bat"
    assert normalize_batting_style("left hand") == "Left-hand bat"
    assert normalize_bowling_style("Right-arm medium") == "Right-arm medium"
    assert normalize_bowling_style("Right arm off break") == "Right-arm off break"
    assert normalize_bowling_style("Slow left-arm orthodox") == "Left-arm orthodox"
    assert normalize_bowling_style("Rightarm fast") == "Right-arm fast"
    assert normalize_playing_role("Top-order batter") == "Batter"
    assert normalize_playing_role("Wicket-keeper/batsman") == "Wicketkeeper-batter"
    assert normalize_playing_role("Opening batsman") == "Batter"
    assert normalize_playing_role("All-rounder") == "All-rounder"


def test_extract_infobox_fields_ignores_empty_values_and_next_parameters() -> None:
    wikitext = """{{Infobox cricketer
| name = Sample
| batting = Right-handed
| bowling =
| role = Bowler
| birth_date = {{Birth date and age|1990|1|2|df=y}}
| country = England
}}
"""
    fields = extract_infobox_fields(wikitext)
    assert fields["batting"] == "Right-handed"
    assert fields["bowling"] is None
    assert fields["role"] == "Bowler"
    assert fields["birth_date"] == "{{Birth date and age|1990|1|2|df=y}}"
    assert fields["country"] == "England"


def test_profile_from_infobox_maps_verified_values() -> None:
    wikitext = """{{Infobox cricketer
| name = Sample
| batting = Right-handed
| bowling = Right-arm fast
| role = Opening batsman
| birth_date = {{Birth date and age|1988|11|5|df=y}}
| country = India
}}
"""
    profile, warnings = profile_from_infobox(wikitext)
    assert warnings == []
    assert profile == PlayerProfileMetadata(
        country="India",
        date_of_birth="1988-11-05",
        playing_role="Batter",
        batting_style="Right-hand bat",
        bowling_style="Right-arm fast",
    )


def test_profile_from_infobox_preserves_missing_fields_as_none() -> None:
    wikitext = """{{Infobox cricketer
| name = Sample
| batting = Left-handed
}}
"""
    profile, warnings = profile_from_infobox(wikitext)
    assert profile.country is None
    assert profile.date_of_birth is None
    assert profile.playing_role is None
    assert profile.bowling_style is None
    assert profile.batting_style == "Left-hand bat"
    assert warnings == []


def test_profile_from_infobox_rejects_conflicting_country_fields() -> None:
    wikitext = """{{Infobox cricketer
| name = Sample
| country = India
| testcountry = Australia
| batting = Right-handed
}}
"""
    profile, warnings = profile_from_infobox(wikitext)
    assert profile.country is None
    assert "conflicting team/country fields" in warnings


def test_profile_from_infobox_warns_about_unparseable_birth_date() -> None:
    wikitext = """{{Infobox cricketer
| name = Sample
| birth_date = sometime in the 1980s
| batting = Right-handed
}}
"""
    profile, warnings = profile_from_infobox(wikitext)
    assert profile.date_of_birth is None
    assert "unparseable birth date" in warnings


def test_non_cricket_infobox_is_not_accepted() -> None:
    assert is_cricket_infobox("{{Infobox cricketer\n| batting = Right-handed\n}}")
    assert is_cricket_infobox("{{ infobox cricketer }}")
    assert not is_cricket_infobox("{{Infobox person\n| occupation = scientist\n}}")
    profile, warnings = profile_from_infobox("{{Infobox person\n| name = X\n}}")
    assert profile == PlayerProfileMetadata()
    assert "not a cricket infobox" in warnings


# ---------------------------------------------------------------------------
# Metadata build: identity resolution and reporting
# ---------------------------------------------------------------------------


def _wikitext(**values: str) -> str:
    lines = ["{{Infobox cricketer", "| name = Sample"]
    for key, value in values.items():
        lines.append(f"| {key} = {value}")
    lines.append("}}")
    return "\n".join(lines)


def test_build_metadata_matches_only_through_the_id_chain() -> None:
    players = [
        {"player_id": "cricsheet-1", "source_names": ["V Kohli"]},
        {"player_id": "cricsheet-2", "source_names": ["V Kohli"]},  # same name!
        {"player_id": "cricsheet-3", "source_names": ["No Map"]},
    ]
    cricinfo_ids_by_player = {
        "cricsheet-1": "253802",
        "cricsheet-2": "999999",
    }
    cricinfo_to_article = {
        "253802": "Virat Kohli",
        "999999": "Someone Else",
    }
    wikitexts = {
        "Virat Kohli": _wikitext(
            batting="Right-handed",
            bowling="Right-arm medium",
            role="Batter",
            birth_date="{{Birth date and age|1988|11|5|df=y}}",
            country="India",
        ),
    }
    metadata = build_metadata(
        players,
        cricinfo_ids_by_player,
        cricinfo_to_article,
        wikitexts,
        verified_at="2026-12-22T00:00:00+00:00",
    )

    assert set(metadata["records"]) == {"cricsheet-1"}
    record = metadata["records"]["cricsheet-1"]
    assert record["fields"]["country"] == "India"
    assert record["fields"]["date_of_birth"] == "1988-11-05"
    assert record["profile_source"] == "en.wikipedia.org"
    assert record["profile_source_id"] == "Virat Kohli"
    assert record["profile_verified_at"] == "2026-12-22T00:00:00+00:00"
    assert record["identity_resolution"] == "cricsheet->cricinfo:253802->wikidata:P2697"
    # Same-name player without its own ID mapping stays unmatched; never merged.
    unmatched_ids = {item["player_id"] for item in metadata["unmatched"]}
    assert "cricsheet-2" in unmatched_ids
    assert "cricsheet-3" in unmatched_ids
    assert metadata["records"].get("cricsheet-2") is None


def test_build_metadata_reports_ambiguous_and_non_cricket_articles() -> None:
    players = [
        {"player_id": "p-1", "source_names": ["Ambiguous"]},
        {"player_id": "p-2", "source_names": ["Not A Cricketer"]},
        {"player_id": "p-3", "source_names": ["Empty Infobox"]},
    ]
    cricinfo_ids_by_player = {"p-1": "1", "p-2": "2", "p-3": "3"}
    cricinfo_to_article = {
        "1": "Shared Article Title",
        "2": "Person Page",
        "3": "Cricketer Without Fields",
    }
    wikitexts = {
        "Person Page": "{{Infobox person\n| name = Someone\n}}",
        "Cricketer Without Fields": "{{Infobox cricketer\n| name = Nobody\n}}",
    }
    metadata = build_metadata(
        players, cricinfo_ids_by_player, cricinfo_to_article, wikitexts
    )
    # Missing wikitext (ambiguous/unfetched article) is reported as unmatched.
    assert [item["player_id"] for item in metadata["unmatched"]] == ["p-1"]
    assert [item["player_id"] for item in metadata["skipped_non_cricket"]] == ["p-2"]
    assert [item["player_id"] for item in metadata["ambiguous"]] == ["p-3"]
    assert metadata["records"] == {}


# ---------------------------------------------------------------------------
# Merge semantics (idempotency and non-destructive updates)
# ---------------------------------------------------------------------------


def test_merge_profile_fills_missing_fields_and_is_idempotent() -> None:
    existing: dict[str, Any] = {
        "country": None,
        "date_of_birth": None,
        "playing_role": None,
        "batting_style": None,
        "bowling_style": None,
    }
    candidate = {
        "country": "India",
        "date_of_birth": "1988-11-05",
        "playing_role": "Batter",
        "batting_style": "Right-hand bat",
        "bowling_style": "Right-arm medium",
        "profile_source": "en.wikipedia.org",
        "profile_source_id": "Virat Kohli",
        "profile_source_url": "https://en.wikipedia.org/wiki/Virat_Kohli",
        "profile_verified_at": "2026-12-22T00:00:00+00:00",
    }
    updates, changed = merge_profile(existing, candidate)
    assert changed is True
    assert updates["country"] == "India"
    assert updates["playing_role"] == "Batter"
    assert updates["profile_source"] == "en.wikipedia.org"

    merged = {**existing, **updates}
    updates_again, changed_again = merge_profile(merged, candidate)
    assert changed_again is False
    assert updates_again == {}


def test_merge_profile_never_overwrites_verified_values_with_missing_values() -> None:
    existing = {
        "country": "India",
        "date_of_birth": "1988-11-05",
        "playing_role": "Batter",
        "batting_style": "Right-hand bat",
        "bowling_style": None,
        "profile_source": "en.wikipedia.org",
        "profile_source_id": "Virat Kohli",
    }
    candidate = {
        "country": None,
        "date_of_birth": None,
        "playing_role": None,
        "batting_style": None,
        "bowling_style": "Right-arm medium",
        "profile_source": "en.wikipedia.org",
        "profile_source_id": "Virat Kohli",
    }
    updates, changed = merge_profile(existing, candidate)
    assert changed is True
    assert "country" not in updates
    assert "date_of_birth" not in updates
    assert updates["bowling_style"] == "Right-arm medium"


def test_merge_profile_keeps_existing_verified_values_from_other_sources() -> None:
    existing = {
        "country": "India",
        "date_of_birth": None,
        "profile_source": "other-verified-source",
        "profile_source_id": "id-1",
    }
    candidate = {
        "country": "Australia",
        "date_of_birth": "1988-11-05",
        "profile_source": "en.wikipedia.org",
        "profile_source_id": "Virat Kohli",
    }
    updates, changed = merge_profile(existing, candidate)
    assert changed is True
    assert "country" not in updates  # existing verified country retained
    assert updates["date_of_birth"] == "1988-11-05"  # missing filled only
    assert "profile_source" not in updates


class _FakePlayersCollection:
    def __init__(self, documents: list[dict[str, Any]]) -> None:
        self.documents = documents
        self.updates: list[tuple[dict[str, Any], dict[str, Any]]] = []

    async def find_one(
        self,
        query: dict[str, Any],
        projection: dict[str, Any],
    ) -> dict[str, Any] | None:
        for document in self.documents:
            if all(document.get(key) == value for key, value in query.items()):
                return {
                    key: document.get(key)
                    for key, value in projection.items()
                    if value and key != "_id"
                }
        return None

    async def update_one(
        self, query: dict[str, Any], update: dict[str, Any]
    ) -> None:
        self.updates.append((query, update))
        for document in self.documents:
            if all(document.get(key) == value for key, value in query.items()):
                document.update(update["$set"])


class _FakeDatabase:
    def __init__(self, players: list[dict[str, Any]]) -> None:
        self.players = _FakePlayersCollection(players)

    def __getitem__(self, name: str) -> _FakePlayersCollection:
        assert name == "players"
        return self.players


def test_apply_metadata_is_idempotent_and_preserves_existing_fields_and_stats() -> None:
    players_documents = [
        {
            "player_id": "p-1",
            "source_names": ["Virat Kohli"],
            "source_snapshot": "7cb8762",
            "country": None,
            "date_of_birth": None,
            "playing_role": None,
            "batting_style": None,
            "bowling_style": None,
        },
    ]
    statistics_documents = [
        {"player_id": "p-1", "batting_runs": 28266, "bowling_wickets": 9}
    ]
    metadata = {
        "records": {
            "p-1": {
                "fields": {
                    "country": "India",
                    "date_of_birth": "1988-11-05",
                    "playing_role": "Batter",
                    "batting_style": "Right-hand bat",
                    "bowling_style": "Right-arm medium",
                },
                "profile_source": "en.wikipedia.org",
                "profile_source_id": "Virat Kohli",
                "profile_source_url": "https://en.wikipedia.org/wiki/Virat_Kohli",
                "profile_verified_at": "2026-12-22T00:00:00+00:00",
            }
        }
    }
    database = _FakeDatabase(players_documents)

    first = asyncio.run(apply_metadata(database, metadata, dry_run=False))
    second = asyncio.run(apply_metadata(database, metadata, dry_run=False))

    assert first["updated_players"] == 1
    assert first["unchanged_players"] == 0
    assert second["updated_players"] == 0
    assert second["unchanged_players"] == 1
    stored = players_documents[0]
    assert stored["country"] == "India"
    assert stored["source_names"] == ["Virat Kohli"]
    assert stored["source_snapshot"] == "7cb8762"
    # Existing statistics were not touched by the players apply step.
    assert statistics_documents[0]["batting_runs"] == 28266


def test_apply_metadata_dry_run_reports_without_writing() -> None:
    players_documents = [{"player_id": "p-1", "country": None}]
    metadata = {
        "records": {
            "p-1": {
                "fields": {
                    "country": "India",
                    "date_of_birth": None,
                    "playing_role": None,
                    "batting_style": None,
                    "bowling_style": None,
                },
                "profile_source": "en.wikipedia.org",
                "profile_source_id": "X",
                "profile_source_url": "https://example.invalid/X",
                "profile_verified_at": "2026-12-22T00:00:00+00:00",
            }
        }
    }
    database = _FakeDatabase(players_documents)

    report = asyncio.run(apply_metadata(database, metadata, dry_run=True))

    assert report["mode"] == "dry-run"
    assert report["updated_players"] == 1
    assert database.players.updates == []
    assert players_documents[0]["country"] is None


def test_apply_metadata_reports_missing_players_without_discarding_them() -> None:
    database = _FakeDatabase([{"player_id": "other"}])
    metadata = {
        "records": {
            "gone": {
                "fields": {"country": "India"},
                "profile_source": "en.wikipedia.org",
                "profile_source_id": "X",
            }
        }
    }
    report = asyncio.run(apply_metadata(database, metadata, dry_run=False))

    assert report["missing_players"] == ["gone"]
    assert report["updated_players"] == 0
