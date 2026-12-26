"""Fakes and Parquet fixture helpers for the historical analytics tests."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

# Full column definitions mirroring data/processed/cricsheet schemas. The real
# ParquetCatalog validates that every required column is present, so fixtures
# write complete rows with sensible defaults for the unused columns.
TABLE_COLUMNS: dict[str, list[tuple[str, pa.DataType]]] = {
    "matches": [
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
    ],
    "innings": [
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
    ],
    "deliveries": [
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
    ],
    "wickets": [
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
    ],
}

COLUMN_TYPES = {
    name: ptype
    for columns in TABLE_COLUMNS.values()
    for name, ptype in columns
}

# Default metric values for the unused catalog columns.
_MATCH_DEFAULTS: dict[str, Any] = {
    "data_version": "1.3.0",
    "revision": 1,
    "source_filename": "fixture.json",
    "match_type": "ODI",
    "created": "2024-01-01",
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
_INNINGS_DEFAULTS: dict[str, Any] = {
    "data_version": "1.3.0",
    "revision": 1,
    "source_filename": "fixture.json",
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
_DELIVERY_DEFAULTS: dict[str, Any] = {
    "data_version": "1.3.0",
    "revision": 1,
    "source_filename": "fixture.json",
    "innings_order": 0,
    "over_order": 0,
    "over_number": 0,
    "delivery_order_in_over": 0,
    "delivery_order_in_innings": 0,
    "actual_delivery": "0.1",
    "batter_id": "b1",
    "batter": "Batter",
    "bowler_id": "bow1",
    "bowler": "Bowler",
    "non_striker_id": "ns1",
    "non_striker": "Non Striker",
    "batter_runs": 1,
    "extras_runs": 0,
    "total_runs": 1,
    "runs_json": '{"batter":1}',
    "legal_delivery": True,
    "legal_ball_number_in_over": 1,
    "legal_ball_number_in_innings": 1,
    "extras_json": None,
    "wickets_json": None,
    "additional_fields_json": None,
}
_WICKET_DEFAULTS: dict[str, Any] = {
    "data_version": "1.3.0",
    "revision": 1,
    "source_filename": "fixture.json",
    "innings_order": 0,
    "over_order": 0,
    "over_number": 0,
    "delivery_order_in_over": 0,
    "delivery_order_in_innings": 0,
    "wicket_order": 0,
    "kind": "bowled",
    "player_out_id": "out1",
    "player_out": "Player Out",
    "bowler_credited": True,
    "fielders_present": False,
    "fielders_json": None,
    "source_wicket_json": "{}",
}
_TABLE_DEFAULTS = {
    "matches": _MATCH_DEFAULTS,
    "innings": _INNINGS_DEFAULTS,
    "deliveries": _DELIVERY_DEFAULTS,
    "wickets": _WICKET_DEFAULTS,
}


def _complete_row(table: str, row: dict[str, Any]) -> dict[str, Any]:
    complete = dict(_TABLE_DEFAULTS[table])
    complete.update(row)
    return complete


def write_partition(
    root: Path, table: str, rows: list[dict[str, Any]]
) -> None:
    """Write rows as format-partitioned Parquet files with full schemas."""
    formats = sorted({str(row.get("format")) for row in rows}) or ["odi"]
    columns = TABLE_COLUMNS[table]
    column_names = [name for name, _ in columns]
    for fmt in formats:
        partition = root / table / f"format={fmt}"
        partition.mkdir(parents=True, exist_ok=True)
        partition_rows = [
            _complete_row(table, row) for row in rows if row.get("format") == fmt
        ]
        arrays = [
            pa.array(
                [row.get(name) for row in partition_rows],
                type=COLUMN_TYPES[name],
            )
            for name in column_names
        ]
        pq.write_table(
            pa.table(dict(zip(column_names, arrays))),
            partition / "part-00000.parquet",
        )


def build_catalog_root(tables: dict[str, list[dict[str, Any]]], root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for table, rows in tables.items():
        write_partition(root, table, rows)
    return root


# ---------------------------------------------------------------------------
# In-memory MongoDB aggregation fake tuned for the analytics pipelines.
# ---------------------------------------------------------------------------


def _get(document: dict[str, Any], field: str) -> Any:
    current: Any = document
    for part in field.split("."):
        if isinstance(current, dict):
            current = current.get(part)
        else:
            return None
    return current


def _matches(document: dict[str, Any], query: dict[str, Any]) -> bool:
    for field, expected in query.items():
        actual = _get(document, field)
        if isinstance(expected, dict):
            for operator, operand in expected.items():
                if operator == "$in" and actual not in operand:
                    return False
                if operator == "$ne" and actual == operand:
                    return False
                if operator == "$gte" and (actual is None or actual < operand):
                    return False
                if operator == "$lte" and (actual is None or actual > operand):
                    return False
                if operator == "$gt" and (actual is None or not actual > operand):
                    return False
                if operator == "$lt" and (actual is None or not actual < operand):
                    return False
        elif actual != expected:
            return False
    return True


class FakeCursor:
    def __init__(self, documents: list[dict[str, Any]]) -> None:
        self.documents = documents

    def __aiter__(self) -> AsyncIterator[dict[str, Any]]:
        async def iterate() -> AsyncIterator[dict[str, Any]]:
            for document in self.documents:
                yield document

        return iterate()

    async def to_list(self, length: int | None = None) -> list[dict[str, Any]]:
        if length is None:
            return list(self.documents)
        return list(self.documents[:length])


class FakeAnalyticsCollection:
    def __init__(self, documents: list[dict[str, Any]] | None = None) -> None:
        self.documents = list(documents or [])
        self.aggregate_error: Exception | None = None
        self.find_error: Exception | None = None
        self.aggregate_calls = 0
        self.find_calls = 0

    def find(
        self, query: dict[str, Any], projection: dict[str, Any] | None = None
    ) -> FakeCursor:
        self.find_calls += 1
        if self.find_error is not None:
            raise self.find_error
        matched = [document for document in self.documents if _matches(document, query)]
        if projection:
            include = {key for key, flag in projection.items() if flag}
            matched = [
                {key: value for key, value in document.items() if key in include}
                for document in matched
            ]
        return FakeCursor(matched)

    async def aggregate(self, pipeline: list[dict[str, Any]]) -> FakeCursor:
        self.aggregate_calls += 1
        if self.aggregate_error is not None:
            raise self.aggregate_error
        documents = list(self.documents)
        for stage in pipeline:
            if "$match" in stage:
                documents = [d for d in documents if _matches(d, stage["$match"])]
            elif "$group" in stage:
                documents = _group(documents, stage["$group"])
            elif "$sort" in stage:
                documents = _sort(documents, stage["$sort"])
            else:  # pragma: no cover - unexpected stage
                raise AssertionError(f"unsupported stage {stage}")
        return FakeCursor(documents)


def _group(
    documents: list[dict[str, Any]], spec: dict[str, Any]
) -> list[dict[str, Any]]:
    id_expr = spec.get("_id")
    buckets: dict[Any, list[dict[str, Any]]] = {}
    for document in documents:
        if id_expr is None:
            key: Any = None
        elif isinstance(id_expr, str) and id_expr.startswith("$"):
            key = _get(document, id_expr[1:])
        elif isinstance(id_expr, dict):
            key = tuple(_get(document, value[1:]) for value in id_expr.values())
        else:
            key = id_expr
        buckets.setdefault(key, []).append(document)

    result: list[dict[str, Any]] = []
    for key, group_documents in buckets.items():
        out: dict[str, Any] = {"_id": key}
        for field, accumulator in spec.items():
            if field == "_id":
                continue
            if not isinstance(accumulator, dict):
                out[field] = accumulator
                continue
            for operator, operand in accumulator.items():
                if operator == "$sum":
                    if operand == 1:
                        out[field] = len(group_documents)
                    elif isinstance(operand, str) and operand.startswith("$"):
                        values = [
                            value
                            for value in (
                                _get(doc, operand[1:]) for doc in group_documents
                            )
                            if isinstance(value, (int, float))
                            and not isinstance(value, bool)
                        ]
                        out[field] = sum(values)
                    else:
                        out[field] = operand * len(group_documents)
                elif operator == "$min":
                    present = [
                        value
                        for value in (_get(doc, operand[1:]) for doc in group_documents)
                        if value is not None
                    ]
                    out[field] = min(present) if present else None
                elif operator == "$max":
                    present = [
                        value
                        for value in (_get(doc, operand[1:]) for doc in group_documents)
                        if value is not None
                    ]
                    out[field] = max(present) if present else None
                else:  # pragma: no cover
                    raise AssertionError(f"unsupported accumulator {operator}")
        result.append(out)
    return result


def _sort(
    documents: list[dict[str, Any]], spec: dict[str, Any]
) -> list[dict[str, Any]]:
    result = list(documents)
    for field, direction in reversed(list(spec.items())):
        result.sort(
            key=lambda document: (
                _get(document, field) is None,
                _get(document, field),
            ),
            reverse=direction < 0,
        )
    return result


class FakeAnalyticsDatabase:
    def __init__(
        self,
        *,
        statistics: list[dict[str, Any]] | None = None,
        matches: list[dict[str, Any]] | None = None,
    ) -> None:
        self.player_statistics = FakeAnalyticsCollection(statistics)
        self.matches = FakeAnalyticsCollection(matches)

    def __getitem__(self, name: str) -> FakeAnalyticsCollection:
        if name == "player_statistics":
            return self.player_statistics
        if name == "matches":
            return self.matches
        raise AssertionError(f"unexpected collection {name}")


def yearly_row(
    player_id: str,
    format_name: str,
    year: int,
    *,
    super_over: bool = False,
    **metrics: Any,
) -> dict[str, Any]:
    """Build a yearly statistics document with sensible defaults."""
    row = {
        "player_id": player_id,
        "source_table": "player_yearly_statistics",
        "format": format_name,
        "year": year,
        "super_over": super_over,
        "matches": 1,
        "batting_runs": 0,
        "batting_runs_complete": True,
        "batting_outs": 0,
        "batting_balls_faced": 0,
        "batting_balls_faced_complete": True,
        "bowling_runs_conceded": 0,
        "bowling_runs_conceded_complete": True,
        "bowling_wickets": 0,
        "bowling_wickets_complete": True,
        "bowling_legal_balls": 0,
        "bowling_legal_balls_complete": True,
    }
    row.update(metrics)
    return row


def match_row(
    match_id: str,
    format_name: str,
    first_date: str,
    *,
    dates: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "match_id": match_id,
        "format": format_name,
        "dates": dates or [first_date],
    }
