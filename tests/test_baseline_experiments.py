from __future__ import annotations

import unittest
from datetime import date

from baseline_experiments.engine import (
    BASELINES,
    compute_metrics,
    evaluate_format,
    predict_baselines,
)


class BaselineExperimentTests(unittest.TestCase):
    def rows(self):
        rows = []
        for match_index in range(1, 21):
            for player_index in range(2):
                rows.append(
                    {
                        "format": "test",
                        "match_id": f"m{match_index:02d}",
                        "innings_order": player_index,
                        "player_id": f"p{player_index}",
                        "match_start_date": date(2020, 1, match_index),
                        "target_runs": match_index + player_index,
                        "prior_format_innings": match_index - 1,
                        "career_average_before": float(match_index),
                        "runs_mean_last_5": (
                            None if match_index < 6 else float(match_index - 1)
                        ),
                        "runs_mean_last_10": (
                            None if match_index < 11 else float(match_index - 2)
                        ),
                    }
                )
        return rows

    def test_split_integrity_and_temporal_order(self):
        predictions, metrics, summary = evaluate_format(self.rows(), "test")
        match_splits = {}
        for row in predictions:
            match_splits.setdefault(row["match_id"], set()).add(row["split"])
        self.assertTrue(all(len(splits) == 1 for splits in match_splits.values()))
        split_dates = summary["splits"]
        self.assertLess(split_dates["train"]["last_date"], split_dates["validation"]["first_date"])
        self.assertLess(split_dates["validation"]["last_date"], split_dates["test"]["first_date"])
        paired = [
            row for row in metrics if row["cohort"] == "all_test_common_coverage"
        ]
        self.assertEqual(len(paired), len(BASELINES))
        self.assertEqual(
            len({row["evaluated_observations"] for row in paired}), 1
        )

    def test_target_changes_do_not_change_predictions(self):
        row = self.rows()[10]
        original = predict_baselines(row)
        changed_target = {**row, "target_runs": 1000000}
        self.assertEqual(predict_baselines(changed_target), original)
        self.assertEqual(set(original), set(BASELINES))

    def test_metric_calculation_and_coverage(self):
        rows = [
            {"target_runs": 1, "career_average_before": 1.0},
            {"target_runs": 3, "career_average_before": 2.0},
            {"target_runs": 10, "career_average_before": None},
        ]
        result = compute_metrics(rows, "career_mean")
        self.assertEqual(result["observations"], 3)
        self.assertEqual(result["evaluated_observations"], 2)
        self.assertAlmostEqual(result["prediction_coverage_pct"], 200 / 3)
        self.assertEqual(result["mae"], 0.5)
        self.assertAlmostEqual(result["rmse"], 2**-0.5)
        self.assertAlmostEqual(result["r2"], 0.5)

    def test_missing_history_is_null_and_row_retained_for_coverage(self):
        row = {
            "target_runs": 0,
            "career_average_before": None,
            "runs_mean_last_5": None,
            "runs_mean_last_10": None,
        }
        self.assertEqual(
            predict_baselines(row),
            {"career_mean": None, "rolling_5_mean": None, "rolling_10_mean": None},
        )
        result = compute_metrics([row], "rolling_5_mean")
        self.assertEqual(result["observations"], 1)
        self.assertEqual(result["evaluated_observations"], 0)
        self.assertEqual(result["prediction_coverage_pct"], 0.0)
        self.assertIsNone(result["mae"])


if __name__ == "__main__":
    unittest.main()
