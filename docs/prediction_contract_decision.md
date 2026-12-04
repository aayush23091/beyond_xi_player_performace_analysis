# Prediction API and UI contract decision

## Status and evidence

This document resolves the proposed prediction contract for a later backend
and frontend implementation. It does not implement either. The inspected
architecture documents, prediction page, feature builder and tests, feature
dictionary, registry, selected model artifacts, preprocessors, and model
selection report are the evidence base:

- [API contract](./api_contract.md)
- [Backend architecture](./backend_architecture.md)
- [ML serving architecture](./ml_serving_architecture.md)
- [MongoDB schema design](./mongodb_schema_design.md)
- [Feature dictionary](./prediction_feature_dictionary.md)
- [Feature builder](../prediction_features/engine.py) and
  [feature tests](../tests/test_prediction_features.py)
- [Selected model registry](../data/processed/model_experiments/explainability/model_registry.json)
- [Model selection report](./final_model_selection_report.md)
- [Prediction page](../src/pages/PerformancePrediction/PerformancePredictionPage.tsx),
  [types](../src/pages/PerformancePrediction/predictionTypes.ts),
  [service](../src/pages/PerformancePrediction/predictionService.ts), and
  [projection chart](../src/pages/PerformancePrediction/components/ProjectionChart.tsx)
- [Player selector data](../src/pages/PlayerExplorer/playerData.ts)

The four architecture documents describe proposals, not deployed endpoints.
The current prediction page calls a fixed illustrative response; it does not
call a backend. All request/response examples below illustrate the proposed
shape, not live model output.

## Decision summary

Expose one pre-match prediction for one player's **observed batter runs in one
future batting innings**. `format` selects the registry model; `player_id`
selects the source history; date, innings number, opposition, and venue provide
current-match context. The backend builds all history features from completed
prior matches only, then passes the exact ordered raw feature row through the
matching saved preprocessor and model.

The successful response contains one raw regression point estimate and model
and feature provenance. It does not claim strike rate, an interval, multiple
future innings, condition sensitivity, or causal feature weights. A validated
online SHAP explanation may replace the page's illustrative feature-driver
percentages; it is a model explanation, not a separately trained output.

## Selected models and supported features

The registry selects model version `2026-12-04`, feature schema
`prediction_features.v1`, for each format. The three selected preprocessors
report the same 24 ordered raw input columns and the same raw names/order as
their matching registry entries. The fitted estimators consume the
preprocessor's transformed output, not those raw columns directly.

| API format | Selected estimator | Model artifact SHA-256 | Preprocessor transformed width |
|---|---|---|---:|
| `test` | `xgboost.XGBRegressor` | `309d76163fabca442aeb679444f83aaf37256b94e23862828f2280a1232a06d3` | 225 |
| `odi` | `sklearn.ensemble.RandomForestRegressor` | `c28381931fb2b26eb2804bdaea0bdd0e6c242ab3a7569cc06543b2b135eac917` | 359 |
| `t20i` | `xgboost.XGBRegressor` (provisional selection) | `6ff3e5c13c53f3902f310e0aae3766ef08aaa28ae739948485fe0ad4f6ec019b` | 543 |

| API format | Matching preprocessor artifact | Preprocessor SHA-256 |
|---|---|---|
| `test` | `data/processed/model_experiments/ml_models/test/artifacts/preprocessor.joblib` | `437bd37ebfcd7c1ad2fe228fb21a4c50a7f0d9d621ddc3cf95d41054c239a92f` |
| `odi` | `data/processed/model_experiments/ml_models/odi/artifacts/preprocessor.joblib` | `efc6c3d23b450054edb0fa9eee6c0df7a9a0e18b9783df3a2392901e351674f0` |
| `t20i` | `data/processed/model_experiments/ml_models/t20i/artifacts/preprocessor.joblib` | `1495df70fefa2ae57ef352bc681b11bebdd816a6a69fc83b11be3dd4e58f0eaf` |

Both the model and preprocessor digest are deployment validation inputs. A
runtime compatibility record must pin and test the serialized-object
environment before serving: Python, scikit-learn, XGBoost, SHAP, joblib, NumPy,
pandas, and PyArrow. The inspected workspace currently uses Python `3.13.5`,
scikit-learn `1.8.0`, XGBoost `3.4.1`, SHAP `0.54.1`, joblib `1.5.3`, NumPy
`2.4.6`, pandas `3.0.3`, and PyArrow `26.0.1`; these are observations, not
authorization to assume cross-environment compatibility. Before deployment,
record the selected pinned versions in a versioned registry revision and run
load, prediction, sparse-matrix, and SHAP checks against all three pairs.

The preprocessor artifacts were inspected directly. Each is a fitted
`ColumnTransformer` with 21 numeric fields and three categorical fields:

- Numeric fields use the saved median imputer with missingness indicators.
- `opposition_team_id`, `venue_id`, and `venue_name` use the `__MISSING__`
  sentinel and saved one-hot encoder with `handle_unknown="ignore"`.
- Do not refit, replace, manually reproduce, densify for XGBoost, or manually
  order the transformed representation at serving time. Use the exact
  registry-matched preprocessor.

The raw predictor columns, in required order, are:

| # | Raw model predictor | Meaning |
|---:|---|---|
| 1 | `innings_number` | One-based innings position in the match. |
| 2 | `opposition_team_id` | Exact source opposition team name; the name is not a canonical team ID. |
| 3 | `venue_id` | Exact source venue identifier, when known. |
| 4 | `venue_name` | Exact source venue name, when known. |
| 5 | `prior_format_innings` | Number of eligible prior same-format batting innings. |
| 6 | `prior_format_runs` | Batter runs summed across those prior innings. |
| 7 | `prior_format_outs` | Qualifying prior dismissals used for the batting-average denominator. |
| 8 | `prior_format_balls_faced` | Balls faced across eligible prior innings. |
| 9 | `prior_runs_last_innings` | Runs in the most recent eligible prior innings. |
| 10 | `runs_mean_last_5` | Mean runs in the five most recent eligible prior innings. |
| 11 | `runs_mean_last_10` | Mean runs in the ten most recent eligible prior innings. |
| 12 | `runs_stddev_last_5` | Population standard deviation of those five scores. |
| 13 | `runs_variance_last_5` | Population variance of those five scores. |
| 14 | `runs_stddev_last_10` | Population standard deviation of those ten scores. |
| 15 | `runs_variance_last_10` | Population variance of those ten scores. |
| 16 | `strike_rate_last_5` | Combined batter runs per 100 balls faced in the last five innings. |
| 17 | `strike_rate_last_10` | Combined batter runs per 100 balls faced in the last ten innings. |
| 18 | `career_average_before` | Prior-format runs divided by qualifying prior outs. |
| 19 | `career_strike_rate_before` | Prior-format runs per 100 prior balls faced. |
| 20 | `opposition_innings_before` | Eligible prior innings against this exact opposition. |
| 21 | `opposition_runs_mean_before` | Mean runs in those opposition innings. |
| 22 | `venue_innings_before` | Eligible prior innings at this venue ID. |
| 23 | `venue_runs_mean_before` | Mean runs in those venue innings. |
| 24 | `days_since_previous_same_format_innings` | Difference between target match start date and latest eligible prior match start date. |

`format`, `player_id`, match ID, dates, source revision, and `target_runs` are
not model predictors. `target_runs` is the historical training label, defined
as the player's sum of `batter_runs` in that innings. The trained model returns
one regression value for observed batter runs; it does not return a strike
rate, a probability distribution, or a sequence of future innings.

## Supported request

Proposed endpoint: `POST /api/v1/predictions`.

```json
{
  "player_id": "<exact Cricsheet player ID>",
  "format": "odi",
  "match_start_date": "2026-12-10",
  "innings_number": 1,
  "opposition_team_id": "Australia",
  "venue_id": "<exact source venue ID>",
  "venue_name": "<exact source venue name>"
}
```

`player_id`, `format`, `match_start_date`, and positive one-based
`innings_number` are required. `opposition_team_id`, `venue_id`, and
`venue_name` are nullable. The `opposition_team_id` field name is retained for
compatibility with the trained schema, but its value is the exact source team
name, not a separate ID.

The frontend should offer source-backed choices where available. The checked-in
data is historical and does not provide a future fixture schedule; choosing a
team or ground is therefore user-supplied future context, not confirmation of a
scheduled match. A known venue selection should submit its source ID and source
name together. If no venue is known, submit both as `null`; do not ask for a
pitch classification.

## Successful response

```json
{
  "prediction_id": "<persisted prediction identifier>",
  "player_id": "<same Cricsheet player ID>",
  "format": "odi",
  "predicted_runs": 34.6,
  "generated_at": "2026-12-04T15:15:00Z",
  "model": {
    "model_type": "sklearn.ensemble.RandomForestRegressor",
    "model_version": "2026-12-04",
    "artifact_sha256": "c28381931fb2b26eb2804bdaea0bdd0e6c242ab3a7569cc06543b2b135eac917",
    "feature_schema_version": "prediction_features.v1"
  },
  "feature_provenance": {
    "source_revision": 1,
    "history_cutoff_exclusive": "2026-12-10",
    "prior_format_innings": 18
  },
  "explanation_status": "available",
  "explanation_error_code": null,
  "explanation": {
    "method": "shap_tree",
    "output_scale": "predicted_runs",
    "expected_value": 27.1,
    "additivity_residual": 0.00001,
    "contributions": [
      {
        "feature": "numeric__runs_mean_last_5",
        "feature_value": 34.2,
        "shap_value": 3.8
      }
    ]
  }
}
```

Numbers in this example are illustrative schema values, not measured output.
`predicted_runs` is the model's unmodified numeric regression output. Do not
clip it or turn it into a range. SHAP contributions may be returned only when
computed for this exact preprocessed input and the additivity check succeeds
(the serving design records `atol=0.0001`, `rtol=1e-05`). Contributions are in
predicted-run units and use transformed feature names. They are signed
associations, not percentages or causes. The API should return the chosen
bounded number of highest-magnitude contributions only after validating the
full explanation.

If inference succeeds but online SHAP calculation or additivity validation
fails, the response still succeeds and is:

```json
{
  "prediction_id": "<persisted prediction identifier>",
  "player_id": "<same Cricsheet player ID>",
  "format": "odi",
  "predicted_runs": 34.6,
  "generated_at": "2026-12-04T15:15:00Z",
  "model": { "...": "same model provenance fields" },
  "feature_provenance": { "...": "same provenance fields" },
  "explanation_status": "unavailable",
  "explanation_error_code": "shap_calculation_failed",
  "explanation": null
}
```

Use `shap_calculation_failed` or `shap_additivity_check_failed` as
implementation-stable error codes. Record the failure in logs and in the
prediction persistence record; never substitute held-out/global SHAP or an
illustrative explanation. `explanation_status="available"` requires a non-null
validated explanation. Persistence remains required for every successful
prediction. Do not report inference as successful if persistence fails.

Use the existing API error envelope for failures. In particular, return
`404` for an unknown player, `409` if the selected format's model or schema is
unavailable/incompatible, `422` for invalid request context, `500` for
unexpected feature/inference/explanation/persistence failures, and `503` when
a required data, model, or database dependency is unavailable. Never substitute
the current illustrative response.

## Validation and context rules

1. **Format:** accept only lowercase `test`, `odi`, or `t20i`. Each currently
   has a selected registry model. Format chooses the model and scopes all
   history; do not mix format histories.
2. **Player:** resolve the exact `player_id` in the source player registry.
   Names and current UI slugs are not IDs. Preserve source names for display;
   the source does not establish a canonical display name. No requirement for
   existing history in the selected format is imposed (see cold-start rule).
3. **Date:** parse a real ISO calendar date. This endpoint is forward-only:
   require a requested start date later than the latest fully ingested source
   match end date. Historical backtesting is a separate capability, not a
   mode enabled by passing a past date.
4. **Innings:** require an integer greater than zero. It represents the
   one-based source match innings position, not a player's career innings
   count. Do not infer it from format or from current match results.
5. **Opposition:** accept `null` or a bounded exact source team name. Prefer
   known source names in the UI. The encoder ignores unseen categories, so an
   unlisted future team name is representable; it must not be silently mapped
   to a different known team. The source does not provide a reliable player
   nationality/team affiliation to validate opposition against a player.
6. **Venue:** accept both fields as `null`, or a source ID/name pair. If a
   known source ID is supplied, verify its name pairing against source data.
   A free-text future venue is not supported in v1. The UI must submit a
   source venue ID/name pair or both fields as null. Never translate a
   venue/pitch profile into a source venue or infer pitch/home-away attributes.
7. **Feature row:** server-side construction must produce exactly one row with
   the registry's 24 raw columns in order. Validate schema, types, and finite
   non-null numeric values before preprocessing. Never accept predictors or
   player-history values from the client.

For unresolved optional context, pass null and let the saved preprocessor's
missing-category behavior apply. For missing numeric history, preserve null;
the saved median imputer and missingness indicators handle it. Counts with no
history use the feature builder's tested zero convention. A genuinely observed
zero score or zero balls remains distinct from missing information.

## Point-in-time feature construction

The saved format-specific prediction-feature Parquets are historical labeled
observations; they are not ready-made rows for arbitrary future requests. For
each request, build the vector from the latest complete normalized source
snapshot using the same definitions as
[the feature builder](../prediction_features/engine.py) and
[feature dictionary](./prediction_feature_dictionary.md):

1. Select the requested player's batting-innings evidence in the requested
   format from normalized matches, innings, deliveries, and wickets. Only
   regulation men's innings are represented in the existing training rows;
   exclude `super_over = true`.
2. For every historical match, use its recorded last date as end date and its
   first date as start date. A historical innings is eligible only when
   `historical_match_end_date < requested match_start_date`. Exclude the
   requested match and all innings in it. The source has no precise match
   start timestamp, so do not claim within-day ordering.
3. Aggregate batter runs from `deliveries.batter_runs` for the striker, and
   derive balls faced using the dictionary rule (wides excluded, no-balls
   counted). Determine outs from recognized wicket kinds, treating retired
   hurt/not out as not out and retired out as out. Do not substitute full-career
   statistics from `data/processed/statistics/`; those can include future
   innings relative to the request.
4. Sort only eligible history with source innings order within completed prior
   matches. Derive format totals, last innings, rolling 5/10 values, career
   rates, exact-opposition and venue-ID aggregates, and the date-gap proxy.
   Opposition/venue means use only eligible same-context innings.
5. Leave history-derived rates/summaries null when denominators, window sizes,
   or matching context are unavailable. Use zero only for the documented
   no-history counts and totals. No target score, current-match delivery,
   result, dismissal status, or same-match earlier innings is allowed into the
   vector.
6. Record the source snapshot/revision and exclusive cutoff used. Fail
   explicitly if required source evidence cannot be read or reconstructed;
   do not fall back to future-inclusive aggregates or the precomputed
   historical target row.

The feature builder's tests establish strict end-date cutoffs, target-match
exclusion (including later Test innings), handling of super overs, and
missing-history nulls. The backend must add request-time coverage for a
synthetic future context; it must not assume a historical offline row proves
that serving is implemented.

## Insufficient history and unavailable features

Allow a known player with zero eligible same-format history as a cold-start
request. Return an explicit history count in provenance (zero), retain zero
history counts/totals and null unavailable summaries, and apply the fitted
preprocessor. Do not invent player profiles, use cross-format history, force a
minimum innings threshold, or replace null rates with zero. Fewer than five or
ten innings means the corresponding rolling window remains null.

Unseen opposition/venue categories are accepted by the fitted encoders as
unknown categories; missing values use the saved sentinel. This does not make
the model informed about those categories. The UI should disclose missing or
unseen context and avoid implying the model has learned a venue/pitch or
bowling matchup effect.

An unrecognized player ID, invalid date, malformed context, venue ID/name
conflict, invalid feature row, missing/unreadable required history source, or
unready/incompatible model is an error, not a demo response or fabricated
default. Clarify in implementation whether the current feature builder's
`prior_format_balls_faced` can remain null when historical ball evidence is
incomplete; its saved preprocessor supports null, but the feature dictionary
declares that count non-nullable.

## Mismatches in the current prediction UI

| Current UI element | Evidence-based mismatch | Required change |
|---|---|---|
| Player selector uses `virat-kohli`-style IDs and labels with country/role | These are local mock records, not Cricsheet IDs. The source player registry has IDs and source names only, not country or role. | Use a source-backed lookup; submit exact `player_id`. Do not show unsupported country/role as source facts. |
| Format options are title case and submit no API format | Model registry keys are lowercase `test`, `odi`, `t20i`; format selects a separate model. | Map display labels to lowercase API enum and report per-format model readiness from API metadata. |
| Opposition dropdown is a small hardcoded set | It is not sourced dynamically and has no guarantee of exact source spelling. No player-team mapping exists to verify a combination. | Use exact source team names where known, allow nullable/unseen context only with clear UI treatment. |
| `Venue & pitch` offers home/away and pitch-style labels | The source has venue ID/name but no reliable home/away or pitch type; these labels are not predictors. | Replace with an optional source venue selector (ID and name). Remove home/away and pitch inputs. |
| No match date or innings number | Both are needed to construct the point-in-time vector; `innings_number` is itself a predictor. | Add future match start date and one-based innings number. |
| Submits only `playerId`, title-case format, opposition, and venue-pitch label | It omits two required inputs and sends mock identifiers/context. | Submit the request schema in this document; never accept client-generated feature values. |
| Projected score range and “uncertainty” margin | The selected regressors do not provide calibrated intervals; current range is explicitly illustrative. | Show one unmodified point estimate. Remove interval/range claims. |
| Projected strike rate | Strike rate is not a model output. Input rolling/career strike-rate features do not mean the model predicts future strike rate. | Remove the card and avoid deriving a rate from predicted runs. |
| “Next 3 innings” chart | Each model predicts one innings, not a rollout. The response has no future sequence. | Remove the projected sequence. Historical chart data would require a separately sourced history response; do not fabricate it from the prediction. |
| Feature-driver percentages/weights | Current percentages are mock values. They are not per-request model explanation. | Remove percentages; show validated signed SHAP contributions only if the online explanation contract is implemented. |
| Venue/pitch sensitivity table | It compares unsupported, fabricated scenarios and includes expected tempo/strike rate. | Remove it; no scenario projections are supported. |
| Hardcoded “training pending” and illustrative-success state | Selected artifacts exist, though no serving backend exists. The page's fixed demo result is not inference. | Show backend model readiness and selected model metadata when available; distinguish “artifact selected” from “serving ready.” Never label a demo as a successful prediction. |
| Model output presented without quality caveat | Registry evaluation is weak and the T20I choice is provisional. | Add concise, approved model-quality and observed-score limitation copy. |

## Known limitations

- The selected model metrics are modest: Test XGBoost R² `0.090`, ODI Random
  Forest `0.117`, and T20I XGBoost `0.135`. Held-out MAE is about 21.95, 19.17,
  and 12.75 runs respectively. Reported overprediction is about 63.6%–67.1%;
  extreme-score error is substantial. These are evaluation results, not
  prediction confidence bounds.
- T20I is explicitly provisional; its saved evaluation has one held-out year.
- The target is recorded batter runs. Source data cannot verify full-innings
  opportunity/censoring, so the estimate is not a guaranteed full-opportunity
  score.
- The estimator has no player-ID input or player-specific embedding. Player
  identity matters only through the constructed history features.
- Same-date match ordering and exact innings timestamps are unavailable.
- A future opposition or venue is not verified by a future fixture schedule in
  this source snapshot. Missing/unseen categories are accepted by preprocessing
  but may have limited evidential support.
- Existing SHAP CSVs explain held-out historical rows/global importance; they
  are not online explanations for new requests. Online SHAP must be computed
  and additivity-checked for the current row.
- The model metrics in the registry, the final model-selection report, and
  `all_test` rows in the saved metrics and robustness CSVs agree. The
  authoritative evaluation cohort is the full saved chronological held-out
  `all_test` cohort for each format: 5,186 Test, 7,164 ODI, and 8,959 T20I
  rows. The report's MAE, RMSE, R² and overprediction values match those
  records. Rolling-10 metrics are a separate paired subset.
- The inspected local preprocessor hashes are ODI
  `efc6c3d23b450054edb0fa9eee6c0df7a9a0e18b9783df3a2392901e351674f0`,
  T20I `1495df70fefa2ae57ef352bc681b11bebdd816a6a69fc83b11be3dd4e58f0eaf`,
  and Test
  `437bd37ebfcd7c1ad2fe228fb21a4c50a7f0d9d621ddc3cf95d41054c239a92f`.
  The deployment design should bind each model to its preprocessor digest and
  runtime versions before serving.
## Resolved decisions

1. **SHAP:** successful inference remains a successful prediction if online
   SHAP calculation or additivity validation fails. The response is
   `explanation_status="unavailable"`, `explanation_error_code` identifies
   the failure, and `explanation` is `null`. Failures are recorded; global,
   held-out, and illustrative SHAP are never fallback explanations.
2. **Opposition and venue:** opposition and venue use exact source-backed
   selections. Both may be `null` when unknown. v1 does not offer free-text
   future venue entry; a venue ID/name pair must be matched when both are
   supplied.
3. **Player names:** retain `source_names` and every alternative alias.
   Players are never merged by name alone; `player_id` is identity. For
   deterministic display, select the lexicographically smallest name after
   case-folding as `display_name`, with the original spelling retained as the
   tie-breaker. The API also exposes `source_names`, and the UI must not imply
   that one spelling overrides the source aliases.
4. **Score display:** API `predicted_runs` remains the unmodified floating-point
   regression output. The UI may round only for display to a whole-run estimate
   and label it as "estimated runs (rounded)" or equivalent. It must not claim
   a confidence interval or present the rounded value as the raw model output.
   Raw `predicted_runs` remains available for API consumers.
5. **Model quality:** display: "This estimate concerns recorded batter runs in
   one innings, not guaranteed runs or opportunity-adjusted performance.
   Historical estimates have modest predictive accuracy (MAE 21.95 Test, 19.17
   ODI, 12.75 T20I runs). T20I model selection is provisional because its
   held-out evaluation covers only 2026." Explain that results are estimates,
   not guarantees or probability intervals.
6. **Cold start:** permit zero prior same-format innings. Explicitly show
   `prior_format_innings=0` or "No prior [Test/ODI/T20I] innings in this
   source history" in the result context. Do not fabricate history or fall back
   to another format.
7. **Persistence:** permit anonymous prediction storage. Predictions are
   retained for 90 days and then deleted, without exposing a user-specific
   prediction history or ownership in v1. Account fields remain unset/null
   until authentication and access control are implemented. No public
   prediction-ID retrieval/history endpoint is included in v1.
8. **Training population:** the training/evaluation population is men's
   international Test, ODI, and T20I cricket. The target is observed batter
   runs, and men's participation/format scope is applied consistently.
