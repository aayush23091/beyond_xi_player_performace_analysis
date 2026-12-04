from __future__ import annotations

import unittest
from datetime import date, timedelta

import numpy as np

from ml_model_experiments.engine import (
    CATEGORICAL_COLUMNS,
    NUMERIC_COLUMNS,
    _build_model,
    _cohorts,
    _feature_frame,
    _score_rows,
    _validate_split,
    build_preprocessor,
)
from prediction_features.engine import PREDICTOR_COLUMNS
from prediction_features.split import chronological_split


class MLModelExperimentTests(unittest.TestCase):
    def rows(self, count: int = 12):
        rows = []
        start = date(2020, 1, 1)
        for index in range(count):
            row = {
                "format": "test",
                "match_id": f"m{index:02d}",
                "innings_order": 1,
                "player_id": f"player-{index}",
                "match_start_date": start + timedelta(days=index),
                "source_revision": index,
                "target_runs": float(index * 2),
            }
            row.update({column: float(index + offset) for offset, column in enumerate(NUMERIC_COLUMNS)})
            row.update(
                {
                    "opposition_team_id": "team-a" if index < 8 else "unseen-team",
                    "venue_id": "venue-a" if index < 8 else "unseen-venue",
                    "venue_name": "Ground A" if index < 8 else "Ground B",
                }
            )
            rows.append(row)
        rows[1]["runs_mean_last_5"] = None
        return rows

    def test_feature_matrix_excludes_target_and_all_metadata(self):
        rows = self.rows()
        original = _feature_frame(rows)
        altered = [dict(row, target_runs=-999999, player_id="changed") for row in rows]
        changed = _feature_frame(altered)
        self.assertEqual(list(original.columns), list(PREDICTOR_COLUMNS))
        self.assertNotIn("target_runs", original.columns)
        self.assertNotIn("player_id", original.columns)
        self.assertNotIn("source_revision", original.columns)
        self.assertTrue(original.equals(changed))

    def test_split_is_whole_match_and_chronological(self):
        split = chronological_split(self.rows())
        _validate_split(split)
        split_for_match = {}
        for name, group in (
            ("train", split.train),
            ("validation", split.validation),
            ("test", split.test),
        ):
            for row in group:
                split_for_match.setdefault(row["match_id"], set()).add(name)
        self.assertTrue(all(len(names) == 1 for names in split_for_match.values()))
        self.assertEqual(set(split_for_match), {row["match_id"] for row in self.rows()})

    def test_preprocessing_learns_training_categories_and_handles_unseen_values(self):
        rows = self.rows()
        train = rows[:8]
        validation = rows[8:]
        preprocessor = build_preprocessor()
        training_matrix = preprocessor.fit_transform(_feature_frame(train))
        validation_matrix = preprocessor.transform(_feature_frame(validation))
        self.assertEqual(training_matrix.shape[1], validation_matrix.shape[1])
        encoder = preprocessor.named_transformers_["categorical"].named_steps["encoder"]
        self.assertNotIn("unseen-team", encoder.categories_[0])
        self.assertNotIn("unseen-venue", encoder.categories_[1])
        validation_values = (
            validation_matrix.toarray()
            if hasattr(validation_matrix, "toarray")
            else validation_matrix
        )
        self.assertTrue(np.isfinite(validation_values).all())
        imputer = preprocessor.named_transformers_["numeric"].named_steps["imputer"]
        expected_median = float(np.median([row["runs_mean_last_5"] for row in train if row["runs_mean_last_5"] is not None]))
        feature_index = list(NUMERIC_COLUMNS).index("runs_mean_last_5")
        self.assertEqual(imputer.statistics_[feature_index], expected_median)
        self.assertEqual(set(CATEGORICAL_COLUMNS), {"opposition_team_id", "venue_id", "venue_name"})

    def test_seeded_models_produce_finite_reproducible_predictions(self):
        rows = self.rows()
        preprocessor = build_preprocessor()
        matrix = preprocessor.fit_transform(_feature_frame(rows))
        targets = np.asarray([row["target_runs"] for row in rows], dtype=float)
        models = (
            _build_model(
                "random_forest",
                {
                    "n_estimators": 12,
                    "max_features": 1.0,
                    "min_samples_leaf": 1,
                    "max_depth": 4,
                },
            ),
            _build_model(
                "xgboost",
                {
                    "n_estimators": 12,
                    "max_depth": 2,
                    "learning_rate": 0.1,
                    "subsample": 1.0,
                    "colsample_bytree": 1.0,
                    "min_child_weight": 1,
                    "reg_lambda": 1.0,
                },
            ),
        )
        for first in models:
            first.fit(matrix, targets)
            prediction = first.predict(matrix)
            second = first.__class__(**first.get_params())
            second.fit(matrix, targets)
            repeated_prediction = second.predict(matrix)
            self.assertEqual(prediction.shape, targets.shape)
            self.assertTrue(np.isfinite(prediction).all())
            np.testing.assert_array_equal(prediction, repeated_prediction)

    def test_metrics_keep_coverage_denominator(self):
        rows = [
            {"target_runs": 2, "prediction": 1.0},
            {"target_runs": 4, "prediction": None},
        ]
        result = _score_rows(rows, "prediction")
        self.assertEqual(result["observations"], 2)
        self.assertEqual(result["evaluated_observations"], 1)
        self.assertEqual(result["prediction_coverage_pct"], 50.0)
        self.assertEqual(result["mae"], 1.0)

    def test_paired_cohort_matches_rows_with_all_baseline_predictions(self):
        rows = [
            {
                "match_id": "paired",
                "target_runs": 20,
                "prior_format_innings": 10,
                "match_start_date": date(2024, 1, 1),
                "career_mean": 19.0,
                "rolling_5_mean": 18.0,
                "rolling_10_mean": 17.0,
            },
            {
                "match_id": "missing_rolling_ten",
                "target_runs": 5,
                "prior_format_innings": 2,
                "match_start_date": date(2024, 1, 2),
                "career_mean": 5.0,
                "rolling_5_mean": 4.0,
                "rolling_10_mean": None,
            },
        ]
        cohorts = _cohorts(rows, 10.0, 25.0)
        self.assertEqual(
            [row["match_id"] for row in cohorts["all_test_common_coverage"]],
            ["paired"],
        )


if __name__ == "__main__":
    unittest.main()
