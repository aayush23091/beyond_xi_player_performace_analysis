from __future__ import annotations

import argparse
import json
import logging
import math
import os
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import pyarrow as pa
import pyarrow.parquet as pq

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = PROJECT_ROOT / "data" / "processed" / "cricsheet"
DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "processed" / "prediction_features"
FORMAT_NAMES = ("test", "odi", "t20i")
OBSERVATION_KEY = ("format", "match_id", "innings_order", "player_id")

METADATA_COLUMNS = (
    "format",
    "match_id",
    "innings_order",
    "player_id",
    "match_start_date",
    "source_revision",
)
LABEL_COLUMNS = ("target_runs",)
PREDICTOR_COLUMNS = (
    "innings_number",
    "opposition_team_id",
    "venue_id",
    "venue_name",
    "prior_format_innings",
    "prior_format_runs",
    "prior_format_outs",
    "prior_format_balls_faced",
    "prior_runs_last_innings",
    "runs_mean_last_5",
    "runs_mean_last_10",
    "runs_stddev_last_5",
    "runs_variance_last_5",
    "runs_stddev_last_10",
    "runs_variance_last_10",
    "strike_rate_last_5",
    "strike_rate_last_10",
    "career_average_before",
    "career_strike_rate_before",
    "opposition_innings_before",
    "opposition_runs_mean_before",
    "venue_innings_before",
    "venue_runs_mean_before",
    "days_since_previous_same_format_innings",
)

OUTPUT_SCHEMA = pa.schema(
    [
        ("format", pa.string()),
        ("match_id", pa.string()),
        ("innings_order", pa.int64()),
        ("player_id", pa.string()),
        ("match_start_date", pa.date32()),
        ("innings_number", pa.int64()),
        ("opposition_team_id", pa.string()),
        ("venue_id", pa.string()),
        ("venue_name", pa.string()),
        ("source_revision", pa.int64()),
        ("target_runs", pa.int64()),
        ("prior_format_innings", pa.int64()),
        ("prior_format_runs", pa.int64()),
        ("prior_format_outs", pa.int64()),
        ("prior_format_balls_faced", pa.int64()),
        ("prior_runs_last_innings", pa.int64()),
        ("runs_mean_last_5", pa.float64()),
        ("runs_mean_last_10", pa.float64()),
        ("runs_stddev_last_5", pa.float64()),
        ("runs_variance_last_5", pa.float64()),
        ("runs_stddev_last_10", pa.float64()),
        ("runs_variance_last_10", pa.float64()),
        ("strike_rate_last_5", pa.float64()),
        ("strike_rate_last_10", pa.float64()),
        ("career_average_before", pa.float64()),
        ("career_strike_rate_before", pa.float64()),
        ("opposition_innings_before", pa.int64()),
        ("opposition_runs_mean_before", pa.float64()),
        ("venue_innings_before", pa.int64()),
        ("venue_runs_mean_before", pa.float64()),
        ("days_since_previous_same_format_innings", pa.int64()),
    ]
)

_OUT_DISMISSALS = {
    "bowled",
    "caught",
    "caught and bowled",
    "handled the ball",
    "hit the ball twice",
    "hit wicket",
    "lbw",
    "obstructing the field",
    "retired out",
    "run out",
    "stumped",
    "timed out",
}
_NON_OUT_DISMISSALS = {"retired hurt", "retired not out"}


def _parse_date(value: Any) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _source_dates(row: Mapping[str, Any]) -> tuple[date | None, date | None]:
    dates = row.get("dates")
    if not isinstance(dates, (list, tuple)) or not dates:
        return None, None
    parsed = [_parse_date(value) for value in dates]
    if any(value is None for value in parsed):
        return None, None
    return parsed[0], parsed[-1]


def _key(row: Mapping[str, Any]) -> tuple[str, str, int]:
    return str(row["format"]), str(row["match_id"]), int(row["innings_order"])


def _participant_key(
    format_name: str, match_id: str, innings_order: int, player_id: str
) -> tuple[str, str, int, str]:
    return format_name, match_id, innings_order, player_id


def _opposition(match: Mapping[str, Any], batting_team: Any) -> str | None:
    teams = match.get("team_names")
    if not isinstance(teams, (list, tuple)) or len(teams) != 2:
        return None
    if batting_team not in teams:
        return None
    opposition = teams[1] if teams[0] == batting_team else teams[0]
    return opposition if isinstance(opposition, str) else None


def _ball_faced(row: Mapping[str, Any]) -> bool | None:
    extras_raw = row.get("extras_json")
    if extras_raw is None:
        return True
    try:
        extras = json.loads(extras_raw)
    except (TypeError, json.JSONDecodeError):
        return None
    if not isinstance(extras, dict):
        return None
    return "wides" not in extras


def _append_exclusion(
    excluded: list[dict[str, Any]],
    counts: Counter[str],
    format_name: str,
    match_id: str,
    innings_order: int,
    player_id: str,
    reason: str,
) -> None:
    counts[reason] += 1
    excluded.append(
        {
            "format": format_name,
            "match_id": match_id,
            "innings_order": innings_order,
            "player_id": player_id,
            "reason": reason,
        }
    )


def build_format_features(
    format_name: str,
    matches: Iterable[Mapping[str, Any]],
    innings: Iterable[Mapping[str, Any]],
    deliveries: Iterable[Mapping[str, Any]],
    wickets: Iterable[Mapping[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Build deterministic observations and explicit exclusions for one format."""
    if format_name not in FORMAT_NAMES:
        raise ValueError(f"Unsupported format: {format_name}")

    match_rows = {
        (str(row.get("format", format_name)), str(row["match_id"])): row
        for row in matches
    }
    match_dates = {
        key: _source_dates(row) for key, row in match_rows.items()
    }
    innings_rows = {_key(row): row for row in innings}
    participant_data: dict[
        tuple[str, str, int, str], dict[str, Any]
    ] = {}

    def participant(key: tuple[str, str, int, str]) -> dict[str, Any]:
        return participant_data.setdefault(
            key,
            {
                "runs": 0,
                "runs_complete": True,
                "balls_faced": 0,
                "balls_complete": True,
                "out": False,
            },
        )

    for delivery in deliveries:
        raw_format = delivery.get("format", format_name)
        if raw_format != format_name:
            continue
        match_id = str(delivery["match_id"])
        innings_order = int(delivery["innings_order"])
        for field in ("batter_id", "non_striker_id"):
            player_id = delivery.get(field)
            if isinstance(player_id, str) and player_id:
                participant(
                    _participant_key(format_name, match_id, innings_order, player_id)
                )
        batter_id = delivery.get("batter_id")
        if isinstance(batter_id, str) and batter_id:
            record = participant(
                _participant_key(format_name, match_id, innings_order, batter_id)
            )
            runs = delivery.get("batter_runs")
            if isinstance(runs, int) and not isinstance(runs, bool):
                record["runs"] += runs
            else:
                record["runs_complete"] = False
            faced = _ball_faced(delivery)
            if faced is True:
                record["balls_faced"] += 1
            elif faced is None:
                record["balls_complete"] = False

    for wicket in wickets:
        if wicket.get("format", format_name) != format_name:
            continue
        player_id = wicket.get("player_out_id")
        if not isinstance(player_id, str) or not player_id:
            continue
        match_id = str(wicket["match_id"])
        innings_order = int(wicket["innings_order"])
        record = participant(
            _participant_key(format_name, match_id, innings_order, player_id)
        )
        kind = wicket.get("kind")
        if kind in _OUT_DISMISSALS:
            record["out"] = True
        elif kind not in _NON_OUT_DISMISSALS:
            logging.warning(
                "Unrecognized dismissal kind treated as not out: %r (%s, %s, %s)",
                kind,
                format_name,
                match_id,
                player_id,
            )

    excluded: list[dict[str, Any]] = []
    exclusion_counts: Counter[str] = Counter()
    eligible: dict[tuple[str, str, int, str], dict[str, Any]] = {}
    for key in sorted(participant_data):
        _, match_id, innings_order, player_id = key
        match_key = (format_name, match_id)
        innings_key = (format_name, match_id, innings_order)
        match = match_rows.get(match_key)
        inning = innings_rows.get(innings_key)
        if match is None:
            _append_exclusion(
                excluded, exclusion_counts, format_name, match_id, innings_order,
                player_id, "missing_match_metadata",
            )
            continue
        if match.get("gender") != "male":
            _append_exclusion(
                excluded, exclusion_counts, format_name, match_id, innings_order,
                player_id, "not_mens_match",
            )
            continue
        if inning is None:
            _append_exclusion(
                excluded, exclusion_counts, format_name, match_id, innings_order,
                player_id, "missing_innings_metadata",
            )
            continue
        if inning.get("super_over") is True:
            _append_exclusion(
                excluded, exclusion_counts, format_name, match_id, innings_order,
                player_id, "super_over",
            )
            continue
        start_date, end_date = match_dates[match_key]
        if start_date is None or end_date is None:
            _append_exclusion(
                excluded, exclusion_counts, format_name, match_id, innings_order,
                player_id, "missing_or_invalid_match_date",
            )
            continue
        record = participant_data[key]
        if not record["runs_complete"]:
            _append_exclusion(
                excluded, exclusion_counts, format_name, match_id, innings_order,
                player_id, "incomplete_batter_runs",
            )
            continue
        eligible[key] = {
            **record,
            "format": format_name,
            "match_id": match_id,
            "innings_order": innings_order,
            "player_id": player_id,
            "start_date": start_date,
            "end_date": end_date,
            "opposition": _opposition(match, inning.get("team_id")),
            "venue_id": match.get("venue_id"),
        }

    history_by_player: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for item in eligible.values():
        history_by_player[(format_name, item["player_id"])].append(item)
    for history in history_by_player.values():
        history.sort(
            key=lambda item: (
                item["end_date"],
                item["start_date"],
                item["match_id"],
                item["innings_order"],
            )
        )

    rows: list[dict[str, Any]] = []
    for key in sorted(eligible):
        current = eligible[key]
        history = [
            item
            for item in history_by_player[(format_name, current["player_id"])]
            if item["match_id"] != current["match_id"]
            and item["end_date"] < current["start_date"]
        ]
        runs = [item["runs"] for item in history]
        prior_balls = (
            sum(item["balls_faced"] for item in history)
            if all(item["balls_complete"] for item in history)
            else None
        )
        current_opposition = current["opposition"]
        opposition_history = (
            [
                item
                for item in history
                if current_opposition is not None
                and item["opposition"] == current_opposition
            ]
            if current_opposition is not None
            else []
        )
        current_venue = current["venue_id"]
        venue_history = (
            [
                item
                for item in history
                if current_venue is not None and item["venue_id"] == current_venue
            ]
            if current_venue is not None
            else []
        )

        def rolling_values(window_size: int) -> tuple[Any, ...]:
            if len(history) < window_size:
                return (None,) * 6
            window = history[-window_size:]
            window_runs = [item["runs"] for item in window]
            mean = sum(window_runs) / window_size
            variance = sum((value - mean) ** 2 for value in window_runs) / window_size
            balls = (
                sum(item["balls_faced"] for item in window)
                if all(item["balls_complete"] for item in window)
                else None
            )
            strike_rate = (
                100 * sum(window_runs) / balls
                if balls is not None and balls > 0
                else None
            )
            return mean, math.sqrt(variance), variance, strike_rate, balls, window

        rolling_5 = rolling_values(5)
        rolling_10 = rolling_values(10)
        latest = history[-1] if history else None
        days_since = (
            (current["start_date"] - latest["start_date"]).days
            if latest is not None
            else None
        )
        row = {
            "format": format_name,
            "match_id": current["match_id"],
            "innings_order": current["innings_order"],
            "player_id": current["player_id"],
            "match_start_date": current["start_date"],
            "innings_number": current["innings_order"] + 1,
            "opposition_team_id": current_opposition,
            "venue_id": current_venue,
            "venue_name": match_rows[(format_name, current["match_id"])].get("venue"),
            "source_revision": match_rows[(format_name, current["match_id"])].get(
                "revision"
            ),
            "target_runs": current["runs"],
            "prior_format_innings": len(history),
            "prior_format_runs": sum(runs),
            "prior_format_outs": sum(item["out"] for item in history),
            "prior_format_balls_faced": prior_balls,
            "prior_runs_last_innings": latest["runs"] if latest is not None else None,
            "runs_mean_last_5": rolling_5[0],
            "runs_mean_last_10": rolling_10[0],
            "runs_stddev_last_5": rolling_5[1],
            "runs_variance_last_5": rolling_5[2],
            "runs_stddev_last_10": rolling_10[1],
            "runs_variance_last_10": rolling_10[2],
            "strike_rate_last_5": rolling_5[3],
            "strike_rate_last_10": rolling_10[3],
            "career_average_before": (
                sum(runs) / sum(item["out"] for item in history)
                if any(item["out"] for item in history)
                else None
            ),
            "career_strike_rate_before": (
                100 * sum(runs) / prior_balls
                if prior_balls is not None and prior_balls > 0
                else None
            ),
            "opposition_innings_before": len(opposition_history),
            "opposition_runs_mean_before": (
                sum(item["runs"] for item in opposition_history)
                / len(opposition_history)
                if opposition_history
                else None
            ),
            "venue_innings_before": len(venue_history),
            "venue_runs_mean_before": (
                sum(item["runs"] for item in venue_history) / len(venue_history)
                if venue_history
                else None
            ),
            "days_since_previous_same_format_innings": days_since,
        }
        rows.append(row)

    _assert_unique_keys(rows)
    return rows, excluded


def _assert_unique_keys(rows: Sequence[Mapping[str, Any]]) -> None:
    keys = [tuple(row[column] for column in OBSERVATION_KEY) for row in rows]
    if len(keys) != len(set(keys)):
        raise AssertionError("Prediction observation key is not unique")


def _assert_no_target_predictors() -> None:
    if "target_runs" in PREDICTOR_COLUMNS:
        raise AssertionError("target_runs must not be a predictor")
    if set(LABEL_COLUMNS) & set(PREDICTOR_COLUMNS):
        raise AssertionError("Label columns must be disjoint from predictors")


def _read_rows(input_root: Path, table_name: str, format_name: str) -> list[dict[str, Any]]:
    files = sorted((input_root / table_name / f"format={format_name}").glob("*.parquet"))
    if not files:
        raise FileNotFoundError(
            f"No Parquet inputs for {table_name} format={format_name} under {input_root}"
        )
    rows: list[dict[str, Any]] = []
    for path in files:
        rows.extend(pq.read_table(path).to_pylist())
    return rows


def _verify_source_targets(
    rows: Sequence[Mapping[str, Any]], deliveries: Iterable[Mapping[str, Any]]
) -> int:
    selected = sorted(rows, key=lambda row: tuple(row[column] for column in OBSERVATION_KEY))
    if not selected:
        return 0
    sample_size = min(20, len(selected))
    sample_indexes = (
        sorted(
            {
                round(index * (len(selected) - 1) / (sample_size - 1))
                for index in range(sample_size)
            }
        )
        if sample_size > 1
        else [0]
    )
    sample = [selected[index] for index in sample_indexes]
    target_keys = {
        (
            row["format"],
            row["match_id"],
            row["innings_order"],
            row["player_id"],
        ): row
        for row in sample
    }
    independent_sums = {key: 0 for key in target_keys}
    for delivery in deliveries:
        key = (
            delivery.get("format"),
            delivery.get("match_id"),
            delivery.get("innings_order"),
            delivery.get("batter_id"),
        )
        if key not in target_keys:
            continue
        batter_runs = delivery.get("batter_runs")
        if not isinstance(batter_runs, int) or isinstance(batter_runs, bool):
            raise AssertionError(f"Selected source target has missing batter_runs: {key}")
        independent_sums[key] += batter_runs
    for key, row in target_keys.items():
        if row["target_runs"] != independent_sums[key]:
            raise AssertionError(
                f"Source delivery verification failed for {key}: "
                f"{row['target_runs']} != {independent_sums[key]}"
            )
    return len(sample)


def verify_source_targets(
    rows: Sequence[Mapping[str, Any]], deliveries: Iterable[Mapping[str, Any]]
) -> int:
    """Independently verify deterministic target samples against striker deliveries."""
    return _verify_source_targets(rows, deliveries)


def _null_percentages(rows: Sequence[Mapping[str, Any]]) -> dict[str, float]:
    if not rows:
        return {column: 100.0 for column in PREDICTOR_COLUMNS}
    return {
        column: round(
            100 * sum(row.get(column) is None for row in rows) / len(rows), 4
        )
        for column in PREDICTOR_COLUMNS
    }


def _format_report(
    format_name: str,
    rows: Sequence[Mapping[str, Any]],
    excluded: Sequence[Mapping[str, Any]],
    verified_sample_rows: int,
    warnings: Sequence[str] = (),
) -> dict[str, Any]:
    exclusion_counts = Counter(row["reason"] for row in excluded)
    dates = [row["match_start_date"] for row in rows]
    distinct_players = len({row["player_id"] for row in rows})
    return {
        "format": format_name,
        "observation_rows": len(rows),
        "unique_players": distinct_players,
        "match_start_date_min": min(dates).isoformat() if dates else None,
        "match_start_date_max": max(dates).isoformat() if dates else None,
        "rows_with_prior_innings": sum(row["prior_format_innings"] >= 1 for row in rows),
        "rows_with_at_least_5_prior_innings": sum(
            row["prior_format_innings"] >= 5 for row in rows
        ),
        "rows_with_at_least_10_prior_innings": sum(
            row["prior_format_innings"] >= 10 for row in rows
        ),
        "rows_with_career_average": sum(
            row["career_average_before"] is not None for row in rows
        ),
        "rows_with_opposition_history": sum(
            row["opposition_innings_before"] > 0 for row in rows
        ),
        "rows_with_venue_history": sum(row["venue_innings_before"] > 0 for row in rows),
        "rolling_5_strike_rate_available": sum(
            row["strike_rate_last_5"] is not None for row in rows
        ),
        "rolling_10_strike_rate_available": sum(
            row["strike_rate_last_10"] is not None for row in rows
        ),
        "feature_null_percentages": _null_percentages(rows),
        "excluded_observations": len(excluded),
        "exclusion_counts": dict(sorted(exclusion_counts.items())),
        "warnings": list(warnings),
        "source_delivery_sample_verified": verified_sample_rows,
        "key_unique": True,
        "target_runs_in_predictors": "target_runs" in PREDICTOR_COLUMNS,
    }


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=True) + "\n",
        encoding="utf-8",
    )


def build_prediction_features(
    input_root: Path = DEFAULT_INPUT, output_root: Path = DEFAULT_OUTPUT
) -> dict[str, Any]:
    """Build all three deterministic Parquet datasets and audit reports."""
    _assert_no_target_predictors()
    input_root = Path(input_root)
    output_root = Path(output_root)
    output_root.mkdir(parents=True, exist_ok=True)
    pending_outputs: list[tuple[Path, Path]] = []
    reports: dict[str, Any] = {}
    all_excluded: list[dict[str, Any]] = []
    try:
        for format_name in FORMAT_NAMES:
            matches = _read_rows(input_root, "matches", format_name)
            innings = _read_rows(input_root, "innings", format_name)
            deliveries = _read_rows(input_root, "deliveries", format_name)
            wickets = _read_rows(input_root, "wickets", format_name)
            rows, excluded = build_format_features(
                format_name, matches, innings, deliveries, wickets
            )
            verified = _verify_source_targets(rows, deliveries)
            unrecognized_kinds = sorted(
                {
                    row.get("kind")
                    for row in wickets
                    if row.get("kind") not in _OUT_DISMISSALS | _NON_OUT_DISMISSALS
                },
                key=lambda value: "" if value is None else str(value),
            )
            warnings = (
                [f"Unrecognized dismissal kinds treated as not out: {unrecognized_kinds}"]
                if unrecognized_kinds
                else []
            )
            unknown_ball_status = sum(
                row.get("batter_id") is not None and _ball_faced(row) is None
                for row in deliveries
            )
            if unknown_ball_status:
                warnings.append(
                    f"{unknown_ball_status} striker deliveries have unknown wides status; "
                    "affected historical balls-faced totals remain null"
                )
            table = pa.Table.from_pylist(rows, schema=OUTPUT_SCHEMA)
            final_path = output_root / f"{format_name}.parquet"
            temporary_path = output_root / f".{format_name}.parquet.tmp"
            pq.write_table(table, temporary_path, compression="zstd")
            pending_outputs.append((temporary_path, final_path))
            reports[format_name] = _format_report(
                format_name, rows, excluded, verified, warnings
            )
            all_excluded.extend(excluded)
            logging.info(
                "%s: %d rows, %d excluded, %d source samples verified",
                format_name,
                len(rows),
                len(excluded),
                verified,
            )
        for temporary_path, final_path in pending_outputs:
            os.replace(temporary_path, final_path)
        _write_json(output_root / "build_report.json", reports)
        excluded_path = output_root / "excluded_observations.jsonl"
        with excluded_path.open("w", encoding="utf-8", newline="\n") as stream:
            for row in sorted(
                all_excluded,
                key=lambda item: (
                    item["format"],
                    item["match_id"],
                    item["innings_order"],
                    item["player_id"],
                    item["reason"],
                ),
            ):
                stream.write(json.dumps(row, sort_keys=True) + "\n")
    except Exception:
        for temporary_path, _ in pending_outputs:
            if temporary_path.exists():
                temporary_path.unlink()
        logging.exception("Prediction feature build failed")
        raise
    return reports


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--log-level", default="INFO")
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level.upper()),
        format="%(levelname)s %(message)s",
    )
    reports = build_prediction_features(args.input, args.output)
    for format_name in FORMAT_NAMES:
        report = reports[format_name]
        logging.info(
            "%s feature null percentages: %s",
            format_name,
            json.dumps(report["feature_null_percentages"], sort_keys=True),
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
