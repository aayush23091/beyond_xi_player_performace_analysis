# Next-innings runs feature dictionary

This document defines a **proposed** row-level dataset for later implementation.
It is a schema and leakage contract only: no feature Parquet is generated here,
no existing processed output is overwritten, and no model is trained.

## Observation grain and key

One row represents one identified player's batting innings in a regulation
men's international match. The unique key is
(`format`, `match_id`, `innings_order`, `player_id`). Multiple Test innings
remain separate. Did-not-bat players and `super_over = true` innings are not
rows. Runs are aggregated from `batter_runs`; extras are not included.

## Proposed dataset schema

The eventual dataset may be stored as Parquet, partitioned by `format`.
`target_runs` is the label and must not be included in the model input matrix.
Fields marked **metadata** are for keys, audit, or chronological splitting and
are not automatically predictors.

| Column | Type | Null? | Role and definition |
|---|---|---:|---|
| `format` | string | No | `test`, `odi`, or `t20i`; separate-format experiments are the initial plan. |
| `match_id` | string | No | Filename-derived Cricsheet match ID; use with format, not `match_type_number`. **Metadata/key.** |
| `innings_order` | int64 | No | Zero-based source position in the match innings array. **Metadata/key.** |
| `player_id` | string | No | Cricsheet registry ID, not player name. **Metadata/key.** |
| `match_start_date` | date32 | No | First source match date; feature-time anchor and chronological split field. **Metadata.** |
| `innings_number` | int64 | No | `innings_order + 1`; source-order innings number. |
| `opposition_team_id` | string | Yes | Exact source team name for the other team, only when resolvable from the two listed match teams. This is not a canonical global team ID. |
| `venue_id` | string | Yes | Source registry venue ID; do not infer when absent. |
| `venue_name` | string | Yes | Exact source venue name. Optional categorical context. |
| `source_revision` | int64 | Yes | Normalized source revision for reproducibility. **Metadata.** |
| `target_runs` | int64 | No | Sum of source `batter_runs` for this player in this innings. **Label only.** |
| `prior_format_innings` | int64 | No | Number of eligible prior same-format batting innings from completed earlier matches. |
| `prior_format_runs` | int64 | No | Sum of target-equivalent batter runs from those prior innings. |
| `prior_format_outs` | int64 | No | Count of prior innings that count as outs under the dismissal rules below. |
| `prior_format_balls_faced` | int64 | No | Sum of prior balls faced using the batting balls-faced rule below. |
| `prior_runs_last_innings` | int64 | Yes | Runs in the latest eligible prior innings. Null when there is no prior innings. |
| `runs_mean_last_5` | float64 | Yes | Arithmetic mean of runs in the five most recent eligible prior innings; null with fewer than five. |
| `runs_mean_last_10` | float64 | Yes | Arithmetic mean of runs in the ten most recent eligible prior innings; null with fewer than ten. |
| `runs_stddev_last_5` | float64 | Yes | Population standard deviation (`ddof=0`) of those five runs; a recent-consistency summary. |
| `runs_variance_last_5` | float64 | Yes | Population variance (`ddof=0`) of those five runs. |
| `runs_stddev_last_10` | float64 | Yes | Population standard deviation (`ddof=0`) of those ten runs. |
| `runs_variance_last_10` | float64 | Yes | Population variance (`ddof=0`) of those ten runs. |
| `strike_rate_last_5` | float64 | Yes | `100 * sum(runs) / sum(balls_faced)` for the five most recent eligible prior innings. Null if fewer than five or denominator is zero. |
| `strike_rate_last_10` | float64 | Yes | Same aggregation for ten most recent eligible prior innings. |
| `career_average_before` | float64 | Yes | `prior_format_runs / prior_format_outs`; null if there are no prior outs. |
| `career_strike_rate_before` | float64 | Yes | `100 * prior_format_runs / prior_format_balls_faced`; null if no prior balls were faced. |
| `opposition_innings_before` | int64 | No | Number of eligible prior innings against the current exact opposition name. Zero means no prior sample. |
| `opposition_runs_mean_before` | float64 | Yes | Mean runs in eligible prior innings against the current opposition; null when count is zero. |
| `venue_innings_before` | int64 | No | Number of eligible prior innings at the current venue ID. Zero means no prior sample. |
| `venue_runs_mean_before` | float64 | Yes | Mean runs in eligible prior innings at the current venue; null when count is zero. |
| `days_since_previous_same_format_innings` | int64 | Yes | Difference between the target match start date and the start date of the latest eligible prior same-format batting innings. Null with no prior history. This is a date proxy, not an innings timestamp. |

The current data has a complete match-level end date in `matches.dates`, but
the end date of the target match is not a predictor and is not required in the
output schema. The feature builder must use the **historical** match end date
for the as-of check:
`historical_match_end_date < target_match_start_date`.

## Feature derivation rules

### Target and batting-innings evidence

- Group by (`format`, `match_id`, `innings_order`, `player_id`).
- Include players identified as striker, non-striker, or dismissed in that
  innings. Do not use roster membership alone; it would incorrectly create
  did-not-bat observations.
- Sum only `deliveries.batter_runs` attributed to the striker. A participant
  without a striker delivery has zero batter runs only when a source batting
  role/dismissal record establishes their presence in the innings.
- If any required batter-run component for the player is unknown, exclude the
  target row as incomplete rather than sum a partial score.
- Keep target, dismissal status, and any outcome-derived fields separate from
  predictors. Dismissed and not-out rows both contribute labels.

### Historical cutoff and order

For every target, first restrict history to the same player and format, exclude
the target match, exclude super overs, and require the prior match's recorded
last date to be strictly earlier than the target match's first date. This
handles overlapping multi-day Tests and same-day matches conservatively.
Within eligible prior matches, order innings by source `innings_order`; order
matches by recorded end date, then match start date and match ID for
determinism. A match ID tie-breaker is not evidence of actual start-time order.
All rows in a match must remain in one evaluation split.

Do not use the target innings or another innings in its match to calculate any
historical feature. In particular, even a Test's first innings is excluded as
history for the same Test's later innings under this feature contract.

### Runs, balls faced, strike rate, and dismissal status

- Runs come from `batter_runs`, not `total_runs` or team innings totals.
- Count a ball faced for each striker delivery except one with a `wides` extra.
  No-balls count as balls faced. This matches the existing statistics
  dictionary; legal balls bowled are a different measure.
- Rolling strike rate is calculated from the combined runs and balls in the
  selected window, not as the mean of individual innings strike rates.
- For a traditional batting average, count recognized dismissals as outs except
  `retired hurt` and `retired not out`; `retired out` counts as an out. If a
  player retires hurt and later is dismissed in the same innings, that innings
  counts as out. The existing derived `batting_outs` metric counts identified
  dismissal events generally and is not a safe point-in-time denominator for
  this feature.
- Zero is a valid run score and a valid balls-faced total. A rate with a
  zero-ball denominator is null, not zero.

### Opposition, venue, and career history

Use the target match's source opposition team name and venue ID as context.
Compute each historical mean only from eligible prior innings with the same
exact opposition name or venue ID. Keep the matching innings count alongside
the mean. Do not use full-dataset opposition, venue, or career aggregates from
`data/processed/statistics/`.

`prior_format_*` fields are format-specific because each initial experiment is
separate. If future work pools formats, it must explicitly define separate
format-scoped histories rather than silently mixing Test, ODI, and T20I runs.

## Null and evaluation policy

- Historical windows with insufficient prior innings are null, not padded with
  zeros. An observed mean of zero is distinct from no history.
- Opposition/venue means are null when their corresponding history count is
  zero or the current identifier is unavailable.
- Career average and strike rate are null for zero denominators.
- Keep metadata and the target outside the predictor list. Exclude match result,
  current/future innings scores, current dismissal status, all-time statistics,
  and any feature computed with a match ending on or after the target start.
- For evaluation, use chronological train/validation/test periods and split by
  whole match. Fit encoders and other learned transforms on training rows only.

## Known source limitations

The input stores dates per match, not per innings or delivery. Test target order
inside a match is known, but a precise real-time boundary is not. The strict
completed-match cutoff avoids using a match that overlaps the target start but
reduces available history conservatively. `days_since_previous_same_format_innings`
is therefore an approximate date-gap feature.

The source does not reliably mark an innings as complete, rain-shortened, or
censored. Actual observed scores from declared, shortened, or no-result
innings remain labels under the selected objective. Do not claim these labels
represent full-length batting opportunity. Player registry IDs and exact
source team/venue strings are useful keys, not comprehensive external profiles
or canonical entities.
