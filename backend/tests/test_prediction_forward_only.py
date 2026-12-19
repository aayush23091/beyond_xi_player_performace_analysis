"""Boundary tests for the approved forward-only date contract (M1).

The approved contract (``docs/prediction_contract_decision.md``) requires the
requested prediction start date to be strictly later than the latest fully
ingested source match end date. These tests exercise the validation directly
through :class:`PredictionFeatureBuilder.validate_forward_only` with controlled
Parquet fixtures so the latest source end date is known exactly.

The Parquet writer helpers and schemas are reused from
``test_prediction_features`` so the fixtures satisfy the catalog's required
column contract.
"""

from __future__ import annotations

import tempfile
from datetime import date
from pathlib import Path

import pytest

from app.data.parquet_catalog import ParquetCatalog
from app.services.prediction_features import (
    PredictionContext,
    PredictionFeatureBuilder,
    PredictionValidationError,
)
from test_prediction_features import (
    delivery_row,
    innings_row,
    match_row,
    wicket_row,
    write_dataset,
)


def make_catalog(matches: list[dict], fmt: str = "test") -> ParquetCatalog:
    tmpdir = tempfile.mkdtemp()
    root = Path(tmpdir)
    write_dataset(root, "matches", matches, fmt)
    write_dataset(
        root,
        "innings",
        [innings_row(m["match_id"], 0, format=fmt) for m in matches],
        fmt,
    )
    write_dataset(
        root,
        "deliveries",
        [
            delivery_row(m["match_id"], 0, format=fmt, batter_id="player-1", batter_runs=5)
            for m in matches
        ],
        fmt,
    )
    write_dataset(
        root,
        "wickets",
        [wicket_row(m["match_id"], 0, format=fmt) for m in matches],
        fmt,
    )
    catalog = ParquetCatalog(root=root)
    catalog.load()
    return catalog


def context(start: str, fmt: str = "test") -> PredictionContext:
    return PredictionContext(
        player_id="player-1",
        format=fmt,
        match_start_date=start,
        innings_number=1,
        opposition_team_id="Team B",
        venue_id="v-1",
        venue_name="Ground One",
    )


# Latest source end date in this fixture is 2020-02-20 (the "overlap" match).
LATEST_SOURCE_END = date(2020, 2, 20)


def fixture_with_latest_at(target_end: str, fmt: str = "test") -> list[dict]:
    return [
        match_row("a", format=fmt, dates=["2020-01-01"]),
        match_row("b", format=fmt, dates=["2020-01-02"]),
        match_row("overlap", format=fmt, dates=["2020-01-03", target_end]),
    ]


def test_date_equal_to_latest_source_end_is_rejected() -> None:
    catalog = make_catalog(fixture_with_latest_at("2020-02-20"))
    builder = PredictionFeatureBuilder(catalog)
    assert builder.latest_source_end_date() == LATEST_SOURCE_END
    with pytest.raises(PredictionValidationError, match="later than the latest ingested"):
        builder.validate_forward_only(context("2020-02-20"))


def test_date_earlier_than_latest_source_end_is_rejected() -> None:
    catalog = make_catalog(fixture_with_latest_at("2020-02-20"))
    builder = PredictionFeatureBuilder(catalog)
    with pytest.raises(PredictionValidationError, match="later than the latest ingested"):
        builder.validate_forward_only(context("2020-02-19"))


def test_date_later_than_latest_source_end_is_accepted() -> None:
    catalog = make_catalog(fixture_with_latest_at("2020-02-20"))
    builder = PredictionFeatureBuilder(catalog)
    # Must not raise.
    builder.validate_forward_only(context("2020-02-21"))


def test_missing_source_date_metadata_is_rejected() -> None:
    # No matches at all -> latest source end date cannot be determined.
    catalog = make_catalog([])
    builder = PredictionFeatureBuilder(catalog)
    assert builder.latest_source_end_date() is None
    with pytest.raises(PredictionValidationError, match="missing or invalid"):
        builder.validate_forward_only(context("2020-02-21"))


def test_invalid_source_date_metadata_is_rejected() -> None:
    # Matches present but every end date is unparseable -> latest is None.
    matches = [
        match_row("a", format="test", dates=["not-a-date"]),
        match_row("b", format="test", dates=[]),
    ]
    catalog = make_catalog(matches)
    builder = PredictionFeatureBuilder(catalog)
    assert builder.latest_source_end_date() is None
    with pytest.raises(PredictionValidationError, match="missing or invalid"):
        builder.validate_forward_only(context("2020-02-21"))


@pytest.mark.parametrize("fmt", ["test", "odi", "t20i"])
def test_forward_only_behaviour_is_consistent_across_formats(fmt: str) -> None:
    matches = [
        match_row("a", format=fmt, dates=["2020-01-01"]),
        match_row("overlap", format=fmt, dates=["2020-01-03", "2020-02-20"]),
    ]
    catalog = make_catalog(matches, fmt=fmt)
    builder = PredictionFeatureBuilder(catalog)
    assert builder.latest_source_end_date() == LATEST_SOURCE_END

    # Equal / earlier rejected.
    with pytest.raises(PredictionValidationError):
        builder.validate_forward_only(context("2020-02-20", fmt=fmt))
    with pytest.raises(PredictionValidationError):
        builder.validate_forward_only(context("2020-01-15", fmt=fmt))

    # Later accepted.
    builder.validate_forward_only(context("2020-02-21", fmt=fmt))


if __name__ == "__main__":
    pytest.main([__file__, "-v"])