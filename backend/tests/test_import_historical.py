from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from pymongo.errors import BulkWriteError, OperationFailure

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from derived_statistics.engine import OUTPUT_SCHEMAS, TABLE_NAMES
from ingestion.cricsheet import ENTITY_SCHEMAS, TABLE_SCHEMAS
from app.core.config import Settings
from scripts import import_historical
from scripts.import_historical import (
    EXPECTED_COUNTS,
    INDEX_SPECS,
    PreflightReport,
    SOURCE_SNAPSHOT,
    STATISTIC_GRAINS,
    _arguments,
    _index_matches_spec,
    _match_document,
    _player_document,
    _run_cli,
    _stat_key_values,
    _statistic_document,
    _upsert_group,
    _arguments,
    inspect_database,
    import_sources,
    migrate_indexes,
    reconcile_import,
    run_import,
    validate_sources,
)


def _row(schema: pa.Schema, **values: Any) -> dict[str, Any]:
    return {name: None for name in schema.names} | values


def _write_rows(path: Path, schema: pa.Schema, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows, schema=schema), path)


def _write_source_fixture(root: Path, *, duplicate_stat: bool = False) -> None:
    source_root = root / "cricsheet"
    players = [
        _row(
            ENTITY_SCHEMAS["players"],
            player_id=player_id,
            source_names=["Shared Name"],
        )
        for player_id in ("efcb778e", "player-2")
    ]
    _write_rows(
        source_root / "players" / "part-00000.parquet",
        ENTITY_SCHEMAS["players"],
        players,
    )
    match = _row(
        TABLE_SCHEMAS["matches"],
        format="t20i",
        match_id="1229824",
        data_version="1.3.0",
    )
    _write_rows(
        source_root / "matches" / "format=t20i" / "part-00000.parquet",
        TABLE_SCHEMAS["matches"],
        [match],
    )
    roster_rows = [
        _row(
            TABLE_SCHEMAS["match_players"],
            format="t20i",
            match_id="1229824",
            player_id="efcb778e",
            player_name="J Butler",
            team_id=team_id,
            team_name=team_name,
        )
        for team_id, team_name in (("team-1", "Guernsey"), ("team-2", "Isle of Man"))
    ]
    roster_rows.append(
        _row(
            TABLE_SCHEMAS["match_players"],
            format="t20i",
            match_id="1229824",
            player_id=None,
            team_id="team-3",
        )
    )
    _write_rows(
        source_root / "match_players" / "format=t20i" / "part-00000.parquet",
        TABLE_SCHEMAS["match_players"],
        roster_rows,
    )
    for source_table in TABLE_NAMES:
        stat = _row(
            OUTPUT_SCHEMAS[source_table],
            player_id="missing-player",
            format="all" if source_table == "player_career_statistics" else "odi",
            super_over=False,
            batting_runs=0,
            batting_runs_complete=True,
            batting_average=None,
            batting_strike_rate=42.375,
        )
        rows = [stat, dict(stat)] if duplicate_stat and source_table == TABLE_NAMES[0] else [stat]
        _write_rows(
            root / "statistics" / source_table / "part-00000.parquet",
            OUTPUT_SCHEMAS[source_table],
            rows,
        )


def _write_reconciliation_fixture(root: Path) -> None:
    _write_rows(
        root / "cricsheet" / "players" / "part-00000.parquet",
        ENTITY_SCHEMAS["players"],
        [
            _row(
                ENTITY_SCHEMAS["players"],
                player_id="player-1",
                source_names=["Source Alias", "Canonical Source Name"],
            )
        ],
    )
    _write_rows(
        root / "cricsheet" / "matches" / "format=odi" / "part-00000.parquet",
        TABLE_SCHEMAS["matches"],
        [
            _row(
                TABLE_SCHEMAS["matches"],
                format="odi",
                match_id="match-1",
                data_version="1.3.0",
            )
        ],
    )
    for source_table in TABLE_NAMES:
        dimensions: dict[str, Any] = {
            "player_id": "player-1",
            "format": "all" if source_table == "player_career_statistics" else "odi",
            "super_over": False,
            "batting_runs": 0,
            "batting_runs_complete": True,
            "batting_average": None,
            "batting_strike_rate": 37.125,
        }
        if source_table == "player_yearly_statistics":
            dimensions["year"] = 2024
        if source_table == "player_opposition_statistics":
            dimensions["opposition"] = None
        if source_table == "player_venue_statistics":
            dimensions.update(venue_id=None, venue=None)
        _write_rows(
            root / "statistics" / source_table / "part-00000.parquet",
            OUTPUT_SCHEMAS[source_table],
            [_row(OUTPUT_SCHEMAS[source_table], **dimensions)],
        )


class FakeCursor:
    def __init__(self, values: list[dict[str, Any]]) -> None:
        self.values = values

    def __aiter__(self):
        async def values():
            for value in self.values:
                yield value

        return values()


class FakeCollection:
    def __init__(
        self,
        indexes: list[dict[str, Any]] | None = None,
        documents: list[dict[str, Any]] | None = None,
    ) -> None:
        self.indexes = indexes or []
        self.documents = documents or []
        self.bulk_sizes: list[int] = []
        self.created_indexes: list[str] = []
        self.dropped_indexes: list[str] = []
        self.events: list[tuple[str, Any]] = []
        self.fail_create_count = 0
        self.fail_drop_count = 0
        self.fail_bulk_after: int | None = None
        self.bulk_acknowledged = True

    async def list_indexes(self) -> FakeCursor:
        self.events.append(
            ("list_indexes", {index["name"] for index in self.indexes})
        )
        return FakeCursor(self.indexes)

    async def aggregate(self, pipeline: list[dict[str, Any]]) -> FakeCursor:
        documents = list(self.documents)
        for step in pipeline:
            if "$match" in step:
                condition = step["$match"]
                for key, value in condition.items():
                    if isinstance(value, dict) and "$gt" in value:
                        documents = [
                            document
                            for document in documents
                            if document.get(key, 0) > value["$gt"]
                        ]
                    else:
                        documents = [
                            document
                            for document in documents
                            if document.get(key) == value
                        ]
            elif "$group" in step:
                keys = step["$group"]["_id"]
                grouped: dict[tuple[Any, ...], int] = {}
                for document in documents:
                    value = tuple(
                        document.get(
                            expression[1:]
                            if isinstance(expression, str)
                            and expression.startswith("$")
                            else expression
                        )
                        for expression in keys.values()
                    )
                    grouped[value] = grouped.get(value, 0) + 1
                documents = [
                    {
                        "_id": dict(zip(keys, value)),
                        "count": count,
                    }
                    for value, count in grouped.items()
                ]
            elif "$limit" in step:
                documents = documents[: step["$limit"]]
        return FakeCursor(
            [document for document in documents if document.get("count", 0) > 1]
        )

    async def create_index(
        self,
        keys: list[tuple[str, int]],
        **options: Any,
    ) -> str:
        if self.fail_create_count:
            self.fail_create_count -= 1
            raise RuntimeError("injected create-index failure")
        index_name = options.pop("name")
        self.indexes.append({"name": index_name, "key": dict(keys), **options})
        self.created_indexes.append(index_name)
        self.events.append(("create_index", index_name))
        return index_name

    async def drop_index(self, name: str) -> None:
        if self.fail_drop_count:
            self.fail_drop_count -= 1
            raise RuntimeError("injected drop-index failure")
        self.indexes = [index for index in self.indexes if index["name"] != name]
        self.dropped_indexes.append(name)
        self.events.append(("drop_index", name))

    async def bulk_write(
        self,
        operations: list[Any],
        *,
        ordered: bool,
    ) -> FakeBulkWriteResult:
        assert ordered is False
        self.bulk_sizes.append(len(operations))
        applied = 0
        for operation in operations:
            if self.fail_bulk_after is not None and applied >= self.fail_bulk_after:
                self.fail_bulk_after = None
                raise BulkWriteError(
                    {
                        "writeErrors": [
                            {
                                "index": applied,
                                "code": 11000,
                                "errmsg": "injected unordered write failure",
                            }
                        ],
                        "nInserted": 0,
                        "nMatched": applied,
                        "nModified": applied,
                        "nUpserted": 0,
                        "upserted": [],
                    }
                )
            query = operation._filter
            document = next(
                (
                    existing
                    for existing in self.documents
                    if all(existing.get(key) == value for key, value in query.items())
                ),
                None,
            )
            if document is None:
                document = dict(query)
                self.documents.append(document)
            document.update(operation._doc["$set"])
            applied += 1
        return FakeBulkWriteResult(self.bulk_acknowledged)

    def find(
        self,
        query: dict[str, Any],
        projection: dict[str, int],
    ) -> FakeCursor:
        fields = {field for field, include in projection.items() if include}
        documents = []
        for document in self.documents:
            if not all(document.get(field) == value for field, value in query.items()):
                continue
            documents.append(
                {field: document[field] for field in fields if field in document}
            )
        return FakeCursor(documents)


class FakeBulkWriteResult:
    def __init__(self, acknowledged: bool) -> None:
        self.acknowledged = acknowledged


class FakeDatabase:
    def __init__(self, collections: dict[str, FakeCollection]) -> None:
        self.collections = collections

    async def list_collection_names(self) -> list[str]:
        return list(self.collections)

    def __getitem__(self, name: str) -> FakeCollection:
        return self.collections.setdefault(name, FakeCollection())


def test_statistics_projection_preserves_null_zero_rates_and_provenance() -> None:
    source_table = "player_format_statistics"
    row = _row(
        OUTPUT_SCHEMAS[source_table],
        player_id="efcb778e",
        format="odi",
        batting_runs=0,
        batting_runs_complete=True,
        batting_average=None,
        batting_strike_rate=42.375,
    )

    document = _statistic_document(source_table, row)

    assert document["source_table"] == source_table
    assert document["source_snapshot"] == SOURCE_SNAPSHOT
    assert document["batting_runs"] == 0
    assert document["batting_runs_complete"] is True
    assert document["batting_average"] is None
    assert document["batting_strike_rate"] == 42.375


@pytest.mark.parametrize("source_table", list(STATISTIC_GRAINS))
def test_each_statistics_source_has_its_declared_unique_grain(
    source_table: str,
) -> None:
    row = _row(
        OUTPUT_SCHEMAS[source_table],
        player_id="player-1",
        format="all" if source_table == "player_career_statistics" else "odi",
        year=2024,
        opposition=None,
        venue_id="venue-1",
        venue="Ground",
        super_over=False,
    )

    assert _stat_key_values(source_table, row) == (
        source_table,
        *(row[field] for field in STATISTIC_GRAINS[source_table]),
    )
    index = next(
        spec
        for spec in INDEX_SPECS["player_statistics"]
        if spec["name"] == f"{source_table}_grain_unique"
    )
    assert tuple(field for field, _ in index["keys"]) == (
        "source_table",
        *STATISTIC_GRAINS[source_table],
    )
    assert index["partialFilterExpression"] == {"source_table": source_table}


def test_duplicate_names_keep_distinct_player_ids_and_source_aliases() -> None:
    first = _player_document({"player_id": "id-1", "source_names": ["Same Name"]})
    second = _player_document({"player_id": "id-2", "source_names": ["Same Name"]})

    assert first["player_id"] != second["player_id"]
    assert first["source_names"] == second["source_names"] == ["Same Name"]
    assert first["source_snapshot"] == SOURCE_SNAPSHOT


def test_match_projection_preserves_source_nulls_and_list_order() -> None:
    row = _row(
        TABLE_SCHEMAS["matches"],
        format="test",
        match_id="match-1",
        dates=["2024-01-03", "2024-01-04"],
        team_names=["Team B", "Team A"],
        venue=None,
    )

    document = _match_document(row)

    assert document["format"] == "test"
    assert document["dates"] == ["2024-01-03", "2024-01-04"]
    assert document["team_names"] == ["Team B", "Team A"]
    assert document["venue"] is None
    assert document["source_snapshot"] == SOURCE_SNAPSHOT


def test_preflight_reports_missing_references_duplicates_and_t20i_anomaly(
    tmp_path: Path,
) -> None:
    _write_source_fixture(tmp_path, duplicate_stat=True)

    report = validate_sources(tmp_path)
    errors = "\n".join(report.errors)

    assert "missing player_id" in errors
    assert "unknown player_id 'missing-player'" in errors
    assert "Duplicate statistic grain" in errors
    assert report.ambiguous_names == [
        {"source_name": "Shared Name", "player_ids": ["efcb778e", "player-2"]}
    ]
    assert report.roster_anomaly["detected"] is True
    assert report.roster_anomaly["team_ids"] == ["team-1", "team-2"]
    assert report.roster_anomaly["source_modified"] is False
    assert any("career" in error for error in errors.splitlines())


def test_career_statistics_validate_format_all(tmp_path: Path) -> None:
    _write_source_fixture(tmp_path)
    career_path = tmp_path / "statistics" / "player_career_statistics" / "part-00000.parquet"
    row = _row(
        OUTPUT_SCHEMAS["player_career_statistics"],
        player_id="efcb778e",
        format="all",
        super_over=False,
    )
    _write_rows(career_path, OUTPUT_SCHEMAS["player_career_statistics"], [row])

    report = validate_sources(tmp_path)

    assert not any(
        "player_career_statistics has invalid format" in error
        for error in report.errors
    )


def test_upserts_are_idempotent_bounded_and_preserve_unrelated_fields() -> None:
    collection = FakeCollection(
        documents=[
            {
                "player_id": "player-1",
                "source_names": ["old"],
                "unrelated": {"keep": True},
            }
        ]
    )
    rows = [
        {"player_id": f"player-{number}", "source_names": [f"Name {number}"]}
        for number in range(1, 6)
    ]
    projector = lambda row: dict(row) | {"source_snapshot": SOURCE_SNAPSHOT}

    async def run_twice() -> None:
        for _ in range(2):
            assert await _upsert_group(
                collection,
                rows,
                project=projector,
                key_fields=("player_id",),
                batch_size=2,
            ) == 5

    asyncio.run(run_twice())

    assert collection.bulk_sizes == [2, 2, 1, 2, 2, 1]
    assert len(collection.documents) == 5
    assert collection.documents[0]["unrelated"] == {"keep": True}
    assert collection.documents[0]["source_names"] == ["Name 1"]
    assert all(
        document["source_snapshot"] == SOURCE_SNAPSHOT
        for document in collection.documents
    )


def test_index_compatibility_and_safe_migration_preserve_records() -> None:
    stats_spec = INDEX_SPECS["player_statistics"][0]
    compatible_stats_index = {
        "key": dict(INDEX_SPECS["player_statistics"][0]["keys"]),
        "unique": True,
        "partialFilterExpression": {"source_table": "player_career_statistics"},
    }
    assert _index_matches_spec(
        compatible_stats_index,
        stats_spec,
    )
    assert not _index_matches_spec(
        {
            "key": dict(stats_spec["keys"]),
            "unique": True,
        },
        stats_spec,
    )
    assert not _index_matches_spec(
        {
            "key": dict(stats_spec["keys"]),
            "unique": True,
            "partialFilterExpression": {"source_table": "another_table"},
        },
        stats_spec,
    )
    assert not import_historical._is_obsolete_unique_index(
        {
            "name": "custom_partial",
            "key": {"match_id": 1},
            "unique": True,
            "partialFilterExpression": {"active": True},
        },
        "matches",
    )

    players = FakeCollection(
        indexes=[
            {"name": "_id_", "key": {"_id": 1}, "unique": True},
            {"name": "player_id_unique", "key": {"player_id": 1}, "unique": True},
        ]
    )
    matches = FakeCollection(
        indexes=[
            {"name": "_id_", "key": {"_id": 1}, "unique": True},
            {"name": "match_id_1", "key": {"match_id": 1}, "unique": True},
        ],
        documents=[{"match_id": "1", "format": "odi", "custom": "keep"}],
    )
    statistics = FakeCollection(
        indexes=[
            {"name": "_id_", "key": {"_id": 1}, "unique": True},
            {
                "name": "player_id_1_format_1",
                "key": {"player_id": 1, "format": 1},
                "unique": True,
            },
        ],
        documents=[{"player_id": "legacy", "format": "odi", "custom": "keep"}],
    )
    database = FakeDatabase(
        {
            "players": players,
            "matches": matches,
            "player_statistics": statistics,
        }
    )

    async def migrate() -> dict[str, Any]:
        inspection = await inspect_database(database)
        assert inspection["safe_to_write"] is True
        assert inspection["index_plan"]["matches"]["remove_obsolete"] == [
            "match_id_1"
        ]
        assert inspection["index_plan"]["player_statistics"]["remove_obsolete"] == [
            "player_id_1_format_1"
        ]
        await migrate_indexes(database, inspection)
        return inspection

    asyncio.run(migrate())

    assert not any(index["name"] == "match_id_1" for index in matches.indexes)
    assert not any(
        index["name"] == "player_id_1_format_1"
        for index in statistics.indexes
    )
    assert any(
        index["name"] == "format_match_id_unique"
        for index in matches.indexes
    )
    assert len(
        [
            index
            for index in statistics.indexes
            if index.get("unique") is True
            and index["name"].endswith("_grain_unique")
        ]
    ) == 5
    assert matches.documents == [
        {"match_id": "1", "format": "odi", "custom": "keep"}
    ]
    assert statistics.documents == [
        {"player_id": "legacy", "format": "odi", "custom": "keep"}
    ]
    for collection, required_names in (
        (matches, {"format_match_id_unique"}),
        (
            statistics,
            {spec["name"] for spec in INDEX_SPECS["player_statistics"]},
        ),
    ):
        for event_index, event in enumerate(collection.events):
            if event[0] == "drop_index":
                assert collection.events[event_index - 1][0] == "list_indexes"
                assert required_names.issubset(collection.events[event_index - 1][1])
    statistic_index_specs = {
        spec["name"]: spec for spec in INDEX_SPECS["player_statistics"]
    }
    for index in statistics.indexes:
        if index["name"] in statistic_index_specs:
            assert index["unique"] is True
            assert index["partialFilterExpression"] == statistic_index_specs[
                index["name"]
            ]["partialFilterExpression"]


def test_index_migration_refuses_conflicting_records() -> None:
    duplicate = {
        "source_table": "player_career_statistics",
        "player_id": "p1",
        "super_over": False,
    }
    database = FakeDatabase(
        {
            "players": FakeCollection(),
            "matches": FakeCollection(),
            "player_statistics": FakeCollection(documents=[duplicate, dict(duplicate)]),
        }
    )

    inspection = asyncio.run(inspect_database(database))

    assert inspection["safe_to_write"] is False
    assert any(
        conflict["collection"] == "player_statistics"
        for conflict in inspection["conflicts"]
    )
    with pytest.raises(ValueError, match="preflight has conflicts"):
        asyncio.run(migrate_indexes(database, inspection))


def test_index_creation_failure_keeps_obsolete_indexes_and_is_rerunnable() -> None:
    matches = FakeCollection(
        indexes=[
            {"name": "_id_", "key": {"_id": 1}, "unique": True},
            {"name": "match_id_1", "key": {"match_id": 1}, "unique": True},
        ],
        documents=[{"match_id": "1", "format": "odi", "custom": "keep"}],
    )
    statistics = FakeCollection(
        indexes=[
            {"name": "_id_", "key": {"_id": 1}, "unique": True},
            {
                "name": "player_id_1_format_1",
                "key": {"player_id": 1, "format": 1},
                "unique": True,
            },
        ],
        documents=[{"player_id": "legacy", "format": "odi", "custom": "keep"}],
    )
    statistics.fail_create_count = 1
    database = FakeDatabase(
        {
            "players": FakeCollection(
                indexes=[
                    {
                        "name": "player_id_unique",
                        "key": {"player_id": 1},
                        "unique": True,
                    }
                ]
            ),
            "matches": matches,
            "player_statistics": statistics,
        }
    )

    async def fail_then_retry() -> None:
        inspection = await inspect_database(database)
        with pytest.raises(RuntimeError, match="injected create-index failure"):
            await migrate_indexes(database, inspection)
        assert not matches.dropped_indexes
        assert not statistics.dropped_indexes
        assert any(index["name"] == "match_id_1" for index in matches.indexes)
        assert any(
            index["name"] == "player_id_1_format_1"
            for index in statistics.indexes
        )

        retry_inspection = await inspect_database(database)
        await migrate_indexes(database, retry_inspection)

    asyncio.run(fail_then_retry())

    assert matches.documents == [
        {"match_id": "1", "format": "odi", "custom": "keep"}
    ]
    assert statistics.documents == [
        {"player_id": "legacy", "format": "odi", "custom": "keep"}
    ]
    assert matches.dropped_indexes == ["match_id_1"]
    assert statistics.dropped_indexes == ["player_id_1_format_1"]


def test_index_drop_failure_can_be_safely_retried() -> None:
    matches = FakeCollection(
        indexes=[
            {"name": "_id_", "key": {"_id": 1}, "unique": True},
            {"name": "match_id_1", "key": {"match_id": 1}, "unique": True},
        ],
        documents=[{"match_id": "1", "format": "odi", "custom": "keep"}],
    )
    statistics = FakeCollection(
        indexes=[
            {"name": "_id_", "key": {"_id": 1}, "unique": True},
            {
                "name": "player_id_1_format_1",
                "key": {"player_id": 1, "format": 1},
                "unique": True,
            },
        ],
        documents=[{"player_id": "legacy", "format": "odi", "custom": "keep"}],
    )
    matches.fail_drop_count = 1
    database = FakeDatabase(
        {
            "players": FakeCollection(
                indexes=[
                    {
                        "name": "player_id_unique",
                        "key": {"player_id": 1},
                        "unique": True,
                    }
                ]
            ),
            "matches": matches,
            "player_statistics": statistics,
        }
    )

    async def fail_then_retry() -> None:
        inspection = await inspect_database(database)
        with pytest.raises(RuntimeError, match="injected drop-index failure"):
            await migrate_indexes(database, inspection)
        assert any(index["name"] == "format_match_id_unique" for index in matches.indexes)
        assert any(index["name"] == "match_id_1" for index in matches.indexes)
        assert all(
            any(index["name"] == spec["name"] for index in statistics.indexes)
            for spec in INDEX_SPECS["player_statistics"]
        )

        retry_inspection = await inspect_database(database)
        await migrate_indexes(database, retry_inspection)

    asyncio.run(fail_then_retry())

    assert matches.documents == [
        {"match_id": "1", "format": "odi", "custom": "keep"}
    ]
    assert statistics.documents == [
        {"player_id": "legacy", "format": "odi", "custom": "keep"}
    ]
    assert not any(index["name"] == "match_id_1" for index in matches.indexes)
    assert not any(
        index["name"] == "player_id_1_format_1"
        for index in statistics.indexes
    )


def test_partial_unordered_bulk_write_failure_is_safe_to_rerun() -> None:
    collection = FakeCollection(
        documents=[
            {
                "player_id": "player-1",
                "custom": "preserve",
            }
        ]
    )
    collection.fail_bulk_after = 1
    rows = [
        {"player_id": f"player-{number}", "source_names": [f"Name {number}"]}
        for number in range(1, 4)
    ]
    projector = lambda row: dict(row) | {"source_snapshot": SOURCE_SNAPSHOT}

    async def fail_then_retry() -> None:
        with pytest.raises(BulkWriteError):
            await _upsert_group(
                collection,
                rows,
                project=projector,
                key_fields=("player_id",),
                batch_size=3,
            )
        assert len(collection.documents) == 1
        assert collection.documents[0]["custom"] == "preserve"

        assert await _upsert_group(
            collection,
            rows,
            project=projector,
            key_fields=("player_id",),
            batch_size=2,
        ) == 3

    asyncio.run(fail_then_retry())

    assert len(collection.documents) == 3
    assert collection.documents[0]["custom"] == "preserve"
    assert all(
        document["source_snapshot"] == SOURCE_SNAPSHOT
        for document in collection.documents
    )


def test_execute_reconciles_snapshot_and_preserves_unrelated_records(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _write_reconciliation_fixture(tmp_path)
    small_expected_counts = {
        "players": 1,
        "match_players": 0,
        "matches": {"test": 0, "odi": 1, "t20i": 0},
        "statistics": {source_table: 1 for source_table in TABLE_NAMES},
        "statistics_total": len(TABLE_NAMES),
    }
    monkeypatch.setattr(
        import_historical,
        "EXPECTED_COUNTS",
        small_expected_counts,
    )
    monkeypatch.setattr(
        import_historical,
        "validate_sources",
        lambda *args, **kwargs: PreflightReport(),
    )
    existing_indexes: dict[str, list[dict[str, Any]]] = {}
    for collection_name, specs in INDEX_SPECS.items():
        existing_indexes[collection_name] = [
            {
                "name": spec["name"],
                "key": dict(spec["keys"]),
                **{
                    key: value
                    for key, value in spec.items()
                    if key not in {"name", "keys"}
                },
            }
            for spec in specs
        ]
    players = FakeCollection(
        indexes=existing_indexes["players"],
        documents=[
            {"player_id": "player-1", "custom": "keep"},
            {"player_id": "unrelated", "source_snapshot": "older"},
        ],
    )
    matches = FakeCollection(
        indexes=existing_indexes["matches"],
        documents=[
            {"format": "odi", "match_id": "match-1", "custom": "keep"},
            {"format": "test", "match_id": "unrelated", "source_snapshot": "older"},
        ],
    )
    statistics = FakeCollection(
        indexes=existing_indexes["player_statistics"],
        documents=[
            {
                "source_table": "legacy_record",
                "player_id": "legacy",
                "format": "odi",
                "custom": "keep",
            }
        ],
    )
    database = FakeDatabase(
        {
            "players": players,
            "matches": matches,
            "player_statistics": statistics,
        }
    )
    settings = Settings(
        mongodb_uri="mongodb://localhost:27017",
        mongodb_database="beyond_xi",
        beyond_xi_env="test",
    )

    async def initialize(app: Any, resolved_settings: Settings) -> None:
        app.state.mongodb_database = database

    async def close(app: Any) -> None:
        return None

    monkeypatch.setattr(import_historical, "initialize_mongodb", initialize)
    monkeypatch.setattr(import_historical, "close_mongodb", close)

    first = asyncio.run(
        run_import(
            settings=settings,
            input_root=tmp_path,
            execute=True,
        )
    )
    second = asyncio.run(
        run_import(
            settings=settings,
            input_root=tmp_path,
            execute=True,
        )
    )

    assert first["status"] == second["status"] == "execute_passed"
    assert first["reconciliation"]["valid"] is True
    assert first["reconciliation"]["collections"]["players"]["observed_count"] == 1
    assert first["reconciliation"]["collections"]["matches"]["observed_count"] == 1
    assert first["reconciliation"]["expected_counts"]["matches_by_format"] == {
        "test": 0,
        "odi": 1,
        "t20i": 0,
    }
    assert first["reconciliation"]["collections"]["matches"]["matches_by_format"][
        "odi"
    ] == {
        "expected_count": 1,
        "source_count": 1,
        "observed_count": 1,
    }
    assert (
        first["reconciliation"]["collections"]["player_statistics"]["observed_count"]
        == len(TABLE_NAMES)
    )
    assert all(
        values["expected_count"] == values["observed_count"] == 1
        for values in first["reconciliation"]["collections"][
            "player_statistics"
        ]["statistics_by_source_table"].values()
    )
    assert players.documents[0]["custom"] == "keep"
    assert matches.documents[0]["custom"] == "keep"
    assert statistics.documents[0]["custom"] == "keep"
    assert len(players.documents) == 2
    assert len(matches.documents) == 2
    assert len(statistics.documents) == len(TABLE_NAMES) + 1

    statistics.documents[1]["batting_runs"] = 99
    failed_projection = asyncio.run(reconcile_import(database, tmp_path))
    assert failed_projection["valid"] is False
    assert any(
        "player_statistics.player_career_statistics" in error
        for error in failed_projection["errors"]
    )

    statistics.documents[1]["batting_runs"] = 0
    statistics.documents.remove(
        next(
            document
            for document in statistics.documents
            if document.get("source_table") == "player_yearly_statistics"
            and document.get("source_snapshot") == SOURCE_SNAPSHOT
        )
    )
    failed_missing = asyncio.run(reconcile_import(database, tmp_path))
    assert failed_missing["valid"] is False
    assert any(
        "player_statistics.player_yearly_statistics" in error
        for error in failed_missing["errors"]
    )


def test_unacknowledged_bulk_write_is_reported_as_failure() -> None:
    collection = FakeCollection()
    collection.bulk_acknowledged = False

    with pytest.raises(RuntimeError, match="was not acknowledged"):
        asyncio.run(
            _upsert_group(
                collection,
                [{"player_id": "player-1"}],
                project=dict,
                key_fields=("player_id",),
                batch_size=1,
            )
        )


def test_dry_run_does_not_create_drop_or_write_indexes_or_documents(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    collections = {
        "players": FakeCollection(
            documents=[
                {"player_id": "duplicate"},
                {"player_id": "duplicate"},
            ]
        ),
        "matches": FakeCollection(),
        "player_statistics": FakeCollection(),
    }
    database = FakeDatabase(collections)
    source_report = PreflightReport()
    monkeypatch.setattr(import_historical, "validate_sources", lambda *args, **kwargs: source_report)

    async def initialize(app: Any, settings: Settings) -> None:
        app.state.mongodb_database = database

    async def close(app: Any) -> None:
        return None

    monkeypatch.setattr(import_historical, "initialize_mongodb", initialize)
    monkeypatch.setattr(import_historical, "close_mongodb", close)
    settings = Settings(
        mongodb_uri="mongodb://localhost:27017",
        mongodb_database="beyond_xi",
        beyond_xi_env="test",
    )
    monkeypatch.setattr(import_historical, "Settings", lambda: settings)

    args = _arguments([])
    result = asyncio.run(run_import(
        settings=settings,
        execute=False,
        input_root=Path("."),
    ))
    exit_code = asyncio.run(_run_cli(args))
    cli_output = capsys.readouterr().out

    assert result["mode"] == "dry-run"
    assert result["source_preflight"]["valid"] is True
    assert result["database_preflight"]["safe_to_write"] is False
    assert result["status"] == "preflight_failed"
    assert exit_code == 1
    assert '"safe_to_write": false' in cli_output
    assert all(not collection.created_indexes for collection in collections.values())
    assert all(not collection.dropped_indexes for collection in collections.values())
    assert all(not collection.bulk_sizes for collection in collections.values())


def test_index_migration_flag_requires_explicit_execute() -> None:
    with pytest.raises(SystemExit) as exit_info:
        _arguments(["--migrate-indexes"])

    assert exit_info.value.code == 2


def test_cli_sanitizes_database_exception_messages(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    secrets = (
        "mongodb://private-user:private-password@private-host/private-database"
    )
    error = OperationFailure(secrets, code=91)

    async def fail_import(**kwargs: Any) -> dict[str, Any]:
        raise error

    monkeypatch.setattr(
        import_historical,
        "Settings",
        lambda: Settings(
            mongodb_uri="mongodb://localhost:27017",
            mongodb_database="beyond_xi",
            beyond_xi_env="test",
        ),
    )
    monkeypatch.setattr(import_historical, "run_import", fail_import)

    exit_code = asyncio.run(_run_cli(_arguments([])))
    output = capsys.readouterr().out

    assert exit_code == 1
    assert "OperationFailure" in output
    assert '"code": 91' in output
    assert "private-user" not in output
    assert "private-password" not in output
    assert "private-host" not in output
    assert "private-database" not in output
    assert "Traceback" not in output


def test_checked_in_snapshot_reconciles_physical_statistics_row_counts() -> None:
    project_root = Path(__file__).resolve().parents[2]
    statistics_root = project_root / "data" / "processed" / "statistics"
    manifest = json.loads(
        (statistics_root / "statistics_summary.json").read_text(encoding="utf-8")
    )
    physical_counts = {
        source_table: pq.read_metadata(
            statistics_root / source_table / "part-00000.parquet"
        ).num_rows
        for source_table in TABLE_NAMES
    }

    report = validate_sources(project_root / "data" / "processed")
    counts = report.as_dict()["counts"]

    assert report.valid, report.errors[:10]
    assert counts["players"] == EXPECTED_COUNTS["players"]
    assert counts["matches"] == EXPECTED_COUNTS["matches"]
    assert counts["match_players"] == EXPECTED_COUNTS["match_players"]
    assert physical_counts == EXPECTED_COUNTS["statistics"]
    assert manifest["output_rows"] == physical_counts
    assert counts["statistics"] == physical_counts
    assert sum(physical_counts.values()) == EXPECTED_COUNTS["statistics_total"]
    assert counts["statistics_total"] == EXPECTED_COUNTS["statistics_total"]
    assert report.roster_anomaly["detected"] is True
