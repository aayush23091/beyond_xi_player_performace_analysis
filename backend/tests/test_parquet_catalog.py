"""Focused tests for the read-only Parquet data catalog (Checkpoint 2.1).

These tests use temporary Parquet fixtures and do not require MongoDB.
"""

from __future__ import annotations

import shutil
import tempfile
import threading
from datetime import date, datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from pandas import testing as pd_testing

from app.data.parquet_catalog import (
    CORE_DATASETS,
    FORMATS,
    ParquetCatalog,
    ParquetCacheError,
    ParquetConfigurationError,
    ParquetCorruptionError,
    ParquetDatasetNotFoundError,
    ParquetSchemaError,
    SnapshotMetadata,
    initialize_parquet_catalog,
    get_parquet_catalog,
    reset_parquet_catalog,
)

# Canonical column types mirroring data/processed/cricsheet schemas.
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

TABLE_COLUMNS = {
    "matches": MATCHES_COLUMNS,
    "innings": INNINGS_COLUMNS,
    "deliveries": DELIVERIES_COLUMNS,
    "wickets": WICKETS_COLUMNS,
}


def _match_row(**overrides):
    row = {
        "match_id": "m1",
        "format": "odi",
        "data_version": "1.3.0",
        "revision": 1,
        "source_filename": "123456.json",
        "match_type": "ODI",
        "created": "2024-01-01",
        "dates": ["2024-01-01", "2024-01-02"],
        "team_names": ["Team A", "Team B"],
        "gender": "male",
        "venue": "Venue X",
        "venue_id": "vx",
        "city": "Cityville",
        "balls_per_over": 6,
        "overs": 50,
        "match_type_number": 1,
        "innings_count": 2,
        "missing_annotations_json": None,
        "source_info_json": "{}",
        "source_meta_json": "{}",
    }
    row.update(overrides)
    return row


def _innings_row(match_id="m1", **overrides):
    row = {
        "match_id": match_id,
        "format": "odi",
        "data_version": "1.3.0",
        "revision": 1,
        "source_filename": "123456.json",
        "innings_order": 0,
        "team_id": "Team A",
        "team_name": "Team A",
        "declared": False,
        "super_over": False,
        "target_runs": None,
        "target_overs": None,
        "penalty_runs_pre": None,
        "penalty_runs_post": None,
        "source_annotations_json": "{}",
    }
    row.update(overrides)
    return row


def _delivery_row(match_id="m1", **overrides):
    row = {
        "match_id": match_id,
        "format": "odi",
        "data_version": "1.3.0",
        "revision": 1,
        "source_filename": "123456.json",
        "innings_order": 0,
        "over_order": 0,
        "over_number": 0,
        "delivery_order_in_over": 0,
        "delivery_order_in_innings": 0,
        "actual_delivery": "0.1",
        "batter_id": "p1",
        "batter": "Batter One",
        "bowler_id": "p2",
        "bowler": "Bowler Two",
        "non_striker_id": "p3",
        "non_striker": "Non Striker Three",
        "batter_runs": 1,
        "extras_runs": 0,
        "total_runs": 1,
        "runs_json": '{"batter":1,"extras":0,"total":1}',
        "legal_delivery": True,
        "legal_ball_number_in_over": 1,
        "legal_ball_number_in_innings": 1,
        "extras_json": None,
        "wickets_json": None,
        "additional_fields_json": None,
    }
    row.update(overrides)
    return row


def _wicket_row(match_id="m1", player_out_id="p4", kind="bowled", **overrides):
    row = {
        "match_id": match_id,
        "format": "odi",
        "data_version": "1.3.0",
        "revision": 1,
        "source_filename": "123456.json",
        "innings_order": 0,
        "over_order": 0,
        "over_number": 0,
        "delivery_order_in_over": 0,
        "delivery_order_in_innings": 0,
        "wicket_order": 0,
        "kind": kind,
        "player_out_id": player_out_id,
        "player_out": "Player Out",
        "bowler_credited": True,
        "fielders_present": False,
        "fielders_json": None,
        "source_wicket_json": "{}",
    }
    row.update(overrides)
    return row


TABLE_COLUMNS = {
    "matches": MATCHES_COLUMNS,
    "innings": INNINGS_COLUMNS,
    "deliveries": DELIVERIES_COLUMNS,
    "wickets": WICKETS_COLUMNS,
}

COLUMN_TYPES = {
    name: ptype for table_cols in TABLE_COLUMNS.values() for name, ptype in table_cols
}


def write_dataset(root: Path, table: str, rows: list[dict], formats=None) -> None:
    """Write rows as a format-partitioned Parquet dataset (all columns)."""
    write_subset(root, table, [name for name, _ in TABLE_COLUMNS[table]], rows, formats)


def write_subset(root: Path, table: str, column_names: list[str], rows: list[dict], formats=None) -> None:
    """Write rows using only the given columns (to simulate a missing column)."""
    if formats is None:
        formats = ["odi"]
    for fmt in formats:
        partition = root / table / f"format={fmt}"
        partition.mkdir(parents=True, exist_ok=True)
        arrays = [
            pa.array([row.get(name) for row in rows], type=COLUMN_TYPES[name])
            for name in column_names
        ]
        pq.write_table(pa.table(dict(zip(column_names, arrays))), partition / "part-00000.parquet")


def build_catalog_root(tables: dict[str, list[dict]]) -> Path:
    root = Path(tempfile.mkdtemp(prefix="parquet_catalog_test_"))
    for table, rows in tables.items():
        write_dataset(root, table, rows)
    return root


# ------------------------------------------------------------------ fixtures


@pytest.fixture
def core_rows():
    matches = [
        _match_row(match_id="m1", venue="Venue X", city="Cityville", dates=["2024-01-01", "2024-01-02"]),
        _match_row(match_id="m2", venue="Venue Y", city="Townsville", dates=["2024-02-01"], format="t20i"),
        _match_row(match_id="m3", venue="Venue X", city="Cityville", dates=["2024-03-01"], format="test"),
    ]
    innings = [
        _innings_row(match_id="m1", innings_order=0, team_id="Team A"),
        _innings_row(match_id="m1", innings_order=1, team_id="Team B"),
        _innings_row(match_id="m2", innings_order=0, team_id="Team A"),
    ]
    deliveries = [
        _delivery_row(match_id="m1", innings_order=0, over_order=0, delivery_order_in_over=0, batter_id="p1", bowler_id="p2"),
        _delivery_row(match_id="m1", innings_order=0, over_order=0, delivery_order_in_over=1, batter_id="p1", bowler_id="p2"),
        _delivery_row(match_id="m1", innings_order=0, over_order=0, delivery_order_in_over=2, batter_id="p3", bowler_id="p2"),
        _delivery_row(match_id="m2", innings_order=0, over_order=0, delivery_order_in_over=0, batter_id="p5", bowler_id="p6"),
    ]
    wickets = [
        _wicket_row(match_id="m1", player_out_id="p4", kind="bowled"),
        _wicket_row(match_id="m1", player_out_id="p7", kind="caught"),
        _wicket_row(match_id="m2", player_out_id="p5", kind="lbw"),
    ]
    return {"matches": matches, "innings": innings, "deliveries": deliveries, "wickets": wickets}


def load_catalog(tables):
    root = build_catalog_root(tables)
    catalog = ParquetCatalog(root=root)
    catalog.load()
    return catalog, root


# ------------------------------------------------------------------ path resolution


def test_catalog_resolves_configured_root(core_rows):
    catalog, root = load_catalog(core_rows)
    assert catalog._root == root.resolve()
    assert catalog.is_loaded()


def test_catalog_missing_root_raises():
    with pytest.raises(ParquetConfigurationError):
        ParquetCatalog(root=Path(tempfile.mkdtemp()) / "does_not_exist")


def test_catalog_missing_dataset_directory_raises(core_rows):
    root = build_catalog_root({k: v for k, v in core_rows.items() if k != "deliveries"})
    catalog = ParquetCatalog(root=root)
    with pytest.raises(ParquetDatasetNotFoundError, match="deliveries"):
        catalog.load()


def test_catalog_no_parquet_files_raises(core_rows):
    root = Path(tempfile.mkdtemp(prefix="empty_"))
    (root / "matches" / "format=odi").mkdir(parents=True)
    catalog = ParquetCatalog(root=root)
    with pytest.raises(ParquetDatasetNotFoundError, match="matches"):
        catalog.load()


# ------------------------------------------------------------------ loading / schema


def test_successful_dataset_loading(core_rows):
    catalog, _ = load_catalog(core_rows)
    for table in CORE_DATASETS:
        assert table in catalog._frames
        assert len(catalog._frames[table]) > 0
        metadata = catalog.snapshot_metadata()
        assert isinstance(metadata, SnapshotMetadata)
        assert metadata.row_counts["matches"] == 3
        assert metadata.row_counts["deliveries"] == 4
        assert metadata.row_counts["wickets"] == 3


def test_schema_validation_missing_column_raises():
    match_columns = [name for name, _ in MATCHES_COLUMNS if name != "venue"]
    root = Path(tempfile.mkdtemp(prefix="schema_col_"))
    try:
        write_subset(root, "matches", match_columns, [_match_row()])
        write_dataset(root, "innings", [_innings_row()])
        write_dataset(root, "deliveries", [_delivery_row()])
        write_dataset(root, "wickets", [_wicket_row()])
        catalog = ParquetCatalog(root=root)
        with pytest.raises(ParquetSchemaError, match="venue"):
            catalog.load()
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_schema_validation_missing_join_key_raises():
    delivery_columns = [name for name, _ in DELIVERIES_COLUMNS if name != "bowler_id"]
    root = Path(tempfile.mkdtemp(prefix="schema_join_"))
    try:
        write_dataset(root, "matches", [_match_row()])
        write_dataset(root, "innings", [_innings_row()])
        write_subset(root, "deliveries", delivery_columns, [_delivery_row()])
        write_dataset(root, "wickets", [_wicket_row()])
        catalog = ParquetCatalog(root=root)
        with pytest.raises(ParquetSchemaError, match="bowler_id"):
            catalog.load()
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_incompatible_partition_schemas_raise():
    root = Path(tempfile.mkdtemp(prefix="schema_"))
    base = [_match_row()]
    write_dataset(root, "matches", base, formats=["odi"])
    # t20i partition with an extra column -> incompatible schema
    extra = [dict(_match_row(), extra_col="x")]
    columns = MATCHES_COLUMNS + [("extra_col", pa.string())]
    partition = root / "matches" / "format=t20i"
    partition.mkdir(parents=True, exist_ok=True)
    arrays = [pa.array([row.get(name) for row in extra], type=ptype) for name, ptype in columns]
    pq.write_table(pa.table({n: a for (n, _), a in zip(columns, arrays)}), partition / "part-00000.parquet")
    catalog = ParquetCatalog(root=root)
    with pytest.raises(ParquetSchemaError):
        catalog.load()


# ------------------------------------------------------------------ corrupted files


def test_corrupted_parquet_raises():
    root = Path(tempfile.mkdtemp(prefix="corrupt_"))
    partition = root / "matches" / "format=odi"
    partition.mkdir(parents=True)
    (partition / "part-00000.parquet").write_bytes(b"not a parquet file")
    catalog = ParquetCatalog(root=root)
    with pytest.raises(ParquetCorruptionError):
        catalog.load()


# ------------------------------------------------------------------ accessors / filtering


def test_get_matches_returns_all_when_no_filter(core_rows):
    catalog, _ = load_catalog(core_rows)
    df = catalog.get_matches()
    assert len(df) == 3
    assert list(df.columns) == list(catalog._frames["matches"].columns)


def test_get_matches_filter_by_match_id(core_rows):
    catalog, _ = load_catalog(core_rows)
    df = catalog.get_matches(match_ids="m1")
    assert len(df) == 1
    assert df.iloc[0]["match_id"] == "m1"


def test_get_matches_filter_by_format(core_rows):
    catalog, _ = load_catalog(core_rows)
    df = catalog.get_matches(formats="t20i")
    assert len(df) == 1
    assert df.iloc[0]["match_id"] == "m2"


def test_get_matches_filter_by_multiple_formats(core_rows):
    catalog, _ = load_catalog(core_rows)
    df = catalog.get_matches(formats=["odi", "test"])
    assert len(df) == 2


def test_get_matches_filter_by_venue(core_rows):
    catalog, _ = load_catalog(core_rows)
    df = catalog.get_matches(venue="Venue X")
    assert len(df) == 2


def test_get_matches_filter_by_date_range(core_rows):
    catalog, _ = load_catalog(core_rows)
    df = catalog.get_matches(date_from=date(2024, 2, 1), date_to=date(2024, 2, 28))
    assert len(df) == 1
    assert df.iloc[0]["match_id"] == "m2"


def test_get_matches_date_range_string_bounds(core_rows):
    catalog, _ = load_catalog(core_rows)
    df = catalog.get_matches(date_from="2024-01-01", date_to="2024-01-31")
    assert len(df) == 1
    assert df.iloc[0]["match_id"] == "m1"


def test_get_matches_unknown_format_raises(core_rows):
    catalog, _ = load_catalog(core_rows)
    with pytest.raises(ParquetConfigurationError, match="Unknown format"):
        catalog.get_matches(formats="first_class")


def test_get_matches_invalid_match_ids_raises(core_rows):
    catalog, _ = load_catalog(core_rows)
    with pytest.raises(ParquetConfigurationError, match="match_ids"):
        catalog.get_matches(match_ids=["m1", ""])


def test_get_matches_invalid_venue_raises(core_rows):
    catalog, _ = load_catalog(core_rows)
    with pytest.raises(ParquetConfigurationError, match="venue"):
        catalog.get_matches(venue="")


def test_get_innings_filter_by_match_and_innings(core_rows):
    catalog, _ = load_catalog(core_rows)
    df = catalog.get_innings(match_ids="m1", innings_order=1)
    assert len(df) == 1
    assert df.iloc[0]["innings_order"] == 1


def test_get_deliveries_filter_by_player(core_rows):
    catalog, _ = load_catalog(core_rows)
    df = catalog.get_deliveries(player_id="p1")
    assert len(df) == 2
    assert all(df["batter_id"] == "p1")


def test_get_deliveries_player_in_bowler_column(core_rows):
    catalog, _ = load_catalog(core_rows)
    df = catalog.get_deliveries(player_id="p2")
    assert len(df) == 3  # p2 is bowler in all three m1 deliveries


def test_get_deliveries_filter_by_match_and_innings(core_rows):
    catalog, _ = load_catalog(core_rows)
    df = catalog.get_deliveries(match_ids="m1", innings_order=0)
    assert len(df) == 3


def test_get_wickets_filter_by_player_out(core_rows):
    catalog, _ = load_catalog(core_rows)
    df = catalog.get_wickets(player_id="p4")
    assert len(df) == 1
    assert df.iloc[0]["kind"] == "bowled"


def test_get_wickets_filter_by_kind(core_rows):
    catalog, _ = load_catalog(core_rows)
    df = catalog.get_wickets(kind="caught")
    assert len(df) == 1


def test_get_venues_returns_distinct_lookup(core_rows):
    catalog, _ = load_catalog(core_rows)
    df = catalog.get_venues()
    assert list(df.columns) == ["venue", "venue_id", "city", "match_id", "format"]
    venues = set(df["venue"])
    assert venues == {"Venue X", "Venue Y"}


def test_get_venues_column_projection(core_rows):
    catalog, _ = load_catalog(core_rows)
    df = catalog.get_venues(columns=["venue", "city"])
    assert list(df.columns) == ["venue", "city"]


def test_accessor_unknown_column_raises(core_rows):
    catalog, _ = load_catalog(core_rows)
    with pytest.raises(ParquetConfigurationError, match="Unknown column"):
        catalog.get_matches(columns=["nonexistent"])


def test_accessor_invalid_innings_order_raises(core_rows):
    catalog, _ = load_catalog(core_rows)
    with pytest.raises(ParquetConfigurationError, match="innings_order"):
        catalog.get_innings(innings_order=-1)


def test_accessor_invalid_player_id_raises(core_rows):
    catalog, _ = load_catalog(core_rows)
    with pytest.raises(ParquetConfigurationError, match="player_id"):
        catalog.get_deliveries(player_id="")


def test_empty_filter_returns_empty_frame(core_rows):
    catalog, _ = load_catalog(core_rows)
    df = catalog.get_matches(match_ids="nonexistent")
    assert len(df) == 0
    assert list(df.columns) == list(catalog._frames["matches"].columns)


# ------------------------------------------------------------------ read-only behavior


def test_returned_frame_is_independent_copy(core_rows):
    catalog, _ = load_catalog(core_rows)
    df = catalog.get_matches(match_ids="m1")
    assert df is not catalog._frames["matches"]
    df.iloc[0, df.columns.get_loc("venue")] = "Mutated"
    assert catalog._frames["matches"].loc[
        catalog._frames["matches"]["match_id"] == "m1", "venue"
    ].iloc[0] == "Venue X"


def test_cached_frame_not_mutated_by_filter(core_rows):
    catalog, _ = load_catalog(core_rows)
    before = catalog._frames["deliveries"].copy()
    catalog.get_deliveries(player_id="p999")
    pd_testing.assert_frame_equal(catalog._frames["deliveries"], before)


# ------------------------------------------------------------------ cache reuse / lifecycle


def test_initialize_and_get_return_same_instance(core_rows):
    root = build_catalog_root(core_rows)
    reset_parquet_catalog()
    try:
        first = initialize_parquet_catalog(root=root)
        second = get_parquet_catalog()
        assert first is second
        assert first.is_loaded()
    finally:
        reset_parquet_catalog()


def test_get_before_initialize_raises():
    reset_parquet_catalog()
    try:
        with pytest.raises(ParquetCacheError, match="not initialized"):
            get_parquet_catalog()
    finally:
        reset_parquet_catalog()


def test_load_reuses_cached_frames(core_rows):
    catalog, _ = load_catalog(core_rows)
    frames_before = catalog._frames
    catalog.load()
    assert catalog._frames is frames_before
    metadata = catalog.snapshot_metadata()
    assert metadata.loaded_at_utc is not None


# ------------------------------------------------------------------ concurrency


def test_concurrent_initialization_returns_same_instance(core_rows):
    root = build_catalog_root(core_rows)
    reset_parquet_catalog()
    errors = []
    instances = []

    def worker():
        try:
            instances.append(initialize_parquet_catalog(root=root))
        except Exception as exc:  # pragma: no cover - defensive
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert not errors, errors
    assert len({id(inst) for inst in instances}) == 1
    catalog = instances[0]
    assert catalog.is_loaded()
    assert len(catalog.get_matches()) == 3
    reset_parquet_catalog()


# ------------------------------------------------------------------ snapshot provenance


def test_snapshot_metadata_stable_for_identical_inputs(core_rows):
    root_a = build_catalog_root(core_rows)
    root_b = build_catalog_root(core_rows)
    try:
        id_a = ParquetCatalog(root=root_a).load().snapshot_id
        id_b = ParquetCatalog(root=root_b).load().snapshot_id
        assert id_a == id_b
        assert len(id_a) == 64
    finally:
        shutil.rmtree(root_a, ignore_errors=True)
        shutil.rmtree(root_b, ignore_errors=True)


def test_snapshot_metadata_contains_expected_fields(core_rows):
    catalog, _ = load_catalog(core_rows)
    metadata = catalog.snapshot_metadata()
    assert metadata.snapshot_id
    assert metadata.datasets == CORE_DATASETS
    assert metadata.row_counts["matches"] == 3
    assert metadata.byte_sizes["matches"] > 0
    assert metadata.loaded_at_utc
    assert metadata.pipeline_version is None
    assert metadata.completed_at_utc is None


def test_snapshot_revision_changes_when_source_files_change(core_rows):
    root = build_catalog_root(core_rows)
    try:
        catalog_a = ParquetCatalog(root=root)
        id_before = catalog_a.load().snapshot_id

        # Rewrite the matches parquet with a different venue (valid Parquet).
        matches_root = root / "matches" / "format=odi"
        files = sorted(matches_root.glob("*.parquet"))
        assert files
        rows = [_match_row(match_id="m1", venue="Changed Venue")]
        write_dataset(root, "matches", rows, formats=["odi"])

        catalog_b = ParquetCatalog(root=root)
        id_after = catalog_b.load().snapshot_id
        assert id_before != id_after
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_ingestion_summary_metadata_read_without_hash(core_rows):
    root = build_catalog_root(core_rows)
    summary = root / "ingestion_summary.json"
    summary.write_text('{"pipeline_version": 2, "completed_at_utc": "2026-01-01T00:00:00+00:00"}')
    try:
        catalog = ParquetCatalog(root=root)
        metadata = catalog.load()
        assert metadata.pipeline_version == 2
        assert metadata.completed_at_utc == "2026-01-01T00:00:00+00:00"
    finally:
        shutil.rmtree(root, ignore_errors=True)
