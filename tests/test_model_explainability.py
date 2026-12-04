from __future__ import annotations

import unittest
from datetime import date, timedelta

import numpy as np
from scipy.sparse import csr_matrix
from sklearn.ensemble import RandomForestRegressor
from xgboost import XGBRegressor

from ml_model_experiments.engine import (
    NUMERIC_COLUMNS,
    _feature_frame,
    build_preprocessor,
)
from ml_model_experiments.explainability_robustness import (
    SELECTED_MODELS,
    _feature_names,
    _individual_explanation_rows,
    _load_artifacts,
    _tree_explanation,
)


class ModelExplainabilityTests(unittest.TestCase):
    def _rows(self, count: int = 12) -> list[dict[str, object]]:
        rows = []
        for index in range(count):
            row: dict[str, object] = {
                column: float(index + offset)
                for offset, column in enumerate(NUMERIC_COLUMNS)
            }
            row.update(
                {
                    "opposition_team_id": "team-a" if index < 8 else None,
                    "venue_id": "venue-a" if index < 8 else None,
                    "venue_name": "Ground A" if index < 8 else None,
                    "target_runs": float(index * 2),
                    "match_id": f"match-{index}",
                    "player_id": f"player-{index}",
                    "match_start_date": date(2020, 1, 1) + timedelta(days=index),
                    "prior_format_innings": index,
                }
            )
            rows.append(row)
        rows[0]["runs_mean_last_5"] = None
        rows[1]["opposition_team_id"] = None
        return rows

    def test_saved_models_load_and_feature_names_align(self):
        for format_name, model_name in SELECTED_MODELS.items():
            with self.subTest(format_name=format_name):
                model, preprocessor = _load_artifacts(format_name)
                names = _feature_names(
                    preprocessor,
                    np.zeros((1, len(preprocessor.get_feature_names_out()))),
                )
                expected_class = (
                    RandomForestRegressor
                    if model_name == "random_forest"
                    else XGBRegressor
                )
                self.assertIsInstance(model, expected_class)
                self.assertEqual(len(names), model.n_features_in_)

    def test_shap_values_reconcile_and_are_reproducible(self):
        rng = np.random.default_rng(42)
        training = rng.normal(size=(30, 4))
        target = training[:, 0] * 2 - training[:, 1] + training[:, 2] * 0.5
        model = RandomForestRegressor(n_estimators=8, random_state=17).fit(
            training, target
        )
        evaluation = rng.normal(size=(6, 4))
        names = ["numeric__a", "numeric__b", "numeric__c", "numeric__d"]
        first_values, first_expected = _tree_explanation(
            model, training, evaluation, names
        )
        second_values, second_expected = _tree_explanation(
            model, training, evaluation, names
        )
        prediction = model.predict(evaluation)
        np.testing.assert_array_equal(first_values, second_values)
        self.assertEqual(first_expected, second_expected)
        np.testing.assert_allclose(
            first_expected + first_values.sum(axis=1),
            prediction,
            atol=1e-4,
            rtol=1e-5,
        )

    def test_xgboost_shap_preserves_sparse_prediction_semantics(self):
        rng = np.random.default_rng(23)
        dense_training = rng.integers(0, 5, size=(60, 4)).astype(float)
        training = csr_matrix(dense_training)
        target = (
            3 * (dense_training[:, 0] > 0)
            + 2 * dense_training[:, 1]
            - dense_training[:, 2]
        )
        model = XGBRegressor(
            n_estimators=8,
            max_depth=2,
            learning_rate=0.2,
            min_child_weight=1,
            objective="reg:squarederror",
            tree_method="hist",
            random_state=19,
            n_jobs=1,
        ).fit(training, target)
        evaluation = csr_matrix(rng.integers(0, 5, size=(8, 4)).astype(float))
        values, expected = _tree_explanation(
            model, training, evaluation, ["a", "b", "c", "d"]
        )
        np.testing.assert_allclose(
            expected + values.sum(axis=1),
            model.predict(evaluation),
            atol=1e-4,
            rtol=1e-5,
        )

    def test_individual_explanations_include_signed_feature_effects(self):
        rows = self._rows(3)
        values = np.asarray([[1.0, -0.5], [-2.0, 0.25], [0.2, 0.1]])
        transformed = np.asarray([[2.0, 0.0], [1.0, 1.0], [3.0, 0.0]])
        predictions = np.asarray([10.5, 8.25, 10.3])
        explanations = _individual_explanation_rows(
            "test",
            "xgboost",
            values,
            10.0,
            transformed,
            ["numeric__runs", "categorical__venue"],
            rows,
            predictions,
        )
        self.assertEqual(len(explanations), 3 * 2)
        self.assertEqual(
            {row["example"] for row in explanations},
            {
                "largest_underprediction",
                "largest_overprediction",
                "median_absolute_error",
            },
        )
        for example in {row["example"] for row in explanations}:
            example_rows = [row for row in explanations if row["example"] == example]
            row_prediction = example_rows[0]["prediction"]
            reconstructed = example_rows[0]["expected_value"] + sum(
                row["shap_value"] for row in example_rows
            )
            self.assertAlmostEqual(row_prediction, reconstructed)
        effects = {row["effect_vs_expected"] for row in explanations}
        self.assertIn("increases prediction", effects)
        self.assertIn("decreases prediction", effects)

    def test_missing_history_is_imputed_without_missing_predictions(self):
        rows = self._rows()
        frame = _feature_frame(rows)
        preprocessor = build_preprocessor()
        training = preprocessor.fit_transform(frame)
        transformed = preprocessor.transform(_feature_frame([rows[0], rows[-1]]))
        model = RandomForestRegressor(n_estimators=5, random_state=3).fit(
            training, np.asarray([row["target_runs"] for row in rows], dtype=float)
        )
        matrix = transformed.toarray() if hasattr(transformed, "toarray") else transformed
        self.assertTrue(np.isfinite(matrix).all())
        self.assertTrue(np.isfinite(model.predict(transformed)).all())
        names = preprocessor.get_feature_names_out()
        self.assertTrue(any("missingindicator" in name for name in names))


if __name__ == "__main__":
    unittest.main()
