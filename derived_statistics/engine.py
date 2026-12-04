from __future__ import annotations

import argparse
import json
import logging
import os
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

import pyarrow as pa
import pyarrow.dataset as ds
import pyarrow.parquet as pq

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = PROJECT_ROOT / "data" / "processed" / "cricsheet"
DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "processed" / "statistics"
TABLE_NAMES = (
    "player_career_statistics",
    "player_format_statistics",
    "player_yearly_statistics",
    "player_opposition_statistics",
    "player_venue_statistics",
)
REQUIRED_TABLES = (
    "matches",
    "match_players",
    "innings",
    "overs",
    "deliveries",
    "delivery_extras",
    "wickets",
    "wicket_fielders",
)
EXCLUDED_BOWLER_EXTRAS = {"byes", "legbyes", "penalty"}
BOUNDARY_DISMISSALS = {
    "bowled",
    "caught",
    "caught and bowled",
    "hit wicket",
    "lbw",
    "stumped",
}

DIMENSION_SCHEMA = [
    ("player_id", pa.string()),
    ("format", pa.string()),
    ("year", pa.int64()),
    ("opposition", pa.string()),
    ("venue_id", pa.string()),
    ("venue", pa.string()),
    ("super_over", pa.bool_()),
]
METRIC_SCHEMA = [
    ("matches", pa.int64()),
    ("batting_innings", pa.int64()),
    ("batting_runs", pa.int64()),
    ("batting_runs_complete", pa.bool_()),
    ("batting_balls_faced", pa.int64()),
    ("batting_balls_faced_complete", pa.bool_()),
    ("batting_outs", pa.int64()),
    ("batting_not_outs", pa.int64()),
    ("batting_average", pa.float64()),
    ("batting_strike_rate", pa.float64()),
    ("batting_highest_score", pa.int64()),
    ("batting_fifties", pa.int64()),
    ("batting_hundreds", pa.int64()),
    ("batting_ducks", pa.int64()),
    ("batting_fours", pa.int64()),
    ("batting_sixes", pa.int64()),
    ("batting_boundaries_complete", pa.bool_()),
    ("bowling_innings", pa.int64()),
    ("bowling_legal_balls", pa.int64()),
    ("bowling_legal_balls_complete", pa.bool_()),
    ("bowling_runs_conceded", pa.int64()),
    ("bowling_runs_conceded_complete", pa.bool_()),
    ("bowling_wickets", pa.int64()),
    ("bowling_wickets_complete", pa.bool_()),
    ("bowling_unclassified_dismissals", pa.int64()),
    ("bowling_average", pa.float64()),
    ("bowling_economy_rate", pa.float64()),
    ("bowling_strike_rate", pa.float64()),
    ("bowling_maidens", pa.int64()),
    ("bowling_maidens_complete", pa.bool_()),
    ("fielding_innings", pa.int64()),
    ("fielding_dismissals", pa.int64()),
    ("fielding_catches", pa.int64()),
    ("fielding_run_outs", pa.int64()),
    ("fielding_stumpings", pa.int64()),
]
OUTPUT_SCHEMAS = {
    name: pa.schema([*(pa.field(field, dtype) for field, dtype in DIMENSION_SCHEMA),
                     *(pa.field(field, dtype) for field, dtype in METRIC_SCHEMA)])
    for name in TABLE_NAMES
}


def _delivery_key(row: Mapping[str, Any]) -> tuple[str, str, int, int]:
    return (
        str(row["format"]),
        str(row["match_id"]),
        int(row["innings_order"]),
        int(row["delivery_order_in_innings"]),
    )


def _innings_key(row: Mapping[str, Any]) -> tuple[str, str, int]:
    return str(row["format"]), str(row["match_id"]), int(row["innings_order"])


def _over_key(row: Mapping[str, Any]) -> tuple[str, str, int, int]:
    return (
        str(row["format"]),
        str(row["match_id"]),
        int(row["innings_order"]),
        int(row["over_order"]),
    )


def _json_object(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, str):
        return None
    try:
        decoded = json.loads(value)
    except (TypeError, ValueError):
        return None
    return decoded if isinstance(decoded, dict) else None


def _new_innings_player() -> dict[str, Any]:
    return {
        "batting_innings": False,
        "batting_runs": 0,
        "batting_runs_complete": True,
        "batting_balls_faced": 0,
        "batting_balls_faced_complete": True,
        "batting_out": False,
        "batting_fours": 0,
        "batting_sixes": 0,
        "batting_boundaries_complete": True,
        "batting_score_complete": True,
        "bowling_innings": False,
        "bowling_legal_balls": 0,
        "bowling_legal_balls_complete": True,
        "bowling_runs_conceded": 0,
        "bowling_runs_conceded_complete": True,
        "bowling_wickets": 0,
        "bowling_unclassified_dismissals": 0,
        "bowling_maidens": 0,
        "bowling_maidens_complete": True,
        "fielding_innings": False,
        "fielding_dismissals": 0,
        "fielding_catches": 0,
        "fielding_run_outs": 0,
        "fielding_stumpings": 0,
    }


def _new_aggregate() -> dict[str, Any]:
    values: dict[str, Any] = {
        "match_ids": set(),
        "batting_innings": 0,
        "batting_runs": 0,
        "batting_runs_complete": True,
        "batting_balls_faced": 0,
        "batting_balls_faced_complete": True,
        "batting_outs": 0,
        "batting_highest_score": None,
        "batting_highest_score_complete": True,
        "batting_fifties": 0,
        "batting_hundreds": 0,
        "batting_ducks": 0,
        "batting_milestones_complete": True,
        "batting_fours": 0,
        "batting_sixes": 0,
        "batting_boundaries_complete": True,
        "bowling_innings": 0,
        "bowling_legal_balls": 0,
        "bowling_legal_balls_complete": True,
        "bowling_runs_conceded": 0,
        "bowling_runs_conceded_complete": True,
        "bowling_wickets": 0,
        "bowling_wickets_complete": True,
        "bowling_unclassified_dismissals": 0,
        "bowling_maidens": 0,
        "bowling_maidens_complete": True,
        "fielding_innings": 0,
        "fielding_dismissals": 0,
        "fielding_catches": 0,
        "fielding_run_outs": 0,
        "fielding_stumpings": 0,
    }
    return values


def _get_player_innings(
    stats: dict[tuple[str, str, int, str, bool], dict[str, Any]],
    match_key: tuple[str, str],
    innings_order: int,
    player_id: str,
    is_super_over: bool,
) -> dict[str, Any]:
    key = (*match_key, innings_order, player_id, is_super_over)
    if key not in stats:
        stats[key] = _new_innings_player()
    return stats[key]


def _extra_values(row: Mapping[str, Any], by_delivery: Mapping[tuple, dict[str, int | None]]) -> dict[str, int | None] | None:
    key = _delivery_key(row)
    values = by_delivery.get(key)
    raw_extras = row.get("extras_json")
    if raw_extras is None:
        return values or {}
    decoded = _json_object(raw_extras)
    if decoded is None:
        return None
    if values is not None:
        return values
    return {str(name): value if isinstance(value, int) else None for name, value in decoded.items()}


def _bowler_runs_conceded(
    total_runs: Any, extra_values: Mapping[str, int | None] | None
) -> int | None:
    if not isinstance(total_runs, int) or extra_values is None:
        return None
    excluded = 0
    for extra_type in EXCLUDED_BOWLER_EXTRAS:
        if extra_type in extra_values:
            amount = extra_values[extra_type]
            if not isinstance(amount, int):
                return None
            excluded += amount
    return total_runs - excluded


def _add_delivery(
    row: Mapping[str, Any],
    innings_players: dict[tuple[str, str, int, str, bool], dict[str, Any]],
    over_players: dict[tuple[str, str, int, int, str], dict[str, Any]],
    over_bowlers: dict[tuple[str, str, int, int], set[str]],
    unknown_bowler_overs: set[tuple[str, str, int, int]],
    innings_context: Mapping[tuple[str, str, int], Mapping[str, Any]],
    extra_by_delivery: Mapping[tuple, dict[str, int | None]],
    wickets_by_delivery: Mapping[tuple, list[Mapping[str, Any]]],
    fielders_by_wicket: Mapping[tuple, list[Mapping[str, Any]]],
    warnings: Counter[str],
    source_totals: Counter[str],
    attributed_totals: Counter[str],
) -> None:
    format_name = str(row["format"])
    match_id = str(row["match_id"])
    match_key = (format_name, match_id)
    innings_order = int(row["innings_order"])
    innings_key = (*match_key, innings_order)
    context = innings_context[innings_key]
    is_super_over = context["super_over"]
    delivery_key = _delivery_key(row)
    over_key = _over_key(row)
    extra_values = _extra_values(row, extra_by_delivery)

    source_totals["deliveries"] += 1
    batter_runs = row.get("batter_runs")
    if isinstance(batter_runs, int):
        source_totals["batter_runs"] += batter_runs
    else:
        warnings["deliveries_missing_batter_runs"] += 1
    if row.get("legal_delivery") is True:
        source_totals["legal_balls"] += 1
    elif row.get("legal_delivery") is None:
        warnings["deliveries_unknown_legality"] += 1
    conceded_runs = _bowler_runs_conceded(row.get("total_runs"), extra_values)
    if conceded_runs is None:
        warnings["deliveries_unknown_bowler_runs"] += 1
    else:
        source_totals["bowler_runs_conceded"] += conceded_runs

    batter_id = row.get("batter_id")
    batter_record: dict[str, Any] | None = None
    if isinstance(batter_id, str):
        batter_record = _get_player_innings(
            innings_players, match_key, innings_order, batter_id, is_super_over
        )
        batter_record["batting_innings"] = True
        if isinstance(batter_runs, int):
            batter_record["batting_runs"] += batter_runs
            attributed_totals["batter_runs"] += batter_runs
        else:
            batter_record["batting_runs_complete"] = False
            batter_record["batting_score_complete"] = False
            batter_record["batting_boundaries_complete"] = False

        legal_delivery = row.get("legal_delivery")
        if legal_delivery is True:
            batter_record["batting_balls_faced"] += 1
        elif legal_delivery is False:
            extras_object = _json_object(row.get("extras_json"))
            if extras_object is not None:
                if "wides" not in extras_object:
                    batter_record["batting_balls_faced"] += 1
            elif row.get("extras_json") is None:
                batter_record["batting_balls_faced"] += 1
            else:
                batter_record["batting_balls_faced_complete"] = False
        else:
            extras_object = _json_object(row.get("extras_json"))
            if extras_object is not None:
                if "wides" not in extras_object:
                    batter_record["batting_balls_faced"] += 1
            elif row.get("extras_json") is None:
                batter_record["batting_balls_faced"] += 1
            else:
                batter_record["batting_balls_faced_complete"] = False

        if batter_runs in (4, 6):
            additional = _json_object(row.get("additional_fields_json"))
            if row.get("additional_fields_json") is not None and additional is None:
                batter_record["batting_boundaries_complete"] = False
            elif additional is None or additional.get("non_boundary") is not True:
                batter_record["batting_fours" if batter_runs == 4 else "batting_sixes"] += 1
    else:
        warnings["deliveries_missing_batter_id"] += 1

    bowler_id = row.get("bowler_id")
    bowler_record: dict[str, Any] | None = None
    if isinstance(bowler_id, str):
        bowler_record = _get_player_innings(
            innings_players, match_key, innings_order, bowler_id, is_super_over
        )
        bowler_record["bowling_innings"] = True
        over_player_key = (*over_key, bowler_id)
        over_state = over_players.setdefault(
            over_player_key,
            {"legal_balls": 0, "runs_conceded": 0, "runs_complete": True},
        )
        over_bowlers[over_key].add(bowler_id)

        if row.get("legal_delivery") is True:
            bowler_record["bowling_legal_balls"] += 1
            over_state["legal_balls"] += 1
            attributed_totals["legal_balls"] += 1
        elif row.get("legal_delivery") is None:
            bowler_record["bowling_legal_balls_complete"] = False
            over_state["legal_complete"] = False
        if conceded_runs is None:
            bowler_record["bowling_runs_conceded_complete"] = False
            over_state["runs_complete"] = False
        else:
            bowler_record["bowling_runs_conceded"] += conceded_runs
            over_state["runs_conceded"] += conceded_runs
            attributed_totals["bowler_runs_conceded"] += conceded_runs
    else:
        warnings["deliveries_missing_bowler_id"] += 1
        unknown_bowler_overs.add(over_key)

    non_striker_id = row.get("non_striker_id")
    if isinstance(non_striker_id, str):
        _get_player_innings(
            innings_players, match_key, innings_order, non_striker_id, is_super_over
        )["batting_innings"] = True
    else:
        warnings["deliveries_missing_non_striker_id"] += 1

    for wicket in wickets_by_delivery.get(delivery_key, []):
        dismissed_id = wicket.get("player_out_id")
        if isinstance(dismissed_id, str):
            dismissed = _get_player_innings(
                innings_players, match_key, innings_order, dismissed_id, is_super_over
            )
            dismissed["batting_innings"] = True
            dismissed["batting_out"] = True
            attributed_totals["dismissals"] += 1
        else:
            warnings["wickets_missing_player_out_id"] += 1

        if wicket.get("bowler_credited") is True:
            if bowler_record is not None:
                bowler_record["bowling_wickets"] += 1
                attributed_totals["bowler_credited_wickets"] += 1
            else:
                warnings["credited_wickets_missing_bowler_id"] += 1
        elif wicket.get("bowler_credited") is None:
            warnings["wickets_with_unclassified_bowler_credit"] += 1
            if bowler_record is not None:
                bowler_record["bowling_unclassified_dismissals"] += 1

        wicket_key = (*delivery_key, int(wicket["wicket_order"]))
        fielder_ids = {
            entry.get("fielder_id")
            for entry in fielders_by_wicket.get(wicket_key, [])
            if isinstance(entry.get("fielder_id"), str)
        }
        kind = wicket.get("kind")
        if kind == "caught and bowled" and isinstance(bowler_id, str):
            fielder_ids.add(bowler_id)
        if kind in {"caught", "caught and bowled", "run out", "stumped"} and not fielder_ids:
            warnings["fielding_dismissals_without_identified_fielder"] += 1
        for fielder_id in fielder_ids:
            fielder_record = _get_player_innings(
                innings_players, match_key, innings_order, fielder_id, is_super_over
            )
            fielder_record["fielding_innings"] = True
            fielder_record["fielding_dismissals"] += 1
            if kind in {"caught", "caught and bowled"}:
                fielder_record["fielding_catches"] += 1
            elif kind == "run out":
                fielder_record["fielding_run_outs"] += 1
            elif kind == "stumped":
                fielder_record["fielding_stumpings"] += 1
def _finalize_maidens(
    innings_players: dict[tuple[str, str, int, str, bool], dict[str, Any]],
    over_players: Mapping[tuple[str, str, int, int, str], Mapping[str, Any]],
    over_bowlers: Mapping[tuple[str, str, int, int], set[str]],
    unknown_bowler_overs: set[tuple[str, str, int, int]],
    over_rows: Mapping[tuple[str, str, int, int], Mapping[str, Any]],
    matches: Mapping[tuple[str, str], Mapping[str, Any]],
    innings_context: Mapping[tuple[str, str, int], Mapping[str, Any]],
) -> None:
    def player_record(
        over_key: tuple[str, str, int, int], player_id: str
    ) -> dict[str, Any] | None:
        context = innings_context.get(over_key[:3])
        if context is None:
            return None
        key = (*over_key[:3], player_id, context["super_over"])
        return innings_players.get(key)

    for over_key in unknown_bowler_overs:
        for bowler_id in over_bowlers.get(over_key, set()):
            record = player_record(over_key, bowler_id)
            if record is not None:
                record["bowling_maidens_complete"] = False

    for over_key, bowlers in over_bowlers.items():
        over_row = over_rows.get(over_key)
        if over_row is None:
            for bowler_id in bowlers:
                record = player_record(over_key, bowler_id)
                if record is not None:
                    record["bowling_maidens_complete"] = False
            continue
        has_unknown_delivery = over_key in unknown_bowler_overs or any(
            not over_players.get((*over_key, bowler), {}).get("legal_complete", True)
            for bowler in bowlers
        )
        is_complete = over_row.get("over_complete") is True and not has_unknown_delivery
        balls_per_over = matches[over_key[:2]].get("balls_per_over")
        if is_complete and len(bowlers) == 1 and isinstance(balls_per_over, int):
            bowler_id = next(iter(bowlers))
            state = over_players[(*over_key, bowler_id)]
            record = player_record(over_key, bowler_id)
            if record is not None:
                if state["legal_balls"] != balls_per_over or not state["runs_complete"]:
                    record["bowling_maidens_complete"] = False
                elif state["runs_conceded"] == 0:
                    record["bowling_maidens"] += 1
        elif (
            over_row.get("over_complete") is None
            or has_unknown_delivery
            or (over_row.get("over_complete") is True and not isinstance(balls_per_over, int))
        ):
            for bowler_id in bowlers:
                record = player_record(over_key, bowler_id)
                if record is not None:
                    record["bowling_maidens_complete"] = False


def _match_opposition(
    player_id: str,
    match_key: tuple[str, str],
    match_context: Mapping[tuple[str, str], Mapping[str, Any]],
    team_by_player_match: Mapping[tuple[str, str, str], str],
) -> str | None:
    own_team = team_by_player_match.get((*match_key, player_id))
    teams = match_context[match_key].get("team_names") or []
    if own_team is not None and len(teams) == 2 and own_team in teams:
        return teams[1] if teams[0] == own_team else teams[0]
    return None


def _dimension_records(
    player_id: str,
    match_key: tuple[str, str],
    is_super_over: bool,
    match_context: Mapping[tuple[str, str], Mapping[str, Any]],
    team_by_player_match: Mapping[tuple[str, str, str], str],
) -> dict[str, tuple[tuple, dict[str, Any]]]:
    context = match_context[match_key]
    format_name = match_key[0]
    opposition = _match_opposition(player_id, match_key, match_context, team_by_player_match)
    common = {
        "player_id": player_id,
        "year": context["year"],
        "opposition": opposition,
        "venue_id": context["venue_id"],
        "venue": context["venue"],
        "super_over": is_super_over,
    }
    records: dict[str, tuple[tuple, dict[str, Any]]] = {}
    records["player_career_statistics"] = (
        (player_id, is_super_over),
        {**common, "format": "all"},
    )
    records["player_format_statistics"] = (
        (player_id, format_name, is_super_over),
        {**common, "format": format_name},
    )
    records["player_yearly_statistics"] = (
        (player_id, format_name, context["year"], is_super_over),
        {**common, "format": format_name},
    )
    records["player_opposition_statistics"] = (
        (player_id, format_name, opposition, is_super_over),
        {**common, "format": format_name},
    )
    records["player_venue_statistics"] = (
        (player_id, format_name, context["venue_id"], context["venue"], is_super_over),
        {**common, "format": format_name},
    )
    return records


def _aggregate_player_innings(
    innings_players: Mapping[tuple[str, str, int, str, bool], Mapping[str, Any]],
    match_context: Mapping[tuple[str, str], Mapping[str, Any]],
    team_by_player_match: Mapping[tuple[str, str, str], str],
    warnings: Counter[str],
) -> dict[str, list[dict[str, Any]]]:
    aggregates: dict[str, dict[tuple, dict[str, Any]]] = {
        name: {} for name in TABLE_NAMES
    }

    for key, record in innings_players.items():
        format_name, match_id, _, player_id, is_super_over = key
        match_key = (format_name, match_id)
        dimensional_records = _dimension_records(
            player_id,
            match_key,
            is_super_over,
            match_context,
            team_by_player_match,
        )
        if dimensional_records["player_opposition_statistics"][1]["opposition"] is None:
            warnings["player_innings_without_reliable_opposition"] += 1

        for name, (group_key, _) in dimensional_records.items():
            aggregate = aggregates[name].setdefault(group_key, _new_aggregate())
            aggregate["match_ids"].add(match_id)
            if record["batting_innings"]:
                aggregate["batting_innings"] += 1
                if record["batting_runs_complete"]:
                    aggregate["batting_runs"] += record["batting_runs"]
                else:
                    aggregate["batting_runs_complete"] = False
                if record["batting_balls_faced_complete"]:
                    aggregate["batting_balls_faced"] += record["batting_balls_faced"]
                else:
                    aggregate["batting_balls_faced_complete"] = False
                if record["batting_out"]:
                    aggregate["batting_outs"] += 1
                if record["batting_score_complete"]:
                    score = record["batting_runs"]
                    previous = aggregate["batting_highest_score"]
                    aggregate["batting_highest_score"] = (
                        score if previous is None else max(previous, score)
                    )
                    if score >= 100:
                        aggregate["batting_hundreds"] += 1
                    elif score >= 50:
                        aggregate["batting_fifties"] += 1
                    if score == 0 and record["batting_out"]:
                        aggregate["batting_ducks"] += 1
                else:
                    aggregate["batting_highest_score_complete"] = False
                    aggregate["batting_milestones_complete"] = False
                if record["batting_boundaries_complete"]:
                    aggregate["batting_fours"] += record["batting_fours"]
                    aggregate["batting_sixes"] += record["batting_sixes"]
                else:
                    aggregate["batting_boundaries_complete"] = False

            if record["bowling_innings"]:
                aggregate["bowling_innings"] += 1
                if record["bowling_legal_balls_complete"]:
                    aggregate["bowling_legal_balls"] += record["bowling_legal_balls"]
                else:
                    aggregate["bowling_legal_balls_complete"] = False
                if record["bowling_runs_conceded_complete"]:
                    aggregate["bowling_runs_conceded"] += record["bowling_runs_conceded"]
                else:
                    aggregate["bowling_runs_conceded_complete"] = False
                aggregate["bowling_wickets"] += record["bowling_wickets"]
                aggregate["bowling_unclassified_dismissals"] += record[
                    "bowling_unclassified_dismissals"
                ]
                if record["bowling_unclassified_dismissals"]:
                    aggregate["bowling_wickets_complete"] = False
                if record["bowling_maidens_complete"]:
                    aggregate["bowling_maidens"] += record["bowling_maidens"]
                else:
                    aggregate["bowling_maidens_complete"] = False

            if record["fielding_innings"]:
                aggregate["fielding_innings"] += 1
                aggregate["fielding_dismissals"] += record["fielding_dismissals"]
                aggregate["fielding_catches"] += record["fielding_catches"]
                aggregate["fielding_run_outs"] += record["fielding_run_outs"]
                aggregate["fielding_stumpings"] += record["fielding_stumpings"]

    output: dict[str, list[dict[str, Any]]] = {}
    for name, groups in aggregates.items():
        rows: list[dict[str, Any]] = []
        for group_key, aggregate in groups.items():
            player_id = group_key[0]
            is_super_over = group_key[-1]
            match_ids = aggregate["match_ids"]
            output_row: dict[str, Any] = {
                "player_id": player_id,
                "year": None,
                "opposition": None,
                "venue_id": None,
                "venue": None,
                "super_over": is_super_over,
            }
            if name == "player_career_statistics":
                output_row["format"] = "all"
            elif name == "player_format_statistics":
                output_row["format"] = group_key[1]
            elif name == "player_yearly_statistics":
                output_row["format"] = group_key[1]
                output_row["year"] = group_key[2]
            elif name == "player_opposition_statistics":
                output_row["format"] = group_key[1]
                output_row["opposition"] = group_key[2]
            else:
                output_row["format"] = group_key[1]
                output_row["venue_id"] = group_key[2]
                output_row["venue"] = group_key[3]

            output_row["matches"] = len(match_ids)
            output_row["batting_innings"] = aggregate["batting_innings"]
            output_row["batting_runs"] = (
                aggregate["batting_runs"] if aggregate["batting_runs_complete"] else None
            )
            output_row["batting_runs_complete"] = aggregate["batting_runs_complete"]
            output_row["batting_balls_faced"] = (
                aggregate["batting_balls_faced"]
                if aggregate["batting_balls_faced_complete"]
                else None
            )
            output_row["batting_balls_faced_complete"] = aggregate[
                "batting_balls_faced_complete"
            ]
            output_row["batting_outs"] = aggregate["batting_outs"]
            output_row["batting_not_outs"] = max(
                aggregate["batting_innings"] - aggregate["batting_outs"], 0
            )
            output_row["batting_average"] = (
                aggregate["batting_runs"] / aggregate["batting_outs"]
                if aggregate["batting_runs_complete"] and aggregate["batting_outs"] > 0
                else None
            )
            balls_faced = output_row["batting_balls_faced"]
            output_row["batting_strike_rate"] = (
                aggregate["batting_runs"] * 100 / balls_faced
                if aggregate["batting_runs_complete"]
                and isinstance(balls_faced, int)
                and balls_faced > 0
                else None
            )
            output_row["batting_highest_score"] = (
                aggregate["batting_highest_score"]
                if aggregate["batting_highest_score_complete"]
                else None
            )
            output_row["batting_fifties"] = (
                aggregate["batting_fifties"] if aggregate["batting_milestones_complete"] else None
            )
            output_row["batting_hundreds"] = (
                aggregate["batting_hundreds"] if aggregate["batting_milestones_complete"] else None
            )
            output_row["batting_ducks"] = (
                aggregate["batting_ducks"] if aggregate["batting_milestones_complete"] else None
            )
            output_row["batting_fours"] = (
                aggregate["batting_fours"] if aggregate["batting_boundaries_complete"] else None
            )
            output_row["batting_sixes"] = (
                aggregate["batting_sixes"] if aggregate["batting_boundaries_complete"] else None
            )
            output_row["batting_boundaries_complete"] = aggregate[
                "batting_boundaries_complete"
            ]
            output_row["bowling_innings"] = aggregate["bowling_innings"]
            output_row["bowling_legal_balls"] = (
                aggregate["bowling_legal_balls"]
                if aggregate["bowling_legal_balls_complete"]
                else None
            )
            output_row["bowling_legal_balls_complete"] = aggregate[
                "bowling_legal_balls_complete"
            ]
            output_row["bowling_runs_conceded"] = (
                aggregate["bowling_runs_conceded"]
                if aggregate["bowling_runs_conceded_complete"]
                else None
            )
            output_row["bowling_runs_conceded_complete"] = aggregate[
                "bowling_runs_conceded_complete"
            ]
            output_row["bowling_wickets"] = (
                aggregate["bowling_wickets"]
                if aggregate["bowling_wickets_complete"]
                else None
            )
            output_row["bowling_wickets_complete"] = aggregate[
                "bowling_wickets_complete"
            ]
            output_row["bowling_unclassified_dismissals"] = aggregate[
                "bowling_unclassified_dismissals"
            ]
            runs_conceded = output_row["bowling_runs_conceded"]
            legal_balls = output_row["bowling_legal_balls"]
            wickets = aggregate["bowling_wickets"]
            output_row["bowling_average"] = (
                runs_conceded / wickets
                if isinstance(runs_conceded, int)
                and aggregate["bowling_wickets_complete"]
                and wickets > 0
                else None
            )
            output_row["bowling_economy_rate"] = (
                runs_conceded * 6 / legal_balls
                if isinstance(runs_conceded, int)
                and isinstance(legal_balls, int)
                and legal_balls > 0
                else None
            )
            output_row["bowling_strike_rate"] = (
                legal_balls / wickets
                if isinstance(legal_balls, int)
                and aggregate["bowling_wickets_complete"]
                and wickets > 0
                else None
            )
            output_row["bowling_maidens"] = (
                aggregate["bowling_maidens"]
                if aggregate["bowling_maidens_complete"]
                else None
            )
            output_row["bowling_maidens_complete"] = aggregate[
                "bowling_maidens_complete"
            ]
            for field in (
                "fielding_innings",
                "fielding_dismissals",
                "fielding_catches",
                "fielding_run_outs",
                "fielding_stumpings",
            ):
                output_row[field] = aggregate[field]
            rows.append(output_row)
        output[name] = rows
    return output


def calculate_statistics(
    tables: Mapping[str, Iterable[Mapping[str, Any]]],
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]:
    """Calculate five auditable player-statistics datasets from normalized rows."""
    missing = set(REQUIRED_TABLES) - set(tables)
    if missing:
        raise ValueError(f"Missing normalized tables: {', '.join(sorted(missing))}")

    warnings: Counter[str] = Counter()
    match_context: dict[tuple[str, str], dict[str, Any]] = {}
    for row in tables["matches"]:
        dates = row.get("dates")
        first_date = dates[0] if isinstance(dates, list) and dates else None
        try:
            year = int(str(first_date)[:4]) if first_date else None
            if year is not None and not (1000 <= year <= 9999):
                year = None
        except (TypeError, ValueError):
            year = None
        key = str(row["format"]), str(row["match_id"])
        match_context[key] = {
            "year": year,
            "venue_id": row.get("venue_id"),
            "venue": row.get("venue"),
            "team_names": row.get("team_names"),
            "balls_per_over": row.get("balls_per_over"),
        }
        if year is None:
            warnings["matches_missing_usable_date"] += 1
        if row.get("venue_id") is None and row.get("venue") is None:
            warnings["matches_missing_venue"] += 1

    innings_context: dict[tuple[str, str, int], dict[str, Any]] = {}
    for row in tables["innings"]:
        innings_context[_innings_key(row)] = {
            "super_over": row.get("super_over") is True,
            "team_id": row.get("team_id"),
        }

    team_by_player_match: dict[tuple[str, str, str], str] = {}
    ambiguous_player_teams: set[tuple[str, str, str]] = set()
    for row in tables["match_players"]:
        player_id = row.get("player_id")
        team_id = row.get("team_id")
        if isinstance(player_id, str) and isinstance(team_id, str):
            key = str(row["format"]), str(row["match_id"]), player_id
            if key in ambiguous_player_teams:
                continue
            previous = team_by_player_match.setdefault(key, team_id)
            if previous != team_id:
                warnings["players_with_multiple_roster_teams"] += 1
                del team_by_player_match[key]
                ambiguous_player_teams.add(key)

    extra_by_delivery: dict[tuple, dict[str, int | None]] = defaultdict(dict)
    extras_row_count = 0
    for row in tables["delivery_extras"]:
        extra_by_delivery[_delivery_key(row)][str(row["extra_type"])] = row.get("runs")
        extras_row_count += 1

    wickets_by_delivery: dict[tuple, list[Mapping[str, Any]]] = defaultdict(list)
    source_totals: Counter[str] = Counter()
    for row in tables["wickets"]:
        wickets_by_delivery[_delivery_key(row)].append(row)
        source_totals["wickets"] += 1
        if row.get("bowler_credited") is True:
            source_totals["bowler_credited_wickets"] += 1

    fielders_by_wicket: dict[tuple, list[Mapping[str, Any]]] = defaultdict(list)
    for row in tables["wicket_fielders"]:
        fielders_by_wicket[
            (*_delivery_key(row), int(row["wicket_order"]))
        ].append(row)
        if not isinstance(row.get("fielder_id"), str):
            warnings["wicket_fielders_missing_player_id"] += 1

    over_rows = {_over_key(row): row for row in tables["overs"]}
    innings_players: dict[tuple[str, str, int, str, bool], dict[str, Any]] = {}
    over_players: dict[tuple[str, str, int, int, str], dict[str, Any]] = {}
    over_bowlers: dict[tuple[str, str, int, int], set[str]] = defaultdict(set)
    unknown_bowler_overs: set[tuple[str, str, int, int]] = set()
    attributed_totals: Counter[str] = Counter()

    for row in tables["deliveries"]:
        _add_delivery(
            row,
            innings_players,
            over_players,
            over_bowlers,
            unknown_bowler_overs,
            innings_context,
            extra_by_delivery,
            wickets_by_delivery,
            fielders_by_wicket,
            warnings,
            source_totals,
            attributed_totals,
        )

    _finalize_maidens(
        innings_players,
        over_players,
        over_bowlers,
        unknown_bowler_overs,
        over_rows,
        match_context,
        innings_context,
    )
    result = _aggregate_player_innings(
        innings_players,
        match_context,
        team_by_player_match,
        warnings,
    )

    source_totals["extras_rows"] = extras_row_count
    reconciliation = {
        "deliveries": {
            "source": source_totals["deliveries"],
            "processed": source_totals["deliveries"],
            "passed": True,
        },
        "batter_runs": {
            "source_known": source_totals["batter_runs"],
            "attributed_known": attributed_totals["batter_runs"],
            "rows_without_player_id": warnings["deliveries_missing_batter_id"],
            "rows_without_runs": warnings["deliveries_missing_batter_runs"],
            "passed": (
                source_totals["batter_runs"] == attributed_totals["batter_runs"]
                and warnings["deliveries_missing_batter_id"] == 0
                and warnings["deliveries_missing_batter_runs"] == 0
            ),
        },
        "legal_balls": {
            "source_known": source_totals["legal_balls"],
            "attributed_known": attributed_totals["legal_balls"],
            "rows_without_bowler_id": warnings["deliveries_missing_bowler_id"],
            "rows_with_unknown_legality": warnings["deliveries_unknown_legality"],
            "passed": (
                source_totals["legal_balls"] == attributed_totals["legal_balls"]
                and warnings["deliveries_missing_bowler_id"] == 0
                and warnings["deliveries_unknown_legality"] == 0
            ),
        },
        "wickets": {
            "source_events": source_totals["wickets"],
            "attributed_dismissals": attributed_totals["dismissals"],
            "passed": (
                source_totals["wickets"] == attributed_totals["dismissals"]
                and warnings["wickets_missing_player_out_id"] == 0
            ),
        },
        "bowler_credited_wickets": {
            "source": source_totals["bowler_credited_wickets"],
            "attributed": attributed_totals["bowler_credited_wickets"],
            "passed": (
                source_totals["bowler_credited_wickets"]
                == attributed_totals["bowler_credited_wickets"]
                and warnings["credited_wickets_missing_bowler_id"] == 0
            ),
        },
        "bowler_runs_conceded": {
            "source_known": source_totals["bowler_runs_conceded"],
            "attributed_known": attributed_totals["bowler_runs_conceded"],
            "rows_without_bowler_id": warnings["deliveries_missing_bowler_id"],
            "rows_with_unknown_values": warnings["deliveries_unknown_bowler_runs"],
            "passed": (
                source_totals["bowler_runs_conceded"]
                == attributed_totals["bowler_runs_conceded"]
                and warnings["deliveries_missing_bowler_id"] == 0
                and warnings["deliveries_unknown_bowler_runs"] == 0
            ),
        },
        "row_counts": {
            "matches": len(match_context),
            "innings": len(innings_context),
            "extras": source_totals["extras_rows"],
            "wickets": source_totals["wickets"],
        },
    }
    return result, {
        "warnings": dict(sorted(warnings.items())),
        "reconciliation": reconciliation,
    }


def _iter_parquet_rows(path: Path, batch_size: int) -> Iterable[dict[str, Any]]:
    dataset = ds.dataset(path, format="parquet", partitioning="hive")
    for batch in dataset.scanner(batch_size=batch_size).to_batches():
        yield from batch.to_pylist()


def _read_small_table(path: Path) -> list[dict[str, Any]]:
    return ds.dataset(path, format="parquet", partitioning="hive").to_table().to_pylist()


def _write_outputs(output_root: Path, outputs: Mapping[str, list[dict[str, Any]]]) -> dict[str, int]:
    row_counts: dict[str, int] = {}
    output_root.mkdir(parents=True, exist_ok=True)
    for name in TABLE_NAMES:
        dataset_dir = output_root / name
        dataset_dir.mkdir(parents=True, exist_ok=True)
        destination = dataset_dir / "part-00000.parquet"
        temporary = dataset_dir / "part-00000.parquet.tmp"
        table = pa.Table.from_pylist(outputs[name], schema=OUTPUT_SCHEMAS[name])
        pq.write_table(table, temporary, compression="zstd")
        os.replace(temporary, destination)
        row_counts[name] = table.num_rows
    return row_counts


def run_statistics(
    input_root: Path = DEFAULT_INPUT,
    output_root: Path = DEFAULT_OUTPUT,
    *,
    batch_size: int = 100_000,
) -> dict[str, Any]:
    """Read normalized Parquet, build derived datasets, and publish a summary."""
    if batch_size <= 0:
        raise ValueError("batch_size must be greater than zero")
    input_root = Path(input_root)
    output_root = Path(output_root)
    manifest_path = input_root / "ingestion_summary.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Ingestion manifest not found: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_tables = manifest.get("tables", {})

    small_tables = {
        "matches": _read_small_table(input_root / "matches"),
        "match_players": _read_small_table(input_root / "match_players"),
        "innings": _read_small_table(input_root / "innings"),
        "overs": _read_small_table(input_root / "overs"),
        "delivery_extras": _read_small_table(input_root / "delivery_extras"),
        "wickets": _read_small_table(input_root / "wickets"),
        "wicket_fielders": _read_small_table(input_root / "wicket_fielders"),
    }
    tables: dict[str, Iterable[Mapping[str, Any]]] = {
        **small_tables,
        "deliveries": _iter_parquet_rows(input_root / "deliveries", batch_size),
    }
    counts = {name: len(rows) for name, rows in small_tables.items()}
    outputs, calculation = calculate_statistics(tables)
    counts["deliveries"] = calculation["reconciliation"]["deliveries"]["processed"]
    count_errors = {
        name: {"manifest": expected_tables[name].get("rows"), "observed": count}
        for name, count in counts.items()
        if name in expected_tables and expected_tables[name].get("rows") != count
    }
    if count_errors:
        raise ValueError(f"Normalized row counts differ from ingestion manifest: {count_errors}")
    output_counts = _write_outputs(output_root, outputs)
    checks = calculation["reconciliation"]
    passed_checks = all(
        check["passed"]
        for check in checks.values()
        if isinstance(check, dict) and "passed" in check
    )
    warnings = calculation["warnings"]
    summary = {
        "statistics_version": 1,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "input_root": str(input_root.resolve()),
        "output_root": str(output_root.resolve()),
        "source_manifest": str(manifest_path.resolve()),
        "source_files": manifest.get("source_files"),
        "input_rows": counts,
        "output_rows": output_counts,
        "warnings": warnings,
        "reconciliation": checks,
        "all_reconciliation_checks_passed": passed_checks,
        "errors": [],
        "error_count": 0,
        "home_away_splits": "not produced: normalized data has no reliable home-team field",
    }
    summary_path = output_root / "statistics_summary.json"
    temporary_summary = output_root / "statistics_summary.json.tmp"
    temporary_summary.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary_summary, summary_path)
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build derived Cricsheet player statistics")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--batch-size", type=int, default=100_000)
    args = parser.parse_args(argv)
    summary = run_statistics(args.input, args.output, batch_size=args.batch_size)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    for warning, count in summary["warnings"].items():
        logging.warning("%s: %s", warning, count)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
