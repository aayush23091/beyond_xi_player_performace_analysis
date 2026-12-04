from __future__ import annotations

import json
import logging
import unittest
from collections import defaultdict
from pathlib import Path
from typing import Any

from derived_statistics.engine import calculate_statistics
from ingestion.cricsheet import (
    BOWLER_CREDIT_DISMISSALS,
    NON_BOWLER_CREDIT_DISMISSALS,
    normalize_match,
)


def make_tables(
    delivery_specs: list[dict[str, Any]],
    *,
    wicket_specs: list[dict[str, Any]] | None = None,
    fielder_specs: list[dict[str, Any]] | None = None,
    innings_specs: list[dict[str, Any]] | None = None,
    player_teams: dict[str, str] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    wicket_specs = wicket_specs or []
    fielder_specs = fielder_specs or []
    innings_specs = innings_specs or []
    counters: dict[tuple[str, str, int, int], int] = defaultdict(int)
    deliveries = []
    extras = []
    match_keys: set[tuple[str, str]] = set()
    innings_keys: set[tuple[str, str, int]] = set()
    player_ids: set[str] = set()
    for spec in delivery_specs:
        format_name = spec.get("format", "t20i")
        match_id = spec.get("match_id", "match-1")
        innings_order = spec.get("innings_order", 0)
        delivery_order = spec["delivery_order_in_innings"]
        over_order = spec.get("over_order", delivery_order // 6)
        over_key = (format_name, match_id, innings_order, over_order)
        delivery_order_in_over = counters[over_key]
        counters[over_key] += 1
        match_keys.add((format_name, match_id))
        innings_keys.add((format_name, match_id, innings_order))
        for field in ("batter_id", "bowler_id", "non_striker_id"):
            if isinstance(spec.get(field), str):
                player_ids.add(spec[field])
        extra_values = spec.get("extras", {})
        legal_delivery = not ("wides" in extra_values or "noballs" in extra_values)
        row = {
            "format": format_name,
            "match_id": match_id,
            "innings_order": innings_order,
            "over_order": over_order,
            "over_number": over_order,
            "delivery_order_in_over": delivery_order_in_over,
            "delivery_order_in_innings": delivery_order,
            "batter_id": spec.get("batter_id"),
            "bowler_id": spec.get("bowler_id"),
            "non_striker_id": spec.get("non_striker_id"),
            "batter_runs": spec.get("batter_runs", 0),
            "total_runs": spec.get("total_runs", spec.get("batter_runs", 0) + sum(extra_values.values())),
            "legal_delivery": spec.get("legal_delivery", legal_delivery),
            "extras_json": json.dumps(extra_values) if "extras" in spec else None,
            "additional_fields_json": (
                json.dumps({"non_boundary": True})
                if spec.get("non_boundary")
                else None
            ),
        }
        deliveries.append(row)
        for extra_order, (extra_type, runs) in enumerate(extra_values.items()):
            extras.append(
                {
                    "format": format_name,
                    "match_id": match_id,
                    "innings_order": innings_order,
                    "over_order": over_order,
                    "over_number": over_order,
                    "delivery_order_in_over": delivery_order_in_over,
                    "delivery_order_in_innings": delivery_order,
                    "extra_order": extra_order,
                    "extra_type": extra_type,
                    "runs": runs,
                }
            )

    wickets = []
    for spec in wicket_specs:
        format_name = spec.get("format", "t20i")
        match_id = spec.get("match_id", "match-1")
        innings_order = spec.get("innings_order", 0)
        delivery_order = spec["delivery_order_in_innings"]
        innings_keys.add((format_name, match_id, innings_order))
        if isinstance(spec.get("player_out_id"), str):
            player_ids.add(spec["player_out_id"])
        kind = spec.get("kind")
        if "bowler_credited" in spec:
            bowler_credited = spec["bowler_credited"]
        elif kind in BOWLER_CREDIT_DISMISSALS:
            bowler_credited = True
        elif kind in NON_BOWLER_CREDIT_DISMISSALS:
            bowler_credited = False
        else:
            bowler_credited = None
        wickets.append(
            {
                "format": format_name,
                "match_id": match_id,
                "innings_order": innings_order,
                "over_order": spec.get("over_order", delivery_order // 6),
                "over_number": spec.get("over_order", delivery_order // 6),
                "delivery_order_in_over": counters[
                    (
                        format_name,
                        match_id,
                        innings_order,
                        spec.get("over_order", delivery_order // 6),
                    )
                ]
                - 1,
                "delivery_order_in_innings": delivery_order,
                "wicket_order": spec.get("wicket_order", 0),
                "kind": kind,
                "player_out_id": spec.get("player_out_id"),
                "bowler_credited": bowler_credited,
            }
        )

    fielders = []
    for spec in fielder_specs:
        format_name = spec.get("format", "t20i")
        match_id = spec.get("match_id", "match-1")
        innings_order = spec.get("innings_order", 0)
        if isinstance(spec.get("fielder_id"), str):
            player_ids.add(spec["fielder_id"])
        fielders.append(
            {
                "format": format_name,
                "match_id": match_id,
                "innings_order": innings_order,
                "over_order": spec.get("over_order", spec["delivery_order_in_innings"] // 6),
                "over_number": spec.get("over_order", spec["delivery_order_in_innings"] // 6),
                "delivery_order_in_over": counters[
                    (
                        format_name,
                        match_id,
                        innings_order,
                        spec.get("over_order", spec["delivery_order_in_innings"] // 6),
                    )
                ]
                - 1,
                "delivery_order_in_innings": spec["delivery_order_in_innings"],
                "wicket_order": spec.get("wicket_order", 0),
                "fielder_order": 0,
                "fielder_id": spec.get("fielder_id"),
            }
        )

    for spec in innings_specs:
        match_keys.add((spec.get("format", "t20i"), spec.get("match_id", "match-1")))
        innings_keys.add(
            (
                spec.get("format", "t20i"),
                spec.get("match_id", "match-1"),
                spec["innings_order"],
            )
        )
    match_rows = []
    for format_name, match_id in sorted(match_keys):
        match_rows.append(
            {
                "format": format_name,
                "match_id": match_id,
                "dates": ["2024-01-01" if match_id == "match-1" else "2025-01-01"],
                "team_names": ["Team A", "Team B"],
                "venue_id": "ground-1",
                "venue": "Ground",
                "balls_per_over": 6,
            }
        )

    innings_rows = []
    for format_name, match_id, innings_order in sorted(innings_keys):
        metadata = next(
            (
                spec
                for spec in innings_specs
                if spec.get("format", "t20i") == format_name
                and spec.get("match_id", "match-1") == match_id
                and spec["innings_order"] == innings_order
            ),
            {},
        )
        innings_rows.append(
            {
                "format": format_name,
                "match_id": match_id,
                "innings_order": innings_order,
                "team_id": metadata.get("team_id", "Team A"),
                "super_over": metadata.get("super_over"),
            }
        )

    overs = []
    for format_name, match_id, innings_order, over_order in sorted(counters):
        count = sum(
            1
            for row in deliveries
            if row["format"] == format_name
            and row["match_id"] == match_id
            and row["innings_order"] == innings_order
            and row["over_order"] == over_order
            and row["legal_delivery"] is True
        )
        overs.append(
            {
                "format": format_name,
                "match_id": match_id,
                "innings_order": innings_order,
                "over_order": over_order,
                "over_complete": count == 6,
                "legal_delivery_count": count,
            }
        )

    player_teams = player_teams or {}
    lineups = []
    for player_id in sorted(player_ids):
        lineups.append(
            {
                "format": "t20i",
                "match_id": "match-1",
                "player_id": player_id,
                "team_id": player_teams.get(
                    player_id, "Team A" if player_id.startswith("bat") else "Team B"
                ),
            }
        )
    # Players appearing in additional formats or matches still need a lineup entry.
    for player_id in sorted(player_ids):
        for format_name, match_id in sorted(match_keys):
            if not any(
                row["player_id"] == player_id
                and row["format"] == format_name
                and row["match_id"] == match_id
                for row in lineups
            ):
                lineups.append(
                    {
                        "format": format_name,
                        "match_id": match_id,
                        "player_id": player_id,
                        "team_id": player_teams.get(
                            player_id,
                            "Team A" if player_id.startswith("bat") else "Team B",
                        ),
                    }
                )

    return {
        "matches": match_rows,
        "match_players": lineups,
        "innings": innings_rows,
        "overs": overs,
        "deliveries": deliveries,
        "delivery_extras": extras,
        "wickets": wickets,
        "wicket_fielders": fielders,
    }


def career_row(tables: dict[str, list[dict[str, Any]]], player_id: str, super_over: bool = False):
    results, _ = calculate_statistics(tables)
    return next(
        row
        for row in results["player_career_statistics"]
        if row["player_id"] == player_id and row["super_over"] is super_over
    )


class DerivedStatisticsTests(unittest.TestCase):
    def test_batting_average_not_outs_strike_rate_and_balls_faced(self) -> None:
        deliveries = []
        for index in range(10):
            deliveries.append(
                {
                    "match_id": "match-1",
                    "delivery_order_in_innings": index,
                    "batter_id": "bat-a",
                    "non_striker_id": "bat-b",
                    "bowler_id": "bowl-a",
                    "batter_runs": 3,
                }
            )
        for index in range(10):
            deliveries.append(
                {
                    "match_id": "match-2",
                    "delivery_order_in_innings": index,
                    "batter_id": "bat-a",
                    "non_striker_id": "bat-c",
                    "bowler_id": "bowl-a",
                    "batter_runs": 2,
                }
            )
        tables = make_tables(
            deliveries,
            wicket_specs=[
                {
                    "match_id": "match-1",
                    "delivery_order_in_innings": 9,
                    "kind": "bowled",
                    "player_out_id": "bat-a",
                }
            ],
        )
        row = career_row(tables, "bat-a")
        self.assertEqual(row["matches"], 2)
        self.assertEqual(row["batting_innings"], 2)
        self.assertEqual(row["batting_runs"], 50)
        self.assertEqual(row["batting_balls_faced"], 20)
        self.assertEqual(row["batting_outs"], 1)
        self.assertEqual(row["batting_not_outs"], 1)
        self.assertEqual(row["batting_average"], 50)
        self.assertEqual(row["batting_strike_rate"], 250)
        self.assertEqual(row["batting_highest_score"], 30)

    def test_wide_no_ball_byes_and_leg_byes_follow_scoring_rules(self) -> None:
        tables = make_tables(
            [
                {
                    "delivery_order_in_innings": 0,
                    "batter_id": "bat-a",
                    "non_striker_id": "bat-b",
                    "bowler_id": "bowl-a",
                    "batter_runs": 4,
                },
                {
                    "delivery_order_in_innings": 1,
                    "batter_id": "bat-a",
                    "non_striker_id": "bat-b",
                    "bowler_id": "bowl-a",
                    "batter_runs": 0,
                    "extras": {"wides": 2},
                },
                {
                    "delivery_order_in_innings": 2,
                    "batter_id": "bat-a",
                    "non_striker_id": "bat-b",
                    "bowler_id": "bowl-a",
                    "batter_runs": 0,
                    "extras": {"noballs": 1},
                },
                {
                    "delivery_order_in_innings": 3,
                    "batter_id": "bat-a",
                    "non_striker_id": "bat-b",
                    "bowler_id": "bowl-a",
                    "batter_runs": 0,
                    "extras": {"byes": 1},
                },
                {
                    "delivery_order_in_innings": 4,
                    "batter_id": "bat-a",
                    "non_striker_id": "bat-b",
                    "bowler_id": "bowl-a",
                    "batter_runs": 0,
                    "extras": {"legbyes": 2},
                },
            ]
        )
        batting = career_row(tables, "bat-a")
        bowling = career_row(tables, "bowl-a")
        self.assertEqual(batting["batting_runs"], 4)
        self.assertEqual(batting["batting_balls_faced"], 4)
        self.assertEqual(bowling["bowling_legal_balls"], 3)
        self.assertEqual(bowling["bowling_runs_conceded"], 7)
        self.assertEqual(bowling["bowling_economy_rate"], 14)

    def test_bowler_credit_catches_stumpings_and_run_outs(self) -> None:
        deliveries = [
            {
                "delivery_order_in_innings": index,
                "batter_id": f"bat-{index}",
                "non_striker_id": "bat-partner",
                "bowler_id": "bowl-a",
                "batter_runs": 0,
            }
            for index in range(4)
        ]
        wickets = [
            {"delivery_order_in_innings": 0, "kind": "caught", "player_out_id": "bat-0"},
            {"delivery_order_in_innings": 1, "kind": "stumped", "player_out_id": "bat-1"},
            {"delivery_order_in_innings": 2, "kind": "run out", "player_out_id": "bat-2"},
            {
                "delivery_order_in_innings": 3,
                "kind": "caught and bowled",
                "player_out_id": "bat-3",
            },
        ]
        fielders = [
            {"delivery_order_in_innings": 0, "fielder_id": "field-catch"},
            {"delivery_order_in_innings": 1, "fielder_id": "field-stump"},
            {"delivery_order_in_innings": 2, "fielder_id": "field-runout"},
        ]
        tables = make_tables(deliveries, wicket_specs=wickets, fielder_specs=fielders)
        bowling = career_row(tables, "bowl-a")
        self.assertEqual(bowling["bowling_wickets"], 3)
        self.assertEqual(career_row(tables, "field-catch")["fielding_catches"], 1)
        self.assertEqual(career_row(tables, "field-stump")["fielding_stumpings"], 1)
        self.assertEqual(career_row(tables, "field-runout")["fielding_run_outs"], 1)
        self.assertEqual(bowling["fielding_catches"], 1)

    def test_unclassified_dismissal_makes_bowling_wicket_rates_incomplete(self) -> None:
        tables = make_tables(
            [
                {
                    "delivery_order_in_innings": 0,
                    "batter_id": "bat-a",
                    "non_striker_id": "bat-b",
                    "bowler_id": "bowl-a",
                    "batter_runs": 0,
                },
                {
                    "delivery_order_in_innings": 1,
                    "batter_id": "bat-a",
                    "non_striker_id": "bat-b",
                    "bowler_id": "bowl-a",
                    "batter_runs": 0,
                },
            ],
            wicket_specs=[
                {
                    "delivery_order_in_innings": 0,
                    "kind": "bowled",
                    "player_out_id": "bat-a",
                },
                {
                    "delivery_order_in_innings": 1,
                    "kind": "future dismissal",
                    "player_out_id": "bat-b",
                },
            ],
        )
        bowling = career_row(tables, "bowl-a")
        self.assertIsNone(bowling["bowling_wickets"])
        self.assertEqual(bowling["bowling_unclassified_dismissals"], 1)
        self.assertFalse(bowling["bowling_wickets_complete"])
        self.assertIsNone(bowling["bowling_average"])
        self.assertIsNone(bowling["bowling_strike_rate"])

    def test_maiden_over_requires_full_legal_over_without_bowler_runs(self) -> None:
        deliveries = []
        for index in range(12):
            deliveries.append(
                {
                    "delivery_order_in_innings": index,
                    "batter_id": "bat-a",
                    "non_striker_id": "bat-b",
                    "bowler_id": "bowl-a",
                    "batter_runs": 0 if index < 6 else 1,
                    "over_order": 0 if index < 6 else 1,
                }
            )
        tables = make_tables(deliveries)
        bowling = career_row(tables, "bowl-a")
        self.assertEqual(bowling["bowling_legal_balls"], 12)
        self.assertEqual(bowling["bowling_maidens"], 1)

    def test_super_over_is_retained_in_its_own_career_row(self) -> None:
        tables = make_tables(
            [
                {
                    "delivery_order_in_innings": 0,
                    "batter_id": "bat-a",
                    "non_striker_id": "bat-b",
                    "bowler_id": "bowl-a",
                    "batter_runs": 4,
                    "innings_order": 0,
                },
                {
                    "delivery_order_in_innings": 0,
                    "batter_id": "bat-a",
                    "non_striker_id": "bat-b",
                    "bowler_id": "bowl-a",
                    "batter_runs": 6,
                    "innings_order": 1,
                },
            ],
            innings_specs=[
                {"innings_order": 0, "super_over": False},
                {"innings_order": 1, "super_over": True},
            ],
        )
        results, _ = calculate_statistics(tables)
        player_rows = [
            row
            for row in results["player_career_statistics"]
            if row["player_id"] == "bat-a"
        ]
        self.assertEqual(len(player_rows), 2)
        self.assertEqual(
            {row["super_over"]: row["batting_runs"] for row in player_rows},
            {False: 4, True: 6},
        )

    def test_test_match_innings_and_zero_wicket_zero_ball_rates(self) -> None:
        tables = make_tables(
            [
                {
                    "format": "test",
                    "delivery_order_in_innings": 0,
                    "batter_id": "bat-a",
                    "non_striker_id": "bat-b",
                    "bowler_id": "bowl-a",
                    "batter_runs": 0,
                    "extras": {"wides": 1},
                },
                {
                    "format": "test",
                    "delivery_order_in_innings": 0,
                    "innings_order": 1,
                    "batter_id": "bat-a",
                    "non_striker_id": "bat-b",
                    "bowler_id": "bowl-a",
                    "batter_runs": 0,
                    "extras": {"wides": 1},
                },
            ],
            innings_specs=[
                {"format": "test", "innings_order": 0},
                {"format": "test", "innings_order": 1},
            ],
        )
        results, _ = calculate_statistics(tables)
        batting = next(
            row
            for row in results["player_format_statistics"]
            if row["player_id"] == "bat-a"
        )
        bowling = next(
            row
            for row in results["player_format_statistics"]
            if row["player_id"] == "bowl-a"
        )
        self.assertEqual((batting["matches"], batting["batting_innings"]), (1, 2))
        self.assertEqual(bowling["bowling_legal_balls"], 0)
        self.assertIsNone(bowling["bowling_average"])
        self.assertIsNone(bowling["bowling_strike_rate"])
        self.assertIsNone(bowling["bowling_economy_rate"])

    def test_non_boundary_runs_do_not_count_as_boundaries(self) -> None:
        tables = make_tables(
            [
                {
                    "delivery_order_in_innings": 0,
                    "batter_id": "bat-a",
                    "non_striker_id": "bat-b",
                    "bowler_id": "bowl-a",
                    "batter_runs": 4,
                    "non_boundary": True,
                },
                {
                    "delivery_order_in_innings": 1,
                    "batter_id": "bat-a",
                    "non_striker_id": "bat-b",
                    "bowler_id": "bowl-a",
                    "batter_runs": 6,
                },
            ]
        )
        batting = career_row(tables, "bat-a")
        self.assertEqual((batting["batting_fours"], batting["batting_sixes"]), (0, 1))

    def test_unknown_source_values_remain_null_and_fail_reconciliation(self) -> None:
        tables = make_tables(
            [
                {
                    "delivery_order_in_innings": 0,
                    "batter_id": "bat-a",
                    "non_striker_id": "bat-b",
                    "bowler_id": "bowl-a",
                }
            ]
        )
        tables["deliveries"][0]["batter_runs"] = None
        tables["deliveries"][0]["total_runs"] = None
        tables["deliveries"][0]["legal_delivery"] = None
        tables["deliveries"][0]["extras_json"] = "null"
        outputs, summary = calculate_statistics(tables)
        batting = next(
            row
            for row in outputs["player_career_statistics"]
            if row["player_id"] == "bat-a"
        )
        bowling = next(
            row
            for row in outputs["player_career_statistics"]
            if row["player_id"] == "bowl-a"
        )
        self.assertIsNone(batting["batting_runs"])
        self.assertIsNone(batting["batting_balls_faced"])
        self.assertFalse(batting["batting_runs_complete"])
        self.assertIsNone(bowling["bowling_legal_balls"])
        self.assertIsNone(bowling["bowling_runs_conceded"])
        self.assertFalse(summary["reconciliation"]["batter_runs"]["passed"])
        self.assertFalse(summary["reconciliation"]["legal_balls"]["passed"])

    def test_dimension_tables_keep_format_year_opposition_and_venue(self) -> None:
        tables = make_tables(
            [
                {
                    "delivery_order_in_innings": 0,
                    "batter_id": "bat-a",
                    "non_striker_id": "bat-b",
                    "bowler_id": "bowl-a",
                    "batter_runs": 1,
                }
            ]
        )
        results, _ = calculate_statistics(tables)
        format_row = results["player_format_statistics"][0]
        yearly_row = results["player_yearly_statistics"][0]
        opposition_row = results["player_opposition_statistics"][0]
        venue_row = results["player_venue_statistics"][0]
        self.assertEqual(format_row["format"], "t20i")
        self.assertEqual(yearly_row["year"], 2024)
        self.assertEqual(opposition_row["opposition"], "Team B")
        self.assertEqual((venue_row["venue_id"], venue_row["venue"]), ("ground-1", "Ground"))

    def test_real_json_innings_reconcile_with_normalized_statistics(self) -> None:
        raw_root = Path(__file__).resolve().parents[1] / "src" / "data" / "raw"
        if not raw_root.is_dir():
            self.skipTest("Bundled Cricsheet JSON files are unavailable")
        source_files = [
            next(iter(sorted((raw_root / format_name).glob("*.json"))), None)
            for format_name in ("test", "odi", "t20i")
        ]
        logger = logging.getLogger("test_derived_statistics_reconciliation")
        logger.addHandler(logging.NullHandler())

        for source in source_files:
            if source is None:
                self.skipTest("A bundled format source directory is empty")
            format_name = source.parent.name
            payload = json.loads(source.read_text(encoding="utf-8"))
            normalized = normalize_match(payload, format_name, source, logger)
            people = payload["info"]["registry"]["people"]
            for innings_order, raw_innings in enumerate(payload["innings"]):
                filtered = {}
                for table_name, rows in normalized.rows.items():
                    if table_name in {"matches", "match_players"}:
                        filtered[table_name] = rows
                    elif table_name in {"innings", "overs", "deliveries", "delivery_extras", "wickets", "wicket_fielders"}:
                        filtered[table_name] = [
                            row for row in rows if row["innings_order"] == innings_order
                        ]
                output, _ = calculate_statistics(filtered)
                derived = {
                    row["player_id"]: row
                    for row in output["player_career_statistics"]
                }
                batters: dict[str, dict[str, int]] = defaultdict(
                    lambda: {"runs": 0, "balls": 0, "outs": 0}
                )
                bowlers: dict[str, dict[str, int]] = defaultdict(
                    lambda: {"legal_balls": 0, "runs": 0, "wickets": 0}
                )
                for over in raw_innings.get("overs", []):
                    for delivery in over.get("deliveries", []):
                        batter_id = people.get(delivery.get("batter"))
                        if batter_id:
                            batting = batters[batter_id]
                            batting["runs"] += delivery["runs"]["batter"]
                            if "wides" not in delivery.get("extras", {}):
                                batting["balls"] += 1
                        bowler_id = people.get(delivery.get("bowler"))
                        if bowler_id:
                            bowling = bowlers[bowler_id]
                            extras = delivery.get("extras", {})
                            if "wides" not in extras and "noballs" not in extras:
                                bowling["legal_balls"] += 1
                            bowling["runs"] += delivery["runs"]["total"] - sum(
                                extras.get(extra, 0) for extra in ("byes", "legbyes", "penalty")
                            )
                        for wicket in delivery.get("wickets", []):
                            dismissed_id = people.get(wicket.get("player_out"))
                            if dismissed_id:
                                batters[dismissed_id]["outs"] += 1
                            if bowler_id and wicket.get("kind") in BOWLER_CREDIT_DISMISSALS:
                                bowlers[bowler_id]["wickets"] += 1

                is_super_over = raw_innings.get("super_over") is True
                for player_id, expected in batters.items():
                    actual = derived[player_id]
                    self.assertEqual(actual["super_over"], is_super_over)
                    self.assertEqual(actual["batting_runs"], expected["runs"])
                    self.assertEqual(actual["batting_balls_faced"], expected["balls"])
                    self.assertEqual(actual["batting_outs"], int(expected["outs"] > 0))
                for player_id, expected in bowlers.items():
                    actual = derived[player_id]
                    self.assertEqual(actual["bowling_legal_balls"], expected["legal_balls"])
                    self.assertEqual(actual["bowling_runs_conceded"], expected["runs"])
                    self.assertEqual(actual["bowling_wickets"], expected["wickets"])


if __name__ == "__main__":
    unittest.main()
