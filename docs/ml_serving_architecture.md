# Beyond XI ML serving architecture

## Saved model inventory

The source of truth is
`data/processed/model_experiments/explainability/model_registry.json`.
Registry version 1 declares feature schema `prediction_features.v1` and digest
`bdabd277b20d246f1b9689d4a9bf17039ee19b9f7eb92c95758657b89ef73dca`. It
selects:

| Format | Selected estimator | Model artifact | Matching preprocessing artifact |
| --- | --- | --- | --- |
| Test | XGBoost (`xgboost.XGBRegressor`) | `data/processed/model_experiments/ml_models/test/artifacts/xgboost.joblib` | `.../test/artifacts/preprocessor.joblib` |
| ODI | Random Forest (`sklearn.ensemble.RandomForestRegressor`) | `data/processed/model_experiments/ml_models/odi/artifacts/random_forest.joblib` | `.../odi/artifacts/preprocessor.joblib` |
| T20I | XGBoost (`xgboost.XGBRegressor`), provisional selection | `data/processed/model_experiments/ml_models/t20i/artifacts/xgboost.joblib` | `.../t20i/artifacts/preprocessor.joblib` |

The manifest records model version `2026-12-04`, SHA-256 per model artifact,
raw predictor columns, model type, configuration, training/evaluation
metadata, and limitations. Model and preprocessor are distinct artifacts; the
preprocessor is not to be refit at serving time. Although every selected model
currently has a `.joblib` suffix, select by the trusted registry `model_type`
and loader implementation, not by a client field or extension. All current
artifacts are loaded using `joblib.load`; verify the digest before loading.
Joblib uses pickle semantics: only load repository-controlled, integrity
verified artifacts from a trusted deployment volume.

## Startup and registry validation

At application lifespan startup, for each format:

1. Parse and validate registry version, format key, selected model entry,
   supported model type, artifact paths constrained beneath the configured
   model root, and the exact feature schema version/digest.
2. Compute SHA-256 for the model artifact and compare it with
   `artifact_sha256`. Compute SHA-256 for `preprocessing_artifact` and compare
   it with `preprocessing_artifact_sha256`. Never pair a model with a
   preprocessor from another format or with an undeclared digest.
3. Load the estimator and matching `preprocessor.joblib` into a per-worker
   cache. Verify estimator family, feature columns, preprocessor raw input
   names/order, transformed width, and compatibility with recorded
   `transformed_feature_count`.
4. Load supported model-specific SHAP machinery, perform a small internal
   prediction/explanation compatibility check without training or changing
   artifacts, and fail readiness on any mismatch.
5. Expose active model type/version and readiness, not filesystem paths, via
   metadata/health endpoints.

Never silently substitute a different model, use a mismatched preprocessor, or
retrain on API startup. Per-worker initialization avoids request-time artifact
loads and makes memory duplication explicit when scaling workers.

## Supported raw predictor contract

Each selected model uses the same ordered 24 raw predictors from the registry:

```text
innings_number
opposition_team_id
venue_id
venue_name
prior_format_innings
prior_format_runs
prior_format_outs
prior_format_balls_faced
prior_runs_last_innings
runs_mean_last_5
runs_mean_last_10
runs_stddev_last_5
runs_variance_last_5
runs_stddev_last_10
runs_variance_last_10
strike_rate_last_5
strike_rate_last_10
career_average_before
career_strike_rate_before
opposition_innings_before
opposition_runs_mean_before
venue_innings_before
venue_runs_mean_before
days_since_previous_same_format_innings
```

`format`, `player_id`, `match_id`, dates, `target_runs`, and source revision are
not model predictors. Format chooses the model; player identity chooses the
history to aggregate but is not passed to the estimator. This model predicts
recorded observed batter runs for one innings. It does not predict strike
rate, a full-opportunity score, multiple future innings, or a calibrated
interval.

Preprocessing was fitted on training-only rows. The saved pipeline uses median
imputation with missingness indicators for numeric columns, and a missing
sentinel plus one-hot encoding with unknown categories ignored for
`opposition_team_id`, `venue_id`, and `venue_name`. Preserve the exact sparse
transformed representation for XGBoost; the explainability report specifically
warns that densifying the matrix changes XGBoost missing-value semantics.
Never construct or order transformed columns manually.

## Point-in-time feature construction

The three `prediction_features/{test,odi,t20i}.parquet` files are labelled
historical observations, not a ready-made row for an arbitrary future innings.
They contain one observation per
`(format, match_id, innings_order, player_id)`, including the outcome
`target_runs`. A new prediction request must build a fresh feature row from
source evidence before invoking the trained model.

Required prediction context:

- exact source `player_id` and format;
- future match start date and one-based innings number;
- exact source opposition team-name category when known;
- venue ID and source venue name when known.

For each request, the feature builder:

1. Reads same-format regulation innings and match metadata for the selected
   player, using normalized Parquet or a separately built point-in-time store.
2. Includes only history whose match **end date is strictly before** the
   requested match start date. Excludes every innings from the target match.
   Same-date match ordering has no timestamp; do not pretend the match ID
   tie-breaker represents real start order.
3. Uses source innings/run/ball/wicket evidence to construct the same-format
   counts/totals, outs, balls faced, previous innings score, rolling 5/10
   means/standard deviations/variances/strike rates, career average/strike
   rate before the target, opposition and venue histories, and day gap using
   the documented match-date proxy.
4. Preserves absent history as null for rate/summary fields. Count fields with
   no prior history follow the feature-builder's tested zero-count convention.
   It does not use full-dataset career/format aggregates as a substitute:
   those aggregates include future innings for historical cutoffs.
5. Produces exactly the registry predictor columns, in the declared order,
   with one row and no labels/metadata. Validate names, types, nulls and
   finite numeric values against the checked-in feature schema before passing
   it to the saved preprocessor.
6. Passes that row through the matching preprocessor, then the selected model.
   Keep the estimator's output as the one predicted observed score; do not
   silently clip or transform it. If product policy requires a non-negative
   display rule, specify and document that separately from raw model output.

The prediction-feature report establishes the historical cutoff, target
construction, excluded super-over treatment, and schema validations. For new
requests, use the same rules over source history with the latest completed
source revisions. Test multi-day Test matches and target-match exclusion
explicitly. A missing player history is a valid cold-start feature state; it
must not be replaced by a fictional player profile.

## Individual SHAP explanation

After prediction, explain that exact preprocessed row using TreeExplainer and
the same saved estimator. Preserve the preprocessing output semantics, feature
names, expected value, and output scale. The existing report used tree-path
dependent perturbation and raw regression outputs; XGBoost used the same sparse
matrix as model prediction. Validate
`expected_value + sum(shap_values)` against the model output with the
project's recorded tolerance (`atol=0.0001`, `rtol=1e-05`) before responding.

Return per-feature contributions in predicted-run units, with the transformed
feature name and contribution sign; optionally include the original raw
feature association if it can be mapped without ambiguity. Rank and truncate
only after computing/validating the full explanation. Do not convert
contributions into percentages or label them causes. SHAP values explain model
associations, not causal effects. If explanation fails or does not reconcile,
return the successful prediction without an explanation:
`explanation_status="unavailable"`, `explanation_error_code` set to
`shap_calculation_failed` or `shap_additivity_check_failed`, and
`explanation=null`. Record the failure. Do not return a fabricated, global,
or held-out explanation fallback.

The current explainability CSVs are held-out test-row explanations and global
feature importance, not an explanation for a new user request. They cannot be
looked up as a proxy for online SHAP.

## Prediction provenance and persistence

For each successful response, record a MongoDB prediction document with:

- exact source player ID, format and future match context;
- raw prediction in observed-run units;
- registry model type/version, model artifact SHA-256, feature-schema version
  and digest;
- matching preprocessing artifact reference (and its digest when added to a
  registry revision);
- source snapshot/revision and history cutoff used to build the feature row;
- explanation status/error code and, only when available, validated SHAP
  expected value/contributions;
- optional authenticated user reference only if authentication is added.

Store only after feature construction, inference, explanation handling, and
required provenance checks succeed. SHAP success is optional to point-estimate
success; persistence, model, and feature provenance remain required. Treat
MongoDB write failure as failure (or define a durable queue/outbox before
permitting a success response without a write). Anonymous records expire after
90 days. Prediction history is immutable: new model activation never rewrites
older records, and v1 exposes no user-specific history or public prediction-ID
revisit endpoint.

## Current screen inputs do not match model inputs/outputs

The checked-in Prediction page asks for a player slug, format, broad
opposition, and a combined venue/pitch label. It displays projected strike
rate, an uncertainty interval, three future innings, feature-driver
percentages, and sensitivity to pitch/home-away conditions. None of those
additional response claims are supported by the saved model contract:

- UI slugs do not map to the Cricsheet player IDs in the model data.
- `innings_number`, actual future match date, exact opposition category, and
  actual venue ID/name are required to construct the predictor row.
- No pitch, home/away, role, player-ID effect, or bowling matchup feature is
  trained into these models.
- Models output one observed-run prediction. The registry does not define a
  calibrated prediction interval or an innings-to-innings rollout.
- Existing SHAP outputs use actual transformed-feature contributions, not
  normalized feature-weight percentages.

Do not translate coarse scenario labels into invented feature values. The
frontend needs a later product/UX change to collect supported context and
display the supported output, or the modeling work must explicitly add, train,
evaluate, and register the desired outputs before they can be served.

## Operational monitoring and limitations

Monitor model-load/schema errors, prediction latency and failure rates,
SHAP-additivity residuals, unknown/missing categorical context, feature
nullability/drift, and per-format prediction counts. Do not automatically
retrain or update the registry based on traffic. Keep model rollout and
rollback as explicit artifact/registry deployments.

Model quality is limited: the saved report gives R² values around 0.09–0.135,
substantial extreme-score error, and overprediction on roughly 64–67% of
held-out rows. T20I is explicitly provisional and has only a single held-out
year in the report. Models predict recorded observed batter runs and cannot
verify full-innings opportunity/censoring. Display these limitations in product
copy and model metadata; do not present SHAP or a point estimate as certainty.

Before backend implementation, add each preprocessor digest and runtime
compatibility record to the versioned registry revision. Pin the serving
Python/scikit-learn/XGBoost/SHAP/joblib/NumPy/pandas/PyArrow versions and run
artifact load, model/preprocessor pair digest, prediction, sparse-matrix
semantics, and SHAP additivity checks end to end. The current repository
contains no online prediction implementation.
