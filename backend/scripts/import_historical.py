from __future__ import annotations

import argparse
import asyncio
import inspect
import json
import sqlite3
import sys
import tempfile
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

import pyarrow.dataset as ds
from fastapi import FastAPI
from pymongo import ASCENDING, UpdateOne
from pymongo.asynchronous.collection import AsyncCollection
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import Settings
from app.db.mongodb import close_mongodb, initialize_mongodb
from derived_statistics.engine import OUTPUT_SCHEMAS, TABLE_NAMES
from ingestion.cricsheet import ENTITY_SCHEMAS, FORMATS, TABLE_SCHEMAS
from scripts.init_mongodb import DATABASE_NAME

DEFAULT_INPUT = PROJECT_ROOT / "data" / "processed"
SOURCE_SNAPSHOT = "7cb8762"
CRICSHEET_DATA_VERSION = "1.3.0"
DEFAULT_BATCH_SIZE = 500
EXPECTED_COUNTS = {
    "players": 6_349,
    "match_players": 158_394,
    "matches": {"test": 906, "odi": 2_627, "t20i": 3_660},
    "statistics": {
        "player_career_statistics": 5_754,
        "player_format_statistics": 8_164,
        "player_yearly_statistics": 26_463,
        "player_opposition_statistics": 50_734,
        "player_venue_statistics": 66_653,
    },
    "statistics_total": 157_768,
}
STATISTIC_GRAINS: dict[str, tuple[str, ...]] = {
    "player_career_statistics": ("player_id", "super_over"),
    "player_format_statistics": ("player_id", "format", "super_over"),
    "player_yearly_statistics": ("player_id", "format", "year", "super_over"),
    "player_opposition_statistics": (
        "player_id",
        "format",
        "opposition",
        "super_over",
    ),
    "player_venue_statistics": (
        "player_id",
        "format",
        "venue_id",
        "venue",
        "super_over",
    ),
}

def _dataset(path: Path, expected_schema: Any) -> ds.Dataset:
    if not path.exists():
        raise FileNotFoundError(f"Parquet source not found: {path}")
    dataset = ds.dataset(path, format="parquet", partitioning="hive")
    actual = dataset.schema
    expected_fields = [(field.name, field.type) for field in expected_schema]
    actual_fields = [(field.name, field.type) for field in actual]
    if actual_fields != expected_fields:
        raise ValueError(
            f"Schema mismatch at {path}: expected {expected_fields}, "
            f"found {actual_fields}"
        )
    return dataset


def _iter_rows(
    path: Path,
    schema: Any,
    batch_size: int,
) -> Iterable[dict[str, Any]]:
    dataset = _dataset(path, schema)
    for batch in dataset.scanner(batch_size=batch_size).to_batches():
        yield from batch.to_pylist()


def _stat_key_values(source_table: str, row: Mapping[str, Any]) -> tuple[Any, ...]:
    return (
        source_table,
        *(row.get(field) for field in STATISTIC_GRAINS[source_table]),
    )


def _json_key(values: Sequence[Any]) -> str:
    return json.dumps(values, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _statistic_document(
    source_table: str,
    row: Mapping[str, Any],
) -> dict[str, Any]:
    document = {name: row.get(name) for name in OUTPUT_SCHEMAS[source_table].names}
    document["source_table"] = source_table
    document["source_snapshot"] = SOURCE_SNAPSHOT
    return document


def _player_document(row: Mapping[str, Any]) -> dict[str, Any]:
    return {
        name: row.get(name)
        for name in ENTITY_SCHEMAS["players"].names
    } | {"source_snapshot": SOURCE_SNAPSHOT}


def _match_document(row: Mapping[str, Any]) -> dict[str, Any]:
    return {
        name: row.get(name)
        for name in TABLE_SCHEMAS["matches"].names
    } | {"source_snapshot": SOURCE_SNAPSHOT}


def _index_specs() -> dict[str, list[dict[str, Any]]]:
    specs: dict[str, list[dict[str, Any]]] = {
        "players": [
            {
                "name": "player_id_unique",
                "keys": (("player_id", ASCENDING),),
                "unique": True,
            }
        ],
        "matches": [
            {
                "name": "format_match_id_unique",
                "keys": (("format", ASCENDING), ("match_id", ASCENDING)),
                "unique": True,
            }
        ],
        "player_statistics": [],
    }
    for source_table, grain in STATISTIC_GRAINS.items():
        specs["player_statistics"].append(
            {
                "name": f"{source_table}_grain_unique",
                "keys": tuple(
                    (field, ASCENDING)
                    for field in ("source_table", *grain)
                ),
                "unique": True,
                "partialFilterExpression": {"source_table": source_table},
            }
        )
    return specs


INDEX_SPECS = _index_specs()
OBSOLETE_INDEXES = {
    "matches": (("match_id", ASCENDING),),
    "player_statistics": (
        ("player_id", ASCENDING),
        ("format", ASCENDING),
    ),
}


class PreflightReport:
    def __init__(self) -> None:
        self.counts: dict[str, Any] = {
            "players": 0,
            "matches": Counter(),
            "match_players": 0,
            "statistics": Counter(),
        }
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.ambiguous_names: list[dict[str, Any]] = []
        self.roster_anomaly: dict[str, Any] = {
            "format": "t20i",
            "match_id": "1229824",
            "player_id": "efcb778e",
            "detected": False,
            "team_ids": [],
            "player_names": [],
            "source_modified": False,
        }

    @property
    def valid(self) -> bool:
        return not self.errors

    def as_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "source_snapshot": SOURCE_SNAPSHOT,
            "cricsheet_data_version": CRICSHEET_DATA_VERSION,
            "counts": {
                "players": self.counts["players"],
                "matches": dict(
                    sorted(
                        self.counts["matches"].items(),
                        key=lambda item: str(item[0]),
                    )
                ),
                "match_players": self.counts["match_players"],
                "statistics": dict(sorted(self.counts["statistics"].items())),
                "statistics_total": sum(self.counts["statistics"].values()),
            },
            "expected_counts": EXPECTED_COUNTS,
            "ambiguous_player_names": {
                "count": len(self.ambiguous_names),
                "examples": self.ambiguous_names[:10],
            },
            "t20i_roster_anomaly": self.roster_anomaly,
            "errors": self.errors,
            "warnings": self.warnings,
            "planned_upserts": {
                "players": self.counts["players"],
                "matches": sum(self.counts["matches"].values()),
                "player_statistics": sum(self.counts["statistics"].values()),
            },
        }


def validate_sources(
    input_root: Path = DEFAULT_INPUT,
    *,
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> PreflightReport:
    if batch_size <= 0:
        raise ValueError("batch_size must be greater than zero")
    input_root = Path(input_root)
    cricsheet_root = input_root / "cricsheet"
    statistics_root = input_root / "statistics"
    report = PreflightReport()
    with tempfile.TemporaryDirectory(prefix="beyond-xi-import-") as temp_dir:
        connection = sqlite3.connect(Path(temp_dir) / "preflight.sqlite")
        connection.executescript(
            """
            CREATE TABLE player_ids (player_id TEXT PRIMARY KEY);
            CREATE TABLE name_ids (
                source_name TEXT NOT NULL,
                player_id TEXT NOT NULL,
                PRIMARY KEY (source_name, player_id)
            );
            CREATE TABLE match_keys (
                format TEXT NOT NULL,
                match_id TEXT NOT NULL,
                PRIMARY KEY (format, match_id)
            );
            CREATE TABLE statistic_keys (
                source_table TEXT NOT NULL,
                key_json TEXT NOT NULL,
                PRIMARY KEY (source_table, key_json)
            );
            """
        )
        try:
            _validate_players(cricsheet_root, report, connection, batch_size)
            _validate_matches(cricsheet_root, report, connection, batch_size)
            _validate_rosters(cricsheet_root, report, connection, batch_size)
            _validate_statistics(
                statistics_root,
                report,
                connection,
                batch_size,
            )
            report.ambiguous_names = [
                {"source_name": name, "player_ids": json.loads(ids)}
                for name, ids in connection.execute(
                    """
                    SELECT source_name, json_group_array(player_id)
                    FROM name_ids
                    GROUP BY source_name
                    HAVING COUNT(*) > 1
                    ORDER BY source_name
                    """
                )
            ]
        finally:
            connection.close()

    _check_source_count(
        report,
        "players",
        report.counts["players"],
        EXPECTED_COUNTS["players"],
    )
    _check_source_count(
        report,
        "match_players",
        report.counts["match_players"],
        EXPECTED_COUNTS["match_players"],
    )
    for format_name, expected_count in EXPECTED_COUNTS["matches"].items():
        _check_source_count(
            report,
            f"matches format={format_name}",
            report.counts["matches"][format_name],
            expected_count,
        )
    for source_table, expected_count in EXPECTED_COUNTS["statistics"].items():
        _check_source_count(
            report,
            source_table,
            report.counts["statistics"][source_table],
            expected_count,
        )
    _check_source_count(
        report,
        "statistics total",
        sum(report.counts["statistics"].values()),
        EXPECTED_COUNTS["statistics_total"],
    )
    if report.ambiguous_names:
        report.warnings.append(
            f"{len(report.ambiguous_names)} source names map to multiple player IDs; "
            "no players were merged."
        )
    if report.roster_anomaly["detected"]:
        report.warnings.append(
            "Known T20I roster anomaly retained unchanged: match 1229824 lists "
            "player efcb778e for multiple teams."
        )
    else:
        report.warnings.append(
            "Known T20I roster anomaly 1229824/efcb778e was not present in the "
            "scanned roster source."
        )
    return report


def _check_source_count(
    report: PreflightReport,
    label: str,
    observed: int,
    expected: int,
) -> None:
    if observed != expected:
        report.errors.append(
            f"{label} row count is {observed}; expected {expected}."
        )


def _validate_players(
    root: Path,
    report: PreflightReport,
    connection: sqlite3.Connection,
    batch_size: int,
) -> None:
    rows = _iter_rows(
        root / "players",
        ENTITY_SCHEMAS["players"],
        batch_size,
    )
    for row in rows:
        report.counts["players"] += 1
        player_id = row.get("player_id")
        if not isinstance(player_id, str) or not player_id:
            report.errors.append("Players source contains a missing or invalid player_id.")
            continue
        try:
            connection.execute("INSERT INTO player_ids VALUES (?)", (player_id,))
        except sqlite3.IntegrityError:
            report.errors.append(f"Duplicate player_id in players source: {player_id}.")
        source_names = row.get("source_names")
        if not isinstance(source_names, list):
            report.errors.append(f"Player {player_id} has invalid source_names.")
            continue
        for name in source_names:
            if not isinstance(name, str) or not name:
                report.errors.append(
                    f"Player {player_id} has a missing or invalid source name."
                )
                continue
            connection.execute(
                "INSERT OR IGNORE INTO name_ids VALUES (?, ?)",
                (name, player_id),
            )


def _validate_matches(
    root: Path,
    report: PreflightReport,
    connection: sqlite3.Connection,
    batch_size: int,
) -> None:
    allowed_formats = set(FORMATS)
    for row in _iter_rows(
        root / "matches",
        TABLE_SCHEMAS["matches"],
        batch_size,
    ):
        report.counts["matches"][row.get("format")] += 1
        format_name, match_id = row.get("format"), row.get("match_id")
        if format_name not in allowed_formats:
            report.errors.append(f"Invalid match format: {format_name!r}.")
        if not isinstance(match_id, str) or not match_id:
            report.errors.append("Matches source contains a missing or invalid match_id.")
            continue
        try:
            connection.execute(
                "INSERT INTO match_keys VALUES (?, ?)",
                (str(format_name), match_id),
            )
        except sqlite3.IntegrityError:
            report.errors.append(
                f"Duplicate match key in source: ({format_name!r}, {match_id!r})."
            )
        if row.get("data_version") != CRICSHEET_DATA_VERSION:
            report.errors.append(
                f"Match {match_id} has data_version {row.get('data_version')!r}; "
                f"expected {CRICSHEET_DATA_VERSION!r}."
            )


def _validate_rosters(
    root: Path,
    report: PreflightReport,
    connection: sqlite3.Connection,
    batch_size: int,
) -> None:
    anomaly_teams: set[str] = set()
    anomaly_names: set[str] = set()
    allowed_formats = set(FORMATS)
    for row in _iter_rows(
        root / "match_players",
        TABLE_SCHEMAS["match_players"],
        batch_size,
    ):
        report.counts["match_players"] += 1
        player_id = row.get("player_id")
        if not isinstance(player_id, str) or not player_id:
            report.errors.append(
                f"Roster row has a missing player_id for "
                f"({row.get('format')!r}, {row.get('match_id')!r})."
            )
        elif connection.execute(
            "SELECT 1 FROM player_ids WHERE player_id = ?",
            (player_id,),
        ).fetchone() is None:
            report.errors.append(
                f"Roster references unknown player_id {player_id!r}."
            )
        if row.get("format") not in allowed_formats:
            report.errors.append(f"Invalid roster format: {row.get('format')!r}.")
        elif connection.execute(
            "SELECT 1 FROM match_keys WHERE format = ? AND match_id = ?",
            (row["format"], row.get("match_id")),
        ).fetchone() is None:
            report.errors.append(
                f"Roster references unknown match "
                f"({row.get('format')!r}, {row.get('match_id')!r})."
            )
        if (
            row.get("format") == "t20i"
            and row.get("match_id") == "1229824"
            and player_id == "efcb778e"
        ):
            team_id = row.get("team_id")
            team_name = row.get("team_name")
            if isinstance(team_id, str):
                anomaly_teams.add(team_id)
            elif isinstance(team_name, str):
                anomaly_teams.add(team_name)
            if isinstance(row.get("player_name"), str):
                anomaly_names.add(row["player_name"])
    report.roster_anomaly["detected"] = len(anomaly_teams) > 1
    report.roster_anomaly["team_ids"] = sorted(anomaly_teams)
    report.roster_anomaly["player_names"] = sorted(anomaly_names)


def _validate_statistics(
    root: Path,
    report: PreflightReport,
    connection: sqlite3.Connection,
    batch_size: int,
) -> None:
    for source_table in TABLE_NAMES:
        count = 0
        schema = OUTPUT_SCHEMAS[source_table]
        expected_formats = (
            {"all"}
            if source_table == "player_career_statistics"
            else set(FORMATS)
        )
        for row in _iter_rows(root / source_table, schema, batch_size):
            count += 1
            report.counts["statistics"][source_table] += 1
            player_id = row.get("player_id")
            if not isinstance(player_id, str) or not player_id:
                report.errors.append(
                    f"{source_table} row contains a missing or invalid player_id."
                )
            elif connection.execute(
                "SELECT 1 FROM player_ids WHERE player_id = ?",
                (player_id,),
            ).fetchone() is None:
                report.errors.append(
                    f"{source_table} references unknown player_id {player_id!r}."
                )
            format_name = row.get("format")
            if format_name not in expected_formats:
                report.errors.append(
                    f"{source_table} has invalid format {format_name!r}."
                )
            key_json = _json_key(_stat_key_values(source_table, row))
            try:
                connection.execute(
                    "INSERT INTO statistic_keys VALUES (?, ?)",
                    (source_table, key_json),
                )
            except sqlite3.IntegrityError:
                report.errors.append(
                    f"Duplicate statistic grain in {source_table}: {key_json}."
                )
        if count == 0:
            report.errors.append(f"Statistics source table is empty: {source_table}.")


def _index_keys(index: Mapping[str, Any]) -> tuple[tuple[str, Any], ...]:
    key = index.get("key", {})
    return tuple(key.items()) if isinstance(key, Mapping) else tuple(key)


async def _collect_async(cursor: Any) -> list[dict[str, Any]]:
    if inspect.isawaitable(cursor):
        cursor = await cursor
    return [document async for document in cursor]


async def _duplicate_records(
    collection: AsyncCollection[dict[str, Any]],
    fields: Sequence[str],
    *,
    match: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    pipeline: list[dict[str, Any]] = []
    if match:
        pipeline.append({"$match": dict(match)})
    pipeline.extend(
        [
            {
                "$group": {
                    "_id": {field: f"${field}" for field in fields},
                    "count": {"$sum": 1},
                }
            },
            {"$match": {"count": {"$gt": 1}}},
            {"$limit": 10},
        ]
    )
    return await _collect_async(collection.aggregate(pipeline))


def _index_matches_spec(
    existing: Mapping[str, Any],
    spec: Mapping[str, Any],
) -> bool:
    if _index_keys(existing) != tuple(spec["keys"]):
        return False
    if existing.get("unique") is not True:
        return False
    expected_partial = spec.get("partialFilterExpression")
    existing_partial = existing.get("partialFilterExpression")
    if existing_partial != expected_partial:
        return False
    if existing.get("collation") or existing.get("sparse") or existing.get("hidden"):
        return False
    return existing.get("expireAfterSeconds") is None


def _is_obsolete_unique_index(
    index: Mapping[str, Any],
    collection_name: str,
) -> bool:
    return (
        index.get("unique") is True
        and _index_keys(index) == OBSOLETE_INDEXES.get(collection_name)
        and isinstance(index.get("name"), str)
        and index.get("name") != "_id_"
        and not any(
            index.get(option)
            for option in (
                "partialFilterExpression",
                "sparse",
                "collation",
                "hidden",
            )
        )
        and index.get("expireAfterSeconds") is None
    )


async def inspect_database(
    database: AsyncDatabase[dict[str, Any]],
) -> dict[str, Any]:
    existing_collections = set(await database.list_collection_names())
    report: dict[str, Any] = {
        "collections": {},
        "index_plan": {},
        "conflicts": [],
        "safe_to_write": True,
    }
    duplicate_checks = [
        ("players", ("player_id",), None),
        ("matches", ("format", "match_id"), None),
        *[
            (
                "player_statistics",
                ("source_table", *grain),
                {"source_table": source_table},
            )
            for source_table, grain in STATISTIC_GRAINS.items()
        ],
    ]
    collections_to_check = {name for name, _, _ in duplicate_checks}
    for collection_name in sorted(collections_to_check):
        present = collection_name in existing_collections
        report["collections"][collection_name] = {"exists": present}
        if not present:
            continue
        collection = database[collection_name]
        if collection_name not in report["collections"]:
            report["collections"][collection_name] = {}
        indexes = await _collect_async(collection.list_indexes())
        report["collections"][collection_name]["indexes"] = indexes

    for collection_name, fields, match in sorted(
        duplicate_checks,
        key=lambda item: (item[0], item[1]),
    ):
        if collection_name not in existing_collections:
            continue
        duplicates = await _duplicate_records(
            database[collection_name],
            fields,
            match=match,
        )
        if duplicates:
            report["conflicts"].append(
                {
                    "collection": collection_name,
                    "key": list(fields),
                    "examples": duplicates,
                }
            )

    for collection_name, specs in INDEX_SPECS.items():
        existing = report["collections"].get(collection_name, {}).get("indexes", [])
        planned_create: list[str] = []
        for spec in specs:
            same_keys = [
                index
                for index in existing
                if _index_keys(index) == tuple(spec["keys"])
            ]
            if any(_index_matches_spec(index, spec) for index in same_keys):
                continue
            if same_keys:
                report["conflicts"].append(
                    {
                        "collection": collection_name,
                        "index": spec["name"],
                        "reason": "An index with the requested key pattern has "
                        "incompatible options.",
                        "examples": [index.get("name") for index in same_keys],
                    }
                )
            else:
                planned_create.append(spec["name"])
        existing_obsolete = [
            index.get("name")
            for index in existing
            if _is_obsolete_unique_index(index, collection_name)
        ]
        report["index_plan"][collection_name] = {
            "create": planned_create,
            "remove_obsolete": existing_obsolete,
        }
    report["safe_to_write"] = not report["conflicts"]
    return report


async def migrate_indexes(
    database: AsyncDatabase[dict[str, Any]],
    inspection: Mapping[str, Any],
) -> None:
    if not inspection["safe_to_write"]:
        raise ValueError("Index migration refused: database preflight has conflicts.")
    for collection_name, specs in INDEX_SPECS.items():
        collection = database[collection_name]
        for spec in specs:
            current_indexes = await _collect_async(collection.list_indexes())
            if any(_index_matches_spec(index, spec) for index in current_indexes):
                continue
            if any(
                _index_keys(index) == tuple(spec["keys"])
                for index in current_indexes
            ):
                raise ValueError(
                    f"Index migration refused: incompatible index for "
                    f"{collection_name}.{spec['name']}."
                )
            options = {
                key: value
                for key, value in spec.items()
                if key not in {"name", "keys"}
            }
            await collection.create_index(
                list(spec["keys"]),
                name=spec["name"],
                **options,
            )
            current_indexes = await _collect_async(collection.list_indexes())
            if not any(
                _index_matches_spec(index, spec)
                for index in current_indexes
            ):
                raise RuntimeError(
                    f"Index verification failed for "
                    f"{collection_name}.{spec['name']}."
                )

    for collection_name, specs in INDEX_SPECS.items():
        indexes = await _collect_async(database[collection_name].list_indexes())
        if any(
            not any(_index_matches_spec(index, spec) for index in indexes)
            for spec in specs
        ):
            raise RuntimeError(
                f"Index verification failed for collection {collection_name}."
            )

    for collection_name, obsolete_names in (
        (name, plan["remove_obsolete"])
        for name, plan in inspection["index_plan"].items()
    ):
        collection = database[collection_name]
        for index_name in obsolete_names:
            indexes = await _collect_async(collection.list_indexes())
            obsolete = next(
                (index for index in indexes if index.get("name") == index_name),
                None,
            )
            if obsolete is None:
                continue
            if not _is_obsolete_unique_index(obsolete, collection_name):
                raise ValueError(
                    f"Index migration refused to remove changed index "
                    f"{collection_name}.{index_name}."
                )
            await collection.drop_index(index_name)


async def _flush_upserts(
    collection: AsyncCollection[dict[str, Any]],
    pending: list[UpdateOne],
) -> None:
    if pending:
        result = await collection.bulk_write(pending, ordered=False)
        if not result.acknowledged:
            raise RuntimeError("MongoDB bulk write was not acknowledged.")
        pending.clear()


async def _upsert_group(
    collection: AsyncCollection[dict[str, Any]],
    rows: Iterable[Mapping[str, Any]],
    *,
    project: Callable[[Mapping[str, Any]], dict[str, Any]],
    key_fields: Sequence[str],
    batch_size: int,
) -> int:
    pending: list[UpdateOne] = []
    count = 0
    for row in rows:
        document = project(row)
        key = {field: document[field] for field in key_fields}
        pending.append(UpdateOne(key, {"$set": document}, upsert=True))
        count += 1
        if len(pending) >= batch_size:
            await _flush_upserts(collection, pending)
    await _flush_upserts(collection, pending)
    return count


def _source_groups(
    input_root: Path,
) -> Iterable[
    tuple[
        str,
        str | None,
        Path,
        Any,
        Callable[[Mapping[str, Any]], dict[str, Any]],
        tuple[str, ...],
    ]
]:
    root = Path(input_root)
    yield (
        "players",
        None,
        root / "cricsheet" / "players",
        ENTITY_SCHEMAS["players"],
        _player_document,
        ("player_id",),
    )
    yield (
        "matches",
        None,
        root / "cricsheet" / "matches",
        TABLE_SCHEMAS["matches"],
        _match_document,
        ("format", "match_id"),
    )
    for source_table in TABLE_NAMES:
        yield (
            "player_statistics",
            source_table,
            root / "statistics" / source_table,
            OUTPUT_SCHEMAS[source_table],
            lambda row, name=source_table: _statistic_document(name, row),
            ("source_table", *STATISTIC_GRAINS[source_table]),
        )


def _projection_json(document: Mapping[str, Any]) -> str:
    return json.dumps(
        document,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )


def _snapshot_expected_count(collection_name: str, source_table: str | None = None) -> int:
    if collection_name == "players":
        return EXPECTED_COUNTS["players"]
    if collection_name == "matches":
        return sum(EXPECTED_COUNTS["matches"].values())
    if collection_name == "player_statistics" and source_table is not None:
        return EXPECTED_COUNTS["statistics"][source_table]
    return EXPECTED_COUNTS["statistics_total"]


def _safe_database_error(error: Exception) -> dict[str, Any]:
    code = getattr(error, "code", None)
    return {
        "type": type(error).__name__,
        "code": code if isinstance(code, int) else None,
    }


async def reconcile_import(
    database: AsyncDatabase[dict[str, Any]],
    input_root: Path,
    *,
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> dict[str, Any]:
    if batch_size <= 0:
        raise ValueError("batch_size must be greater than zero")
    report: dict[str, Any] = {
        "valid": True,
        "source_snapshot": SOURCE_SNAPSHOT,
        "expected_counts": {
            "players": EXPECTED_COUNTS["players"],
            "matches": sum(EXPECTED_COUNTS["matches"].values()),
            "matches_by_format": EXPECTED_COUNTS["matches"],
            "player_statistics": EXPECTED_COUNTS["statistics_total"],
            "statistics_by_source_table": EXPECTED_COUNTS["statistics"],
        },
        "collections": {},
        "errors": [],
    }
    with tempfile.TemporaryDirectory(prefix="beyond-xi-reconcile-") as temp_dir:
        connection = sqlite3.connect(Path(temp_dir) / "expected.sqlite")
        connection.executescript(
            """
            CREATE TABLE expected_documents (
                collection_name TEXT NOT NULL,
                source_table TEXT NOT NULL DEFAULT '',
                key_json TEXT NOT NULL,
                projection_json TEXT NOT NULL,
                PRIMARY KEY (collection_name, key_json)
            );
            CREATE TABLE observed_keys (
                collection_name TEXT NOT NULL,
                key_json TEXT NOT NULL,
                PRIMARY KEY (collection_name, key_json)
            );
            """
        )
        expected_counts: Counter[tuple[str, str | None]] = Counter()
        expected_match_formats: Counter[Any] = Counter()
        projection_fields: dict[str, tuple[str, ...]] = {}
        source_errors: set[tuple[str, str | None]] = set()
        try:
            for (
                collection_name,
                source_table,
                path,
                schema,
                project,
                key_fields,
            ) in _source_groups(Path(input_root)):
                group_key = (collection_name, source_table)
                for row in _iter_rows(path, schema, batch_size):
                    document = project(row)
                    key_json = _json_key(
                        tuple(document.get(field) for field in key_fields)
                    )
                    try:
                        connection.execute(
                            """
                            INSERT INTO expected_documents
                                (collection_name, source_table, key_json, projection_json)
                            VALUES (?, ?, ?, ?)
                            """,
                            (
                                collection_name,
                                source_table or "",
                                key_json,
                                _projection_json(document),
                            ),
                        )
                    except sqlite3.IntegrityError:
                        source_errors.add(group_key)
                    expected_counts[group_key] += 1
                    if collection_name == "matches":
                        expected_match_formats[document.get("format")] += 1
                    projection_fields.setdefault(
                        collection_name,
                        tuple(document.keys()),
                    )

            groups = [
                ("players", None),
                ("matches", None),
                *(
                    ("player_statistics", source_table)
                    for source_table in TABLE_NAMES
                ),
            ]
            for collection_name, source_table in groups:
                count = expected_counts[(collection_name, source_table)]
                target = _snapshot_expected_count(collection_name, source_table)
                if count != target:
                    report["errors"].append(
                        f"{collection_name}"
                        f"{'.' + source_table if source_table else ''}: "
                        f"source has {count} rows; expected {target}."
                    )
                if (collection_name, source_table) in source_errors:
                    report["errors"].append(
                        f"{collection_name}"
                        f"{'.' + source_table if source_table else ''}: "
                        "source contains duplicate reconciliation keys."
                    )

            collection_groups = {
                name: [table for group_collection, table in groups if group_collection == name]
                for name in ("players", "matches", "player_statistics")
            }
            for collection_name, tables in collection_groups.items():
                expected_count = sum(
                    expected_counts[(collection_name, source_table)]
                    for source_table in tables
                )
                collection_report: dict[str, Any] = {
                    "expected_count": expected_count,
                    "observed_count": 0,
                    "missing_key_count": 0,
                    "missing_key_examples": [],
                    "unexpected_key_count": 0,
                    "unexpected_key_examples": [],
                    "duplicate_key_count": 0,
                    "projection_mismatch_count": 0,
                    "statistics_by_source_table": {},
                }
                observed_by_table: Counter[str] = Counter()
                observed_by_format: Counter[Any] = Counter()
                table_issue_counts: Counter[str] = Counter()
                unknown_table_count = 0
                projection = {
                    field: 1
                    for field in projection_fields.get(collection_name, ())
                }
                projection["_id"] = 0
                try:
                    cursor = database[collection_name].find(
                        {"source_snapshot": SOURCE_SNAPSHOT},
                        projection,
                    )
                    async for document in cursor:
                        collection_report["observed_count"] += 1
                        source_table = (
                            document.get("source_table")
                            if collection_name == "player_statistics"
                            else None
                        )
                        if collection_name == "player_statistics":
                            if source_table not in STATISTIC_GRAINS:
                                collection_report["unexpected_key_count"] += 1
                                unknown_table_count += 1
                                continue
                            observed_by_table[source_table] += 1
                            key_fields = (
                                "source_table",
                                *STATISTIC_GRAINS[source_table],
                            )
                        elif collection_name == "players":
                            key_fields = ("player_id",)
                        else:
                            observed_by_format[document.get("format")] += 1
                            key_fields = ("format", "match_id")
                        key_json = _json_key(
                            tuple(document.get(field) for field in key_fields)
                        )
                        try:
                            connection.execute(
                                "INSERT INTO observed_keys VALUES (?, ?)",
                                (collection_name, key_json),
                            )
                        except sqlite3.IntegrityError:
                            collection_report["duplicate_key_count"] += 1
                            if source_table is not None:
                                table_issue_counts[source_table] += 1
                            continue
                        expected = connection.execute(
                            """
                            SELECT projection_json
                            FROM expected_documents
                            WHERE collection_name = ? AND key_json = ?
                            """,
                            (collection_name, key_json),
                        ).fetchone()
                        if expected is None:
                            collection_report["unexpected_key_count"] += 1
                            if source_table is not None:
                                table_issue_counts[source_table] += 1
                            if len(collection_report["unexpected_key_examples"]) < 10:
                                collection_report["unexpected_key_examples"].append(
                                    key_json
                                )
                            continue
                        actual_projection = {
                            field: document[field]
                            for field in projection_fields[collection_name]
                            if field in document
                        }
                        if _projection_json(actual_projection) != expected[0]:
                            collection_report["projection_mismatch_count"] += 1
                            if source_table is not None:
                                table_issue_counts[source_table] += 1
                        connection.execute(
                            """
                            DELETE FROM expected_documents
                            WHERE collection_name = ? AND key_json = ?
                            """,
                            (collection_name, key_json),
                        )
                except PyMongoError as error:
                    error_info = _safe_database_error(error)
                    collection_report["database_error"] = error_info
                    report["errors"].append(
                        f"{collection_name}: MongoDB reconciliation query failed "
                        f"({error_info['type']}, code={error_info['code']})."
                    )

                remaining = connection.execute(
                    """
                    SELECT COUNT(*)
                    FROM expected_documents
                    WHERE collection_name = ?
                    """,
                    (collection_name,),
                ).fetchone()[0]
                collection_report["missing_key_count"] = remaining
                collection_report["missing_key_examples"] = [
                    row[0]
                    for row in connection.execute(
                        """
                        SELECT key_json
                        FROM expected_documents
                        WHERE collection_name = ?
                        ORDER BY key_json
                        LIMIT 10
                        """,
                        (collection_name,),
                    )
                ]
                if collection_name == "player_statistics":
                    missing_by_table = dict(
                        connection.execute(
                            """
                            SELECT source_table, COUNT(*)
                            FROM expected_documents
                            WHERE collection_name = ?
                            GROUP BY source_table
                            """,
                            (collection_name,),
                        )
                    )
                    for table in TABLE_NAMES:
                        expected_table = expected_counts[
                            (collection_name, table)
                        ]
                        observed_table = observed_by_table[table]
                        missing_table = missing_by_table.get(table, 0)
                        if missing_table:
                            table_issue_counts[table] += missing_table
                        if observed_table != _snapshot_expected_count(
                            collection_name,
                            table,
                        ):
                            table_issue_counts[table] += 1
                        collection_report["statistics_by_source_table"][table] = {
                            "expected_count": expected_table,
                            "observed_count": observed_table,
                            "missing_key_count": missing_table,
                            "issue_count": table_issue_counts[table],
                        }
                        if table_issue_counts[table]:
                            report["errors"].append(
                                f"player_statistics.{table}: reconciliation failed "
                                f"with {table_issue_counts[table]} key or projection "
                                "issue(s)."
                            )
                    if unknown_table_count:
                        report["errors"].append(
                            "player_statistics: snapshot contains "
                            f"{unknown_table_count} document(s) with unknown source_table."
                        )
                elif collection_name == "matches":
                    collection_report["matches_by_format"] = {
                        format_name: {
                            "expected_count": EXPECTED_COUNTS["matches"][format_name],
                            "source_count": expected_match_formats[format_name],
                            "observed_count": observed_by_format[format_name],
                        }
                        for format_name in FORMATS
                    }
                    for format_name in FORMATS:
                        expected_format_count = EXPECTED_COUNTS["matches"][
                            format_name
                        ]
                        if (
                            expected_match_formats[format_name]
                            != expected_format_count
                            or observed_by_format[format_name]
                            != expected_format_count
                        ):
                            report["errors"].append(
                                f"matches format={format_name}: expected "
                                f"{expected_format_count}, found source "
                                f"{expected_match_formats[format_name]} and "
                                f"snapshot {observed_by_format[format_name]}."
                            )
                if (
                    collection_report["observed_count"] != expected_count
                    or collection_report["missing_key_count"]
                    or collection_report["unexpected_key_count"]
                    or collection_report["duplicate_key_count"]
                    or collection_report["projection_mismatch_count"]
                ):
                    report["errors"].append(
                        f"{collection_name}: snapshot counts or projections "
                        "did not reconcile."
                    )
                report["collections"][collection_name] = collection_report
        finally:
            connection.close()

    report["valid"] = not report["errors"]
    return report


async def import_sources(
    database: AsyncDatabase[dict[str, Any]],
    input_root: Path,
    *,
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> dict[str, Any]:
    if batch_size <= 0:
        raise ValueError("batch_size must be greater than zero")
    counts: dict[str, Any] = {"player_statistics": {}}
    for (
        collection_name,
        source_table,
        path,
        schema,
        project,
        key_fields,
    ) in _source_groups(Path(input_root)):
        count = await _upsert_group(
            database[collection_name],
            _iter_rows(path, schema, batch_size),
            project=project,
            key_fields=key_fields,
            batch_size=batch_size,
        )
        if collection_name == "player_statistics":
            counts["player_statistics"][source_table] = count
        else:
            counts[collection_name] = count
    return counts


async def run_import(
    *,
    settings: Settings,
    input_root: Path = DEFAULT_INPUT,
    execute: bool = False,
    allow_index_migration: bool = False,
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> dict[str, Any]:
    if settings.mongodb_database != DATABASE_NAME:
        raise ValueError(f"MONGODB_DATABASE must be set to {DATABASE_NAME!r}.")
    source_report = validate_sources(input_root, batch_size=batch_size)
    output: dict[str, Any] = {"source_preflight": source_report.as_dict()}
    if not source_report.valid and execute:
        output["database_preflight"] = {
            "skipped": True,
            "reason": "Source validation failed.",
        }
        output["status"] = "source_preflight_failed"
        return output

    app = FastAPI()
    try:
        await initialize_mongodb(app, settings)
        database = app.state.mongodb_database
        database_report = await inspect_database(database)
        output["database_preflight"] = database_report
        if not execute:
            output["mode"] = "dry-run"
            output["status"] = (
                "dry_run_passed"
                if source_report.valid and database_report["safe_to_write"]
                else "preflight_failed"
            )
            return output
        if not database_report["safe_to_write"]:
            output["mode"] = "execute"
            output["status"] = "database_preflight_failed"
            return output
        pending_migrations = any(
            plan["create"] or plan["remove_obsolete"]
            for plan in database_report["index_plan"].values()
        )
        if pending_migrations and not allow_index_migration:
            output["mode"] = "execute"
            output["status"] = "index_migration_required"
            output["message"] = (
                "Index changes are required; rerun with --execute "
                "--migrate-indexes after reviewing the dry-run."
            )
            return output
        if allow_index_migration:
            await migrate_indexes(database, database_report)
        output["written_counts"] = await import_sources(
            database,
            input_root,
            batch_size=batch_size,
        )
        output["reconciliation"] = await reconcile_import(
            database,
            input_root,
            batch_size=batch_size,
        )
        output["mode"] = "execute"
        output["status"] = (
            "execute_passed"
            if output["reconciliation"]["valid"]
            else "reconciliation_failed"
        )
        return output
    finally:
        await close_mongodb(app)


def _arguments(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Preflight or import historical Beyond XI Parquet data."
    )
    parser.add_argument("--input-root", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Perform bounded upserts after successful source/database preflight.",
    )
    parser.add_argument(
        "--migrate-indexes",
        action="store_true",
        help="Explicitly create target indexes and remove only obsolete unique indexes.",
    )
    args = parser.parse_args(argv)
    if args.migrate_indexes and not args.execute:
        parser.error("--migrate-indexes requires --execute.")
    if args.batch_size <= 0:
        parser.error("--batch-size must be greater than zero.")
    return args


async def _run_cli(args: argparse.Namespace) -> int:
    try:
        settings = Settings()
        result = await run_import(
            settings=settings,
            input_root=args.input_root,
            execute=args.execute,
            allow_index_migration=args.migrate_indexes,
            batch_size=args.batch_size,
        )
    except (PyMongoError, RuntimeError) as error:
        print(
            json.dumps(
                {
                    "status": (
                        "database_error"
                        if isinstance(error, PyMongoError)
                        else "import_error"
                    ),
                    "database_error": _safe_database_error(error),
                },
                indent=2,
            )
        )
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
    return 0 if result["status"] in {"dry_run_passed", "execute_passed"} else 1


def main(argv: Sequence[str] | None = None) -> int:
    args = _arguments(argv)
    return asyncio.run(_run_cli(args))


if __name__ == "__main__":
    raise SystemExit(main())
