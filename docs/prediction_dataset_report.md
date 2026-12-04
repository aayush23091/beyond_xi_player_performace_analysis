# Prediction feature dataset report

**Build date:** 2026-12-04  
**Inputs:** Existing normalized Parquet datasets in `data/processed/cricsheet/`  
**Builder:** `python -m prediction_features`  
**Outputs:** `data/processed/prediction_features/{test,odi,t20i}.parquet`

The builder creates one regulation-innings observation per
(`format`, `match_id`, `innings_order`, `player_id`). It was run against the
existing normalized datasets. No source JSON, normalized dataset, or derived
statistics output was changed. Full-dataset derived statistics were not read or
joined. No models were trained.

## Output counts and validation

| Format | Rows | Unique players | Match-start date range | Excluded observations | Source target checks |
|---|---:|---:|---|---:|---:|
| Test | 33,265 | 1,069 | 2001-12-19–2026-11-27 | 0 | 20 / 20 passed |
| ODI | 46,390 | 1,954 | 2002-06-27–2026-12-01 | 29 | 20 / 20 passed |
| T20I | 59,431 | 4,484 | 2005-02-17–2026-12-02 | 168 | 20 / 20 passed |

The excluded observations are all players evidenced in super-over innings:
29 ODI and 168 T20I participant rows. No Test super-over observations were
present. The exclusion details and reasons are recorded in
`data/processed/prediction_features/excluded_observations.jsonl`; build
summaries are in `data/processed/prediction_features/build_report.json`.
Players without batting-role evidence do not become candidate observations;
roster membership alone is never used to create a row.

The composite observation key is asserted unique. `target_runs` is asserted
disjoint from the explicit predictor column list. For each format, 20
deterministically selected target values were independently recomputed from
source striker deliveries and matched. The output uses Parquet `date32` for
`match_start_date`; all three files have the same schema.

## Historical feature availability

All histories are same-format, player-specific and drawn only from regulation
innings in another match whose recorded end date is strictly before the target
match start date. Test innings within one match stay separate observations,
but never supply one another's history.

| Availability | Test | ODI | T20I |
|---|---:|---:|---:|
| At least one prior innings | 31,437 | 44,436 | 54,705 |
| At least five prior innings | 28,197 | 38,418 | 41,807 |
| At least ten prior innings | 25,053 | 32,983 | 31,582 |
| Career average available | 31,291 | 43,814 | 53,152 |
| Prior innings against target opposition | 25,363 | 35,088 | 32,118 |
| Prior innings at target venue | 13,487 | 24,208 | 34,531 |
| Five-innings strike rate available | 28,197 | 38,418 | 41,807 |
| Ten-innings strike rate available | 25,053 | 32,983 | 31,582 |

### Predictor null percentages

Percentages are calculated over all output rows. Null historical values mean
that the required prior evidence or denominator is unavailable; they are not
replaced by zero. The count predictors remain zero when the corresponding
history count is zero.

| Predictor | Test | ODI | T20I |
|---|---:|---:|---:|
| `innings_number` | 0.0000% | 0.0000% | 0.0000% |
| `opposition_team_id` | 0.0000% | 0.0000% | 0.0000% |
| `venue_id` | 0.0000% | 0.0000% | 0.0000% |
| `venue_name` | 0.0000% | 0.0000% | 0.0000% |
| `prior_format_innings` | 0.0000% | 0.0000% | 0.0000% |
| `prior_format_runs` | 0.0000% | 0.0000% | 0.0000% |
| `prior_format_outs` | 0.0000% | 0.0000% | 0.0000% |
| `prior_format_balls_faced` | 0.0000% | 0.0000% | 0.0000% |
| `prior_runs_last_innings` | 5.4953% | 4.2121% | 7.9521% |
| `runs_mean_last_5` | 15.2352% | 17.1847% | 29.6546% |
| `runs_mean_last_10` | 24.6866% | 28.9006% | 46.8594% |
| `runs_stddev_last_5` | 15.2352% | 17.1847% | 29.6546% |
| `runs_variance_last_5` | 15.2352% | 17.1847% | 29.6546% |
| `runs_stddev_last_10` | 24.6866% | 28.9006% | 46.8594% |
| `runs_variance_last_10` | 24.6866% | 28.9006% | 46.8594% |
| `strike_rate_last_5` | 15.2352% | 17.1847% | 29.6546% |
| `strike_rate_last_10` | 24.6866% | 28.9006% | 46.8594% |
| `career_average_before` | 5.9342% | 5.5529% | 10.5652% |
| `career_strike_rate_before` | 5.5043% | 4.2768% | 8.1389% |
| `opposition_innings_before` | 0.0000% | 0.0000% | 0.0000% |
| `opposition_runs_mean_before` | 23.7547% | 24.3630% | 45.9575% |
| `venue_innings_before` | 0.0000% | 0.0000% | 0.0000% |
| `venue_runs_mean_before` | 59.4559% | 47.8163% | 41.8973% |
| `days_since_previous_same_format_innings` | 5.4953% | 4.2121% | 7.9521% |

## Warnings and unresolved data limitations

- The build report contains no source dismissal or balls-faced warnings for this
  snapshot. Unexpected dismissal kinds are treated as not-out for the career
  denominator and reported. Unknown wides status leaves affected historical
  balls-faced totals null and is reported rather than inferred.
- The source does not identify per-innings interruption or completion
  reliably. Recorded runs from shortened, declared, or no-result innings are
  retained as the observed-score target; they do not represent full-opportunity
  scores.
- Dates are match-level. A Test match ending on or after the target start is
  excluded from history, and no innings from the target match is used. The
  days-since feature is a match-start-date proxy, not an exact innings interval.
- Player IDs and source venue/team names retain the limits of the supplied
  registry; no external profile, role, availability, pitch, or weather data is
  inferred.

Run `python -m unittest discover -s tests -v` to run the automated tests. The
tests cover the strict cutoff and same-match exclusion, overlapping multi-day
Tests, rolling windows, dismissal and retirement denominators, wide/no-ball
balls faced, missing history, incomplete labels, source score verification,
key/label separation, and whole-match chronological splitting.
