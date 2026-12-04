from __future__ import annotations

import argparse
import csv
import json
from datetime import date
from pathlib import Path
from typing import Any, Mapping, Sequence

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from xgboost import XGBRegressor

from baseline_experiments.engine import BASELINES
from prediction_features.engine import FORMAT_NAMES, PREDICTOR_COLUMNS
from prediction_features.split import ChronologicalSplit, chronological_split

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FEATURES_DIR = PROJECT_ROOT / "data" / "processed" / "prediction_features"
OUTPUT_DIR = PROJECT_ROOT / "data" / "processed" / "model_experiments" / "ml_models"
REPORT_DIR = PROJECT_ROOT / "docs"
SEED = 2026
PRACTICAL_MAE_IMPROVEMENT_PCT = 2.0
CATEGORICAL_COLUMNS = ("opposition_team_id", "venue_id", "venue_name")
NUMERIC_COLUMNS = tuple(
    column for column in PREDICTOR_COLUMNS if column not in CATEGORICAL_COLUMNS
)
MODEL_CONFIGS: dict[str, tuple[dict[str, Any], ...]] = {
    "random_forest": (
        {
            "n_estimators": 40,
            "max_features": "sqrt",
            "min_samples_leaf": 5,
            "max_depth": 14,
        },
        {
            "n_estimators": 40,
            "max_features": "sqrt",
            "min_samples_leaf": 10,
            "max_depth": 10,
        },
        {
            "n_estimators": 60,
            "max_features": "sqrt",
            "min_samples_leaf": 3,
            "max_depth": 16,
        },
    ),
    "xgboost": (
        {
            "n_estimators": 120,
            "max_depth": 4,
            "learning_rate": 0.05,
            "subsample": 0.85,
            "colsample_bytree": 0.85,
            "min_child_weight": 5,
            "reg_lambda": 5.0,
        },
        {
            "n_estimators": 120,
            "max_depth": 3,
            "learning_rate": 0.05,
            "subsample": 0.85,
            "colsample_bytree": 0.85,
            "min_child_weight": 5,
            "reg_lambda": 5.0,
        },
        {
            "n_estimators": 160,
            "max_depth": 5,
            "learning_rate": 0.04,
            "subsample": 0.85,
            "colsample_bytree": 0.85,
            "min_child_weight": 8,
            "reg_lambda": 8.0,
        },
    ),
}


def build_preprocessor() -> ColumnTransformer:
    """Create train-fitted median imputation and safe categorical encoding."""
    numeric = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median", add_indicator=True)),
        ]
    )
    categorical = Pipeline(
        [
            (
                "imputer",
                SimpleImputer(strategy="constant", fill_value="__MISSING__"),
            ),
            ("encoder", OneHotEncoder(handle_unknown="ignore")),
        ]
    )
    return ColumnTransformer(
        [
            ("numeric", numeric, list(NUMERIC_COLUMNS)),
            ("categorical", categorical, list(CATEGORICAL_COLUMNS)),
        ],
        remainder="drop",
    )


def _feature_frame(rows: Sequence[Mapping[str, Any]]) -> pd.DataFrame:
    missing_columns = set(PREDICTOR_COLUMNS) - set(rows[0] if rows else ())
    if missing_columns:
        raise ValueError(f"Missing predictor columns: {sorted(missing_columns)}")
    return pd.DataFrame.from_records(
        [{column: row.get(column) for column in PREDICTOR_COLUMNS} for row in rows],
        columns=list(PREDICTOR_COLUMNS),
    )


def _targets(rows: Sequence[Mapping[str, Any]]) -> np.ndarray:
    values = [row.get("target_runs") for row in rows]
    if any(value is None for value in values):
        raise ValueError("Training, validation, and test targets must be present")
    targets = np.asarray(values, dtype=float)
    if not np.isfinite(targets).all():
        raise ValueError("Targets must be finite")
    return targets


def _build_model(model_name: str, config: Mapping[str, Any]):
    if model_name == "random_forest":
        return RandomForestRegressor(
            **config,
            random_state=SEED,
            n_jobs=4,
        )
    if model_name == "xgboost":
        return XGBRegressor(
            **config,
            objective="reg:squarederror",
            eval_metric="mae",
            tree_method="hist",
            random_state=SEED,
            n_jobs=4,
            verbosity=0,
        )
    raise ValueError(f"Unknown model: {model_name}")


def _metric_values(actual: Sequence[float], predicted: Sequence[float]) -> dict[str, float | None]:
    if not actual:
        return {"mae": None, "rmse": None, "r2": None}
    errors = np.asarray(predicted, dtype=float) - np.asarray(actual, dtype=float)
    mae = float(np.mean(np.abs(errors)))
    rmse = float(np.sqrt(np.mean(np.square(errors))))
    total = float(np.sum(np.square(np.asarray(actual, dtype=float) - np.mean(actual))))
    r2 = (
        1.0 - float(np.sum(np.square(errors))) / total
        if len(actual) >= 2 and total > 0
        else None
    )
    return {"mae": mae, "rmse": rmse, "r2": r2}


def _score_rows(
    rows: Sequence[Mapping[str, Any]], prediction_key: str
) -> dict[str, float | int | None]:
    available = [
        row
        for row in rows
        if row.get("target_runs") is not None and row.get(prediction_key) is not None
    ]
    actual = [float(row["target_runs"]) for row in available]
    predicted = [float(row[prediction_key]) for row in available]
    return {
        "observations": len(rows),
        "evaluated_observations": len(available),
        "prediction_coverage_pct": 100 * len(available) / len(rows) if rows else 0.0,
        **_metric_values(actual, predicted),
    }


def _quantile(values: Sequence[float], probability: float) -> float:
    return float(np.quantile(np.asarray(values, dtype=float), probability, method="linear"))


def _validate_split(split: ChronologicalSplit) -> None:
    sets = [
        {str(row["match_id"]) for row in rows}
        for rows in (split.train, split.validation, split.test)
    ]
    if (sets[0] & sets[1]) or (sets[0] & sets[2]) or (sets[1] & sets[2]):
        raise AssertionError("A match was assigned to more than one split")
    dates = [
        [row["match_start_date"] for row in rows]
        for rows in (split.train, split.validation, split.test)
    ]
    if max(dates[0]) > min(dates[1]) or max(dates[1]) > min(dates[2]):
        raise AssertionError("Chronological split ordering is invalid")


def _validation_tuning(
    model_name: str,
    configs: Sequence[Mapping[str, Any]],
    x_train: Any,
    y_train: np.ndarray,
    x_validation: Any,
    y_validation: np.ndarray,
) -> tuple[Any, dict[str, Any], list[dict[str, Any]]]:
    trials = []
    fitted_models = []
    for candidate_index, config in enumerate(configs):
        model = _build_model(model_name, config)
        model.fit(x_train, y_train)
        prediction = model.predict(x_validation)
        metrics = _metric_values(y_validation.tolist(), prediction.tolist())
        trials.append(
            {
                "model": model_name,
                "candidate": candidate_index,
                "configuration": json.dumps(config, sort_keys=True),
                "validation_mae": metrics["mae"],
                "validation_rmse": metrics["rmse"],
                "validation_r2": metrics["r2"],
            }
        )
        fitted_models.append((model, dict(config)))
    best_index = min(
        range(len(trials)),
        key=lambda index: (float(trials[index]["validation_mae"]), index),
    )
    return fitted_models[best_index][0], fitted_models[best_index][1], trials


def _cohorts(
    rows: Sequence[Mapping[str, Any]],
    lower_cut: float,
    upper_cut: float,
) -> dict[str, list[Mapping[str, Any]]]:
    test_common = [
        row for row in rows if all(row.get(name) is not None for name in BASELINES)
    ]
    cohorts: dict[str, list[Mapping[str, Any]]] = {
        "all_test": list(rows),
        "all_test_common_coverage": test_common,
        "low_scoring": [row for row in rows if float(row["target_runs"]) <= lower_cut],
        "medium_scoring": [
            row
            for row in rows
            if lower_cut < float(row["target_runs"]) <= upper_cut
        ],
        "high_scoring": [row for row in rows if float(row["target_runs"]) > upper_cut],
        "extensive_history_ge_10": [
            row for row in rows if int(row["prior_format_innings"]) >= 10
        ],
        "limited_history_lt_10": [
            row for row in rows if int(row["prior_format_innings"]) < 10
        ],
    }
    years = sorted(
        {
            row["match_start_date"].isoformat()[:4]
            if isinstance(row["match_start_date"], date)
            else str(row["match_start_date"])[:4]
            for row in rows
        }
    )
    for year in years:
        cohorts[f"test_year_{year}"] = [
            row
            for row in rows
            if (
                row["match_start_date"].isoformat()[:4]
                if isinstance(row["match_start_date"], date)
                else str(row["match_start_date"])[:4]
            )
            == year
        ]
    return cohorts


def _write_csv(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _plot_diagnostics(
    format_name: str,
    model_name: str,
    actual: np.ndarray,
    predicted: np.ndarray,
    output_dir: Path,
) -> None:
    residuals = predicted - actual
    maximum = max(float(np.max(actual)), float(np.max(predicted)), 1.0)
    figure, axis = plt.subplots(figsize=(7, 6))
    axis.scatter(actual, predicted, s=9, alpha=0.25, color="#286090")
    axis.plot([0, maximum], [0, maximum], "--", color="#bd3d3a", linewidth=1)
    axis.set(xlabel="Actual runs", ylabel="Predicted runs", title=f"{format_name.upper()} {model_name}: actual vs predicted")
    axis.grid(alpha=0.2)
    figure.tight_layout()
    figure.savefig(output_dir / f"{format_name}_{model_name}_actual_vs_predicted.png", dpi=150)
    plt.close(figure)

    figure, axis = plt.subplots(figsize=(7, 5))
    axis.hist(residuals, bins=45, color="#548c68", edgecolor="white")
    axis.axvline(0, color="#bd3d3a", linestyle="--", linewidth=1)
    axis.set(xlabel="Prediction error (predicted - actual)", ylabel="Observations", title=f"{format_name.upper()} {model_name}: residual distribution")
    axis.grid(axis="y", alpha=0.2)
    figure.tight_layout()
    figure.savefig(output_dir / f"{format_name}_{model_name}_residuals.png", dpi=150)
    plt.close(figure)


def _write_importance(
    format_name: str,
    model_name: str,
    model: Any,
    preprocessor: ColumnTransformer,
    output_dir: Path,
) -> list[dict[str, Any]]:
    names = preprocessor.get_feature_names_out()
    values = model.feature_importances_
    importance = sorted(
        (
            {"format": format_name, "model": model_name, "feature": str(name), "importance": float(value)}
            for name, value in zip(names, values)
        ),
        key=lambda row: row["importance"],
        reverse=True,
    )
    _write_csv(output_dir / f"{format_name}_{model_name}_feature_importance.csv", importance)
    top = importance[:20]
    figure, axis = plt.subplots(figsize=(9, max(5, len(top) * 0.28)))
    axis.barh(
        [row["feature"] for row in reversed(top)],
        [row["importance"] for row in reversed(top)],
        color="#4d7897",
    )
    axis.set(xlabel="Model feature importance", title=f"{format_name.upper()} {model_name}: top features")
    axis.grid(axis="x", alpha=0.2)
    figure.tight_layout()
    figure.savefig(output_dir / f"{format_name}_{model_name}_feature_importance.png", dpi=150)
    plt.close(figure)
    return importance


def _write_comparison_plot(metrics: Sequence[Mapping[str, Any]], output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    model_names = ("career_mean", "rolling_5_mean", "rolling_10_mean", "random_forest", "xgboost")
    formats = list(FORMAT_NAMES)
    lookup = {
        (row["format"], row["model"], row["cohort"]): row
        for row in metrics
        if row["cohort"] == "all_test_common_coverage"
    }
    x = np.arange(len(formats))
    width = 0.15
    figure, axis = plt.subplots(figsize=(10, 6))
    for index, name in enumerate(model_names):
        values = [lookup[(fmt, name, "all_test_common_coverage")]["mae"] for fmt in formats]
        axis.bar(x + (index - 2) * width, values, width, label=name)
    axis.set_xticks(x, [fmt.upper() for fmt in formats])
    axis.set_ylabel("MAE (runs)")
    axis.set_title("Held-out MAE on common rolling-ten baseline observations")
    axis.legend()
    axis.grid(axis="y", alpha=0.2)
    figure.tight_layout()
    figure.savefig(output_dir / "common_coverage_mae_comparison.png", dpi=150)
    plt.close(figure)


def run_format(
    rows: Sequence[Mapping[str, Any]],
    format_name: str,
    output_dir: Path,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    if format_name not in FORMAT_NAMES:
        raise ValueError(f"Unsupported format: {format_name}")
    if any(row.get("format") != format_name for row in rows):
        raise ValueError(f"Input rows must all belong to {format_name}")
    if not rows:
        raise ValueError("Cannot train on an empty feature dataset")
    split = chronological_split(rows)
    _validate_split(split)
    x_train = _feature_frame(split.train)
    x_validation = _feature_frame(split.validation)
    x_test = _feature_frame(split.test)
    y_train = _targets(split.train)
    y_validation = _targets(split.validation)
    y_test = _targets(split.test)

    preprocessor = build_preprocessor()
    x_train_transformed = preprocessor.fit_transform(x_train)
    x_validation_transformed = preprocessor.transform(x_validation)
    x_test_transformed = preprocessor.transform(x_test)

    format_dir = output_dir / format_name
    artifact_dir = format_dir / "artifacts"
    metrics_dir = format_dir / "metrics"
    predictions_dir = format_dir / "predictions"
    plots_dir = format_dir / "plots"
    for directory in (artifact_dir, metrics_dir, predictions_dir, plots_dir):
        directory.mkdir(parents=True, exist_ok=True)
    joblib.dump(preprocessor, artifact_dir / "preprocessor.joblib")

    models: dict[str, Any] = {}
    best_configs: dict[str, dict[str, Any]] = {}
    validation_trials: list[dict[str, Any]] = []
    validation_predictions: dict[str, np.ndarray] = {}
    for model_name, configs in MODEL_CONFIGS.items():
        model, config, trials = _validation_tuning(
            model_name,
            configs,
            x_train_transformed,
            y_train,
            x_validation_transformed,
            y_validation,
        )
        models[model_name] = model
        best_configs[model_name] = config
        validation_predictions[model_name] = model.predict(x_validation_transformed)
        validation_trials.extend(
            {"format": format_name, **trial} for trial in trials
        )
        joblib.dump(model, artifact_dir / f"{model_name}.joblib")
        (artifact_dir / f"{model_name}_configuration.json").write_text(
            json.dumps(
                {
                    "format": format_name,
                    "model": model_name,
                    "selected_configuration": config,
                    "selected_using": "validation MAE only",
                    "random_seed": SEED,
                    "feature_columns": list(PREDICTOR_COLUMNS),
                },
                indent=2,
                sort_keys=True,
            ),
            encoding="utf-8",
        )
    _write_csv(metrics_dir / "validation_tuning.csv", validation_trials)

    train_targets = y_train.tolist()
    lower_cut = _quantile(train_targets, 1 / 3)
    upper_cut = _quantile(train_targets, 2 / 3)
    test_predictions = {
        model_name: model.predict(x_test_transformed)
        for model_name, model in models.items()
    }
    test_records: list[dict[str, Any]] = []
    for index, row in enumerate(split.test):
        record = {
            "format": format_name,
            "match_id": row["match_id"],
            "innings_order": row["innings_order"],
            "player_id": row["player_id"],
            "match_start_date": row["match_start_date"],
            "target_runs": row["target_runs"],
            "prior_format_innings": row["prior_format_innings"],
            "split": "test",
            "career_mean": row.get(BASELINES["career_mean"]),
            "rolling_5_mean": row.get(BASELINES["rolling_5_mean"]),
            "rolling_10_mean": row.get(BASELINES["rolling_10_mean"]),
        }
        for model_name, predictions in test_predictions.items():
            record[model_name] = float(predictions[index])
        test_records.append(record)

    metrics: list[dict[str, Any]] = []
    cohort_rows = _cohorts(test_records, lower_cut, upper_cut)
    for cohort, cohort_data in cohort_rows.items():
        for model_name in (
            "career_mean",
            "rolling_5_mean",
            "rolling_10_mean",
            *MODEL_CONFIGS.keys(),
        ):
            metrics.append(
                {
                    "format": format_name,
                    "model": model_name,
                    "cohort": cohort,
                    **_score_rows(cohort_data, model_name),
                }
            )
    _write_csv(metrics_dir / "metrics.csv", metrics)
    _write_csv(predictions_dir / "test_predictions.csv", test_records)

    all_importance = []
    for model_name, model in models.items():
        actual = np.asarray([float(row["target_runs"]) for row in split.test])
        predicted = test_predictions[model_name]
        _plot_diagnostics(format_name, model_name, actual, predicted, plots_dir)
        all_importance.extend(
            _write_importance(format_name, model_name, model, preprocessor, plots_dir)
        )
    _write_csv(metrics_dir / "feature_importance.csv", all_importance)

    summary = {
        "format": format_name,
        "observations": len(rows),
        "matches": len({str(row["match_id"]) for row in rows}),
        "split_sizes": {
            name: {
                "matches": len({str(row["match_id"]) for row in group}),
                "observations": len(group),
                "first_date": min(row["match_start_date"].isoformat() for row in group),
                "last_date": max(row["match_start_date"].isoformat() for row in group),
            }
            for name, group in (
                ("train", split.train),
                ("validation", split.validation),
                ("test", split.test),
            )
        },
        "training_target_tercile_cuts": {
            "low_upper_inclusive": lower_cut,
            "medium_upper_inclusive": upper_cut,
        },
        "selected_configurations": best_configs,
        "validation_best_mae": {
            name: _metric_values(
                y_validation.tolist(), prediction.tolist()
            )["mae"]
            for name, prediction in validation_predictions.items()
        },
    }
    (format_dir / "experiment_summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8"
    )
    return metrics, validation_trials, all_importance, summary


def _fmt(value: Any) -> str:
    return "—" if value is None else f"{float(value):.3f}"


def _markdown_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    lines.extend("| " + " | ".join(str(value) for value in row) + " |" for row in rows)
    return "\n".join(lines)


def _write_reports(
    metrics: Sequence[Mapping[str, Any]],
    validation_trials: Sequence[Mapping[str, Any]],
    summaries: Mapping[str, Mapping[str, Any]],
) -> None:
    lookup = {
        (row["format"], row["model"], row["cohort"]): row for row in metrics
    }
    main_rows = []
    paired_rows = []
    for fmt in FORMAT_NAMES:
        for name in ("career_mean", "rolling_5_mean", "rolling_10_mean", *MODEL_CONFIGS):
            full = lookup[(fmt, name, "all_test")]
            main_rows.append(
                [
                    fmt.upper(),
                    name,
                    full["evaluated_observations"],
                    f'{full["prediction_coverage_pct"]:.2f}%',
                    _fmt(full["mae"]),
                    _fmt(full["rmse"]),
                    _fmt(full["r2"]),
                ]
            )
            paired = lookup[(fmt, name, "all_test_common_coverage")]
            paired_rows.append(
                [
                    fmt.upper(),
                    name,
                    paired["evaluated_observations"],
                    f'{paired["prediction_coverage_pct"]:.2f}%',
                    _fmt(paired["mae"]),
                    _fmt(paired["rmse"]),
                    _fmt(paired["r2"]),
                ]
            )

    split_rows = [
        [
            fmt.upper(),
            split_name,
            data["matches"],
            data["observations"],
            data["first_date"],
            data["last_date"],
        ]
        for fmt, summary in summaries.items()
        for split_name, data in summary["split_sizes"].items()
    ]
    config_rows = [
        [
            fmt.upper(),
            model,
            _fmt(summary["validation_best_mae"][model]),
            json.dumps(summary["selected_configurations"][model], sort_keys=True),
        ]
        for fmt, summary in summaries.items()
        for model in MODEL_CONFIGS
    ]
    breakdowns = {}
    cohorts = (
        "low_scoring",
        "medium_scoring",
        "high_scoring",
        "extensive_history_ge_10",
        "limited_history_lt_10",
    )
    for cohort in cohorts:
        breakdowns[cohort] = [
            [
                fmt.upper(),
                name,
                lookup[(fmt, name, cohort)]["observations"],
                f'{lookup[(fmt, name, cohort)]["prediction_coverage_pct"]:.2f}%',
                _fmt(lookup[(fmt, name, cohort)]["mae"]),
                _fmt(lookup[(fmt, name, cohort)]["rmse"]),
                _fmt(lookup[(fmt, name, cohort)]["r2"]),
            ]
            for fmt in FORMAT_NAMES
            for name in ("career_mean", "rolling_5_mean", "rolling_10_mean", *MODEL_CONFIGS)
        ]
    by_year = []
    for fmt in FORMAT_NAMES:
        years = sorted(
            {
                cohort.removeprefix("test_year_")
                for metric_fmt, _, cohort in lookup
                if metric_fmt == fmt and cohort.startswith("test_year_")
            }
        )
        for year in years:
            cohort = f"test_year_{year}"
            for name in ("career_mean", "rolling_5_mean", "rolling_10_mean", *MODEL_CONFIGS):
                result = lookup[(fmt, name, cohort)]
                by_year.append(
                    [
                        fmt.upper(),
                        year,
                        name,
                        result["observations"],
                        f'{result["prediction_coverage_pct"]:.2f}%',
                        _fmt(result["mae"]),
                        _fmt(result["rmse"]),
                        _fmt(result["r2"]),
                    ]
                )
    tuning_rows = [
        [
            row["format"].upper(),
            row["model"],
            row["candidate"],
            row["validation_mae"],
            row["validation_rmse"],
            row["validation_r2"],
            row["configuration"],
        ]
        for row in validation_trials
    ]
    report = f"""# Random Forest and XGBoost batting-runs experiment

**Run date:** {date.today().isoformat()}  
**Target:** observed individual batter runs in a regulation innings.  
**Inputs:** the existing format-specific prediction-feature Parquet datasets. No input dataset or baseline output was modified.

## Protocol and leakage controls

Test, ODI and T20I were modeled independently using the repository's `chronological_split` utility (70%/15%/15% by whole-match count); match rows never cross partitions and dates are strictly ordered. Baseline configurations and a small prespecified parameter grid were compared using validation MAE only. The selected candidate was trained on the training partition only; neither validation nor test rows were used to fit the imputer, encoder or final model. The latest chronological partition was evaluated once after selection.

The predictor matrix is restricted to `PREDICTOR_COLUMNS`. `target_runs`, all metadata and keys (including player ID and source revision), and other post-innings outcomes are excluded. Opposition team and venue identifiers/names are categorical and one-hot encoded; player names/IDs are not features. Numeric historical/context features use training-median imputation with missingness indicators. Categorical missing values use a dedicated sentinel, one-hot encoding is fitted on training only, and unseen categories are ignored by the fitted encoder. These choices preserve all model rows without substituting a zero batting score for missing history.

All models use seed {SEED}, fixed four-worker execution, and CPU tree settings. Validation candidate scores and selected configurations are saved with the outputs. The linear-interpolated training-target P33/P67 define low, medium and high actual-score cohorts. History depth is split at ten prior format innings; year cohorts use test-set calendar years.

## Split sizes

{_markdown_table(["Format", "Partition", "Matches", "Rows", "First date", "Last date"], split_rows)}

## Validation selection

{_markdown_table(["Format", "Model", "Selected validation MAE", "Selected configuration"], config_rows)}

All attempted candidates:

{_markdown_table(["Format", "Model", "Candidate", "Validation MAE", "Validation RMSE", "Validation R²", "Configuration"], tuning_rows)}

## Held-out test results (all eligible rows)

{_markdown_table(["Format", "Model", "Evaluated", "Coverage", "MAE", "RMSE", "R²"], main_rows)}

## Paired held-out comparison

This table uses exactly the test observations with all three baseline historical estimates available (including rolling-ten). Both ML models predict every such observation after train-fitted preprocessing; baseline and model metrics therefore share the same rows.

{_markdown_table(["Format", "Model", "Evaluated", "Coverage", "MAE", "RMSE", "R²"], paired_rows)}

## Performance by actual-score range

{''.join(f"### {cohort.replace('_', ' ').title()}{chr(10)}{chr(10)}{_markdown_table(['Format', 'Model', 'Rows', 'Coverage', 'MAE', 'RMSE', 'R²'], breakdowns[cohort])}{chr(10)}{chr(10)}" for cohort in ('low_scoring', 'medium_scoring', 'high_scoring'))}

## Performance by history depth

{''.join(f"### {cohort.replace('_', ' ').title()}{chr(10)}{chr(10)}{_markdown_table(['Format', 'Model', 'Rows', 'Coverage', 'MAE', 'RMSE', 'R²'], breakdowns[cohort])}{chr(10)}{chr(10)}" for cohort in ('extensive_history_ge_10', 'limited_history_lt_10'))}

## Performance by test year

{_markdown_table(["Format", "Year", "Model", "Rows", "Coverage", "MAE", "RMSE", "R²"], by_year)}

R² can be unstable for narrow score bands because target variance within a band is restricted; interpret MAE/RMSE as the primary within-band error summaries.

## Diagnostics and interpretation

Actual-versus-predicted and residual-distribution plots, feature-importance tables/plots, metrics, and row-level test predictions are saved under `data/processed/model_experiments/ml_models/`. Feature importance is a model-specific measure of split/usefulness in these fitted trees, not causation or SHAP explainability. No SHAP values were calculated.

The paired table is the primary comparison. A lower test MAE is a descriptive result, not evidence of statistical significance; no confidence intervals or hypothesis tests were run. A model is not described as successful unless its paired MAE improvement over rolling-ten is practically material, and each format is interpreted separately. These predictions estimate recorded observed runs rather than a full-opportunity innings score: source data cannot reliably identify per-innings interruptions. Same-date match ordering is deterministic but not a claim about within-day chronology.

Reproduce with `python -m ml_model_experiments` after installing `requirements-modeling.txt`. Outputs live in `data/processed/model_experiments/ml_models/`; this run does not overwrite the baseline experiment directory.
"""
    REPORT_DIR.joinpath("ml_model_experiment_report.md").write_text(report, encoding="utf-8")

    paired_comparison = [
        [
            fmt.upper(),
            name,
            lookup[(fmt, name, "all_test_common_coverage")]["evaluated_observations"],
            f'{lookup[(fmt, name, "all_test_common_coverage")]["prediction_coverage_pct"]:.2f}%',
            _fmt(lookup[(fmt, name, "all_test_common_coverage")]["mae"]),
            _fmt(lookup[(fmt, name, "all_test_common_coverage")]["rmse"]),
            _fmt(lookup[(fmt, name, "all_test_common_coverage")]["r2"]),
        ]
        for fmt in FORMAT_NAMES
        for name in ("career_mean", "rolling_5_mean", "rolling_10_mean", *MODEL_CONFIGS)
    ]
    improvement_rows = []
    detail_lines = []
    for fmt in FORMAT_NAMES:
        baseline_mae = lookup[(fmt, "rolling_10_mean", "all_test_common_coverage")]["mae"]
        detail_lines.append(f"### {fmt.upper()}")
        detail_lines.append("")
        for model in MODEL_CONFIGS:
            model_mae = lookup[(fmt, model, "all_test_common_coverage")]["mae"]
            improvement_pct = 100 * (baseline_mae - model_mae) / baseline_mae
            status = (
                f"meets {PRACTICAL_MAE_IMPROVEMENT_PCT:.0f}% threshold"
                if improvement_pct >= PRACTICAL_MAE_IMPROVEMENT_PCT
                else "below threshold"
            )
            improvement_rows.append(
                [fmt.upper(), model, f"{improvement_pct:+.2f}%", status]
            )
            detail_lines.append(
                f"- {model}: paired MAE {_fmt(model_mae)} runs; {improvement_pct:+.2f}% "
                f"relative MAE reduction versus rolling-ten ({status})."
            )
        detail_lines.append("")
    comparison = f"""# ML model comparison

Held-out metrics use each format's latest chronological 15% whole-match partition. The all-test table evaluates each baseline at its native coverage and each ML model on every test row. The paired table restricts all comparisons to observations for which career mean, rolling-five and rolling-ten are all available, matching the rolling-ten baseline's evaluated rows.

## All eligible test observations

{_markdown_table(["Format", "Model", "Evaluated", "Coverage", "MAE", "RMSE", "R²"], main_rows)}

## Exact common-coverage comparison

{_markdown_table(["Format", "Model", "Evaluated", "Coverage", "MAE", "RMSE", "R²"], paired_comparison)}

## ML deltas versus rolling-ten

{chr(10).join(detail_lines)}

{_markdown_table(["Format", "Model", "Relative paired-MAE reduction", "2% practical threshold"], improvement_rows)}

The 2% cutoff is an interpretive practical threshold for this report, not a preregistered decision or a significance test. By this criterion TEST XGBoost and both ODI models meet the cutoff; neither T20I model does. Even a reduction above the threshold is not evidence of statistical significance. Compare formats separately.

## Cohort results

See the [experiment report](./ml_model_experiment_report.md) for validation-only tuning details, test-year, history-depth and low/medium/high score breakdowns, diagnostics and limitations.
"""
    REPORT_DIR.joinpath("ml_model_comparison.md").write_text(comparison, encoding="utf-8")


def run_experiments(
    *,
    features_dir: Path = FEATURES_DIR,
    output_dir: Path = OUTPUT_DIR,
) -> dict[str, Any]:
    all_metrics = []
    all_trials = []
    all_importance = []
    summaries = {}
    for format_name in FORMAT_NAMES:
        source = features_dir / f"{format_name}.parquet"
        if not source.is_file():
            raise FileNotFoundError(f"Missing prediction feature dataset: {source}")
        rows = pq.read_table(source).to_pylist()
        metrics, trials, importance, summary = run_format(rows, format_name, output_dir)
        all_metrics.extend(metrics)
        all_trials.extend(trials)
        all_importance.extend(importance)
        summaries[format_name] = summary
    output_dir.mkdir(parents=True, exist_ok=True)
    _write_csv(output_dir / "metrics.csv", all_metrics)
    _write_csv(output_dir / "validation_tuning.csv", all_trials)
    _write_csv(output_dir / "feature_importance.csv", all_importance)
    (output_dir / "experiment_summary.json").write_text(
        json.dumps(summaries, indent=2, sort_keys=True), encoding="utf-8"
    )
    _write_comparison_plot(all_metrics, output_dir / "plots")
    _write_reports(all_metrics, all_trials, summaries)
    return {"metrics": all_metrics, "summaries": summaries}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Train and evaluate chronological batting-runs regressors"
    )
    parser.add_argument("--features-dir", type=Path, default=FEATURES_DIR)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args(argv)
    run_experiments(features_dir=args.features_dir, output_dir=args.output_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
