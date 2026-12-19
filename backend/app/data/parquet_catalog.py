"""Read-only Parquet data catalog for normalized Cricsheet datasets.

This component provides a process-level, read-only cache of the normalized
Cricsheet Parquet datasets (match metadata, innings metadata, deliveries and
wickets) plus canonical venue lookup data. It is intended to supply historical
data to the online prediction feature builder in a later checkpoint.

The catalog loads the dataset snapshot once per application process, treats the
loaded data as immutable for the lifetime of the process, and exposes filtered
read-only access. No automatic hot reload is implemented.

Public API surface:
    initialize_parquet_catalog, get_parquet_catalog, reset_parquet_catalog
    ParquetCatalog, SnapshotMetadata
    ParquetCatalogError and its subclasses
"""

from __future__ import annotations

import hashlib
import logging
import threading
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from app.core.config import Settings

logger = logging.getLogger(__name__)

# The normalized formats present in the processed Cricsheet output.
FORMATS: tuple[str, ...] = ("test", "odi", "t20i")

# Datasets loaded by this checkpoint. Deliberately a subset of the full
# processed output so the cache does not blindly duplicate every table.
CORE_DATASETS: tuple[str, ...] = ("matches", "innings", "deliveries", "wickets")

# Columns that must be present in each loaded dataset. A superset is accepted;
# missing required columns are treated as a schema error.
REQUIRED_COLUMNS: dict[str, frozenset[str]] = {
    "matches": frozenset(
        {
            "match_id",
            "format",
            "data_version",
            "revision",
            "source_filename",
            "match_type",
            "created",
            "dates",
            "team_names",
            "gender",
            "venue",
            "venue_id",
            "city",
            "balls_per_over",
            "overs",
            "match_type_number",
            "innings_count",
            "missing_annotations_json",
            "source_info_json",
            "source_meta_json",
        }
    ),
    "innings": frozenset(
        {
            "match_id",
            "format",
            "data_version",
            "revision",
            "source_filename",
            "innings_order",
            "team_id",
            "team_name",
            "declared",
            "super_over",
            "target_runs",
            "target_overs",
            "penalty_runs_pre",
            "penalty_runs_post",
            "source_annotations_json",
        }
    ),
    "deliveries": frozenset(
        {
            "match_id",
            "format",
            "data_version",
            "revision",
            "source_filename",
            "innings_order",
            "over_order",
            "over_number",
            "delivery_order_in_over",
            "delivery_order_in_innings",
            "actual_delivery",
            "batter_id",
            "batter",
            "bowler_id",
            "bowler",
            "non_striker_id",
            "non_striker",
            "batter_runs",
            "extras_runs",
            "total_runs",
            "runs_json",
            "legal_delivery",
            "legal_ball_number_in_over",
            "legal_ball_number_in_innings",
            "extras_json",
            "wickets_json",
            "additional_fields_json",
        }
    ),
    "wickets": frozenset(
        {
            "match_id",
            "format",
            "data_version",
            "revision",
            "source_filename",
            "innings_order",
            "over_order",
            "over_number",
            "delivery_order_in_over",
            "delivery_order_in_innings",
            "wicket_order",
            "kind",
            "player_out_id",
            "player_out",
            "bowler_credited",
            "fielders_present",
            "fielders_json",
            "source_wicket_json",
        }
    ),
}

# Join keys shared between match-derived tables. `deliveries` and `wickets`
# both identify a delivery by this tuple, so wickets can be joined to the
# parent delivery on these columns plus `wicket_order`.
DELIVERY_JOIN_KEYS: tuple[str, ...] = (
    "match_id",
    "innings_order",
    "over_order",
    "delivery_order_in_over",
)

# Columns used to filter deliveries by a player (any of the three participants).
DELIVERY_PLAYER_COLUMNS: tuple[str, ...] = ("batter_id", "bowler_id", "non_striker_id")


class ParquetCatalogError(Exception):
    """Base exception for the Parquet catalog."""


class ParquetDatasetError(ParquetCatalogError):
    """A required dataset file is missing or cannot be read."""


class ParquetDatasetNotFoundError(ParquetDatasetError):
    """A required dataset file or directory does not exist."""


class ParquetCorruptionError(ParquetDatasetError):
    """A Parquet file is corrupted or unreadable."""


class ParquetSchemaError(ParquetCatalogError):
    """A dataset schema is missing required columns or is incompatible."""


class ParquetConfigurationError(ParquetCatalogError):
    """Invalid configuration or filter arguments."""


class ParquetCacheError(ParquetCatalogError):
    """The process-level cache is not initialized or is being replaced."""


@dataclass(frozen=True)
class SnapshotMetadata:
    """Source provenance metadata for the loaded dataset snapshot."""

    snapshot_id: str
    source_root: str
    datasets: tuple[str, ...]
    row_counts: dict[str, int]
    byte_sizes: dict[str, int]
    pipeline_version: int | None
    completed_at_utc: str | None
    loaded_at_utc: str


def _isodate(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value)
    return text or None


def _overlaps_range(dates: Any, date_from: str | None, date_to: str | None) -> bool:
    if date_from is None and date_to is None:
        return True
    if dates is None:
        return False
    for item in dates:
        if item is None:
            continue
        item_text = str(item)
        if date_from is not None and item_text < date_from:
            continue
        if date_to is not None and item_text > date_to:
            continue
        return True
    return False


def _as_string_list(value: Any, label: str) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        values = [value]
    else:
        try:
            values = list(value)
        except TypeError as e:
            raise ParquetConfigurationError(
                f"Invalid {label}: must be a string or a list of strings"
            ) from e
    result = []
    for item in values:
        if not isinstance(item, str) or not item:
            raise ParquetConfigurationError(
                f"Invalid {label}: entries must be non-empty strings"
            )
        result.append(item)
    return result


def _validate_formats(formats: Any) -> list[str]:
    if formats is None:
        return list(FORMATS)
    requested = _as_string_list(formats, "formats")
    unknown = [fmt for fmt in requested if fmt not in FORMATS]
    if unknown:
        raise ParquetConfigurationError(
            f"Unknown format(s): {', '.join(sorted(unknown))}; "
            f"supported: {', '.join(FORMATS)}"
        )
    return requested


def _validate_non_negative_int(value: Any, label: str) -> int:
    if value is None:
        return -1
    if isinstance(value, bool) or not isinstance(value, int):
        raise ParquetConfigurationError(f"Invalid {label}: must be a non-negative integer")
    if value < 0:
        raise ParquetConfigurationError(f"Invalid {label}: must be a non-negative integer")
    return value


def _safe_dataset_label(root: Path, table: str, format_partition: str | None = None) -> str:
    """Return a non-filesystem path label for error messages.

    Absolute filesystem paths are intentionally not surfaced in API-facing
    error messages; detailed paths are logged separately for operators.
    """
    parts = [table]
    if format_partition is not None:
        parts.append(f"format={format_partition}")
    return "/".join(parts)


class ParquetCatalog:
    """Read-only, process-level cache of normalized Cricsheet Parquet datasets."""

    def __init__(self, root: Path | None = None, settings: Settings | None = None) -> None:
        if root is None:
            if settings is None:
                settings = Settings()
            root = settings.cricsheet_data_root
        self._root = Path(root).resolve()
        if not self._root.is_dir():
            raise ParquetConfigurationError(
                f"Cricsheet data root is not a directory: {self._root}"
            )
        self._settings = settings
        self._frames: dict[str, pd.DataFrame] = {}
        self._row_counts: dict[str, int] = {}
        self._byte_sizes: dict[str, int] = {}
        self._snapshot_id: str | None = None
        self._loaded = False
        self._loaded_at_utc: str | None = None
        self._lock = threading.RLock()

    # ------------------------------------------------------------------ load

    def load(self) -> SnapshotMetadata:
        """Load the dataset snapshot once. Safe to call repeatedly; returns
        the cached metadata after the first successful load."""
        with self._lock:
            if self._loaded:
                return self.snapshot_metadata()

            logger.info("Loading Parquet dataset snapshot from %s", self._root)
            frames: dict[str, pd.DataFrame] = {}
            row_counts: dict[str, int] = {}
            byte_sizes: dict[str, int] = {}

            for table in CORE_DATASETS:
                table_root = self._root / table
                frames[table], row_counts[table], byte_sizes[table] = self._load_table(
                    table, table_root
                )
                logger.info(
                    "Loaded dataset %s: %s rows, %s bytes",
                    table,
                    row_counts[table],
                    byte_sizes[table],
                )

            self._frames = frames
            self._row_counts = row_counts
            self._byte_sizes = byte_sizes
            self._snapshot_id = self._compute_snapshot_id()
            self._loaded_at_utc = datetime.now(timezone.utc).isoformat()
            self._loaded = True

            logger.info(
                "Parquet dataset snapshot loaded (snapshot_id=%s, datasets=%s)",
                self._snapshot_id,
                ", ".join(CORE_DATASETS),
            )
            return self.snapshot_metadata()

    def _load_table(self, table: str, table_root: Path) -> tuple[pd.DataFrame, int, int]:
        if not table_root.is_dir():
            raise ParquetDatasetNotFoundError(
                f"Dataset directory not found: {table}"
            )

        files = sorted(
            file_path
            for file_path in table_root.rglob("*.parquet")
            if file_path.is_file()
        )
        if not files:
            raise ParquetDatasetNotFoundError(
                f"No Parquet files found for dataset: {table}"
            )

        expected_schema: pa.Schema | None = None
        partitions: list[pa.Table] = []
        total_bytes = 0
        for file_path in files:
            label = _safe_dataset_label(self._root, table)
            try:
                file_stats = file_path.stat()
                total_bytes += file_stats.st_size
                table_part = pq.read_table(file_path)
            except ParquetCatalogError:
                raise
            except Exception as exc:  # corrupted / unreadable Parquet
                logger.debug(
                    "Failed to read Parquet file %s: %s", file_path, exc
                )
                raise ParquetCorruptionError(
                    f"Corrupted or unreadable Parquet file in dataset {label}"
                ) from exc

            if expected_schema is None:
                expected_schema = table_part.schema
            elif table_part.schema != expected_schema:
                raise ParquetSchemaError(
                    f"Incompatible schema across partitions in dataset {label}: "
                    f"{file_path} does not match the first partition schema"
                )
            partitions.append(table_part)

        combined = pa.concat_tables(partitions, promote_options="default")
        missing = REQUIRED_COLUMNS[table] - set(combined.column_names)
        if missing:
            raise ParquetSchemaError(
                f"Dataset {table} is missing required columns: "
                f"{', '.join(sorted(missing))}"
            )

        # Validate the delivery join key is present where it is expected.
        if table in ("deliveries", "wickets"):
            join_missing = set(DELIVERY_JOIN_KEYS) - set(combined.column_names)
            if join_missing:
                raise ParquetSchemaError(
                    f"Dataset {table} is missing delivery join key columns: "
                    f"{', '.join(sorted(join_missing))}"
                )

        frame = combined.to_pandas()
        return frame, combined.num_rows, total_bytes

    # -------------------------------------------------------------- snapshot

    def _compute_snapshot_id(self) -> str:
        """Deterministic snapshot identifier derived from dataset file contents.

        Hashes the relative path and content of every Parquet file under the
        configured root. Stable for identical inputs; changes when any source
        file changes. The ingestion manifest is intentionally excluded because
        its completion timestamp is non-deterministic across reruns.
        """
        digest = hashlib.sha256()
        files = sorted(
            file_path
            for file_path in self._root.rglob("*.parquet")
            if file_path.is_file()
        )
        for file_path in files:
            digest.update(file_path.relative_to(self._root).as_posix().encode("utf-8"))
            digest.update(b"\0")
            with file_path.open("rb") as handle:
                for chunk in iter(lambda: handle.read(65536), b""):
                    digest.update(chunk)
            digest.update(b"\0")
        return digest.hexdigest()

    def snapshot_metadata(self) -> SnapshotMetadata:
        if not self._loaded:
            raise ParquetCacheError(
                "Parquet catalog not initialized. Call load() first."
            )
        assert self._snapshot_id is not None
        assert self._loaded_at_utc is not None
        # Read ingestion summary metadata without including it in the snapshot id.
        pipeline_version: int | None = None
        completed_at_utc: str | None = None
        summary_path = self._root / "ingestion_summary.json"
        if summary_path.is_file():
            try:
                import json

                with summary_path.open("r") as handle:
                    summary = json.load(handle)
                pipeline_version = summary.get("pipeline_version")
                completed_at_utc = summary.get("completed_at_utc")
            except Exception:  # summary is optional metadata only
                logger.debug("Could not read ingestion summary metadata", exc_info=True)

        return SnapshotMetadata(
            snapshot_id=self._snapshot_id,
            source_root=str(self._root),
            datasets=CORE_DATASETS,
            row_counts=dict(self._row_counts),
            byte_sizes=dict(self._byte_sizes),
            pipeline_version=pipeline_version,
            completed_at_utc=completed_at_utc,
            loaded_at_utc=self._loaded_at_utc,
        )

    def is_loaded(self) -> bool:
        return self._loaded

    # ------------------------------------------------------------ accessors

    def _require_loaded(self) -> None:
        if not self._loaded:
            raise ParquetCacheError(
                "Parquet catalog not initialized. Call load() first."
            )

    def _frame(self, table: str) -> pd.DataFrame:
        self._require_loaded()
        return self._frames[table]

    def _filter_frame(
        self,
        df: pd.DataFrame,
        match_ids: list[str] | None = None,
        formats: list[str] | None = None,
    ) -> pd.DataFrame:
        mask = pd.Series(True, index=df.index)
        if match_ids:
            mask &= df["match_id"].isin(match_ids)
        if formats:
            mask &= df["format"].isin(formats)
        return df.loc[mask]

    def get_matches(
        self,
        match_ids: str | list[str] | None = None,
        formats: str | list[str] | None = None,
        date_from: Any = None,
        date_to: Any = None,
        venue: str | None = None,
        columns: list[str] | None = None,
    ) -> pd.DataFrame:
        df = self._frame("matches")
        fmt_list = _validate_formats(formats)
        id_list = _as_string_list(match_ids, "match_ids") if match_ids is not None else None

        mask = pd.Series(True, index=df.index)
        if id_list:
            mask &= df["match_id"].isin(id_list)
        if fmt_list:
            mask &= df["format"].isin(fmt_list)
        if venue is not None:
            if not isinstance(venue, str) or not venue:
                raise ParquetConfigurationError("Invalid venue: must be a non-empty string")
            mask &= df["venue"] == venue
        date_from_iso = _isodate(date_from)
        date_to_iso = _isodate(date_to)
        if date_from_iso is not None or date_to_iso is not None:
            mask &= df["dates"].apply(
                lambda ds: _overlaps_range(ds, date_from_iso, date_to_iso)
            )

        result = df.loc[mask]
        return self._project(result, columns)

    def latest_match_end_date(self) -> date | None:
        """Return the latest fully ingested source match end date.

        The end date of a match is the last element of its ``dates`` list (the
        same definition used by the offline feature engine). The result is the
        maximum end date across every match in the loaded snapshot, regardless
        of format. Dates are compared as calendar dates (``datetime.date``)
        with no timezone component, matching the request ``match_start_date``
        semantics.

        Returns ``None`` when the snapshot contains no match with a usable
        (non-empty, ISO-8601 parseable) end date. Callers must treat ``None``
        as "source date metadata missing or invalid" and fail explicitly.
        """
        self._require_loaded()
        df = self._frame("matches")
        latest: date | None = None
        for dates in df["dates"]:
            if dates is None:
                continue
            try:
                last = list(dates)[-1]
            except (TypeError, IndexError):
                continue
            if last is None:
                continue
            try:
                end = date.fromisoformat(str(last))
            except (TypeError, ValueError):
                continue
            if latest is None or end > latest:
                latest = end
        return latest

    def get_innings(
        self,
        match_ids: str | list[str] | None = None,
        formats: str | list[str] | None = None,
        team_id: str | None = None,
        innings_order: int | None = None,
        columns: list[str] | None = None,
    ) -> pd.DataFrame:
        df = self._frame("innings")
        fmt_list = _validate_formats(formats)
        id_list = _as_string_list(match_ids, "match_ids") if match_ids is not None else None
        order = _validate_non_negative_int(innings_order, "innings_order")

        mask = pd.Series(True, index=df.index)
        if id_list:
            mask &= df["match_id"].isin(id_list)
        if fmt_list:
            mask &= df["format"].isin(fmt_list)
        if team_id is not None:
            if not isinstance(team_id, str) or not team_id:
                raise ParquetConfigurationError("Invalid team_id: must be a non-empty string")
            mask &= df["team_id"] == team_id
        if order >= 0:
            mask &= df["innings_order"] == order

        return self._project(df.loc[mask], columns)

    def get_deliveries(
        self,
        match_ids: str | list[str] | None = None,
        formats: str | list[str] | None = None,
        player_id: str | None = None,
        innings_order: int | None = None,
        columns: list[str] | None = None,
    ) -> pd.DataFrame:
        df = self._frame("deliveries")
        fmt_list = _validate_formats(formats)
        id_list = _as_string_list(match_ids, "match_ids") if match_ids is not None else None
        order = _validate_non_negative_int(innings_order, "innings_order")

        mask = pd.Series(True, index=df.index)
        if id_list:
            mask &= df["match_id"].isin(id_list)
        if fmt_list:
            mask &= df["format"].isin(fmt_list)
        if player_id is not None:
            if not isinstance(player_id, str) or not player_id:
                raise ParquetConfigurationError("Invalid player_id: must be a non-empty string")
            player_mask = pd.Series(False, index=df.index)
            for column in DELIVERY_PLAYER_COLUMNS:
                player_mask |= df[column] == player_id
            mask &= player_mask
        if order >= 0:
            mask &= df["innings_order"] == order

        return self._project(df.loc[mask], columns)

    def get_wickets(
        self,
        match_ids: str | list[str] | None = None,
        formats: str | list[str] | None = None,
        player_id: str | None = None,
        kind: str | None = None,
        columns: list[str] | None = None,
    ) -> pd.DataFrame:
        df = self._frame("wickets")
        fmt_list = _validate_formats(formats)
        id_list = _as_string_list(match_ids, "match_ids") if match_ids is not None else None

        mask = pd.Series(True, index=df.index)
        if id_list:
            mask &= df["match_id"].isin(id_list)
        if fmt_list:
            mask &= df["format"].isin(fmt_list)
        if player_id is not None:
            if not isinstance(player_id, str) or not player_id:
                raise ParquetConfigurationError("Invalid player_id: must be a non-empty string")
            mask &= df["player_out_id"] == player_id
        if kind is not None:
            if not isinstance(kind, str) or not kind:
                raise ParquetConfigurationError("Invalid kind: must be a non-empty string")
            mask &= df["kind"] == kind

        return self._project(df.loc[mask], columns)

    def get_venues(self, columns: list[str] | None = None) -> pd.DataFrame:
        """Canonical venue lookup derived from matches.parquet."""
        df = self._frame("matches")
        venue_columns = ["venue", "venue_id", "city", "match_id", "format"]
        missing = [c for c in venue_columns if c not in df.columns]
        if missing:
            raise ParquetSchemaError(
                f"Dataset matches is missing venue lookup columns: {', '.join(missing)}"
            )
        venues = (
            df.loc[df["venue"].notna(), venue_columns]
            .drop_duplicates(subset=["venue", "venue_id"])
            .reset_index(drop=True)
        )
        return self._project(venues, columns)

    @staticmethod
    def _project(df: pd.DataFrame, columns: list[str] | None) -> pd.DataFrame:
        if columns is None:
            return df.copy()
        invalid = [c for c in columns if c not in df.columns]
        if invalid:
            raise ParquetConfigurationError(
                f"Unknown column(s): {', '.join(invalid)}"
            )
        return df.loc[:, columns].copy()


# ------------------------------------------------------------------ process cache

_catalog: ParquetCatalog | None = None
_catalog_lock = threading.Lock()


def initialize_parquet_catalog(
    settings: Settings | None = None, root: Path | None = None
) -> ParquetCatalog:
    """Initialize and load the process-level Parquet catalog.

    Initialization is protected by a lock. The catalog instance is only
    published after it has been fully built and loaded, so callers can never
    observe partially initialized data. There is no hot reload; the snapshot is
    immutable for the lifetime of the process.
    """
    global _catalog
    if _catalog is not None:
        return _catalog
    with _catalog_lock:
        if _catalog is None:
            catalog = ParquetCatalog(root=root, settings=settings)
            catalog.load()
            _catalog = catalog
        return _catalog


def get_parquet_catalog() -> ParquetCatalog:
    """Return the initialized catalog, raising if it has not been loaded."""
    if _catalog is None:
        raise ParquetCacheError(
            "Parquet catalog not initialized. Call initialize_parquet_catalog() first."
        )
    return _catalog


def reset_parquet_catalog() -> None:
    """Clear the process-level cache (primarily for tests)."""
    global _catalog
    with _catalog_lock:
        _catalog = None
