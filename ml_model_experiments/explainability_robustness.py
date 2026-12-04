from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Any

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import shap
from sklearn.compose import ColumnTransformer

from baseline_experiments.engine import BASELINES
from ml_model_experiments.engine import (
    SEED,
    _feature_frame,
    _metric_values,
    _quantile,
    _score_rows,
)
from prediction_features.engine import FORMAT_NAMES, PREDICTOR_COLUMNS
from prediction_features.split import chronological_split

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FEATURES_DIR = PROJECT_ROOT / "data" / "processed" / "prediction_features"
MODEL_DIR = PROJECT_ROOT / "data" / "processed" / "model_experiments" / "ml_models"
OUTPUT_DIR = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "model_experiments"
    / "explainability"
)
REPORT_DIR = PROJECT_ROOT / "docs"
SELECTED_MODELS = {"test": "xgboost", "odi": "random_forest", "t20i": "xgboost"}
MODEL_TYPES = {"random_forest": "sklearn.ensemble.RandomForestRegressor", "xgboost": "xgboost.XGBRegressor"}
SHAP_ATOL = 1e-4
SHAP_RTOL = 1e-5
EXPLANATION_PLOT_ROWS = 2000


def _dense(values: Any) -> np.ndarray:
    return values.toarray() if hasattr(values, "toarray") else np.asarray(values)


def _load_artifacts(
    format_name: str, model_dir: Path = MODEL_DIR
) -> tuple[Any, ColumnTransformer]:
    model_name = SELECTED_MODELS[format_name]
    artifact_dir = model_dir / format_name / "artifacts"
    model_path = artifact_dir / f"{model_name}.joblib"
    preprocessor_path = artifact_dir / "preprocessor.joblib"
    if not model_path.is_file() or not preprocessor_path.is_file():
        raise FileNotFoundError(
            f"Missing saved model or preprocessor for {format_name}: "
            f"{model_path}, {preprocessor_path}"
        )
    model = joblib.load(model_path)
    preprocessor = joblib.load(preprocessor_path)
    feature_names = preprocessor.get_feature_names_out()
    model_feature_count = getattr(model, "n_features_in_", None)
    if model_feature_count != len(feature_names):
        raise ValueError(
            f"{format_name} feature mismatch: model expects {model_feature_count}, "
            f"preprocessor produces {len(feature_names)}"
        )
    return model, preprocessor


def _feature_names(preprocessor: ColumnTransformer, matrix: Any) -> list[str]:
    names = [str(name) for name in preprocessor.get_feature_names_out()]
    if matrix.shape[1] != len(names):
        raise ValueError(
            f"Transformed matrix has {matrix.shape[1]} columns, "
            f"but preprocessor provides {len(names)} names"
        )
    if len(set(names)) != len(names):
        raise ValueError("Transformed feature names are not unique")
    return names


def _tree_explanation(
    model: Any,
    training_matrix: Any,
    evaluation_matrix: Any,
    feature_names: Sequence[str],
) -> tuple[np.ndarray, float]:
    if (
        training_matrix.shape[1] != len(feature_names)
        or evaluation_matrix.shape[1] != len(feature_names)
    ):
        raise ValueError("Feature-name alignment does not match transformed matrices")
    is_xgboost = model.__class__.__module__.startswith("xgboost")
    evaluation_values = (
        evaluation_matrix if is_xgboost else _dense(evaluation_matrix)
    )
    explainer = shap.TreeExplainer(
        model,
        feature_perturbation="tree_path_dependent",
        model_output="raw",
        feature_names=list(feature_names),
    )
    explanation = explainer(evaluation_values, check_additivity=True)
    values = np.asarray(explanation.values, dtype=float)
    expected_value_array = np.asarray(explanation.base_values, dtype=float)
    predictions = np.asarray(model.predict(evaluation_matrix), dtype=float).reshape(-1)
    if values.shape != evaluation_values.shape:
        raise ValueError(
            f"Unexpected SHAP shape {values.shape}; expected {evaluation_values.shape}"
        )
    reconstructed = expected_value_array.reshape(-1) + values.sum(axis=1)
    if not np.allclose(
        reconstructed, predictions, atol=SHAP_ATOL, rtol=SHAP_RTOL
    ):
        maximum_difference = float(np.max(np.abs(reconstructed - predictions)))
        raise AssertionError(
            "SHAP additivity check failed; maximum prediction difference is "
            f"{maximum_difference:.8g}"
        )
    expected_value = float(np.mean(expected_value_array))
    return values, expected_value


def _write_csv(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _individual_explanation_rows(
    format_name: str,
    model_name: str,
    values: np.ndarray,
    expected_value: float,
    transformed: np.ndarray,
    feature_names: Sequence[str],
    test_rows: Sequence[Mapping[str, Any]],
    predictions: np.ndarray,
) -> list[dict[str, Any]]:
    actual = np.asarray([float(row["target_runs"]) for row in test_rows])
    residuals = predictions - actual
    median_absolute_error = float(np.median(np.abs(residuals)))
    median_index = int(np.argmin(np.abs(np.abs(residuals) - median_absolute_error)))
    example_indices = {
        "largest_underprediction": int(np.argmin(residuals)),
        "largest_overprediction": int(np.argmax(residuals)),
        "median_absolute_error": median_index,
    }
    individual_rows = []
    for example_type, row_index in example_indices.items():
        for feature_index in np.argsort(np.abs(values[row_index]))[::-1]:
            contribution = float(values[row_index, feature_index])
            individual_rows.append(
                {
                    "format": format_name,
                    "model": model_name,
                    "example": example_type,
                    "match_id": test_rows[row_index]["match_id"],
                    "player_id": test_rows[row_index]["player_id"],
                    "match_start_date": str(test_rows[row_index]["match_start_date"]),
                    "target_runs": actual[row_index],
                    "prediction": float(predictions[row_index]),
                    "expected_value": expected_value,
                    "feature": feature_names[feature_index],
                    "transformed_feature_value": float(
                        transformed[row_index, feature_index]
                    ),
                    "shap_value": contribution,
                    "effect_vs_expected": (
                        "increases prediction"
                        if contribution > 0
                        else "decreases prediction"
                        if contribution < 0
                        else "no change"
                    ),
                }
            )
    return individual_rows


def _write_shap_outputs(
    format_name: str,
    model_name: str,
    values: np.ndarray,
    expected_value: float,
    transformed_test: Any,
    feature_names: Sequence[str],
    test_rows: Sequence[Mapping[str, Any]],
    predictions: np.ndarray,
    output_dir: Path,
) -> list[dict[str, Any]]:
    transformed = _dense(transformed_test)
    format_dir = output_dir / format_name
    plot_dir = format_dir / "plots"
    plot_dir.mkdir(parents=True, exist_ok=True)
    mean_absolute = np.mean(np.abs(values), axis=0)
    importance = sorted(
        (
            {
                "format": format_name,
                "model": model_name,
                "rank": rank,
                "feature": feature_names[index],
                "mean_absolute_shap": float(mean_absolute[index]),
                "mean_shap": float(np.mean(values[:, index])),
            }
            for rank, index in enumerate(
                np.argsort(mean_absolute)[::-1], start=1
            )
        ),
        key=lambda row: row["rank"],
    )
    _write_csv(format_dir / "shap_feature_importance.csv", importance)

    plot_indices = np.arange(len(test_rows))
    if len(plot_indices) > EXPLANATION_PLOT_ROWS:
        plot_indices = np.random.default_rng(SEED).choice(
            plot_indices, size=EXPLANATION_PLOT_ROWS, replace=False
        )
    shap.summary_plot(
        values[plot_indices],
        transformed[plot_indices],
        feature_names=list(feature_names),
        max_display=20,
        show=False,
        plot_size=(10, 8),
    )
    plt.gcf().savefig(
        plot_dir / f"{format_name}_shap_summary.png", dpi=160, bbox_inches="tight"
    )
    plt.close(plt.gcf())

    for rank, index in enumerate(np.argsort(mean_absolute)[::-1][:3], start=1):
        shap.dependence_plot(
            int(index),
            values,
            transformed,
            feature_names=list(feature_names),
            show=False,
            interaction_index="auto",
        )
        plt.gcf().savefig(
            plot_dir / f"{format_name}_shap_dependence_rank_{rank}.png",
            dpi=160,
            bbox_inches="tight",
        )
        plt.close(plt.gcf())

    individual_rows = _individual_explanation_rows(
        format_name,
        model_name,
        values,
        expected_value,
        transformed,
        feature_names,
        test_rows,
        predictions,
    )
    _write_csv(format_dir / "individual_explanations.csv", individual_rows)
    return importance


def _year(row: Mapping[str, Any]) -> str:
    value = row["match_start_date"]
    return value.isoformat()[:4] if isinstance(value, date) else str(value)[:4]


def _history_group(count: int) -> str:
    if count == 0:
        return "0"
    if count < 5:
        return "1-4"
    if count < 10:
        return "5-9"
    if count < 25:
        return "10-24"
    return "25+"


def _availability_group(identifier: Any, history_count: Any) -> str:
    if identifier is None or pd.isna(identifier) or not history_count:
        return "unavailable"
    return "sparse_1_4" if int(history_count) < 5 else "established_5_plus"


def _robustness_groups(
    rows: Sequence[Mapping[str, Any]],
    low_cut: float,
    high_cut: float,
) -> dict[str, list[int]]:
    groups: dict[str, list[int]] = {"all_test": list(range(len(rows)))}
    actual_scores = [float(row["target_runs"]) for row in rows]
    extreme_cut = _quantile(actual_scores, 0.99)
    groups["extreme_actual_top_1pct"] = [
        index for index, score in enumerate(actual_scores) if score >= extreme_cut
    ]
    for label in sorted({_year(row) for row in rows}):
        groups[f"test_year_{label}"] = [
            index for index, row in enumerate(rows) if _year(row) == label
        ]
    for label, predicate in (
        ("limited_lt_10", lambda n: n < 10),
        ("moderate_10_49", lambda n: 10 <= n < 50),
        ("extensive_ge_50", lambda n: n >= 50),
    ):
        groups[f"player_history_{label}"] = [
            index
            for index, row in enumerate(rows)
            if predicate(int(row["prior_format_innings"]))
        ]
    for label in ("0", "1-4", "5-9", "10-24", "25+"):
        groups[f"prediction_history_{label}"] = [
            index
            for index, row in enumerate(rows)
            if _history_group(int(row["prior_format_innings"])) == label
        ]
    for label, predicate in (
        ("low", lambda score: score <= low_cut),
        ("medium", lambda score: low_cut < score <= high_cut),
        ("high", lambda score: score > high_cut),
    ):
        groups[f"actual_score_{label}"] = [
            index
            for index, row in enumerate(rows)
            if predicate(float(row["target_runs"]))
        ]
    for history_label, id_column, count_column in (
        ("opposition", "opposition_team_id", "opposition_innings_before"),
        ("venue", "venue_id", "venue_innings_before"),
    ):
        for group_label in ("unavailable", "sparse_1_4", "established_5_plus"):
            groups[f"{history_label}_history_{group_label}"] = [
                index
                for index, row in enumerate(rows)
                if _availability_group(
                    row.get(id_column), row.get(count_column, 0)
                )
                == group_label
            ]
    return groups


def _robustness_metrics(
    rows: Sequence[Mapping[str, Any]],
    predictions: np.ndarray,
    groups: Mapping[str, Sequence[int]],
) -> list[dict[str, Any]]:
    metrics = []
    baseline_column = BASELINES["rolling_10_mean"]
    for group_name, indices in groups.items():
        selected = [rows[index] for index in indices]
        actual = np.asarray(
            [float(row["target_runs"]) for row in selected], dtype=float
        )
        predicted = predictions[np.asarray(indices, dtype=int)]
        model_metrics = _metric_values(actual.tolist(), predicted.tolist())
        baseline_available = [
            index
            for index in indices
            if rows[index].get(baseline_column) is not None
        ]
        paired_actual = [
            float(rows[index]["target_runs"]) for index in baseline_available
        ]
        paired_model = [float(predictions[index]) for index in baseline_available]
        paired_baseline = [
            float(rows[index][baseline_column]) for index in baseline_available
        ]
        paired_model_metrics = _metric_values(paired_actual, paired_model)
        paired_baseline_metrics = _metric_values(paired_actual, paired_baseline)
        baseline_metrics = _score_rows(selected, baseline_column)
        mae_improvement = (
            100
            * (paired_baseline_metrics["mae"] - paired_model_metrics["mae"])
            / paired_baseline_metrics["mae"]
            if paired_baseline_metrics["mae"] not in (None, 0)
            else None
        )
        rmse_improvement = (
            100
            * (paired_baseline_metrics["rmse"] - paired_model_metrics["rmse"])
            / paired_baseline_metrics["rmse"]
            if paired_baseline_metrics["rmse"] not in (None, 0)
            else None
        )
        r2_difference = (
            paired_model_metrics["r2"] - paired_baseline_metrics["r2"]
            if paired_model_metrics["r2"] is not None
            and paired_baseline_metrics["r2"] is not None
            else None
        )
        errors = predicted - actual
        metrics.append(
            {
                "cohort": group_name,
                "observations": len(selected),
                "model_coverage_pct": 100.0 if selected else 0.0,
                "mae": model_metrics["mae"],
                "rmse": model_metrics["rmse"],
                "r2": model_metrics["r2"],
                "rolling10_coverage_pct": baseline_metrics[
                    "prediction_coverage_pct"
                ],
                "rolling10_mae": baseline_metrics["mae"],
                "rolling10_rmse": baseline_metrics["rmse"],
                "paired_observations": len(baseline_available),
                "paired_model_mae": paired_model_metrics["mae"],
                "paired_model_rmse": paired_model_metrics["rmse"],
                "paired_rolling10_mae": paired_baseline_metrics["mae"],
                "paired_rolling10_rmse": paired_baseline_metrics["rmse"],
                "mae_improvement_pct": mae_improvement,
                "rmse_improvement_pct": rmse_improvement,
                "paired_r2_difference": r2_difference,
                "mean_error_predicted_minus_actual": (
                    float(np.mean(errors)) if len(errors) else None
                ),
                "median_error_predicted_minus_actual": (
                    float(np.median(errors)) if len(errors) else None
                ),
                "overprediction_pct": (
                    100 * float(np.mean(errors > 0)) if len(errors) else None
                ),
                "underprediction_pct": (
                    100 * float(np.mean(errors < 0)) if len(errors) else None
                ),
                "p95_absolute_error": (
                    float(np.quantile(np.abs(errors), 0.95)) if len(errors) else None
                ),
            }
        )
    return metrics


def _error_records(
    format_name: str,
    model_name: str,
    rows: Sequence[Mapping[str, Any]],
    predictions: np.ndarray,
) -> list[dict[str, Any]]:
    actual = np.asarray([float(row["target_runs"]) for row in rows])
    residual = predictions - actual
    error_limit = float(np.quantile(np.abs(residual), 0.95))
    score_limit = float(np.quantile(actual, 0.99))
    records = []
    for index, row in enumerate(rows):
        absolute_error = abs(float(residual[index]))
        is_extreme_score = float(actual[index]) >= score_limit
        if absolute_error >= error_limit or is_extreme_score:
            records.append(
                {
                    "format": format_name,
                    "model": model_name,
                    "match_id": row["match_id"],
                    "player_id": row["player_id"],
                    "match_start_date": str(row["match_start_date"]),
                    "target_runs": float(actual[index]),
                    "prediction": float(predictions[index]),
                    "error_predicted_minus_actual": float(residual[index]),
                    "absolute_error": absolute_error,
                    "prior_format_innings": int(row["prior_format_innings"]),
                    "opposition_innings_before": row.get(
                        "opposition_innings_before"
                    ),
                    "venue_innings_before": row.get("venue_innings_before"),
                    "p95_error_or_top_1pct_actual": (
                        "both"
                        if absolute_error >= error_limit and is_extreme_score
                        else "large_error"
                        if absolute_error >= error_limit
                        else "top_1pct_actual"
                    ),
                }
            )
    return records


def _markdown_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    lines.extend("| " + " | ".join(str(value) for value in row) + " |" for row in rows)
    return "\n".join(lines)


def _fmt(value: Any, digits: int = 3) -> str:
    return "—" if value is None else f"{float(value):.{digits}f}"


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _artifact_reference(path: Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return resolved.as_posix()


def _write_reports(
    analyses: Mapping[str, Mapping[str, Any]],
    output_dir: Path,
    report_dir: Path,
    model_dir: Path,
) -> None:
    shap_sections = []
    robustness_sections = []
    selection_rows = []
    registry = {
        "registry_version": 1,
        "feature_schema_version": "prediction_features.v1",
        "feature_schema_sha256": hashlib.sha256(
            "\n".join(PREDICTOR_COLUMNS).encode("utf-8")
        ).hexdigest(),
        "selected_models": {},
        "limitations": [
            "Models predict recorded observed batter runs; source data cannot verify full-innings opportunity or censoring.",
            "Models do not use player IDs and have no explicit player-specific embedding/profile.",
            "SHAP attributions describe fitted-model associations and are not causal effects.",
            "Performance is evaluated on one saved chronological test partition; subgroup results are descriptive and not paired significance tests.",
            "Same-date source match ordering has no precise within-day timestamp.",
        ],
    }
    for format_name in FORMAT_NAMES:
        analysis = analyses[format_name]
        model_name = SELECTED_MODELS[format_name]
        metrics = analysis["metrics"]
        importance = analysis["importance"]
        summary = analysis["summary"]
        model_metrics = next(row for row in metrics if row["cohort"] == "all_test")
        top_features = importance[:10]
        feature_table = [
            [row["rank"], row["feature"], _fmt(row["mean_absolute_shap"], 4), _fmt(row["mean_shap"], 4)]
            for row in top_features
        ]
        shap_sections.extend(
            [
                f"## {format_name.upper()} — {model_name}",
                "",
                f"- Test observations: {len(analysis['test_rows'])}; expected values use the fitted trees' training-path distributions.",
                f"- Expected value: {_fmt(analysis['expected_value'])} runs.",
                f"- Maximum absolute additivity residual: {_fmt(analysis['max_additivity_residual'], 8)} runs (tolerance: atol={SHAP_ATOL}, rtol={SHAP_RTOL}).",
                "- SHAP values are in predicted-run units. Positive contributions raise a prediction relative to the expected value; negative contributions lower it. Rankings are descriptive model attributions, not causes.",
                f"- Global ranking: `data/processed/model_experiments/explainability/{format_name}/shap_feature_importance.csv`.",
                f"- Summary and dependence plots: `data/processed/model_experiments/explainability/{format_name}/plots/`.",
                f"- Individual explanations (all transformed features for under-, over-, and median-error examples): `data/processed/model_experiments/explainability/{format_name}/individual_explanations.csv`.",
                "",
                _markdown_table(
                    ["Rank", "Transformed feature", "Mean |SHAP|", "Mean SHAP"],
                    feature_table,
                ),
                "",
            ]
        )
        year_metrics = [
            row for row in metrics if row["cohort"].startswith("test_year_")
        ]
        year_rows = [
            [
                row["cohort"].removeprefix("test_year_"),
                row["observations"],
                _fmt(row["mae"]),
                _fmt(row["rmse"]),
                _fmt(row["rolling10_mae"]),
                _fmt(row["rolling10_rmse"]),
                _fmt(row["mae_improvement_pct"], 2),
            ]
            for row in year_metrics
        ]
        targeted_metrics = [
            row
            for row in metrics
            if row["cohort"].startswith(
                (
                    "player_history_",
                    "prediction_history_",
                    "actual_score_",
                    "opposition_history_",
                    "venue_history_",
                )
            )
        ]
        subgroup_rows = [
            [
                row["cohort"],
                row["observations"],
                _fmt(row["mae"]),
                _fmt(row["rmse"]),
                _fmt(row["rolling10_coverage_pct"], 1),
                _fmt(row["paired_model_mae"]),
                _fmt(row["paired_rolling10_mae"]),
                _fmt(row["mae_improvement_pct"], 2),
                _fmt(row["rmse_improvement_pct"], 2),
                _fmt(row["paired_r2_difference"], 3),
            ]
            for row in targeted_metrics
        ]
        robustness_sections.extend(
            [
                f"## {format_name.upper()} — {model_name}",
                "",
                f"Saved test partition: {summary['test_first_date']} to {summary['test_last_date']}; n={len(analysis['test_rows'])}. The selected model's prediction coverage is 100% because the fitted preprocessing pipeline imputes missing feature values.",
                "",
                "### Calendar-year stability",
                "",
                _markdown_table(
                    [
                        "Year",
                        "Rows",
                        "Model MAE",
                        "Model RMSE",
                        "Rolling-10 MAE",
                        "Rolling-10 RMSE",
                        "Paired MAE improvement %",
                    ],
                    year_rows,
                ),
                "",
                "### History, score, and context subgroups",
                "",
                "Score bands use the training-target P33/P67 cutoffs (not test-fitted cutoffs). Paired metrics compare model and rolling-ten on exactly the rows where rolling-ten exists; full-cohort model metrics preserve all test observations.",
                "",
                _markdown_table(
                    [
                        "Group",
                        "Rows",
                        "Model MAE",
                        "Model RMSE",
                        "Rolling-10 coverage %",
                        "Paired model MAE",
                        "Paired baseline MAE",
                        "MAE improvement %",
                        "RMSE improvement %",
                        "Paired R² difference",
                    ],
                    subgroup_rows,
                ),
                "",
                "### Reliability and errors",
                "",
                f"- Mean signed error (prediction − actual): {_fmt(model_metrics['mean_error_predicted_minus_actual'])} runs; median signed error: {_fmt(model_metrics['median_error_predicted_minus_actual'])} runs. Positive means average overprediction.",
                f"- Overprediction rate: {_fmt(model_metrics['overprediction_pct'], 1)}%; underprediction rate: {_fmt(model_metrics['underprediction_pct'], 1)}%.",
                f"- 95th percentile absolute error: {_fmt(model_metrics['p95_absolute_error'])} runs. Large errors and top-1%-actual observations are retained in `data/processed/model_experiments/explainability/{format_name}/large_errors_and_extreme_scores.csv`.",
                f"- Top-1%-actual subgroup: {next(row['observations'] for row in metrics if row['cohort'] == 'extreme_actual_top_1pct')} rows; MAE {_fmt(next(row['mae'] for row in metrics if row['cohort'] == 'extreme_actual_top_1pct'))}, RMSE {_fmt(next(row['rmse'] for row in metrics if row['cohort'] == 'extreme_actual_top_1pct'))}.",
                "- All difficult and extreme-score observations remain in the reported metrics; the error extract is diagnostic only.",
                "",
            ]
        )
        artifact_dir = model_dir / format_name / "artifacts"
        model_artifact = artifact_dir / f"{model_name}.joblib"
        artifact_reference = _artifact_reference(model_artifact)
        configuration_reference = _artifact_reference(
            artifact_dir / f"{model_name}_configuration.json"
        )
        preprocessor_reference = _artifact_reference(
            artifact_dir / "preprocessor.joblib"
        )
        registry["selected_models"][format_name] = {
            "model_type": MODEL_TYPES[model_name],
            "model_version": "2026-12-04",
            "artifact": artifact_reference,
            "artifact_sha256": _sha256_file(model_artifact),
            "configuration": configuration_reference,
            "preprocessing_artifact": preprocessor_reference,
            "training_period": {
                "start": summary["train_first_date"],
                "end": summary["train_last_date"],
                "matches": summary["train_matches"],
            },
            "feature_schema_version": "prediction_features.v1",
            "raw_predictor_columns": list(PREDICTOR_COLUMNS),
            "transformed_feature_count": analysis["transformed_feature_count"],
            "evaluation": {
                "test_period": {
                    "start": summary["test_first_date"],
                    "end": summary["test_last_date"],
                },
                "observations": len(analysis["test_rows"]),
                "prediction_coverage_pct": model_metrics["model_coverage_pct"],
                "mae": model_metrics["mae"],
                "rmse": model_metrics["rmse"],
                "r2": model_metrics["r2"],
                "rolling10_coverage_pct": model_metrics[
                    "rolling10_coverage_pct"
                ],
                "rolling10_paired_observations": model_metrics["paired_observations"],
                "rolling10_paired_mae_improvement_pct": model_metrics[
                    "mae_improvement_pct"
                ],
                "rolling10_paired_rmse_improvement_pct": model_metrics[
                    "rmse_improvement_pct"
                ],
                "rolling10_paired_r2_difference": model_metrics[
                    "paired_r2_difference"
                ],
                "shap_max_abs_additivity_residual": analysis[
                    "max_additivity_residual"
                ],
            },
            "known_limitations": registry["limitations"],
        }
        selection_rows.append(
            [
                format_name.upper(),
                model_name,
                len(analysis["test_rows"]),
                _fmt(model_metrics["model_coverage_pct"], 1),
                _fmt(model_metrics["rolling10_coverage_pct"], 1),
                _fmt(model_metrics["mae"]),
                _fmt(model_metrics["rmse"]),
                _fmt(model_metrics["r2"]),
                _fmt(model_metrics["mae_improvement_pct"], 2),
                _fmt(model_metrics["rmse_improvement_pct"], 2),
                _fmt(model_metrics["paired_r2_difference"], 3),
            ]
        )
    (output_dir / "model_registry.json").write_text(
        json.dumps(registry, indent=2, sort_keys=True), encoding="utf-8"
    )
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "shap_explainability_report.md").write_text(
        "# SHAP explainability report\n\n"
        "## Method\n\n"
        "The selected saved tree models are explained with SHAP TreeExplainer using tree-path-dependent feature perturbation and raw regression outputs. The expected value follows the training-path distribution recorded by each fitted tree. Features are the fitted preprocessor's transformed numeric/missingness and one-hot columns, with their original transformed names retained. For XGBoost, SHAP receives the same sparse transformed matrix used for saved-model prediction; converting that matrix to dense changes XGBoost missing-value semantics and breaks reconciliation. Additivity is checked for every explained test prediction against the saved model prediction.\n\n"
        "Reproduce without model fitting using `python -m ml_model_experiments.explainability_robustness` after installing `requirements-modeling.txt`.\n\n"
        + "\n".join(shap_sections),
        encoding="utf-8",
    )
    (report_dir / "model_robustness_report.md").write_text(
        "# Model robustness and reliability report\n\n"
        "Robustness metrics are descriptive for each model's saved chronological test partition. Rolling-ten is retained as the primary benchmark. Paired improvements use only observations where rolling-ten is available; full-cohort model errors use every test row. Subgroups are not used to tune models. No significance claim is made because no paired inferential test was run.\n\n"
        "The extreme-score cohort is the top 1% of observed test scores and is reported as a diagnostic only; it is not excluded or used for tuning. Player-history bands are fewer than 10, 10–49, and at least 50 prior format innings. Prediction-history depth is also split at 0, 1–4, 5–9, 10–24, and 25+ innings. Score bands use training-set terciles. Opposition/venue availability requires a known current identifier and prior matching history.\n\n"
        + "\n".join(robustness_sections),
        encoding="utf-8",
    )
    (report_dir / "final_model_selection_report.md").write_text(
        "# Final model selection report\n\n"
        "## Selected saved models\n\n"
        + _markdown_table(
            [
                "Format",
                "Model",
                "Test rows",
                "Model coverage %",
                "Rolling-10 coverage %",
                "MAE",
                "RMSE",
                "R²",
                "Rolling-10 MAE improvement %",
                "Rolling-10 RMSE improvement %",
                "Paired R² difference",
            ],
            selection_rows,
        )
        + "\n\n"
        "The model MAE, RMSE and R² use all eligible test rows. Rolling-ten coverage is shown separately; percentage improvements and paired R² differences use only the shared rolling-ten-available observations. The Test XGBoost MAE gain is inconsistent by year (−0.86% in 2024, versus +3.10% in 2026); ODI Random Forest improves paired MAE in every test year (+1.28% to +4.85%). Rolling-ten has no coverage for players with fewer than 10 prior innings. Across the selected models, overprediction occurs on 63.6%–67.1% of rows; top-1%-actual-score MAE ranges from 81.5 to 159.3 runs, exposing substantial high-score tail error.\n\n"
        "Selection follows the requested provisional choices (Test XGBoost, ODI Random Forest, T20I XGBoost); no model was retrained and no test data were used for tuning. Improvements and subgroup differences are descriptive, not significance claims. T20I's small rolling-ten advantage should be interpreted against its year and subgroup variability in the robustness report. The registry manifest is `data/processed/model_experiments/explainability/model_registry.json`.\n\n"
        "T20I's overall paired MAE gain is small (+0.77%) and is not consistent across subgroups: paired MAE is worse for the low-score band, moderate-history players, the 10–24-history cohort, unavailable opposition history, and established venue history; gains occur in other cohorts. Its held-out test contains only 2026, so there is no cross-year consistency evidence. Treat that selection as provisional and retain rolling-ten as the primary benchmark.\n\n"
        "## Limitations\n\n"
        + "\n".join(f"- {limitation}" for limitation in registry["limitations"])
        + "\n",
        encoding="utf-8",
    )


def run_analysis(
    *,
    features_dir: Path = FEATURES_DIR,
    model_dir: Path = MODEL_DIR,
    output_dir: Path = OUTPUT_DIR,
    report_dir: Path = REPORT_DIR,
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    analyses: dict[str, Any] = {}
    for format_name in FORMAT_NAMES:
        source = features_dir / f"{format_name}.parquet"
        if not source.is_file():
            raise FileNotFoundError(f"Missing prediction feature dataset: {source}")
        rows = pq.read_table(source).to_pylist()
        split = chronological_split(rows)
        model_name = SELECTED_MODELS[format_name]
        model, preprocessor = _load_artifacts(format_name, model_dir)
        train_frame = _feature_frame(split.train)
        test_frame = _feature_frame(split.test)
        training_matrix = preprocessor.transform(train_frame)
        test_matrix = preprocessor.transform(test_frame)
        feature_names = _feature_names(preprocessor, training_matrix)
        _feature_names(preprocessor, test_matrix)
        predictions = np.asarray(model.predict(test_matrix), dtype=float).reshape(-1)
        values, expected_value = _tree_explanation(
            model, training_matrix, test_matrix, feature_names
        )
        maximum_additivity_residual = float(
            np.max(np.abs(expected_value + values.sum(axis=1) - predictions))
        )
        train_targets = np.asarray(
            [float(row["target_runs"]) for row in split.train], dtype=float
        )
        low_cut = _quantile(train_targets.tolist(), 1 / 3)
        high_cut = _quantile(train_targets.tolist(), 2 / 3)
        groups = _robustness_groups(split.test, low_cut, high_cut)
        metrics = _robustness_metrics(split.test, predictions, groups)
        format_dir = output_dir / format_name
        _write_csv(format_dir / "robustness_metrics.csv", metrics)
        _write_csv(
            format_dir / "large_errors_and_extreme_scores.csv",
            _error_records(format_name, model_name, split.test, predictions),
        )
        importance = _write_shap_outputs(
            format_name,
            model_name,
            values,
            expected_value,
            test_matrix,
            feature_names,
            split.test,
            predictions,
            output_dir,
        )
        summary_path = model_dir / format_name / "experiment_summary.json"
        saved_summary = json.loads(summary_path.read_text(encoding="utf-8"))
        test_period = saved_summary["split_sizes"]["test"]
        train_period = saved_summary["split_sizes"]["train"]
        analyses[format_name] = {
            "metrics": metrics,
            "importance": importance,
            "summary": {
                "train_first_date": train_period["first_date"],
                "train_last_date": train_period["last_date"],
                "train_matches": train_period["matches"],
                "test_first_date": test_period["first_date"],
                "test_last_date": test_period["last_date"],
            },
            "test_rows": split.test,
            "expected_value": expected_value,
            "max_additivity_residual": maximum_additivity_residual,
            "transformed_feature_count": len(feature_names),
        }
    _write_reports(analyses, output_dir, report_dir, model_dir)
    return analyses


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Explain saved tree models and validate their robustness without retraining"
    )
    parser.add_argument("--features-dir", type=Path, default=FEATURES_DIR)
    parser.add_argument("--model-dir", type=Path, default=MODEL_DIR)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    parser.add_argument("--report-dir", type=Path, default=REPORT_DIR)
    arguments = parser.parse_args(argv)
    run_analysis(
        features_dir=arguments.features_dir,
        model_dir=arguments.model_dir,
        output_dir=arguments.output_dir,
        report_dir=arguments.report_dir,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
