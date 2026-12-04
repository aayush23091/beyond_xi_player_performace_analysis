"""Normalize Cricsheet JSON match files into reproducible Parquet datasets."""

from __future__ import annotations

import argparse
import json
import logging
import math
import os
import shutil
import sys
import tempfile
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FORMATS = ("test", "odi", "t20i")
DEFAULT_INPUT = PROJECT_ROOT / "src" / "data" / "raw"
DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "processed" / "cricsheet"
BATCH_SIZE = 10_000

COMMON_FIELDS = [
    ("match_id", pa.string()),
    ("format", pa.string()),
    ("data_version", pa.string()),
    ("revision", pa.int64()),
    ("source_filename", pa.string()),
]

TABLE_SCHEMAS: dict[str, pa.Schema] = {
    "matches": pa.schema(
        [
            *COMMON_FIELDS,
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
    ),
    "match_players": pa.schema(
        [
            *COMMON_FIELDS,
            ("team_id", pa.string()),
            ("team_name", pa.string()),
            ("player_id", pa.string()),
            ("player_name", pa.string()),
            ("lineup_order", pa.int64()),
        ]
    ),
    "innings": pa.schema(
        [
            *COMMON_FIELDS,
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
    ),
    "overs": pa.schema(
        [
            *COMMON_FIELDS,
            ("innings_order", pa.int64()),
            ("over_order", pa.int64()),
            ("over_number", pa.int64()),
            ("over_number_source_json", pa.string()),
            ("delivery_count", pa.int64()),
            ("legal_delivery_count", pa.int64()),
            ("over_complete", pa.bool_()),
        ]
    ),
    "deliveries": pa.schema(
        [
            *COMMON_FIELDS,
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
    ),
    "delivery_extras": pa.schema(
        [
            *COMMON_FIELDS,
            ("innings_order", pa.int64()),
            ("over_order", pa.int64()),
            ("over_number", pa.int64()),
            ("delivery_order_in_over", pa.int64()),
            ("delivery_order_in_innings", pa.int64()),
            ("extra_order", pa.int64()),
            ("extra_type", pa.string()),
            ("runs", pa.int64()),
            ("source_value_json", pa.string()),
        ]
    ),
    "wickets": pa.schema(
        [
            *COMMON_FIELDS,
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
    ),
    "wicket_fielders": pa.schema(
        [
            *COMMON_FIELDS,
            ("innings_order", pa.int64()),
            ("over_order", pa.int64()),
            ("over_number", pa.int64()),
            ("delivery_order_in_over", pa.int64()),
            ("delivery_order_in_innings", pa.int64()),
            ("wicket_order", pa.int64()),
            ("fielder_order", pa.int64()),
            ("fielder_id", pa.string()),
            ("fielder_name", pa.string()),
            ("source_fielder_json", pa.string()),
        ]
    ),
}

ENTITY_SCHEMAS = {
    "teams": pa.schema(
        [
            ("team_id", pa.string()),
            ("team_name", pa.string()),
        ]
    ),
    "players": pa.schema(
        [
            ("player_id", pa.string()),
            ("source_names", pa.list_(pa.string())),
        ]
    ),
}

BOWLER_CREDIT_DISMISSALS = {
    "bowled",
    "caught",
    "caught and bowled",
    "hit wicket",
    "lbw",
    "stumped",
}
NON_BOWLER_CREDIT_DISMISSALS = {
    "handled the ball",
    "hit the ball twice",
    "obstructing the field",
    "retired hurt",
    "retired not out",
    "retired out",
    "run out",
    "timed out",
}


class DataValidationError(ValueError):
    """Raised when a source record cannot be normalized without losing data."""


@dataclass
class NormalizedMatch:
    rows: dict[str, list[dict[str, Any]]]
    team_names: set[str]
    player_names_by_id: dict[str, set[str]]
    has_missing_annotations: bool
    has_t20i_overs_anomaly: bool


def _json_text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _mapping(value: Any, label: str, source: Path) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise DataValidationError(f"{source}: {label} must be a JSON object")
    return value


def _safe_int(value: Any, label: str, logger: logging.Logger) -> int | None:
    if value is None:
        return None
    if type(value) is int:
        return value
    logger.warning("Unexpected non-integer %s value %r; retained in source JSON", label, value)
    return None


def _safe_number(value: Any, label: str, logger: logging.Logger) -> float | None:
    if value is None:
        return None
    if type(value) in (int, float) and math.isfinite(value):
        return float(value)
    logger.warning("Unexpected non-numeric %s value %r; retained in source JSON", label, value)
    return None


def _safe_bool(value: Any, label: str, logger: logging.Logger) -> bool | None:
    if value is None:
        return None
    if type(value) is bool:
        return value
    logger.warning("Unexpected non-boolean %s value %r; retained in source JSON", label, value)
    return None


def _registry_id(name: Any, people: dict[str, Any], label: str, logger: logging.Logger) -> str | None:
    if not isinstance(name, str):
        logger.warning("Unexpected %s name %r; source value retained", label, name)
        return None
    identifier = people.get(name)
    if identifier is None:
        logger.warning("No Cricsheet registry identifier for %s %r", label, name)
        return None
    if not isinstance(identifier, str) or not identifier:
        logger.warning("Unexpected registry identifier for %s %r: %r", label, name, identifier)
        return None
    return identifier


def _source_common(
    match_id: str,
    format_name: str,
    data_version: Any,
    revision: int | None,
    source_filename: str,
) -> dict[str, Any]:
    return {
        "match_id": match_id,
        "format": format_name,
        "data_version": data_version if isinstance(data_version, str) else None,
        "revision": revision,
        "source_filename": source_filename,
    }


def normalize_match(
    payload: Any,
    format_name: str,
    source: Path,
    logger: logging.Logger | None = None,
) -> NormalizedMatch:
    """Normalize one Cricsheet match while keeping source values and ordering."""
    logger = logger or logging.getLogger(__name__)
    match = _mapping(payload, "match", source)
    metadata = _mapping(match.get("meta"), "meta", source)
    info = _mapping(match.get("info"), "info", source)
    innings_source = match.get("innings")
    if not isinstance(innings_source, list):
        raise DataValidationError(f"{source}: innings must be a JSON array")

    match_id = source.stem
    source_filename = source.name
    data_version = metadata.get("data_version")
    if not isinstance(data_version, str):
        logger.warning("%s: missing or unexpected meta.data_version", source_filename)
    revision = _safe_int(metadata.get("revision"), "meta.revision", logger)
    if revision is None:
        logger.warning("%s: missing or unexpected meta.revision", source_filename)
    common = _source_common(match_id, format_name, data_version, revision, source_filename)

    teams_value = info.get("teams", [])
    if not isinstance(teams_value, list) or any(not isinstance(team, str) for team in teams_value):
        logger.warning("%s: info.teams is missing or contains unexpected values", source_filename)
        team_names = [team for team in teams_value if isinstance(team, str)] if isinstance(teams_value, list) else []
    else:
        team_names = teams_value

    registry_value = info.get("registry", {})
    registry = registry_value if isinstance(registry_value, dict) else {}
    people_value = registry.get("people", {})
    people = people_value if isinstance(people_value, dict) else {}
    if not isinstance(people_value, dict):
        logger.warning("%s: info.registry.people is missing or malformed", source_filename)
    player_names_by_id: dict[str, set[str]] = {}
    for player_name, player_id in people.items():
        if isinstance(player_name, str) and isinstance(player_id, str) and player_id:
            player_names_by_id.setdefault(player_id, set()).add(player_name)
        else:
            logger.warning(
                "%s: unexpected player registry entry %r: %r",
                source_filename,
                player_name,
                player_id,
            )

    venue = info.get("venue")
    venues_value = registry.get("venues", {})
    venues = venues_value if isinstance(venues_value, dict) else {}
    venue_id = venues.get(venue) if isinstance(venue, str) else None
    if venue_id is not None and not isinstance(venue_id, str):
        logger.warning("%s: unexpected registry venue identifier %r", source_filename, venue_id)
        venue_id = None

    overs_limit = _safe_int(info.get("overs"), "info.overs", logger)
    balls_per_over = _safe_int(info.get("balls_per_over"), "info.balls_per_over", logger)
    anomaly = format_name == "t20i" and overs_limit == 50
    if anomaly:
        logger.warning(
            "%s: T20I source has info.overs=50; retaining source value unchanged",
            source_filename,
        )

    missing_annotations = info.get("missing")
    has_missing_annotations = "missing" in info
    match_row = {
        **common,
        "match_type": info.get("match_type") if isinstance(info.get("match_type"), str) else None,
        "created": metadata.get("created") if isinstance(metadata.get("created"), str) else None,
        "dates": info.get("dates") if isinstance(info.get("dates"), list) else None,
        "team_names": team_names,
        "gender": info.get("gender") if isinstance(info.get("gender"), str) else None,
        "venue": venue if isinstance(venue, str) else None,
        "venue_id": venue_id,
        "city": info.get("city") if isinstance(info.get("city"), str) else None,
        "balls_per_over": balls_per_over,
        "overs": overs_limit,
        "match_type_number": _safe_int(info.get("match_type_number"), "info.match_type_number", logger),
        "innings_count": len(innings_source),
        "missing_annotations_json": (
            _json_text(missing_annotations) if has_missing_annotations else None
        ),
        "source_info_json": _json_text(info),
        "source_meta_json": _json_text(metadata),
    }
    rows: dict[str, list[dict[str, Any]]] = {
        "matches": [match_row],
        "match_players": [],
        "innings": [],
        "overs": [],
        "deliveries": [],
        "delivery_extras": [],
        "wickets": [],
        "wicket_fielders": [],
    }

    lineups = info.get("players")
    if not isinstance(lineups, dict):
        logger.warning("%s: info.players is missing or malformed; no lineup rows emitted", source_filename)
    else:
        lineup_teams = list(team_names) + [
            team_name for team_name in lineups if team_name not in team_names
        ]
        for team_name in lineup_teams:
            if team_name not in team_names:
                logger.warning(
                    "%s: roster team %r is not listed in info.teams; retaining it",
                    source_filename,
                    team_name,
                )
            player_names = lineups.get(team_name, [])
            if not isinstance(player_names, list):
                logger.warning(
                    "%s: lineup for %r is not an array; lineup rows omitted",
                    source_filename,
                    team_name,
                )
                continue
            for lineup_order, player_name in enumerate(player_names):
                player_id = _registry_id(player_name, people, "player", logger)
                rows["match_players"].append(
                    {
                        **common,
                        "team_id": team_name,
                        "team_name": team_name,
                        "player_id": player_id,
                        "player_name": player_name if isinstance(player_name, str) else None,
                        "lineup_order": lineup_order,
                    }
                )

    team_names_set = set(team_names)
    if isinstance(lineups, dict):
        team_names_set.update(name for name in lineups if isinstance(name, str))
    for innings_order, innings_value in enumerate(innings_source):
        innings = _mapping(innings_value, f"innings[{innings_order}]", source)
        batting_team = innings.get("team")
        if not isinstance(batting_team, str):
            logger.warning(
                "%s: innings %s has missing or unexpected team value %r",
                source_filename,
                innings_order,
                batting_team,
            )
            batting_team = None
        if batting_team:
            team_names_set.add(batting_team)
        target_value = innings.get("target")
        target = target_value if isinstance(target_value, dict) else {}
        penalty_value = innings.get("penalty_runs")
        penalty = penalty_value if isinstance(penalty_value, dict) else {}
        overs_value = innings.get("overs")
        if not isinstance(overs_value, list):
            raise DataValidationError(
                f"{source}: innings[{innings_order}].overs must be a JSON array"
            )
        annotations = {
            key: value
            for key, value in innings.items()
            if key != "overs"
        }
        rows["innings"].append(
            {
                **common,
                "innings_order": innings_order,
                "team_id": batting_team,
                "team_name": batting_team,
                "declared": _safe_bool(innings.get("declared"), "innings.declared", logger),
                "super_over": _safe_bool(innings.get("super_over"), "innings.super_over", logger),
                "target_runs": _safe_int(target.get("runs"), "innings.target.runs", logger),
                "target_overs": _safe_number(
                    target.get("overs"), "innings.target.overs", logger
                ),
                "penalty_runs_pre": _safe_int(
                    penalty.get("pre"), "innings.penalty_runs.pre", logger
                ),
                "penalty_runs_post": _safe_int(
                    penalty.get("post"), "innings.penalty_runs.post", logger
                ),
                "source_annotations_json": _json_text(annotations),
            }
        )

        legal_balls_in_innings = 0
        delivery_order_in_innings = 0
        for over_order, over_value in enumerate(overs_value):
            over = _mapping(over_value, f"innings[{innings_order}].overs[{over_order}]", source)
            deliveries = over.get("deliveries")
            if not isinstance(deliveries, list):
                raise DataValidationError(
                    f"{source}: innings[{innings_order}].overs[{over_order}].deliveries "
                    "must be a JSON array"
                )
            over_number = _safe_int(over.get("over"), "over number", logger)
            legal_balls_in_over = 0
            for delivery_order_in_over, delivery_value in enumerate(deliveries):
                delivery = _mapping(
                    delivery_value,
                    f"innings[{innings_order}].overs[{over_order}].deliveries"
                    f"[{delivery_order_in_over}]",
                    source,
                )
                runs = _mapping(
                    delivery.get("runs"),
                    f"innings[{innings_order}].overs[{over_order}].deliveries"
                    f"[{delivery_order_in_over}].runs",
                    source,
                )
                extras_value = delivery.get("extras")
                extras = extras_value if isinstance(extras_value, dict) else None
                if "extras" in delivery and not isinstance(extras_value, dict):
                    logger.warning("%s: delivery extras are not an object", source_filename)
                if extras is None:
                    legal_delivery = None if "extras" in delivery else True
                else:
                    legal_delivery = not ("wides" in extras or "noballs" in extras)

                legal_ball_number_in_over = None
                legal_ball_number_in_innings = None
                if legal_delivery is True:
                    legal_balls_in_over += 1
                    legal_balls_in_innings += 1
                    legal_ball_number_in_over = legal_balls_in_over
                    legal_ball_number_in_innings = legal_balls_in_innings

                batter = delivery.get("batter")
                bowler = delivery.get("bowler")
                non_striker = delivery.get("non_striker")
                batter_id = _registry_id(batter, people, "batter", logger)
                bowler_id = _registry_id(bowler, people, "bowler", logger)
                non_striker_id = _registry_id(non_striker, people, "non-striker", logger)
                extras_json = _json_text(extras_value) if "extras" in delivery else None
                wickets_value = delivery.get("wickets")
                wickets_json = _json_text(wickets_value) if "wickets" in delivery else None
                additional = {
                    key: value
                    for key, value in delivery.items()
                    if key
                    not in {
                        "actual_delivery",
                        "batter",
                        "bowler",
                        "extras",
                        "non_striker",
                        "runs",
                        "wickets",
                    }
                }
                for source_field, normalized_value in (
                    ("actual_delivery", delivery.get("actual_delivery")),
                    ("batter", batter),
                    ("bowler", bowler),
                    ("non_striker", non_striker),
                ):
                    if source_field in delivery and not isinstance(normalized_value, str):
                        additional[source_field] = normalized_value
                rows["deliveries"].append(
                    {
                        **common,
                        "innings_order": innings_order,
                        "over_order": over_order,
                        "over_number": over_number,
                        "delivery_order_in_over": delivery_order_in_over,
                        "delivery_order_in_innings": delivery_order_in_innings,
                        "actual_delivery": (
                            delivery.get("actual_delivery")
                            if isinstance(delivery.get("actual_delivery"), str)
                            else None
                        ),
                        "batter_id": batter_id,
                        "batter": batter if isinstance(batter, str) else None,
                        "bowler_id": bowler_id,
                        "bowler": bowler if isinstance(bowler, str) else None,
                        "non_striker_id": non_striker_id,
                        "non_striker": non_striker if isinstance(non_striker, str) else None,
                        "batter_runs": _safe_int(runs.get("batter"), "runs.batter", logger),
                        "extras_runs": _safe_int(runs.get("extras"), "runs.extras", logger),
                        "total_runs": _safe_int(runs.get("total"), "runs.total", logger),
                        "runs_json": _json_text(runs),
                        "legal_delivery": legal_delivery,
                        "legal_ball_number_in_over": legal_ball_number_in_over,
                        "legal_ball_number_in_innings": legal_ball_number_in_innings,
                        "extras_json": extras_json,
                        "wickets_json": wickets_json,
                        "additional_fields_json": _json_text(additional) if additional else None,
                    }
                )

                if extras is not None:
                    for extra_order, (extra_type, extra_runs) in enumerate(extras.items()):
                        rows["delivery_extras"].append(
                            {
                                **common,
                                "innings_order": innings_order,
                                "over_order": over_order,
                                "over_number": over_number,
                                "delivery_order_in_over": delivery_order_in_over,
                                "delivery_order_in_innings": delivery_order_in_innings,
                                "extra_order": extra_order,
                                "extra_type": (
                                    extra_type if isinstance(extra_type, str) else str(extra_type)
                                ),
                                "runs": _safe_int(extra_runs, f"extras.{extra_type}", logger),
                                "source_value_json": _json_text(extra_runs),
                            }
                        )

                wickets = delivery.get("wickets", [])
                if not isinstance(wickets, list):
                    logger.warning("%s: delivery wickets are not an array", source_filename)
                    wickets = []
                for wicket_order, wicket_value in enumerate(wickets):
                    wicket = _mapping(
                        wicket_value,
                        f"innings[{innings_order}].overs[{over_order}].deliveries"
                        f"[{delivery_order_in_over}].wickets[{wicket_order}]",
                        source,
                    )
                    kind = wicket.get("kind")
                    if isinstance(kind, str) and kind in BOWLER_CREDIT_DISMISSALS:
                        bowler_credited: bool | None = True
                    elif isinstance(kind, str) and kind in NON_BOWLER_CREDIT_DISMISSALS:
                        bowler_credited = False
                    else:
                        bowler_credited = None
                        logger.warning(
                            "%s: unrecognized dismissal kind %r; bowler credit left null",
                            source_filename,
                            kind,
                        )
                    player_out = wicket.get("player_out")
                    fielders_present = "fielders" in wicket
                    fielders_value = wicket.get("fielders")
                    rows["wickets"].append(
                        {
                            **common,
                            "innings_order": innings_order,
                            "over_order": over_order,
                            "over_number": over_number,
                            "delivery_order_in_over": delivery_order_in_over,
                            "delivery_order_in_innings": delivery_order_in_innings,
                            "wicket_order": wicket_order,
                            "kind": kind if isinstance(kind, str) else None,
                            "player_out_id": _registry_id(
                                player_out, people, "dismissed player", logger
                            ),
                            "player_out": player_out if isinstance(player_out, str) else None,
                            "bowler_credited": bowler_credited,
                            "fielders_present": fielders_present,
                            "fielders_json": (
                                _json_text(fielders_value) if fielders_present else None
                            ),
                            "source_wicket_json": _json_text(wicket),
                        }
                    )
                    if fielders_value is None:
                        fielder_values: list[Any] = []
                    elif isinstance(fielders_value, list):
                        fielder_values = fielders_value
                    else:
                        logger.warning("%s: wicket fielders are not an array", source_filename)
                        fielder_values = []
                    for fielder_order, fielder_value in enumerate(fielder_values):
                        if isinstance(fielder_value, dict):
                            fielder_name = fielder_value.get("name")
                        elif isinstance(fielder_value, str):
                            fielder_name = fielder_value
                        else:
                            fielder_name = None
                            logger.warning(
                                "%s: unexpected wicket fielder value %r",
                                source_filename,
                                fielder_value,
                            )
                        rows["wicket_fielders"].append(
                            {
                                **common,
                                "innings_order": innings_order,
                                "over_order": over_order,
                                "over_number": over_number,
                                "delivery_order_in_over": delivery_order_in_over,
                                "delivery_order_in_innings": delivery_order_in_innings,
                                "wicket_order": wicket_order,
                                "fielder_order": fielder_order,
                                "fielder_id": _registry_id(
                                    fielder_name, people, "fielder", logger
                                )
                                if fielder_name is not None
                                else None,
                                "fielder_name": (
                                    fielder_name if isinstance(fielder_name, str) else None
                                ),
                                "source_fielder_json": _json_text(fielder_value),
                            }
                        )
                delivery_order_in_innings += 1

            over_complete = (
                legal_balls_in_over == balls_per_over
                if balls_per_over is not None and balls_per_over > 0
                else None
            )
            rows["overs"].append(
                {
                    **common,
                    "innings_order": innings_order,
                    "over_order": over_order,
                    "over_number": over_number,
                    "over_number_source_json": (
                        _json_text(over["over"]) if "over" in over else None
                    ),
                    "delivery_count": len(deliveries),
                    "legal_delivery_count": legal_balls_in_over,
                    "over_complete": over_complete,
                }
            )

    return NormalizedMatch(
        rows=rows,
        team_names=team_names_set,
        player_names_by_id=player_names_by_id,
        has_missing_annotations=has_missing_annotations,
        has_t20i_overs_anomaly=anomaly,
    )


class ParquetSink:
    def __init__(
        self,
        root: Path,
        table_name: str,
        format_name: str,
        schema: pa.Schema,
        batch_size: int,
    ) -> None:
        self.path = root / table_name / f"format={format_name}" / "part-00000.parquet"
        self.schema = schema
        self.batch_size = batch_size
        self.rows: list[dict[str, Any]] = []
        self.writer: pq.ParquetWriter | None = None
        self.row_count = 0

    def append(self, rows: list[dict[str, Any]]) -> None:
        self.rows.extend(rows)
        if len(self.rows) >= self.batch_size:
            self.flush()

    def flush(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.writer is None:
            self.writer = pq.ParquetWriter(
                self.path,
                self.schema,
                compression="zstd",
                use_dictionary=True,
            )
        table = pa.Table.from_pylist(self.rows, schema=self.schema)
        self.writer.write_table(table, row_group_size=self.batch_size)
        self.row_count += table.num_rows
        self.rows.clear()

    def close(self) -> None:
        if self.rows:
            self.flush()
        if self.writer is not None:
            self.writer.close()
        else:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            pq.write_table(pa.Table.from_pylist([], schema=self.schema), self.path)

    def abort(self) -> None:
        if self.writer is not None:
            self.writer.close()


def _write_entity_table(path: Path, schema: pa.Schema, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    table = pa.Table.from_pylist(rows, schema=schema)
    pq.write_table(table, path, compression="zstd", use_dictionary=True)


def _setup_logger(log_path: Path) -> logging.Logger:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("cricsheet_ingestion")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    for handler in logger.handlers[:]:
        handler.close()
        logger.removeHandler(handler)
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    console = logging.StreamHandler()
    console.setFormatter(formatter)
    file_handler = logging.FileHandler(log_path, mode="w", encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(console)
    logger.addHandler(file_handler)
    return logger


def _close_logger(logger: logging.Logger) -> None:
    for handler in logger.handlers[:]:
        handler.flush()
        handler.close()
        logger.removeHandler(handler)


def _replace_output(stage: Path, output: Path, logger: logging.Logger) -> None:
    backup = output.with_name(f"{output.name}.backup-{os.getpid()}")
    had_output = output.exists()
    if backup.exists():
        raise OSError(f"Refusing to overwrite existing ingestion backup: {backup}")
    backup_ready = False
    try:
        if had_output:
            if not output.is_dir():
                raise NotADirectoryError(f"Output path is not a directory: {output}")
            shutil.copytree(output, backup)
            backup_ready = True
        output.mkdir(parents=True, exist_ok=True)
        stage_files = sorted(
            (path for path in stage.rglob("*") if path.is_file()),
            key=lambda path: (path.name == "ingestion_summary.json", str(path)),
        )
        expected_paths = {path.relative_to(stage) for path in stage_files}
        for source_file in stage_files:
            destination = output / source_file.relative_to(stage)
            destination.parent.mkdir(parents=True, exist_ok=True)
            os.replace(source_file, destination)

        for existing_file in output.rglob("*"):
            if existing_file.is_file() and existing_file.relative_to(output) not in expected_paths:
                existing_file.unlink()
        for directory in sorted(
            (path for path in output.rglob("*") if path.is_dir()),
            key=lambda path: len(path.parts),
            reverse=True,
        ):
            if not any(directory.iterdir()):
                directory.rmdir()
    except OSError:
        if had_output and backup_ready:
            shutil.rmtree(output, ignore_errors=True)
            shutil.copytree(backup, output)
        elif had_output and backup.exists():
            shutil.rmtree(backup, ignore_errors=True)
        elif not had_output and output.exists():
            shutil.rmtree(output, ignore_errors=True)
        raise
    if backup.exists():
        try:
            shutil.rmtree(backup)
        except OSError as error:
            logger.warning("New output committed, but could not remove old backup %s: %s", backup, error)


def run_ingestion(
    input_root: Path = DEFAULT_INPUT,
    output_dir: Path = DEFAULT_OUTPUT,
    batch_size: int = BATCH_SIZE,
) -> dict[str, Any]:
    """Read each source JSON once and atomically replace the managed output."""
    input_root = input_root.resolve()
    output_dir = output_dir.resolve()
    if batch_size < 1:
        raise ValueError("batch_size must be greater than zero")
    if (
        output_dir == input_root
        or input_root in output_dir.parents
        or output_dir in input_root.parents
    ):
        raise ValueError("Input and output paths must not overlap; raw source files are read-only")
    for format_name in FORMATS:
        if not (input_root / format_name).is_dir():
            raise FileNotFoundError(f"Missing Cricsheet format directory: {input_root / format_name}")

    files_by_format = {
        format_name: sorted((input_root / format_name).glob("*.json"))
        for format_name in FORMATS
    }
    total_files = sum(len(files) for files in files_by_format.values())
    if total_files == 0:
        raise ValueError(f"No JSON match files found under {input_root}")

    output_dir.parent.mkdir(parents=True, exist_ok=True)
    logger = _setup_logger(output_dir.parent / f"{output_dir.name}.log")
    logger.info("Starting ingestion of %s JSON files from %s", total_files, input_root)
    stage = Path(tempfile.mkdtemp(prefix=f".{output_dir.name}.tmp-", dir=output_dir.parent))

    sinks = {
        (table, format_name): ParquetSink(
            stage, table, format_name, schema, batch_size
        )
        for format_name in FORMATS
        for table, schema in TABLE_SCHEMAS.items()
    }
    processed_files = 0
    invalid_files = 0
    missing_annotation_matches = 0
    anomaly_matches = 0
    team_names: set[str] = set()
    player_names_by_id: dict[str, set[str]] = {}
    committed = False

    try:
        for format_name in FORMATS:
            for source in files_by_format[format_name]:
                try:
                    with source.open("r", encoding="utf-8") as stream:
                        payload = json.load(stream)
                    normalized = normalize_match(payload, format_name, source, logger)
                except (OSError, UnicodeDecodeError, json.JSONDecodeError, DataValidationError) as error:
                    logger.error("Could not ingest %s: %s", source, error)
                    invalid_files += 1
                    continue

                for table_name, rows in normalized.rows.items():
                    sinks[(table_name, format_name)].append(rows)
                team_names.update(normalized.team_names)
                for player_id, names in normalized.player_names_by_id.items():
                    player_names_by_id.setdefault(player_id, set()).update(names)
                missing_annotation_matches += normalized.has_missing_annotations
                anomaly_matches += normalized.has_t20i_overs_anomaly
                processed_files += 1
                if processed_files % 250 == 0 or processed_files == total_files:
                    logger.info("Processed %s/%s source files", processed_files, total_files)

        if invalid_files:
            raise DataValidationError(
                f"{invalid_files} source file(s) failed validation; previous output was not replaced"
            )

        for sink in sinks.values():
            sink.close()
        team_rows = [{"team_id": name, "team_name": name} for name in sorted(team_names)]
        player_rows = [
            {"player_id": player_id, "source_names": sorted(names)}
            for player_id, names in sorted(player_names_by_id.items())
        ]
        _write_entity_table(stage / "teams" / "part-00000.parquet", ENTITY_SCHEMAS["teams"], team_rows)
        _write_entity_table(
            stage / "players" / "part-00000.parquet", ENTITY_SCHEMAS["players"], player_rows
        )

        table_counts = {
            table: sum(
                sink.row_count
                for (sink_table, _), sink in sinks.items()
                if sink_table == table
            )
            for table in TABLE_SCHEMAS
        }
        table_counts["teams"] = len(team_rows)
        table_counts["players"] = len(player_rows)
        parquet_bytes_by_table: Counter[str] = Counter()
        for parquet_file in stage.rglob("*.parquet"):
            table_name = parquet_file.relative_to(stage).parts[0]
            parquet_bytes_by_table[table_name] += parquet_file.stat().st_size
        summary = {
            "pipeline_version": 1,
            "completed_at_utc": datetime.now(timezone.utc).isoformat(),
            "input_root": str(input_root),
            "formats": list(FORMATS),
            "source_files": processed_files,
            "tables": {
                table: {
                    "rows": table_counts[table],
                    "parquet_bytes": parquet_bytes_by_table[table],
                }
                for table in sorted(table_counts)
            },
            "parquet_bytes_total": sum(parquet_bytes_by_table.values()),
            "warnings": {
                "matches_with_missing_annotations": missing_annotation_matches,
                "t20i_info_overs_50_preserved": anomaly_matches,
            },
        }
        (stage / "ingestion_summary.json").write_text(
            json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        if missing_annotation_matches:
            logger.warning(
                "%s matches contain info.missing annotations; annotations were preserved",
                missing_annotation_matches,
            )
        if anomaly_matches != 11 and input_root == DEFAULT_INPUT.resolve():
            logger.warning(
                "Expected 11 T20I info.overs=50 metadata anomalies in the supplied dataset; found %s",
                anomaly_matches,
            )
        logger.info(
            "Validation summary: %s source matches with missing annotations; "
            "%s T20I info.overs=50 anomalies retained",
            missing_annotation_matches,
            anomaly_matches,
        )
        _replace_output(stage, output_dir, logger)
        committed = True
        logger.info(
            "Ingestion complete: %s matches; %s Parquet bytes written to %s",
            processed_files,
            summary["parquet_bytes_total"],
            output_dir,
        )
        summary["output_dir"] = str(output_dir)
        return summary
    finally:
        try:
            if not committed:
                for sink in sinks.values():
                    sink.abort()
            if stage.exists():
                shutil.rmtree(stage)
        finally:
            _close_logger(logger)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="Raw Cricsheet root")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Managed Parquet output")
    parser.add_argument("--batch-size", type=int, default=BATCH_SIZE, help="Parquet row batch size")
    args = parser.parse_args(argv)
    try:
        summary = run_ingestion(args.input, args.output, args.batch_size)
    except (OSError, ValueError, DataValidationError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    for table_name, details in summary["tables"].items():
        print(
            f"{table_name}: {details['rows']:,} rows, "
            f"{details['parquet_bytes']:,} Parquet bytes"
        )
    print(f"Total Parquet storage: {summary['parquet_bytes_total']:,} bytes")
    print(f"Output: {summary['output_dir']}")
    print(f"Warnings: {summary['warnings']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
