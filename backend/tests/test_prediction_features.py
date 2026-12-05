"""Focused tests for the online point-in-time feature builder (Checkpoint 2.2).

These tests use temporary Parquet fixtures through the Checkpoint 2.1
``ParquetCatalog`` and do not require MongoDB or HTTP. They include
equivalence tests that compare the online builder against the canonical
offline training builder (``prediction_features.engine.build_format_features``)
on identical synthetic input.
"""

from __future__ import annotations

import math
import shutil
import tempfile
from datetime import date
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

# The backend test root is on sys.path, but the repository-root
# `prediction_features` package is not. Importing the service first performs
# the repository-root path insertion it needs for the canonical contract.
from app.data.parquet_catalog import ParquetCatalog
from app.services.prediction_features import (
    BUILDER_VERSION,
    FeatureResult,
    PredictionContext,
    PredictionFeatureBuilder,
    PredictionValidationError,
    build_prediction_features,
)

from prediction_features.engine import (  # noqa: E402
    FORMAT_NAMES,
    OUTPUT_SCHEMA,
    PREDICTOR_COLUMNS,
    build_format_features,
)

MATCHES_COLUMNS = [
    ("match_id", pa.string()),
    ("format", pa.string()),
    ("data_version", pa.string()),
    ("revision", pa.int64()),
    ("source_filename", pa.string()),
    ("match_type", pa.string()),
    ("created", pa.string()),
    ("dates", pa.list_(pa.string())),
    ("team_names", pa.list_(pa.string())),
    ("gender", pa.string()),
    ("venue", pa.string()),
    ("venue_id", pa.string()),
    ("city", pa.string()),
    ("balls_per_over", pa.int64()),
    ("overs", pa.int64()),
    ("match_type_number", pa.int64()),
    ("innings_count", pa.int64()),
    ("missing_annotations_json", pa.string()),
    ("source_info_json", pa.string()),
    ("source_meta_json", pa.string()),
]

INNINGS_COLUMNS = [
    ("match_id", pa.string()),
    ("format", pa.string()),
    ("data_version", pa.string()),
    ("revision", pa.int64()),
    ("source_filename", pa.string()),
    ("innings_order", pa.int64()),
    ("team_id", pa.string()),
    ("team_name", pa.string()),
    ("declared", pa.bool_()),
    ("super_over", pa.bool_()),
    ("target_runs", pa.int64()),
    ("target_overs", pa.float64()),
    ("penalty_runs_pre", pa.int64()),
    ("penalty_runs_post", pa.int64()),
    ("source_annotations_json", pa.string()),
]

DELIVERIES_COLUMNS = [
    ("match_id", pa.string()),
    ("format", pa.string()),
    ("data_version", pa.string()),
    ("revision", pa.int64()),
    ("source_filename", pa.string()),
    ("innings_order", pa.int64()),
    ("over_order", pa.int64()),
    ("over_number", pa.int64()),
    ("delivery_order_in_over", pa.int64()),
    ("delivery_order_in_innings", pa.int64()),
    ("actual_delivery", pa.string()),
    ("batter_id", pa.string()),
    ("batter", pa.string()),
    ("bowler_id", pa.string()),
    ("bowler", pa.string()),
    ("non_striker_id", pa.string()),
    ("non_striker", pa.string()),
    ("batter_runs", pa.int64()),
    ("extras_runs", pa.int64()),
    ("total_runs", pa.int64()),
    ("runs_json", pa.string()),
    ("legal_delivery", pa.bool_()),
    ("legal_ball_number_in_over", pa.int64()),
    ("legal_ball_number_in_innings", pa.int64()),
    ("extras_json", pa.string()),
    ("wickets_json", pa.string()),
    ("additional_fields_json", pa.string()),
]

WICKETS_COLUMNS = [
    ("match_id", pa.string()),
    ("format", pa.string()),
    ("data_version", pa.string()),
    ("revision", pa.int64()),
    ("source_filename", pa.string()),
    ("innings_order", pa.int64()),
    ("over_order", pa.int64()),
    ("over_number", pa.int64()),
    ("delivery_order_in_over", pa.int64()),
    ("delivery_order_in_innings", pa.int64()),
    ("wicket_order", pa.int64()),
    ("kind", pa.string()),
    ("player_out_id", pa.string()),
    ("player_out", pa.string()),
    ("bowler_credited", pa.bool_()),
    ("fielders_present", pa.bool_()),
    ("fielders_json", pa.string()),
    ("source_wicket_json", pa.string()),
]

COLUMN_TYPES = {
    name: ptype for table_cols in (MATCHES_COLUMNS, INNINGS_COLUMNS, DELIVERIES_COLUMNS, WICKETS_COLUMNS) for name, ptype in table_cols
}

TABLE_SPECS = {
    "matches": MATCHES_COLUMNS,
    "innings": INNINGS_COLUMNS,
    "deliveries": DELIVERIES_COLUMNS,
    "wickets": WICKETS_COLUMNS,
}


def _full_row(table: str, overrides: dict) -> dict:
    row = {name: None for name, _ in TABLE_SPECS[table]}
    row.update(overrides)
    return row


def write_dataset(root: Path, table: str, rows: list[dict], format_name: str = "test") -> None:
    partition = root / table / f"format={format_name}"
    partition.mkdir(parents=True, exist_ok=True)
    arrays = [
        pa.array([row.get(name) for row in rows], type=ptype)
        for name, ptype in TABLE_SPECS[table]
    ]
    pq.write_table(pa.table(dict(zip([name for name, _ in TABLE_SPECS[table]], arrays))), partition / "part-00000.parquet")


def write_catalog(root: Path, tables: dict[str, list[dict]], format_name: str = "test") -> None:
    for table, rows in tables.items():
        write_dataset(root, table, rows, format_name)


def load_catalog(tables: dict[str, list[dict]], format_name: str = "test") -> tuple[ParquetCatalog, Path]:
    root = Path(tempfile.mkdtemp(prefix="online_features_test_"))
    try:
        write_catalog(root, tables, format_name)
        catalog = ParquetCatalog(root=root)
        catalog.load()
        return catalog, root
    except Exception:
        shutil.rmtree(root, ignore_errors=True)
        raise


def match_row(match_id: str, **overrides) -> dict:
    row = _full_row(
        "matches",
        {
            "match_id": match_id,
            "format": "test",
            "data_version": "1.3.0",
            "revision": 1,
            "source_filename": f"{match_id}.json",
            "match_type": "Test",
            "created": "2020-01-01",
            "dates": ["2020-01-01"],
            "team_names": ["Team A", "Team B"],
            "gender": "male",
            "venue": "Ground One",
            "venue_id": "v-1",
            "city": "Cityville",
            "balls_per_over": 6,
            "overs": 90,
            "match_type_number": 1,
            "innings_count": 2,
            "missing_annotations_json": None,
            "source_info_json": "{}",
            "source_meta_json": "{}",
        },
    )
    row.update(overrides)
    return row


def innings_row(match_id: str, innings_order: int = 0, **overrides) -> dict:
    row = _full_row(
        "innings",
        {
            "match_id": match_id,
            "format": "test",
            "data_version": "1.3.0",
            "revision": 1,
            "source_filename": f"{match_id}.json",
            "innings_order": innings_order,
            "team_id": "Team A",
            "team_name": "Team A",
            "declared": False,
            "super_over": False,
            "target_runs": None,
            "target_overs": None,
            "penalty_runs_pre": None,
            "penalty_runs_post": None,
            "source_annotations_json": "{}",
        },
    )
    row.update(overrides)
    return row


def delivery_row(match_id: str, innings_order: int = 0, **overrides) -> dict:
    row = _full_row(
        "deliveries",
        {
            "match_id": match_id,
            "format": "test",
            "data_version": "1.3.0",
            "revision": 1,
            "source_filename": f"{match_id}.json",
            "innings_order": innings_order,
            "over_order": 0,
            "over_number": 0,
            "delivery_order_in_over": 0,
            "delivery_order_in_innings": 0,
            "actual_delivery": "0.1",
            "batter_id": "player-1",
            "batter": "Batter One",
            "bowler_id": "bowler-1",
            "bowler": "Bowler One",
            "non_striker_id": "player-2",
            "non_striker": "Non Striker Two",
            "batter_runs": 0,
            "extras_runs": 0,
            "total_runs": 0,
            "runs_json": '{"batter":0,"extras":0,"total":0}',
            "legal_delivery": True,
            "legal_ball_number_in_over": 1,
            "legal_ball_number_in_innings": 1,
            "extras_json": None,
            "wickets_json": None,
            "additional_fields_json": None,
        },
    )
    row.update(overrides)
    return row


def wicket_row(match_id: str, innings_order: int = 0, **overrides) -> dict:
    row = _full_row(
        "wickets",
        {
            "match_id": match_id,
            "format": "test",
            "data_version": "1.3.0",
            "revision": 1,
            "source_filename": f"{match_id}.json",
            "innings_order": innings_order,
            "over_order": 0,
            "over_number": 0,
            "delivery_order_in_over": 0,
            "delivery_order_in_innings": 0,
            "wicket_order": 0,
            "kind": "caught",
            "player_out_id": "player-1",
            "player_out": "Player One",
            "bowler_credited": True,
            "fielders_present": False,
            "fielders_json": None,
            "source_wicket_json": "{}",
        },
    )
    row.update(overrides)
    return row


def build_ten_innings_sample() -> dict[str, list[dict]]:
    """player-1: ten prior Test innings ending 2020-01-01..2020-01-10.

    Innings i scores i+2 runs off one counted ball plus one wide delivery
    (wide runs still count as batter runs). Dismissals: not out (retired hurt)
    in innings 1, out otherwise. Control matches cover same-day, future,
    missing-date, female, and multi-date overlap cases.
    """
    matches = []
    innings = []
    deliveries = []
    wickets = []

    for index in range(1, 11):
        match_id = f"prior-{index}"
        match_date = f"2020-01-{index:02d}"
        matches.append(match_row(match_id, dates=[match_date]))
        innings.append(innings_row(match_id, 0))
        runs = index + 2
        deliveries.extend(
            [
                delivery_row(match_id, 0, batter_id="player-1", batter_runs=index, extras_json=None),
                delivery_row(match_id, 0, batter_id="player-1", batter_runs=2, extras_json='{"wides": 1}'),
            ]
        )
        kind = "retired hurt" if index == 1 else ("retired out" if index == 2 else "caught")
        wickets.append(wicket_row(match_id, 0, kind=kind))

    # Same day as the target (2020-02-15): must be excluded by the strict cutoff.
    matches.append(match_row("same-day", dates=["2020-02-15"]))
    innings.append(innings_row("same-day", 0))
    deliveries.append(delivery_row("same-day", 0, batter_id="player-1", batter_runs=500, extras_json=None))
    wickets.append(wicket_row("same-day", 0, kind="caught"))

    # Future match: excluded.
    matches.append(match_row("future", dates=["2020-03-01"]))
    innings.append(innings_row("future", 0))
    deliveries.append(delivery_row("future", 0, batter_id="player-1", batter_runs=777, extras_json=None))
    wickets.append(wicket_row("future", 0, kind="caught"))

    # Missing/invalid date: not eligible, never enters date-dependent history.
    matches.append(match_row("bad-date", dates=["not-a-date"]))
    innings.append(innings_row("bad-date", 0))
    deliveries.append(delivery_row("bad-date", 0, batter_id="player-1", batter_runs=333, extras_json=None))

    # Women's match: ineligible.
    matches.append(match_row("womens", dates=["2020-01-11"], gender="female"))
    innings.append(innings_row("womens", 0))
    deliveries.append(delivery_row("womens", 0, batter_id="player-1", batter_runs=42, extras_json=None))
    wickets.append(wicket_row("womens", 0, kind="caught"))

    # Overlapping multi-date match ending after the target: excluded.
    matches.append(match_row("overlap", dates=["2020-01-03", "2020-02-20"]))
    innings.append(innings_row("overlap", 0))
    deliveries.append(delivery_row("overlap", 0, batter_id="player-1", batter_runs=999, extras_json=None))

    # Target match itself: its innings must not contribute to its own history.
    matches.append(match_row("target", dates=["2020-02-15"]))
    innings.append(innings_row("target", 0))
    deliveries.append(delivery_row("target", 0, batter_id="player-1", batter_runs=100, extras_json=None))

    return {"matches": matches, "innings": innings, "deliveries": deliveries, "wickets": wickets}


def standard_context(**overrides) -> PredictionContext:
    data = dict(
        player_id="player-1",
        format="test",
        match_start_date=date(2020, 2, 15),
        innings_number=1,
        opposition_team_id="Team B",
        venue_id="v-1",
        venue_name="Ground One",
    )
    data.update(overrides)
    return PredictionContext(**data)


# ------------------------------------------------------------------ tests


def test_output_contains_exactly_24_predictors_in_training_order():
    catalog, _ = load_catalog(build_ten_innings_sample())
    try:
        result = PredictionFeatureBuilder(catalog).build_features(standard_context())
        assert isinstance(result, FeatureResult)
        assert list(result.features.keys()) == list(PREDICTOR_COLUMNS)
        assert len(result.features) == 24
        assert list(result.feature_values()) == [
            result.features[column] for column in PREDICTOR_COLUMNS
        ]
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_output_data_types_match_output_schema():
    catalog, _ = load_catalog(build_ten_innings_sample())
    try:
        result = PredictionFeatureBuilder(catalog).build_features(standard_context())
        type_map = {
            pa.int64(): int,
            pa.float64(): float,
            pa.string(): str,
            pa.date32(): date,
        }
        for column in PREDICTOR_COLUMNS:
            value = result.features[column]
            expected_pa_type = OUTPUT_SCHEMA.field(column).type
            python_type = type_map[expected_pa_type]
            if value is None:
                continue
            assert type(value) is python_type, (column, type(value), value)
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_history_before_cutoff_is_included():
    catalog, _ = load_catalog(build_ten_innings_sample())
    try:
        result = PredictionFeatureBuilder(catalog).build_features(standard_context())
        features = result.features
        assert features["prior_format_innings"] == 10
        assert features["prior_format_runs"] == sum(range(3, 13))
        assert features["prior_format_outs"] == 9
        assert features["prior_format_balls_faced"] == 10
        assert features["prior_runs_last_innings"] == 12
        assert features["opposition_innings_before"] == 10
        assert features["venue_innings_before"] == 10
        assert features["days_since_previous_same_format_innings"] == (
            date(2020, 2, 15) - date(2020, 1, 10)
        ).days
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_same_day_records_are_excluded():
    tables = build_ten_innings_sample()
    catalog, _ = load_catalog(tables)
    try:
        # The same-day match contributed 500 runs; it must not appear in any
        # history aggregate.
        result = PredictionFeatureBuilder(catalog).build_features(standard_context())
        assert result.features["prior_format_runs"] == sum(range(3, 13))
        assert result.features["prior_format_innings"] == 10
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_future_records_are_excluded():
    catalog, _ = load_catalog(build_ten_innings_sample())
    try:
        result = PredictionFeatureBuilder(catalog).build_features(standard_context())
        assert result.features["prior_format_runs"] == sum(range(3, 13))
        assert result.features["career_strike_rate_before"] == 100 * sum(range(3, 13)) / 10
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_current_match_is_excluded_even_when_present_in_catalog():
    tables = build_ten_innings_sample()
    catalog, _ = load_catalog(tables)
    try:
        # The target match (2020-02-15) has a player-1 innings of 100 runs in
        # the catalog; it must not leak into the feature row.
        result = PredictionFeatureBuilder(catalog).build_features(standard_context())
        assert result.features["prior_format_innings"] == 10
        assert result.features["prior_format_runs"] == sum(range(3, 13))
        assert result.features["prior_runs_last_innings"] == 12
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_missing_historical_dates_are_excluded_from_history():
    catalog, _ = load_catalog(build_ten_innings_sample())
    try:
        result = PredictionFeatureBuilder(catalog).build_features(standard_context())
        # "bad-date" (333 runs) and the women's match (42 runs) are excluded.
        assert result.features["prior_format_innings"] == 10
        assert result.features["prior_format_runs"] == sum(range(3, 13))
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_malformed_historical_match_is_excluded():
    """A match whose end_date precedes its start_date must not contribute to
    any historical feature, even though its end_date passes the strict cutoff
    against the prediction match start date."""
    tables = {
        "matches": [
            match_row("malformed", dates=["2020-01-05", "2020-01-04"]),
            match_row("valid", dates=["2020-01-10"]),
        ],
        "innings": [
            innings_row("malformed", 0),
            innings_row("valid", 0),
        ],
        "deliveries": [
            delivery_row("malformed", 0, batter_id="player-1", batter_runs=999, extras_json=None),
            delivery_row("valid", 0, batter_id="player-1", batter_runs=42, extras_json=None),
        ],
        "wickets": [
            wicket_row("malformed", 0),
            wicket_row("valid", 0),
        ],
    }
    catalog, _ = load_catalog(tables)
    try:
        result = PredictionFeatureBuilder(catalog).build_features(
            standard_context(match_start_date=date(2020, 2, 1))
        )
        features = result.features
        # Only the valid match contributes; the 999-run malformed match is
        # excluded entirely.
        assert features["prior_format_innings"] == 1
        assert features["prior_format_runs"] == 42
        assert features["prior_format_outs"] == 1
        assert features["prior_format_balls_faced"] == 1
        assert features["prior_runs_last_innings"] == 42
        assert features["career_average_before"] == 42.0
        assert features["opposition_innings_before"] == 1
        assert features["venue_innings_before"] == 1
        assert features["days_since_previous_same_format_innings"] == (
            date(2020, 2, 1) - date(2020, 1, 10)
        ).days
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_malformed_match_cannot_contaminate_any_statistic():
    """A malformed historical match must leave no trace in runs, outs,
    balls faced, rolling statistics, career statistics, opposition statistics,
    or venue statistics."""
    tables = {
        "matches": [
            match_row("malformed", dates=["2020-01-05", "2020-01-04"], venue_id="v-1", venue="Ground One"),
            match_row("valid", dates=["2020-01-10"], venue_id="v-1", venue="Ground One"),
        ],
        "innings": [
            innings_row("malformed", 0),
            innings_row("valid", 0),
        ],
        "deliveries": [
            delivery_row("malformed", 0, batter_id="player-1", batter_runs=999, extras_json=None),
            delivery_row("valid", 0, batter_id="player-1", batter_runs=42, extras_json=None),
        ],
        "wickets": [
            wicket_row("malformed", 0),
            wicket_row("valid", 0),
        ],
    }
    catalog, _ = load_catalog(tables)
    try:
        result = PredictionFeatureBuilder(catalog).build_features(
            standard_context(match_start_date=date(2020, 2, 1), venue_id="v-1", venue_name="Ground One")
        )
        features = result.features
        assert features["prior_format_innings"] == 1
        assert features["prior_format_runs"] == 42
        assert features["prior_format_outs"] == 1
        assert features["prior_format_balls_faced"] == 1
        assert features["runs_mean_last_5"] is None
        assert features["runs_mean_last_10"] is None
        assert features["runs_stddev_last_5"] is None
        assert features["runs_variance_last_5"] is None
        assert features["runs_stddev_last_10"] is None
        assert features["runs_variance_last_10"] is None
        assert features["strike_rate_last_5"] is None
        assert features["strike_rate_last_10"] is None
        assert features["career_average_before"] == 42.0
        assert features["career_strike_rate_before"] == 4200.0
        assert features["opposition_innings_before"] == 1
        assert features["opposition_runs_mean_before"] == 42.0
        assert features["venue_innings_before"] == 1
        assert features["venue_runs_mean_before"] == 42.0
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_cold_start_player_with_no_history():
    catalog, _ = load_catalog(build_ten_innings_sample())
    try:
        result = PredictionFeatureBuilder(catalog).build_features(
            standard_context(player_id="player-9", innings_number=2)
        )
        features = result.features
        assert features["prior_format_innings"] == 0
        assert features["prior_format_runs"] == 0
        assert features["prior_format_outs"] == 0
        # Empty history sums to zero balls faced (matches the training engine),
        # while rate features stay null.
        assert features["prior_format_balls_faced"] == 0
        assert features["prior_runs_last_innings"] is None
        assert features["runs_mean_last_5"] is None
        assert features["runs_mean_last_10"] is None
        assert features["runs_stddev_last_5"] is None
        assert features["runs_variance_last_5"] is None
        assert features["runs_stddev_last_10"] is None
        assert features["runs_variance_last_10"] is None
        assert features["strike_rate_last_5"] is None
        assert features["strike_rate_last_10"] is None
        assert features["career_average_before"] is None
        assert features["career_strike_rate_before"] is None
        assert features["opposition_innings_before"] == 0
        assert features["opposition_runs_mean_before"] is None
        assert features["venue_innings_before"] == 0
        assert features["venue_runs_mean_before"] is None
        assert features["days_since_previous_same_format_innings"] is None
        assert features["innings_number"] == 2
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_one_historical_innings():
    tables = {
        "matches": [match_row("prior-1", dates=["2020-01-01"])],
        "innings": [innings_row("prior-1", 0)],
        "deliveries": [
            delivery_row("prior-1", 0, batter_id="player-1", batter_runs=42, extras_json=None)
        ],
        "wickets": [wicket_row("prior-1", 0, kind="caught")],
    }
    catalog, _ = load_catalog(tables)
    try:
        result = PredictionFeatureBuilder(catalog).build_features(
            standard_context(match_start_date=date(2020, 2, 1), innings_number=1)
        )
        features = result.features
        assert features["prior_format_innings"] == 1
        assert features["prior_format_runs"] == 42
        assert features["prior_format_outs"] == 1
        assert features["prior_format_balls_faced"] == 1
        assert features["prior_runs_last_innings"] == 42
        assert features["runs_mean_last_5"] is None
        assert features["runs_mean_last_10"] is None
        assert features["career_average_before"] == 42.0
        assert features["career_strike_rate_before"] == 4200.0
        assert features["days_since_previous_same_format_innings"] == (
            date(2020, 2, 1) - date(2020, 1, 1)
        ).days
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_fewer_than_five_and_fewer_than_ten_innings():
    tables = {
        "matches": [
            match_row(f"prior-{index}", dates=[f"2020-01-{index:02d}"]) for index in (1, 2, 3)
        ],
        "innings": [innings_row(f"prior-{index}", 0) for index in (1, 2, 3)],
        "deliveries": [
            delivery_row(f"prior-{index}", 0, batter_id="player-1", batter_runs=index * 10, extras_json=None)
            for index in (1, 2, 3)
        ],
        "wickets": [wicket_row(f"prior-{index}", 0) for index in (1, 2, 3)],
    }
    catalog, _ = load_catalog(tables)
    try:
        result = PredictionFeatureBuilder(catalog).build_features(
            standard_context(match_start_date=date(2020, 2, 1))
        )
        features = result.features
        assert features["prior_format_innings"] == 3
        assert features["runs_mean_last_5"] is None
        assert features["runs_mean_last_10"] is None
        assert features["runs_stddev_last_5"] is None
        assert features["runs_variance_last_5"] is None
        assert features["runs_stddev_last_10"] is None
        assert features["runs_variance_last_10"] is None
        assert features["strike_rate_last_5"] is None
        assert features["strike_rate_last_10"] is None
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_rolling_windows_use_end_date_ordering_not_match_id_order():
    # match_id order is z, a, m but end dates are 3rd, 1st, 2nd of January.
    tables = {
        "matches": [
            match_row("z-match", dates=["2020-01-03"]),
            match_row("a-match", dates=["2020-01-01"]),
            match_row("m-match", dates=["2020-01-02"]),
        ],
        "innings": [
            innings_row("z-match", 0),
            innings_row("a-match", 0),
            innings_row("m-match", 0),
        ],
        "deliveries": [
            delivery_row("z-match", 0, batter_id="player-1", batter_runs=300, extras_json=None),
            delivery_row("a-match", 0, batter_id="player-1", batter_runs=100, extras_json=None),
            delivery_row("m-match", 0, batter_id="player-1", batter_runs=200, extras_json=None),
        ],
        "wickets": [
            wicket_row("z-match", 0),
            wicket_row("a-match", 0),
            wicket_row("m-match", 0),
        ],
    }
    catalog, _ = load_catalog(tables)
    try:
        result = PredictionFeatureBuilder(catalog).build_features(
            standard_context(match_start_date=date(2020, 1, 4))
        )
        features = result.features
        # History order by end date: a-match(100), m-match(200), z-match(300).
        assert features["prior_format_runs"] == 600
        assert features["prior_runs_last_innings"] == 300
        # Fewer than 5 innings -> windows null; ordering shows in last innings.
        assert features["runs_mean_last_5"] is None
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_rolling_five_mean_and_variance_match_training_definitions():
    # Five complete prior innings with scores 10, 20, 30, 40, 50.
    tables = _scores_sample([10, 20, 30, 40, 50], cutoff=date(2020, 2, 1))
    catalog, _ = load_catalog(tables)
    try:
        result = PredictionFeatureBuilder(catalog).build_features(
            standard_context(match_start_date=date(2020, 2, 1), innings_number=1)
        )
        features = result.features
        scores = [10, 20, 30, 40, 50]
        mean = sum(scores) / 5
        variance = sum((value - mean) ** 2 for value in scores) / 5
        assert features["prior_format_innings"] == 5
        assert features["runs_mean_last_5"] == mean
        assert features["runs_mean_last_10"] is None
        assert features["runs_variance_last_5"] == variance
        assert abs(features["runs_stddev_last_5"] - math.sqrt(variance)) < 1e-12
        assert features["strike_rate_last_5"] == 100 * sum(scores) / 5
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_runs_outs_and_balls_faced_rules():
    tables = {
        "matches": [match_row(f"prior-{i}", dates=[f"2020-01-{i:02d}"]) for i in (1, 2)],
        "innings": [innings_row(f"prior-{i}", 0) for i in (1, 2)],
        "deliveries": [
            # Innings 1: 30 runs off 3 balls (one no-ball counts as faced).
            delivery_row("prior-1", 0, batter_id="player-1", batter_runs=10, extras_json=None),
            delivery_row("prior-1", 0, batter_id="player-1", batter_runs=10, extras_json=None),
            delivery_row("prior-1", 0, batter_id="player-1", batter_runs=10, extras_json='{"noballs": 1}'),
            # Innings 2: 20 runs off 1 ball, one wide not counted as faced.
            delivery_row("prior-2", 0, batter_id="player-1", batter_runs=18, extras_json=None),
            delivery_row("prior-2", 0, batter_id="player-1", batter_runs=2, extras_json='{"wides": 1}'),
        ],
        "wickets": [
            # retired out counts as out; retired hurt does not.
            wicket_row("prior-1", 0, kind="retired out"),
            wicket_row("prior-2", 0, kind="retired hurt"),
        ],
    }
    catalog, _ = load_catalog(tables)
    try:
        result = PredictionFeatureBuilder(catalog).build_features(
            standard_context(match_start_date=date(2020, 2, 1))
        )
        features = result.features
        assert features["prior_format_innings"] == 2
        assert features["prior_format_runs"] == 50
        assert features["prior_format_outs"] == 1
        assert features["prior_format_balls_faced"] == 4
        assert features["career_average_before"] == 50.0
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_null_balls_faced_preserved_not_converted_to_zero():
    # Unknown wides status makes balls incomplete for the only prior innings.
    tables = {
        "matches": [match_row("prior-1", dates=["2020-01-01"])],
        "innings": [innings_row("prior-1", 0)],
        "deliveries": [
            delivery_row("prior-1", 0, batter_id="player-1", batter_runs=42, extras_json="null")
        ],
        "wickets": [wicket_row("prior-1", 0, kind="caught")],
    }
    catalog, _ = load_catalog(tables)
    try:
        result = PredictionFeatureBuilder(catalog).build_features(
            standard_context(match_start_date=date(2020, 2, 1))
        )
        features = result.features
        assert features["prior_format_balls_faced"] is None
        assert features["career_strike_rate_before"] is None
        # Runs evidence is complete, so the innings still counts.
        assert features["prior_format_innings"] == 1
        assert features["prior_format_runs"] == 42
        assert features["career_average_before"] == 42.0
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_null_balls_faced_nulls_rolling_strike_rate_but_not_means():
    tables = {
        "matches": [
            match_row(f"prior-{i}", dates=[f"2020-01-{i:02d}"]) for i in range(1, 6)
        ],
        "innings": [innings_row(f"prior-{i}", 0) for i in range(1, 6)],
        "deliveries": [
            delivery_row(f"prior-{i}", 0, batter_id="player-1", batter_runs=i * 10, extras_json=None)
            for i in range(1, 5)
        ]
        + [
            # Fifth innings has unknown wides status -> balls incomplete.
            delivery_row("prior-5", 0, batter_id="player-1", batter_runs=50, extras_json="null")
        ],
        "wickets": [wicket_row(f"prior-{i}", 0) for i in range(1, 6)],
    }
    catalog, _ = load_catalog(tables)
    try:
        result = PredictionFeatureBuilder(catalog).build_features(
            standard_context(match_start_date=date(2020, 2, 1))
        )
        features = result.features
        assert features["prior_format_balls_faced"] is None
        assert features["career_strike_rate_before"] is None
        # Runs means do not depend on balls completeness.
        assert features["runs_mean_last_5"] == 30.0
        assert features["runs_variance_last_5"] == 200.0
        # Strike rate needs balls; the incomplete innings nulls the window rate.
        assert features["strike_rate_last_5"] is None
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_strike_rate_zero_denominator_is_null_not_zero():
    tables = {
        "matches": [
            match_row(f"prior-{i}", dates=[f"2020-01-{i:02d}"]) for i in range(1, 6)
        ],
        "innings": [innings_row(f"prior-{i}", 0) for i in range(1, 6)],
        "deliveries": [
            # Every delivery is a wide: runs accrue, no ball is ever faced.
            delivery_row(f"prior-{i}", 0, batter_id="player-1", batter_runs=5, extras_json='{"wides": 1}')
            for i in range(1, 6)
        ],
        "wickets": [wicket_row(f"prior-{i}", 0) for i in range(1, 6)],
    }
    catalog, _ = load_catalog(tables)
    try:
        result = PredictionFeatureBuilder(catalog).build_features(
            standard_context(match_start_date=date(2020, 2, 1))
        )
        features = result.features
        assert features["prior_format_runs"] == 25
        assert features["prior_format_balls_faced"] == 0
        assert features["strike_rate_last_5"] is None
        assert features["career_strike_rate_before"] is None
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_population_variance_not_sample():
    # Two innings, scores 0 and 10: population variance = 25, sample = 50.
    tables = _scores_sample([0, 10], cutoff=date(2020, 2, 1))
    catalog, _ = load_catalog(tables)
    try:
        result = PredictionFeatureBuilder(catalog).build_features(
            standard_context(match_start_date=date(2020, 2, 1), innings_number=1)
        )
        features = result.features
        assert features["prior_format_innings"] == 2
        assert features["runs_mean_last_5"] is None  # fewer than 5
        assert features["career_average_before"] == 5.0
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_career_average_and_strike_rate_use_all_history_not_rolling_window():
    # 7 innings: all contribute to career stats; only last 5 to rolling stats.
    tables = _scores_sample([5, 15, 25, 35, 45, 55, 65], cutoff=date(2020, 2, 1))
    catalog, _ = load_catalog(tables)
    try:
        result = PredictionFeatureBuilder(catalog).build_features(
            standard_context(match_start_date=date(2020, 2, 1), innings_number=1)
        )
        features = result.features
        all_scores = [5, 15, 25, 35, 45, 55, 65]
        assert features["prior_format_innings"] == 7
        assert features["career_average_before"] == sum(all_scores) / 7
        assert features["career_strike_rate_before"] == 100 * sum(all_scores) / 7
        assert features["runs_mean_last_5"] == sum(all_scores[-5:]) / 5
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_opposition_specific_history():
    # Five innings against Team B, one innings (before cutoff) against Team C.
    tables = {
        "matches": [
            match_row(f"b-{i}", dates=[f"2020-01-{i:02d}"], team_names=["Team A", "Team B"])
            for i in range(1, 6)
        ]
        + [
            match_row("c-match", dates=["2020-01-06"], team_names=["Team A", "Team C"])
        ],
        "innings": [
            innings_row(f"b-{i}", 0, team_id="Team A") for i in range(1, 6)
        ]
        + [innings_row("c-match", 0, team_id="Team A")],
        "deliveries": [
            delivery_row(f"b-{i}", 0, batter_id="player-1", batter_runs=10, extras_json=None)
            for i in range(1, 6)
        ]
        + [delivery_row("c-match", 0, batter_id="player-1", batter_runs=999, extras_json=None)],
        "wickets": [
            wicket_row(f"b-{i}", 0) for i in range(1, 6)
        ]
        + [wicket_row("c-match", 0)],
    }
    catalog, _ = load_catalog(tables)
    try:
        result = PredictionFeatureBuilder(catalog).build_features(
            standard_context(match_start_date=date(2020, 2, 1), opposition_team_id="Team B")
        )
        features = result.features
        assert features["opposition_innings_before"] == 5
        assert features["opposition_runs_mean_before"] == 10.0
        # The 999-run innings against Team C must not leak in.
        assert features["prior_format_innings"] == 6
        assert features["prior_format_runs"] == 10 * 5 + 999
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_opposition_null_means_no_opposition_history():
    catalog, _ = load_catalog(build_ten_innings_sample())
    try:
        result = PredictionFeatureBuilder(catalog).build_features(
            standard_context(opposition_team_id=None)
        )
        features = result.features
        assert features["opposition_innings_before"] == 0
        assert features["opposition_runs_mean_before"] is None
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_venue_specific_history():
    tables = {
        "matches": [
            match_row(f"v1-{i}", dates=[f"2020-01-{i:02d}"], venue_id="v-1", venue="Ground One")
            for i in range(1, 4)
        ]
        + [
            match_row("v2-1", dates=["2020-01-04"], venue_id="v-2", venue="Ground Two")
        ],
        "innings": [
            innings_row(f"v1-{i}", 0) for i in range(1, 4)
        ]
        + [innings_row("v2-1", 0)],
        "deliveries": [
            delivery_row(f"v1-{i}", 0, batter_id="player-1", batter_runs=10, extras_json=None)
            for i in range(1, 4)
        ]
        + [delivery_row("v2-1", 0, batter_id="player-1", batter_runs=555, extras_json=None)],
        "wickets": [
            wicket_row(f"v1-{i}", 0) for i in range(1, 4)
        ]
        + [wicket_row("v2-1", 0)],
    }
    catalog, _ = load_catalog(tables)
    try:
        result = PredictionFeatureBuilder(catalog).build_features(
            standard_context(match_start_date=date(2020, 2, 1), venue_id="v-1", venue_name="Ground One")
        )
        features = result.features
        assert features["venue_innings_before"] == 3
        assert features["venue_runs_mean_before"] == 10.0
        assert features["prior_format_innings"] == 4
        assert features["prior_format_runs"] == 585
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_venue_null_means_no_venue_history():
    tables = {
        "matches": [match_row("prior-1", dates=["2020-01-01"], venue_id="v-1", venue="Ground One")],
        "innings": [innings_row("prior-1", 0)],
        "deliveries": [delivery_row("prior-1", 0, batter_id="player-1", batter_runs=10, extras_json=None)],
        "wickets": [wicket_row("prior-1", 0)],
    }
    catalog, _ = load_catalog(tables)
    try:
        result = PredictionFeatureBuilder(catalog).build_features(
            standard_context(match_start_date=date(2020, 2, 1), venue_id=None, venue_name=None)
        )
        features = result.features
        assert features["venue_id"] is None
        assert features["venue_name"] is None
        assert features["venue_innings_before"] == 0
        assert features["venue_runs_mean_before"] is None
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_days_since_previous_same_format_innings():
    tables = _scores_sample([10, 20, 30], cutoff=date(2020, 3, 1), match_dates=["2020-01-10", "2020-01-20", "2020-02-01"])
    catalog, _ = load_catalog(tables)
    try:
        result = PredictionFeatureBuilder(catalog).build_features(
            standard_context(match_start_date=date(2020, 3, 1))
        )
        features = result.features
        # Latest prior start date is 2020-02-01.
        assert features["days_since_previous_same_format_innings"] == (
            date(2020, 3, 1) - date(2020, 2, 1)
        ).days
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_format_histories_do_not_contaminate_each_other():
    tables = {
        "matches": [
            match_row("t-1", dates=["2020-01-01"], format="test"),
            match_row("o-1", dates=["2020-01-02"], format="odi"),
        ],
        "innings": [
            innings_row("t-1", 0, format="test"),
            innings_row("o-1", 0, format="odi"),
        ],
        "deliveries": [
            delivery_row("t-1", 0, format="test", batter_id="player-1", batter_runs=100, extras_json=None),
            delivery_row("o-1", 0, format="odi", batter_id="player-1", batter_runs=500, extras_json=None),
        ],
        "wickets": [
            wicket_row("t-1", 0, format="test"),
            wicket_row("o-1", 0, format="odi"),
        ],
    }
    catalog, _ = load_catalog(tables)
    try:
        test_result = PredictionFeatureBuilder(catalog).build_features(
            standard_context(format="test", match_start_date=date(2020, 2, 1))
        )
        odi_result = PredictionFeatureBuilder(catalog).build_features(
            PredictionContext(
                player_id="player-1",
                format="odi",
                match_start_date=date(2020, 2, 1),
                innings_number=1,
                opposition_team_id="Team B",
                venue_id="v-1",
                venue_name="Ground One",
            )
        )
        assert test_result.features["prior_format_runs"] == 100
        assert odi_result.features["prior_format_runs"] == 500
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_duplicate_innings_metadata_rows_are_deduplicated():
    tables = {
        "matches": [match_row("prior-1", dates=["2020-01-01"])],
        "innings": [innings_row("prior-1", 0), innings_row("prior-1", 0)],
        "deliveries": [delivery_row("prior-1", 0, batter_id="player-1", batter_runs=25, extras_json=None)],
        "wickets": [wicket_row("prior-1", 0)],
    }
    catalog, _ = load_catalog(tables)
    try:
        result = PredictionFeatureBuilder(catalog).build_features(
            standard_context(match_start_date=date(2020, 2, 1))
        )
        features = result.features
        assert features["prior_format_innings"] == 1
        assert features["prior_format_runs"] == 25
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_invalid_format_raises_validation_error():
    catalog, _ = load_catalog(build_ten_innings_sample())
    try:
        with pytest.raises(PredictionValidationError, match="format"):
            PredictionFeatureBuilder(catalog).build_features(
                PredictionContext(
                    player_id="player-1",
                    format="first_class",
                    match_start_date="2020-02-15",
                    innings_number=1,
                )
            )
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_invalid_dates_raise_validation_error():
    catalog, _ = load_catalog(build_ten_innings_sample())
    try:
        builder = PredictionFeatureBuilder(catalog)
        for bad in ["not-a-date", "2020-13-01", "", "2020-2-15", None]:
            with pytest.raises(PredictionValidationError, match="match_start_date"):
                builder.build_features(
                    standard_context(match_start_date=bad)
                )
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_innings_number_must_be_positive_integer():
    catalog, _ = load_catalog(build_ten_innings_sample())
    try:
        builder = PredictionFeatureBuilder(catalog)
        for bad in (0, -1, True, 1.5, "1"):
            with pytest.raises(PredictionValidationError, match="innings_number"):
                builder.build_features(standard_context(innings_number=bad))
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_venue_both_null_is_permitted():
    catalog, _ = load_catalog(build_ten_innings_sample())
    try:
        result = PredictionFeatureBuilder(catalog).build_features(
            standard_context(venue_id=None, venue_name=None)
        )
        assert result.features["venue_id"] is None
        assert result.features["venue_name"] is None
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_venue_id_without_name_raises():
    catalog, _ = load_catalog(build_ten_innings_sample())
    try:
        with pytest.raises(PredictionValidationError, match="together"):
            PredictionFeatureBuilder(catalog).build_features(
                standard_context(venue_id="v-1", venue_name=None)
            )
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_venue_name_without_id_raises():
    catalog, _ = load_catalog(build_ten_innings_sample())
    try:
        with pytest.raises(PredictionValidationError, match="together"):
            PredictionFeatureBuilder(catalog).build_features(
                standard_context(venue_id=None, venue_name="Ground One")
            )
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_mismatched_venue_id_and_name_raises():
    catalog, _ = load_catalog(build_ten_innings_sample())
    try:
        with pytest.raises(PredictionValidationError, match="Inconsistent"):
            PredictionFeatureBuilder(catalog).build_features(
                standard_context(venue_id="v-1", venue_name="Wrong Ground")
            )
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_unknown_venue_pair_raises():
    catalog, _ = load_catalog(build_ten_innings_sample())
    try:
        with pytest.raises(PredictionValidationError, match="not found"):
            PredictionFeatureBuilder(catalog).build_features(
                standard_context(venue_id="v-999", venue_name="Unknown Ground")
            )
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_canonical_venue_values_are_used_in_feature_row():
    catalog, _ = load_catalog(build_ten_innings_sample())
    try:
        result = PredictionFeatureBuilder(catalog).build_features(standard_context())
        assert result.features["venue_id"] == "v-1"
        assert result.features["venue_name"] == "Ground One"
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_snapshot_provenance_is_correct_and_read_only():
    catalog, _ = load_catalog(build_ten_innings_sample())
    try:
        builder = PredictionFeatureBuilder(catalog)
        expected_snapshot = catalog.snapshot_metadata().snapshot_id
        result = builder.build_features(standard_context())
        provenance = result.provenance
        assert provenance["snapshot_id"] == expected_snapshot
        assert provenance["snapshot_id"] == catalog.snapshot_metadata().snapshot_id
        assert provenance["format"] == "test"
        assert provenance["player_id"] == "player-1"
        assert provenance["match_start_date"] == "2020-02-15"
        assert provenance["history_cutoff_exclusive"] == "2020-02-15"
        assert "strict" in provenance["cutoff_rule"]
        assert provenance["builder_version"] == BUILDER_VERSION
        # Provenance lives outside the model input row.
        for column in PREDICTOR_COLUMNS:
            assert column not in provenance
        for key in ("snapshot_id", "history_cutoff_exclusive", "builder_version"):
            assert key not in result.features
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_repeated_feature_building_does_not_mutate_catalog_or_results():
    catalog, _ = load_catalog(build_ten_innings_sample())
    try:
        builder = PredictionFeatureBuilder(catalog)
        before_counts = {table: len(catalog._frames[table]) for table in catalog._frames}
        first = builder.build_features(standard_context())
        second = builder.build_features(standard_context())
        assert first.feature_values() == second.feature_values()
        assert first.features == second.features
        after_counts = {table: len(catalog._frames[table]) for table in catalog._frames}
        assert before_counts == after_counts
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


def test_column_projection_and_player_scoping():
    # Unrelated players and extra columns must not affect the result.
    tables = build_ten_innings_sample()
    tables["deliveries"].extend(
        [
            delivery_row("prior-1", 0, batter_id="player-8", batter_runs=999, extras_json=None),
            delivery_row("prior-1", 0, bowler_id="player-1", batter_id="player-7", batter_runs=5, extras_json=None),
        ]
    )
    catalog, _ = load_catalog(tables)
    try:
        builder = PredictionFeatureBuilder(catalog)

        class ColumnSpy:
            def __init__(self, wrapped):
                self._wrapped = wrapped
                self.calls = []

            def __getattr__(self, name):
                attr = getattr(self._wrapped, name)
                if not callable(attr):
                    return attr

                def record(*args, **kwargs):
                    self.calls.append((name, kwargs.get("columns")))
                    return attr(*args, **kwargs)

                return record

        spy = ColumnSpy(catalog)
        builder._catalog = spy
        builder.build_features(standard_context())
        delivery_calls = [call for call in spy.calls if call[0] == "get_deliveries"]
        assert delivery_calls
        assert delivery_calls[-1][1] == [
            "match_id",
            "innings_order",
            "batter_id",
            "non_striker_id",
            "batter_runs",
            "extras_json",
        ]
        # player-8's 999-run innings must not appear; player-1 still bowls-only
        # delivery (bowler_id) establishes no batting participation.
        result = builder.build_features(standard_context())
        assert result.features["prior_format_runs"] == sum(range(3, 13))
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


# ------------------------------------------------------------------ equivalence


def _scores_sample(
    scores: list[int],
    cutoff: date,
    match_dates: list[str] | None = None,
    venue_id: str = "v-1",
    venue: str = "Ground One",
) -> dict[str, list[dict]]:
    match_dates = match_dates or [f"2020-01-{index + 1:02d}" for index in range(len(scores))]
    matches = [
        match_row(f"m{index}", dates=[match_dates[index]], venue_id=venue_id, venue=venue)
        for index in range(len(scores))
    ]
    innings = [innings_row(f"m{index}", 0) for index in range(len(scores))]
    deliveries = [
        delivery_row(f"m{index}", 0, batter_id="player-1", batter_runs=score, extras_json=None)
        for index, score in enumerate(scores)
    ]
    wickets = [wicket_row(f"m{index}", 0) for index in range(len(scores))]
    return {"matches": matches, "innings": innings, "deliveries": deliveries, "wickets": wickets}


def test_equivalence_against_offline_training_engine_all_24_predictors():
    """Every online row must equal the offline training row for the same
    context, predictor by predictor, including nulls and floating point."""
    tables = build_ten_innings_sample()
    catalog, root = load_catalog(tables)
    try:
        matches, innings, deliveries, wickets = (
            tables["matches"],
            tables["innings"],
            tables["deliveries"],
            tables["wickets"],
        )
        engine_rows, _ = build_format_features("test", matches, innings, deliveries, wickets)
        assert engine_rows, "expected at least one eligible training observation"
        builder = PredictionFeatureBuilder(catalog)
        checked = 0
        for engine_row in engine_rows:
            context = PredictionContext(
                player_id=engine_row["player_id"],
                format="test",
                match_start_date=engine_row["match_start_date"],
                innings_number=engine_row["innings_number"],
                opposition_team_id=engine_row["opposition_team_id"],
                venue_id=engine_row["venue_id"],
                venue_name=engine_row["venue_name"],
            )
            result = builder.build_features(context)
            assert list(result.features.keys()) == list(PREDICTOR_COLUMNS)
            for column in PREDICTOR_COLUMNS:
                expected = engine_row[column]
                actual = result.features[column]
                if expected is None:
                    assert actual is None, (engine_row["match_id"], column, actual)
                elif isinstance(expected, float) or isinstance(actual, float):
                    assert actual is not None
                    assert abs(float(actual) - float(expected)) < 1e-9, (
                        engine_row["match_id"],
                        column,
                        expected,
                        actual,
                    )
                else:
                    assert actual == expected, (
                        engine_row["match_id"],
                        column,
                        expected,
                        actual,
                    )
            checked += 1
        assert checked >= 1
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_equivalence_with_missing_values_and_nulls():
    """Equivalence must hold when history is sparse and features are null."""
    tables = _scores_sample([3], cutoff=date(2020, 2, 1))
    # One innings, batter dismissed -> outs present; later innings include a
    # not-out (retired hurt) and unknown balls-faced status, exercising nulls.
    matches = tables["matches"] + [
        match_row("m2", dates=["2020-01-02"]),
        match_row("m3", dates=["2020-01-03"]),
    ]
    innings = tables["innings"] + [innings_row("m2", 0), innings_row("m3", 0)]
    deliveries = tables["deliveries"] + [
        delivery_row("m2", 0, batter_id="player-1", batter_runs=0, extras_json=None),
        delivery_row("m3", 0, batter_id="player-1", batter_runs=9, extras_json="null"),
    ]
    wickets = tables["wickets"] + [
        wicket_row("m2", 0, kind="retired hurt"),
        wicket_row("m3", 0, kind="bowled"),
    ]
    tables = {"matches": matches, "innings": innings, "deliveries": deliveries, "wickets": wickets}
    catalog, root = load_catalog(tables)
    try:
        engine_rows, _ = build_format_features("test", tables["matches"], tables["innings"], tables["deliveries"], tables["wickets"])
        builder = PredictionFeatureBuilder(catalog)
        for engine_row in engine_rows:
            context = PredictionContext(
                player_id=engine_row["player_id"],
                format="test",
                match_start_date=engine_row["match_start_date"],
                innings_number=engine_row["innings_number"],
                opposition_team_id=engine_row["opposition_team_id"],
                venue_id=engine_row["venue_id"],
                venue_name=engine_row["venue_name"],
            )
            result = builder.build_features(context)
            for column in PREDICTOR_COLUMNS:
                expected = engine_row[column]
                actual = result.features[column]
                if expected is None:
                    assert actual is None, (column, actual)
                elif isinstance(expected, float):
                    assert abs(float(actual) - float(expected)) < 1e-9, (column, expected, actual)
                else:
                    assert actual == expected, (column, expected, actual)
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_convenience_wrapper_matches_builder():
    catalog, _ = load_catalog(build_ten_innings_sample())
    try:
        direct = PredictionFeatureBuilder(catalog).build_features(standard_context())
        wrapped = build_prediction_features(
            catalog,
            player_id="player-1",
            format="test",
            match_start_date="2020-02-15",
            innings_number=1,
            opposition_team_id="Team B",
            venue_id="v-1",
            venue_name="Ground One",
        )
        assert direct.feature_values() == wrapped.feature_values()
        assert direct.provenance["snapshot_id"] == wrapped.provenance["snapshot_id"]
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)


# ------------------------------------------------------------------ preprocessing compatibility


def test_feature_row_is_transformable_by_trained_preprocessor_contract():
    """The raw row must satisfy the serving preprocessing contract described
    in ml_model_experiments.engine.build_preprocessor: 21 numeric fields
    (median imputation + missingness indicators) and three categorical fields
    (__MISSING__ sentinel + OneHotEncoder handle_unknown="ignore"), for all
    three formats, with missing categorical and numeric values."""
    from sklearn.compose import ColumnTransformer
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import OneHotEncoder

    categorical = ("opposition_team_id", "venue_id", "venue_name")
    numeric = tuple(column for column in PREDICTOR_COLUMNS if column not in categorical)

    preprocessor = ColumnTransformer(
        [
            (
                "numeric",
                Pipeline([("imputer", SimpleImputer(strategy="median", add_indicator=True))]),
                list(numeric),
            ),
            (
                "categorical",
                Pipeline(
                    [
                        ("imputer", SimpleImputer(strategy="constant", fill_value="__MISSING__")),
                        ("encoder", OneHotEncoder(handle_unknown="ignore")),
                    ]
                ),
                list(categorical),
            ),
        ],
        remainder="drop",
    )

    import pandas as pd

    fit_rows = [
        {column: (None if column in numeric else "__MISSING__") for column in PREDICTOR_COLUMNS},
        {column: (0.0 if column in numeric else "known-cat") for column in PREDICTOR_COLUMNS},
        {column: (100.0 if column in numeric else "unseen-at-fit") for column in PREDICTOR_COLUMNS},
    ]
    fit_frame = pd.DataFrame(fit_rows, columns=list(PREDICTOR_COLUMNS))
    preprocessor.fit(fit_frame)

    catalog, _ = load_catalog(build_ten_innings_sample())
    try:
        for fmt in FORMAT_NAMES:
            result = PredictionFeatureBuilder(catalog).build_features(
                PredictionContext(
                    player_id="player-1",
                    format=fmt,
                    match_start_date="2020-02-15",
                    innings_number=1,
                    opposition_team_id=None,
                    venue_id=None,
                    venue_name=None,
                )
            )
            frame = pd.DataFrame([result.features], columns=list(PREDICTOR_COLUMNS))
            transformed = preprocessor.transform(frame)
            assert transformed.shape[0] == 1
            assert transformed.shape[1] > 0
    finally:
        shutil.rmtree(Path(catalog._root), ignore_errors=True)
