from __future__ import annotations

import unittest
from datetime import date

from prediction_features.engine import (
    LABEL_COLUMNS,
    OUTPUT_SCHEMA,
    PREDICTOR_COLUMNS,
    build_format_features,
    verify_source_targets,
)
from prediction_features.split import chronological_split


def build_sample():
    matches = []
    innings = []
    deliveries = []
    wickets = []

    def match(match_id: str, dates: list[str]) -> None:
        matches.append(
            {
                "format": "test",
                "match_id": match_id,
                "gender": "male",
                "dates": dates,
                "team_names": ["Team A", "Team B"],
                "venue_id": "ground-1",
                "venue": "Ground",
                "revision": 1,
            }
        )

    def inning(match_id: str, order: int, *, super_over: bool | None = None) -> None:
        innings.append(
            {
                "format": "test",
                "match_id": match_id,
                "innings_order": order,
                "team_id": "Team A",
                "super_over": super_over,
            }
        )

    for index in range(1, 11):
        match(f"prior-{index}", [f"2020-01-{index:02d}"])
        inning(f"prior-{index}", 0)
        deliveries.extend(
            [
                {
                    "format": "test",
                    "match_id": f"prior-{index}",
                    "innings_order": 0,
                    "batter_id": "player-1",
                    "non_striker_id": "other-player",
                    "batter_runs": index,
                    "extras_json": '{"noballs": 1}',
                },
                {
                    "format": "test",
                    "match_id": f"prior-{index}",
                    "innings_order": 0,
                    "batter_id": "player-1",
                    "non_striker_id": "other-player",
                    "batter_runs": 2,
                    "extras_json": '{"wides": 1}',
                },
            ]
        )
        kind = "retired hurt" if index == 1 else (
            "retired out" if index == 2 else "caught"
        )
        wickets.append(
            {
                "format": "test",
                "match_id": f"prior-{index}",
                "innings_order": 0,
                "player_out_id": "player-1",
                "kind": kind,
            }
        )
        if index == 3:
            wickets.append(
                {
                    "format": "test",
                    "match_id": f"prior-{index}",
                    "innings_order": 0,
                    "player_out_id": "player-1",
                    "kind": "retired hurt",
                }
            )

    match("overlap", ["2020-01-03", "2020-02-20"])
    inning("overlap", 0)
    deliveries.append(
        {
            "format": "test",
            "match_id": "overlap",
            "innings_order": 0,
            "batter_id": "player-1",
            "non_striker_id": None,
            "batter_runs": 999,
            "extras_json": None,
        }
    )

    match("target", ["2020-02-15", "2020-02-16"])
    inning("target", 0)
    inning("target", 1)
    deliveries.extend(
        [
            {
                "format": "test",
                "match_id": "target",
                "innings_order": 0,
                "batter_id": "player-1",
                "non_striker_id": "player-2",
                "batter_runs": 100,
                "extras_json": None,
            },
            {
                "format": "test",
                "match_id": "target",
                "innings_order": 1,
                "batter_id": "player-1",
                "non_striker_id": "player-2",
                "batter_runs": 4,
                "extras_json": None,
            },
        ]
    )

    match("debut", ["2020-02-01"])
    inning("debut", 0)
    deliveries.append(
        {
            "format": "test",
            "match_id": "debut",
            "innings_order": 0,
            "batter_id": "player-3",
            "non_striker_id": "player-4",
            "batter_runs": 0,
            "extras_json": None,
        }
    )

    match("super", ["2020-02-02"])
    inning("super", 0, super_over=True)
    deliveries.append(
        {
            "format": "test",
            "match_id": "super",
            "innings_order": 0,
            "batter_id": "player-5",
            "non_striker_id": None,
            "batter_runs": 6,
            "extras_json": None,
        }
    )
    return matches, innings, deliveries, wickets


class PredictionFeatureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.matches, self.innings, self.deliveries, self.wickets = build_sample()
        self.rows, self.excluded = build_format_features(
            "test", self.matches, self.innings, self.deliveries, self.wickets
        )

    def row(self, match_id: str, innings_order: int, player_id: str = "player-1"):
        return next(
            row
            for row in self.rows
            if row["match_id"] == match_id
            and row["innings_order"] == innings_order
            and row["player_id"] == player_id
        )

    def test_strict_cutoff_excludes_overlapping_and_same_match_innings(self) -> None:
        first_target = self.row("target", 0)
        second_target = self.row("target", 1)
        self.assertEqual(first_target["prior_format_innings"], 10)
        self.assertEqual(second_target["prior_format_innings"], 10)
        self.assertEqual(first_target["prior_format_runs"], sum(range(1, 11)) + 20)
        self.assertEqual(first_target["prior_runs_last_innings"], 12)

    def test_rolling_window_and_retirement_out_denominator(self) -> None:
        target = self.row("target", 0)
        expected_runs = [index + 2 for index in range(6, 11)]
        mean = sum(expected_runs) / 5
        variance = sum((value - mean) ** 2 for value in expected_runs) / 5
        self.assertEqual(target["runs_mean_last_5"], mean)
        self.assertAlmostEqual(target["runs_variance_last_5"], variance)
        self.assertAlmostEqual(target["runs_stddev_last_5"], variance**0.5)
        self.assertEqual(target["strike_rate_last_5"], 100 * sum(expected_runs) / 5)
        all_expected_runs = [index + 2 for index in range(1, 11)]
        self.assertEqual(target["runs_mean_last_10"], sum(all_expected_runs) / 10)
        self.assertEqual(target["prior_format_outs"], 9)
        self.assertEqual(
            target["career_average_before"], sum(all_expected_runs) / 9
        )

    def test_wide_excluded_and_no_ball_counted_as_balls_faced(self) -> None:
        target = self.row("target", 0)
        self.assertEqual(target["prior_format_balls_faced"], 10)
        self.assertEqual(target["career_strike_rate_before"], 100 * 75 / 10)

    def test_missing_history_is_null_not_zero_and_valid_zero_is_retained(self) -> None:
        debut = self.row("debut", 0, "player-3")
        self.assertEqual(debut["target_runs"], 0)
        self.assertEqual(debut["prior_format_innings"], 0)
        self.assertEqual(debut["prior_format_runs"], 0)
        self.assertIsNone(debut["prior_runs_last_innings"])
        self.assertIsNone(debut["runs_mean_last_5"])
        self.assertIsNone(debut["runs_mean_last_10"])
        self.assertIsNone(debut["career_average_before"])
        self.assertEqual(debut["opposition_innings_before"], 0)
        self.assertIsNone(debut["opposition_runs_mean_before"])
        self.assertEqual(debut["venue_innings_before"], 0)
        self.assertIsNone(debut["venue_runs_mean_before"])

    def test_did_not_bat_has_no_observation_and_super_over_is_logged(self) -> None:
        self.assertFalse(any(row["player_id"] == "did-not-bat" for row in self.rows))
        self.assertFalse(any(row["match_id"] == "super" for row in self.rows))
        self.assertIn(
            {"format": "test", "match_id": "super", "innings_order": 0,
             "player_id": "player-5", "reason": "super_over"},
            self.excluded,
        )

    def test_target_is_separate_from_predictors_and_key_is_unique(self) -> None:
        self.assertNotIn("target_runs", PREDICTOR_COLUMNS)
        self.assertTrue(set(LABEL_COLUMNS).isdisjoint(PREDICTOR_COLUMNS))
        keys = {
            (row["format"], row["match_id"], row["innings_order"], row["player_id"])
            for row in self.rows
        }
        self.assertEqual(len(keys), len(self.rows))
        self.assertEqual(OUTPUT_SCHEMA.field("match_start_date").type.__str__(), "date32[day]")

    def test_selected_targets_match_source_striker_deliveries(self) -> None:
        self.assertGreater(
            verify_source_targets(self.rows, self.deliveries),
            0,
        )

    def test_incomplete_target_is_excluded_and_logged(self) -> None:
        deliveries = [dict(row) for row in self.deliveries]
        next(
            row
            for row in deliveries
            if row["match_id"] == "prior-3" and row["batter_id"] == "player-1"
        )["batter_runs"] = None
        rows, excluded = build_format_features(
            "test", self.matches, self.innings, deliveries, self.wickets
        )
        self.assertFalse(
            any(
                row["match_id"] == "prior-3" and row["player_id"] == "player-1"
                for row in rows
            )
        )
        self.assertIn(
            {
                "format": "test",
                "match_id": "prior-3",
                "innings_order": 0,
                "player_id": "player-1",
                "reason": "incomplete_batter_runs",
            },
            excluded,
        )

    def test_unknown_wides_status_is_not_fabricated_as_zero_or_one(self) -> None:
        deliveries = [dict(row) for row in self.deliveries]
        next(
            row
            for row in deliveries
            if row["match_id"] == "prior-1" and row["batter_id"] == "player-1"
        )["extras_json"] = "null"
        rows, _ = build_format_features(
            "test", self.matches, self.innings, deliveries, self.wickets
        )
        target = next(
            row for row in rows
            if row["match_id"] == "target" and row["player_id"] == "player-1"
        )
        self.assertIsNone(target["prior_format_balls_faced"])
        self.assertIsNone(target["career_strike_rate_before"])

    def test_chronological_split_assigns_whole_matches_and_new_players(self) -> None:
        rows = [
            {
                "match_id": f"m{match_index}",
                "match_start_date": date(2020, 1, match_index),
                "player_id": f"player-{match_index}",
                "innings_order": 0,
            }
            for match_index in range(1, 11)
        ]
        rows.extend(
            [
                {
                    "match_id": "m10",
                    "match_start_date": date(2020, 1, 10),
                    "player_id": "established-player",
                    "innings_order": 1,
                }
            ]
        )
        split = chronological_split(
            rows, validation_fraction=0.2, test_fraction=0.2,
            unseen_player_evaluation=True,
        )
        train_matches = {row["match_id"] for row in split.train}
        validation_matches = {row["match_id"] for row in split.validation}
        test_matches = {row["match_id"] for row in split.test}
        self.assertFalse(train_matches & validation_matches)
        self.assertFalse(train_matches & test_matches)
        self.assertFalse(validation_matches & test_matches)
        self.assertLess(
            max(row["match_start_date"] for row in split.train),
            min(row["match_start_date"] for row in split.validation),
        )
        self.assertLess(
            max(row["match_start_date"] for row in split.validation),
            min(row["match_start_date"] for row in split.test),
        )
        self.assertIn("player-9", split.unseen_player_ids)
        self.assertTrue(
            all(row["player_id"] in split.unseen_player_ids for row in split.unseen_player_test)
        )


if __name__ == "__main__":
    unittest.main()
