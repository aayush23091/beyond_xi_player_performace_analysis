from __future__ import annotations

import argparse
import csv
import html
import json
import math
from datetime import date
from pathlib import Path
from typing import Any, Mapping, Sequence

import pyarrow as pa
import pyarrow.parquet as pq

from prediction_features.engine import FORMAT_NAMES
from prediction_features.split import ChronologicalSplit, chronological_split

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FEATURES_DIR = PROJECT_ROOT / "data" / "processed" / "prediction_features"
OUTPUT_DIR = PROJECT_ROOT / "data" / "processed" / "model_experiments" / "baselines"
REPORT_DIR = PROJECT_ROOT / "docs"
BASELINES = {
    "career_mean": "career_average_before",
    "rolling_5_mean": "runs_mean_last_5",
    "rolling_10_mean": "runs_mean_last_10",
}


def predict_baselines(row: Mapping[str, Any]) -> dict[str, float | None]:
    """Return only point-in-time feature estimates; target_runs is never read."""
    predictions: dict[str, float | None] = {}
    for baseline, feature in BASELINES.items():
        value = row.get(feature)
        if value is None:
            predictions[baseline] = None
            continue
        prediction = float(value)
        if not math.isfinite(prediction):
            raise ValueError(f"{feature} must be finite when present")
        predictions[baseline] = prediction
    return predictions


def _metric_values(
    actual: Sequence[float], predicted: Sequence[float]
) -> dict[str, float | None]:
    if not actual:
        return {"mae": None, "rmse": None, "r2": None}
    errors = [prediction - target for target, prediction in zip(actual, predicted)]
    mae = sum(abs(error) for error in errors) / len(errors)
    rmse = math.sqrt(sum(error * error for error in errors) / len(errors))
    mean_actual = sum(actual) / len(actual)
    total_sum_squares = sum((target - mean_actual) ** 2 for target in actual)
    r2 = (
        1 - sum(error * error for error in errors) / total_sum_squares
        if len(actual) >= 2 and total_sum_squares > 0
        else None
    )
    return {"mae": mae, "rmse": rmse, "r2": r2}


def compute_metrics(
    rows: Sequence[Mapping[str, Any]],
    baseline: str,
    *,
    prediction_key: str | None = None,
) -> dict[str, float | int | None]:
    """Calculate metrics and coverage without dropping unavailable-feature rows."""
    if baseline not in BASELINES:
        raise ValueError(f"Unknown baseline: {baseline}")
    feature = prediction_key or BASELINES[baseline]
    available = [
        row for row in rows
        if row.get(feature) is not None and row.get("target_runs") is not None
    ]
    actual = [float(row["target_runs"]) for row in available]
    predicted = [float(row[feature]) for row in available]
    metrics = _metric_values(actual, predicted)
    return {
        "observations": len(rows),
        "evaluated_observations": len(available),
        "prediction_coverage_pct": (
            100 * len(available) / len(rows) if rows else 0.0
        ),
        **metrics,
    }


def _quantile(values: Sequence[float], probability: float) -> float:
    ordered = sorted(values)
    if not ordered:
        raise ValueError("Cannot calculate a quantile from no training targets")
    position = (len(ordered) - 1) * probability
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] * (1 - fraction) + ordered[upper] * fraction


def _scoring_range(
    target: float, lower_cut: float, upper_cut: float
) -> str:
    if target <= lower_cut:
        return "low_scoring"
    if target <= upper_cut:
        return "medium_scoring"
    return "high_scoring"


def _match_ids(rows: Sequence[Mapping[str, Any]]) -> set[str]:
    return {str(row["match_id"]) for row in rows}


def _iso(value: Any) -> str:
    return value.isoformat() if isinstance(value, date) else str(value)


def _validate_split(split: ChronologicalSplit) -> None:
    train_ids = _match_ids(split.train)
    validation_ids = _match_ids(split.validation)
    test_ids = _match_ids(split.test)
    if (train_ids & validation_ids) or (train_ids & test_ids) or (validation_ids & test_ids):
        raise AssertionError("A match was assigned to more than one split")
    if max(row["match_start_date"] for row in split.train) > min(
        row["match_start_date"] for row in split.validation
    ):
        raise AssertionError("Training dates extend beyond validation dates")
    if max(row["match_start_date"] for row in split.validation) > min(
        row["match_start_date"] for row in split.test
    ):
        raise AssertionError("Validation dates extend beyond test dates")


def evaluate_format(
    rows: Sequence[Mapping[str, Any]],
    format_name: str,
    *,
    validation_fraction: float = 0.15,
    test_fraction: float = 0.15,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Split one format and score three unfit, point-in-time historical baselines."""
    if format_name not in FORMAT_NAMES:
        raise ValueError(f"Unsupported format: {format_name}")
    if any(row.get("format") != format_name for row in rows):
        raise ValueError(f"Input rows must all belong to {format_name}")
    split = chronological_split(
        rows,
        validation_fraction=validation_fraction,
        test_fraction=test_fraction,
    )
    _validate_split(split)
    train_targets = [float(row["target_runs"]) for row in split.train]
    lower_cut = _quantile(train_targets, 1 / 3)
    upper_cut = _quantile(train_targets, 2 / 3)

    split_for_match: dict[str, str] = {}
    for split_name, split_rows in (
        ("train", split.train),
        ("validation", split.validation),
        ("test", split.test),
    ):
        split_for_match.update({str(row["match_id"]): split_name for row in split_rows})

    predictions: list[dict[str, Any]] = []
    for row in rows:
        estimates = predict_baselines(row)
        predictions.append(
            {
                "format": format_name,
                "match_id": row["match_id"],
                "innings_order": row["innings_order"],
                "player_id": row["player_id"],
                "match_start_date": row["match_start_date"],
                "target_runs": row["target_runs"],
                "prior_format_innings": row["prior_format_innings"],
                "split": split_for_match[str(row["match_id"])],
                **estimates,
            }
        )

    test_rows = [
        {**row, **predict_baselines(row)}
        for row in split.test
    ]
    metrics: list[dict[str, Any]] = []

    def add_cohort(cohort: str, cohort_rows: Sequence[Mapping[str, Any]]) -> None:
        for baseline in BASELINES:
            metrics.append(
                {
                    "format": format_name,
                    "baseline": baseline,
                    "cohort": cohort,
                    **compute_metrics(
                        cohort_rows, baseline, prediction_key=baseline
                    ),
                }
            )

    add_cohort("all_test", test_rows)
    add_cohort(
        "all_test_common_coverage",
        [
            row for row in test_rows
            if all(row[baseline] is not None for baseline in BASELINES)
        ],
    )
    for band in ("low_scoring", "medium_scoring", "high_scoring"):
        band_rows = [
            row for row in test_rows
            if _scoring_range(row["target_runs"], lower_cut, upper_cut) == band
        ]
        add_cohort(band, band_rows)
    add_cohort(
        "extensive_history_ge_10",
        [row for row in test_rows if row["prior_format_innings"] >= 10],
    )
    add_cohort(
        "limited_history_lt_10",
        [row for row in test_rows if row["prior_format_innings"] < 10],
    )
    years = sorted({_iso(row["match_start_date"])[:4] for row in test_rows})
    for year in years:
        add_cohort(
            f"test_year_{year}",
            [row for row in test_rows if _iso(row["match_start_date"])[:4] == year],
        )

    split_summary = {}
    for split_name, split_rows in (
        ("train", split.train),
        ("validation", split.validation),
        ("test", split.test),
    ):
        split_summary[split_name] = {
            "matches": len(_match_ids(split_rows)),
            "observations": len(split_rows),
            "first_date": min(_iso(row["match_start_date"]) for row in split_rows),
            "last_date": max(_iso(row["match_start_date"]) for row in split_rows),
        }
    summary = {
        "format": format_name,
        "total_observations": len(rows),
        "total_matches": len(_match_ids(rows)),
        "splits": split_summary,
        "training_target_tercile_cuts": {
            "low_upper_inclusive": lower_cut,
            "medium_upper_inclusive": upper_cut,
        },
        "test_period": split_summary["test"],
    }
    return predictions, metrics, summary


def _write_csv(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _markdown_table(
    headers: Sequence[str], rows: Sequence[Sequence[Any]]
) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    lines.extend("| " + " | ".join(str(value) for value in row) + " |" for row in rows)
    return "\n".join(lines)


def _fmt(value: Any, digits: int = 3) -> str:
    return "—" if value is None else f"{value:.{digits}f}"


def _metric_lookup(metrics: Sequence[Mapping[str, Any]]) -> dict[tuple[str, str, str], Mapping[str, Any]]:
    return {
        (row["format"], row["baseline"], row["cohort"]): row for row in metrics
    }


def _comparison_svg(metrics: Sequence[Mapping[str, Any]], path: Path) -> None:
    lookup = _metric_lookup(metrics)
    formats = list(FORMAT_NAMES)
    baselines = list(BASELINES)
    colors = ("#245b8f", "#e08b2c", "#4b8b57")
    values = [
        lookup[(fmt, baseline, "all_test_common_coverage")]["mae"]
        for fmt in formats for baseline in baselines
    ]
    max_value = max(value for value in values if value is not None) * 1.15
    width, height = 900, 450
    left, top, chart_width, chart_height = 85, 55, 770, 310
    bar_group = chart_width / len(formats)
    bar_width = 48
    elements = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<text x="450" y="28" text-anchor="middle" font-family="Arial" font-size="18">Test-set MAE on common-coverage rows</text>',
    ]
    for tick in range(6):
        value = max_value * tick / 5
        y = top + chart_height - chart_height * tick / 5
        elements.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left + chart_width}" y2="{y:.1f}" stroke="#dddddd"/>')
        elements.append(f'<text x="{left - 10}" y="{y + 4:.1f}" text-anchor="end" font-family="Arial" font-size="11">{value:.1f}</text>')
    for fmt_index, fmt in enumerate(formats):
        center = left + bar_group * (fmt_index + 0.5)
        for baseline_index, baseline in enumerate(baselines):
            value = lookup[(fmt, baseline, "all_test_common_coverage")]["mae"]
            x = center + (baseline_index - 1) * (bar_width + 7) - bar_width / 2
            bar_height = chart_height * value / max_value
            y = top + chart_height - bar_height
            elements.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_width}" height="{bar_height:.1f}" fill="{colors[baseline_index]}"/>')
            elements.append(f'<text x="{x + bar_width / 2:.1f}" y="{y - 5:.1f}" text-anchor="middle" font-family="Arial" font-size="10">{value:.1f}</text>')
        elements.append(f'<text x="{center:.1f}" y="{top + chart_height + 24}" text-anchor="middle" font-family="Arial" font-size="13">{fmt.upper()}</text>')
    for index, baseline in enumerate(baselines):
        x = left + 110 + index * 205
        elements.append(f'<rect x="{x}" y="405" width="14" height="14" fill="{colors[index]}"/>')
        elements.append(f'<text x="{x + 20}" y="417" font-family="Arial" font-size="12">{html.escape(baseline)}</text>')
    elements.append("</svg>")
    path.write_text("\n".join(elements), encoding="utf-8")


def _write_docs(
    metrics: Sequence[Mapping[str, Any]],
    summaries: Mapping[str, Mapping[str, Any]],
) -> None:
    lookup = _metric_lookup(metrics)
    overview_rows = []
    comparison_rows = []
    paired_rows = []
    for fmt in FORMAT_NAMES:
        best = min(
            BASELINES,
            key=lambda baseline: lookup[(fmt, baseline, "all_test_common_coverage")]["mae"],
        )
        career_mae = lookup[(fmt, "career_mean", "all_test_common_coverage")]["mae"]
        best_recent = min(
            lookup[(fmt, baseline, "all_test_common_coverage")]["mae"]
            for baseline in ("rolling_5_mean", "rolling_10_mean")
        )
        overview_rows.append(
            [
                fmt.upper(),
                summaries[fmt]["total_observations"],
                summaries[fmt]["total_matches"],
                summaries[fmt]["splits"]["test"]["observations"],
                summaries[fmt]["test_period"]["first_date"],
                summaries[fmt]["test_period"]["last_date"],
                best,
                _fmt(lookup[(fmt, best, "all_test_common_coverage")]["mae"]),
                "Yes" if best_recent < career_mae else "No",
            ]
        )
        for baseline in BASELINES:
            result = lookup[(fmt, baseline, "all_test")]
            comparison_rows.append(
                [
                    fmt.upper(),
                    baseline,
                    result["evaluated_observations"],
                    f'{result["prediction_coverage_pct"]:.2f}%',
                    _fmt(result["mae"]),
                    _fmt(result["rmse"]),
                    _fmt(result["r2"]),
                ]
            )
            paired = lookup[(fmt, baseline, "all_test_common_coverage")]
            paired_rows.append(
                [
                    fmt.upper(),
                    baseline,
                    paired["evaluated_observations"],
                    f'{paired["prediction_coverage_pct"]:.2f}%',
                    _fmt(paired["mae"]),
                    _fmt(paired["rmse"]),
                    _fmt(paired["r2"]),
                ]
            )

    split_rows = []
    for fmt in FORMAT_NAMES:
        for split_name, data in summaries[fmt]["splits"].items():
            split_rows.append(
                [fmt.upper(), split_name, data["matches"], data["observations"], data["first_date"], data["last_date"]]
            )
    by_band = []
    for fmt in FORMAT_NAMES:
        for cohort in ("low_scoring", "medium_scoring", "high_scoring"):
            for baseline in BASELINES:
                row = lookup[(fmt, baseline, cohort)]
                by_band.append(
                    [fmt.upper(), cohort, baseline, row["observations"], f'{row["prediction_coverage_pct"]:.2f}%', _fmt(row["mae"]), _fmt(row["rmse"])]
                )
    by_history = []
    for fmt in FORMAT_NAMES:
        for cohort in ("extensive_history_ge_10", "limited_history_lt_10"):
            for baseline in BASELINES:
                row = lookup[(fmt, baseline, cohort)]
                by_history.append(
                    [fmt.upper(), cohort, baseline, row["observations"], f'{row["prediction_coverage_pct"]:.2f}%', _fmt(row["mae"]), _fmt(row["rmse"])]
                )
    by_year = []
    for fmt in FORMAT_NAMES:
        years = sorted(
            cohort.removeprefix("test_year_")
            for cohort in {
                cohort
                for metric_format, _, cohort in lookup
                if metric_format == fmt and cohort.startswith("test_year_")
            }
        )
        for year in years:
            for baseline in BASELINES:
                row = lookup[(fmt, baseline, f"test_year_{year}")]
                by_year.append(
                    [fmt.upper(), year, baseline, row["observations"], f'{row["prediction_coverage_pct"]:.2f}%', _fmt(row["mae"]), _fmt(row["rmse"])]
                )
    report = f"""# Baseline batting-runs experiment report

**Run date:** {date.today().isoformat()}  
**Target:** observed individual batter runs in a regulation innings.  
**Inputs:** the existing format-specific Parquet feature datasets; no input data was modified.

## Design and leakage controls

The experiment uses the repository's `chronological_split` utility independently for Test, ODI and T20I, with its documented 70%/15%/15% whole-match allocation (fractions are by match count). Matches are sorted by match-start date and deterministic match ID. No random splitting is used and complete matches stay together. The test period is the latest chronological partition shown below.

Predictions are point-in-time historical features only: `career_average_before`, `runs_mean_last_5`, and `runs_mean_last_10`. The script never reads `target_runs` when generating predictions. A missing historical feature produces a null prediction; the row remains in saved outputs and the coverage denominator. Metrics use only rows with both observed target and baseline estimate. No preprocessing or parameters are fitted.

Scoring bands use training-target terciles independently per format, calculated with linear interpolation: low is at or below training P33, medium is above P33 and at or below P67, and high is above P67. History strata use `prior_format_innings >= 10` (extensive) versus `< 10` (limited). Chronological periods are calendar years within the test partition. MAE/RMSE/R² are calculated on the available predictions of each cohort; R² is null if it is undefined.

## Dataset and split sizes

{_markdown_table(["Format", "Partition", "Matches", "Rows", "First date", "Last date"], split_rows)}

## Format-level summary

{_markdown_table(["Format", "Input rows", "Matches", "Test rows", "Test first date", "Test last date", "Best paired-MAE baseline", "Paired MAE", "Recent form improves over career"], overview_rows)}

## Overall held-out test results

{_markdown_table(["Format", "Baseline", "Evaluated", "Coverage", "MAE", "RMSE", "R²"], comparison_rows)}

The table above scores each baseline wherever its feature is available. To compare errors on the same players/innings, the following table restricts evaluation to rows where all three historical features are available.

{_markdown_table(["Format", "Baseline", "Common evaluated", "Common coverage", "MAE", "RMSE", "R²"], paired_rows)}

![Test-set MAE comparison on common-coverage rows](../data/processed/model_experiments/baselines/baseline_mae_comparison.svg)

## Test performance by scoring band

{_markdown_table(["Format", "Training-derived band", "Baseline", "Rows", "Coverage", "MAE", "RMSE"], by_band)}

## Test performance by prior-history depth

{_markdown_table(["Format", "History cohort", "Baseline", "Rows", "Coverage", "MAE", "RMSE"], by_history)}

## Test performance by chronological year

{_markdown_table(["Format", "Test year", "Baseline", "Rows", "Coverage", "MAE", "RMSE"], by_year)}

## Interpretation and limitations

The smallest test MAE identifies the best of these three baselines for a format; it is a descriptive comparison, not a significance test. Recent-form improvement is assessed by whether either rolling mean has lower test MAE than the career mean. Cross-format comparisons are descriptive because target distributions, match populations, and evaluation periods differ. The evaluation does not establish statistical significance.

These are observed-score predictions, not full-opportunity projections: interrupted/no-result innings are retained as labeled by the feature dataset, which cannot reliably identify per-innings censoring. Match-start dates have no within-day start time, so same-date ordering is a deterministic tie-break. Point-in-time feature histories use the strict completed-match cutoff documented in the feature reports.

Reproduce with `python -m baseline_experiments`. Outputs are stored in `data/processed/model_experiments/baselines/`; the comparison summary is in [baseline_model_comparison.md](./baseline_model_comparison.md).
"""
    REPORT_DIR.joinpath("baseline_experiment_report.md").write_text(report, encoding="utf-8")

    compare_lines = [
        "# Baseline model comparison",
        "",
        "Held-out results below use the latest 15% of each format's matches after the repository's chronological whole-match split. The first table scores each baseline wherever its feature is available; rankings and error deltas use common-coverage rows where all three estimates exist.",
        "",
        _markdown_table(["Format", "Baseline", "Evaluated", "Coverage", "MAE", "RMSE", "R²"], comparison_rows),
        "",
        "### Paired common-coverage comparison",
        "",
        _markdown_table(["Format", "Baseline", "Common evaluated", "Common coverage", "MAE", "RMSE", "R²"], paired_rows),
        "",
        "## Baseline ranking and error differences",
        "",
    ]
    for fmt in FORMAT_NAMES:
        by_error = sorted(
            BASELINES,
            key=lambda baseline: lookup[(fmt, baseline, "all_test_common_coverage")]["mae"],
        )
        career = lookup[(fmt, "career_mean", "all_test_common_coverage")]
        compare_lines.append(f"### {fmt.upper()}")
        compare_lines.append("")
        compare_lines.append(
            f"Best by paired MAE: **{by_error[0]}** (MAE {_fmt(lookup[(fmt, by_error[0], 'all_test_common_coverage')]['mae'])}; RMSE {_fmt(lookup[(fmt, by_error[0], 'all_test_common_coverage')]['rmse'])})."
        )
        for baseline in ("rolling_5_mean", "rolling_10_mean"):
            result = lookup[(fmt, baseline, "all_test_common_coverage")]
            delta = result["mae"] - career["mae"]
            compare_lines.append(
                f"- {baseline} paired MAE minus career-mean paired MAE: {_fmt(delta)} runs "
                f"({'improvement' if delta < 0 else 'higher error' if delta > 0 else 'no change'})."
            )
        compare_lines.append("")
    compare_lines.extend(
        [
            "## Interpretation",
            "",
            "Metric differences are descriptive only; no confidence intervals or significance tests were performed. Coverage differences are important: rolling windows are undefined until a player has enough prior innings, while the career mean is undefined until there is a prior dismissal denominator. All rows, including missing estimates, are saved and counted for coverage.",
            "",
            "Absolute errors differ across formats: Test and ODI errors are higher than T20I errors in this snapshot, while their target run distributions are also higher. Treat those cross-format differences as descriptive rather than evidence that one format is inherently more predictable.",
            "",
            "The companion [experiment report](./baseline_experiment_report.md) contains scoring-band, history-depth, and calendar-year breakdowns, split boundaries, and methods. The MAE chart is [baseline_mae_comparison.svg](../data/processed/model_experiments/baselines/baseline_mae_comparison.svg).",
        ]
    )
    REPORT_DIR.joinpath("baseline_model_comparison.md").write_text(
        "\n".join(compare_lines) + "\n", encoding="utf-8"
    )


def run_experiments(
    *,
    features_dir: Path = FEATURES_DIR,
    output_dir: Path = OUTPUT_DIR,
) -> dict[str, Any]:
    all_metrics: list[dict[str, Any]] = []
    summaries: dict[str, Any] = {}
    for format_name in FORMAT_NAMES:
        source = features_dir / f"{format_name}.parquet"
        if not source.is_file():
            raise FileNotFoundError(f"Missing prediction feature dataset: {source}")
        rows = pq.read_table(source).to_pylist()
        predictions, metrics, summary = evaluate_format(rows, format_name)
        output_dir.mkdir(parents=True, exist_ok=True)
        pq.write_table(
            pa.Table.from_pylist(predictions),
            output_dir / f"{format_name}_predictions.parquet",
            compression="zstd",
        )
        all_metrics.extend(metrics)
        summaries[format_name] = summary
    _write_csv(output_dir / "metrics.csv", all_metrics)
    (output_dir / "experiment_summary.json").write_text(
        json.dumps(summaries, indent=2, sort_keys=True), encoding="utf-8"
    )
    _comparison_svg(all_metrics, output_dir / "baseline_mae_comparison.svg")
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    _write_docs(all_metrics, summaries)
    return {"metrics": all_metrics, "summaries": summaries}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run point-in-time batting-run baselines")
    parser.add_argument("--features-dir", type=Path, default=FEATURES_DIR)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args(argv)
    results = run_experiments(
        features_dir=args.features_dir,
        output_dir=args.output_dir,
    )
    for fmt in FORMAT_NAMES:
        summary = results["summaries"][fmt]
        print(
            f"{fmt}: {summary['total_observations']} rows; "
            f"{summary['splits']['test']['observations']} test rows "
            f"({summary['test_period']['first_date']} to {summary['test_period']['last_date']})"
        )
    print(f"Experiment outputs: {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
