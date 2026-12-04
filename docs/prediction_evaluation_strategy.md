# Prediction evaluation strategy

This document defines an evaluation split policy for the separate Test, ODI,
and T20I feature files. It does not train a model or fit preprocessing.

## Split by chronological match

Use the format-specific dataset at
`data/processed/prediction_features/{test,odi,t20i}.parquet`. Assign each
`match_id` to exactly one of train, validation, or test. Never split player
innings rows from the same match across those sets. Sort whole matches by
`match_start_date`, then `match_id` as a deterministic tie-breaker. The
tie-breaker does not imply actual within-day match order.

The utility defaults to 70% train, 15% validation, and 15% test by whole-match
count. It accepts custom validation and test fractions, and requires at least
three distinct matches. Rounding is performed at match boundaries; actual row
fractions can differ because matches contain different numbers of observations.
All train match dates precede validation, and all validation match dates
precede test. Do not shuffle.

```python
import pyarrow.parquet as pq

from prediction_features import chronological_split

rows = pq.read_table(
    "data/processed/prediction_features/odi.parquet"
).to_pylist()
split = chronological_split(
    rows,
    validation_fraction=0.15,
    test_fraction=0.15,
    unseen_player_evaluation=True,
)
```

Use separate split runs for each format. The utility returns row dictionaries in
`split.train`, `split.validation`, and `split.test`, plus the match-boundary
assignment. It checks match-date consistency and never returns a match in more
than one split.

## Unseen-player evaluation

With `unseen_player_evaluation=True`, `split.unseen_player_ids` contains test
players who appear in neither train nor validation. `split.unseen_player_test`
selects those players' rows from the test split for a cold-start metric. The
regular test partition remains assigned by whole match; use this filtered
subset only as an additional test cohort, not as a new row-level split.

## Target, metadata, predictors, and preprocessing

The implementation exposes `METADATA_COLUMNS`, `LABEL_COLUMNS`, and
`PREDICTOR_COLUMNS` in `prediction_features.engine`. Keep `target_runs` as the
label, never place it or metadata/key fields in the model input matrix, and
retain match/player keys for audits and group assignment. Predictor fields are
the feature dictionary's innings context and historical summaries.

The split utility intentionally does not fit encoders, imputers, scalers, or
any other learned transformation. If preprocessing is introduced for a later
experiment:

1. Select predictor columns only.
2. Fit every learned transformation on `split.train` only.
3. Apply the fitted transformation unchanged to validation, test, and the
   unseen-player test cohort.
4. Preserve historical nulls or use a missingness strategy learned from
   training rows. Do not fill missing history with a performance zero.
5. Keep `target_runs` separate as the response variable.

The Random Forest/XGBoost experiment uses only `PREDICTOR_COLUMNS`. Numeric
historical/context columns are median-imputed with missingness indicators;
opposition-team and venue fields are treated as categorical, with missing
categories imputed to a sentinel and one-hot encoded. Imputers and encoders are
fit on the training partition only. One-hot encoders ignore categories first
seen in validation/test. Player names and IDs, target values, and all metadata
keys are excluded from predictors.

## Evaluation cautions

- The completed-match cutoff used during feature generation is distinct from
  the train/validation/test assignment. It prevents target-time leakage even
  when matches overlap in calendar time.
- Same-date match ordering is deterministic but cannot represent real start
  times, which are absent from the source.
- Shortened and no-result innings remain observed-score labels because
  per-innings censoring is unavailable. Results should not be interpreted as
  full-opportunity predictions without a separately verified censoring policy.
- Compare performance by format and chronological period. The player
  population and competition mix change over time, especially in T20Is.
- Do not use match outcomes, final innings totals, current-innings deliveries,
  dismissal status, or full-dataset derived statistics as predictors.
