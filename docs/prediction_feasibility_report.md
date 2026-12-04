# Next-innings batting-runs prediction feasibility audit

**Audit date:** 2026-12-04
**Source:** Existing normalized Cricsheet Parquet and derived-statistics outputs under `data/processed/`. No input or processed dataset was changed, and no model was trained.

## Executive summary

The normalized data supports a leakage-controlled historical experiment for all
three men's international formats. The proposed observation is one player in
one regulation batting innings, keyed by format, match, source innings order,
and Cricsheet player ID. The target is the player's sum of source
`deliveries.batter_runs` in that innings.

| Format | Eligible observations | Unique players | Match-start date coverage | Rows with at least 5 prior innings | Rows with at least 10 prior innings | Assessment |
|---|---:|---:|---|---:|---:|---|
| Test | 33,265 | 1,069 | 2001-12-19–2026-11-27 | 28,197 | 25,053 | Feasible; more limited match count and multi-day ordering require strict cutoffs. |
| ODI | 46,390 | 1,954 | 2002-06-27–2026-12-01 | 38,418 | 32,983 | Feasible for a chronological experiment. |
| T20I | 59,431 | 4,484 | 2005-02-17–2026-12-02 | 41,807 | 31,582 | Feasible; the broad player pool and later growth make chronological drift important. |

These are eligible target rows, not a promise that all optional history features
are populated. A new player, a new opposition, or a new venue naturally has
null historical summaries. A null feature means no qualifying prior evidence;
it must not be changed to zero.

## Inspected data and identifiers

The normalized source has 7,193 matches (906 Tests, 2,627 ODIs, 3,660 T20Is),
15,894 innings, 3,960,334 deliveries, 114,434 wicket events, 158,394 roster
rows, and 6,349 registry player IDs. All source matches are marked `gender =
"male"` in the existing validation report.

Relevant fields are present:

| Data | Fields used or assessed |
|---|---|
| `matches` | `format`, `match_id`, `gender`, ordered `dates`, `team_names`, `venue`, `venue_id`, `missing_annotations_json`, `source_info_json`, `revision` |
| `innings` | `innings_order`, batting `team_id`/`team_name`, `super_over`, `declared`, targets and source annotations |
| `deliveries` | `innings_order`, `delivery_order_in_innings`, `batter_id`, `non_striker_id`, `batter_runs`, `legal_delivery`, `extras_json` |
| `wickets` | `innings_order`, `player_out_id`, `kind` |
| `match_players`, `players`, `teams` | roster membership and source registry IDs/names |
| Derived statistics | career, format, yearly, opposition and venue aggregates |

`player_id` is the player key; names are not stable identifiers. `team_id` is
the exact source team name rather than a canonical external team ID. `venue_id`
is the source registry ID. The data has no player age, batting hand, role,
fitness, pitch, weather, or reliable home/away attribute. Do not invent these.

The five derived statistics outputs are aggregates over the supplied history,
not point-in-time snapshots. They must not be joined into training observations
as career or form features. In particular, the existing
`player_career_statistics` and `player_format_statistics` values include future
innings relative to historical targets. The statistics dictionary also counts
an identified dismissal event as an out; prediction-feature career averages
need explicit treatment for retirement events rather than blindly reusing that
aggregate.

## Observation and label rules

1. Select the requested format and men's matches. Use the first `matches.dates`
   value as the match start date and the last as the recorded end date.
2. A batting-innings participant is evidenced by a non-null
   `batter_id`, `non_striker_id`, or `wickets.player_out_id` in that innings.
   Aggregate all evidence to one row per
   (`format`, `match_id`, `innings_order`, `player_id`). A player in the roster
   with no batting-role evidence is a did-not-bat player and is excluded.
3. Sum `batter_runs` only for deliveries where that player is the striker.
   Extras, team totals, penalties, and non-striker runs are not batter runs.
   A participant with no striker deliveries has a score of zero only when
   their source role/dismissal evidence is present. If a required batter-run
   value is unknown, the label is incomplete and the row is excluded rather
   than assigned a partial score.
4. Include dismissed and not-out innings. The target is runs, not dismissal
   status; dismissal status is label-side QA and never a predictor.
   `retired hurt` and `retired not out` are not outs for a traditional career
   average; `retired out` is an out. Include these participants' observed runs
   when their innings score is known. A retired-hurt event alone must not be
   treated as a completed dismissal.
5. Exclude an innings only when `super_over = true`. The source has 12 such ODI
   innings and 70 T20I innings; none in Tests. In these files ordinary innings
   omit the optional flag, so null is the source's ordinary-innings convention,
   not an inferred super over.
6. Preserve separate Test innings using source `innings_order`; convert its
   zero-based value to one-based `innings_number` for the proposed feature
   column. Do not combine a player's innings from the same Test into one row.
7. Opposition is the other exact team name only when the batting team maps to
   one of exactly two listed match teams. Otherwise keep the target row and set
   opposition features to null; do not infer an opponent from player names or
   aggregates. The audited candidate rows had no unresolved opposition.
8. The audited candidate rows had a match date, venue name, venue ID, and
   complete `batter_runs`; no target row was lost for those fields. This is a
   statement about this snapshot, not a guarantee for future source revisions.

### Abandoned, shortened, and incomplete innings

The normalized schema has no dependable per-innings `completed`,
`abandoned`, or censoring flag. Limited-overs targets and source annotations
are retained, but do not establish that an innings had its full intended
opportunity. There are 103 ODI and 81 T20I matches whose source outcome is
`no result`; a match-level result does not say which individual innings was
interrupted.

For the stated target—runs actually scored in the next batting innings—include
the recorded score of a shortened, declared, or no-result innings when the
player's score is complete. An innings with no recorded batting-role evidence
creates no observation. Do not fabricate a full-length score or label it
complete for a different estimand. If the desired target is a full-opportunity
score, these records need a separately verified innings-completion source or
an explicit censoring policy.

The 563 matches with `missing_annotations_json` (1 Test, 164 ODIs, 398 T20Is)
are not automatically excluded: the existing audit identifies those
annotations as omissions such as player-of-match, reviews, powerplays, or
umpires, not missing batter-run totals. Retain the annotation as provenance and
revisit it if a future feature depends on one of those fields.

## Target distribution and observation counts

The score statistics below are computed across eligible regulation innings.
Standard deviation is sample standard deviation; percentile values use linear
interpolation, so some percentiles are fractional although scores are integers.

| Format | Mean | Median | Std. dev. | Zero scores | P25 | P75 | P90 | P95 | P99 | Max |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Test | 27.051 | 14 | 35.839 | 12.87% | 4 | 36 | 71 | 101 | 167 | 400 |
| ODI | 23.948 | 14 | 27.983 | 10.48% | 4 | 34 | 63 | 82.55 | 121.11 | 264 |
| T20I | 15.608 | 9 | 18.663 | 12.74% | 2 | 22 | 41 | 55 | 83 | 172 |

| Format | Regulation match innings | Target rows with a dismissal | Not-out/retired-hurt rows |
|---|---:|---:|---:|
| Test | 3,366 | 29,099 | 4,166 |
| ODI | 5,185 | 38,124 | 8,266 |
| T20I | 7,261 | 46,979 | 12,452 |

Dismissal-status counts are based on source wicket kinds; retirement hurt and
retired not out are treated as not out, while retired out is treated as out.
They do not change target eligibility or target runs.

## Feature availability measured with a strict prior-match cutoff

For a target match, eligible history contains only regulation batting innings
from matches whose recorded end date is **strictly before** the target match's
start date. This is stricter than ordering by match start alone and prevents a
multi-day Test that overlaps the target date from being used as history.
Observations are ordered by match dates, match ID, and source innings order;
the match ID is only a deterministic tie-breaker, not a claim about within-day
start times. All innings in the target match are excluded from its history.

| Format | Target rows with ≥1 prior innings | With ≥5 | With ≥10 | Distinct players with a target having ≥5 / ≥10 prior innings |
|---|---:|---:|---:|---:|
| Test | 31,437 | 28,197 | 25,053 | 708 / 580 |
| ODI | 44,436 | 38,418 | 32,983 | 1,236 / 917 |
| T20I | 54,705 | 41,807 | 31,582 | 2,428 / 1,606 |

For additional perspective, unique players with at least 5 / 10 eligible
innings anywhere in this snapshot are 782 / 622 in Tests, 1,321 / 965 in ODIs,
and 2,679 / 1,733 in T20Is. These totals describe the whole data snapshot; the
strict-prior row counts above are the more relevant measure of usable training
features at a prediction point.

| Feature availability, target rows | Test | ODI | T20I |
|---|---:|---:|---:|
| Missing target runs, date, player ID, opposition, venue name, or venue ID | 0 | 0 | 0 |
| Prior career average has at least one prior dismissal denominator | 31,291 | 43,814 | 53,152 |
| At least one prior innings against the current opposition | 25,363 | 35,088 | 32,118 |
| At least one prior innings at the current venue | 13,487 | 24,208 | 34,531 |
| Rolling five-innings strike rate has five prior innings and a nonzero balls-faced denominator | 28,197 | 38,418 | 41,807 |
| Rolling ten-innings strike rate has ten prior innings and a nonzero balls-faced denominator | 25,053 | 32,983 | 31,582 |

Context identifiers and labels are complete in this snapshot. Historical
features are naturally unavailable for early-career rows and unseen
opposition/venue combinations. `days_since_previous_same_format_innings` can
be calculated for each row with prior history, but is a match-start-date gap
proxy, not an exact interval between innings: Cricsheet has match dates, not
per-innings dates or times.

## Leakage controls and evaluation design

- Build the label from normalized deliveries and player-role evidence; do not
  use the derived full-career or full-format statistics as historical inputs.
- Exclude current-match innings even when a Test has an earlier source innings
  order. The requested features use earlier matches only.
- For each target, only include historical matches with
  `historical_match_end_date < target_match_start_date`. Do not use a prior
  match merely because its start date is earlier.
- Compute rolling windows over eligible earlier innings only; never include
  the target score or future innings. Use the most recent five/ten prior
  innings, with source innings order inside a completed prior match.
- Build all target observations first, check uniqueness of the composite key,
  then split chronologically by whole `match_id`. Every innings and player row
  from a match belongs to exactly one evaluation split. Do not randomly split
  rows or deliveries from the same match across splits.
- Fit any learned preprocessing (category vocabularies, imputers, scalers) on
  the training period only. Preserve null historical features as null or use a
  training-fitted missingness strategy; do not convert lack of history into
  observed zero performance.
- Do not use match outcome, final innings totals, target score, dismissal
  status, current-innings deliveries, current-match derived statistics, or
  future records as predictors. Current opponent, venue, format, and innings
  number are pre-innings context; current-match outcome information is not.

## Feasibility by format and limitations

- **Test — feasible, with caution.** There are 33,265 target rows and 1,069
  players across nearly 25 years. Rolling history is available on 28,197 rows
  at five innings and 25,053 at ten. Tests have up to four innings, declarations,
  and multi-day overlap; the completed-match cutoff is essential. Match-start
  dates cannot identify a precise within-Test prediction timestamp.
- **ODI — feasible.** There are 46,390 rows, 1,954 players, and over 24 years
  of coverage. Most rows have five- and ten-innings histories. Twelve
  super-over innings are excluded. Shortened/no-result innings remain observed
  actual scores because the source does not reliably identify per-innings
  censoring.
- **T20I — feasible.** There are 59,431 rows and 4,484 players across more than
  21 years. The format has the largest sample, but many players have short
  careers and the competition/player mix changes over time; an evaluation
  should preserve chronological eras. Seventy super-over innings are excluded.

These counts are sufficient to justify separate chronological experiments;
they do not establish predictive accuracy. Important remaining limits are
opportunity censoring in interrupted innings, no per-innings timestamp,
limited history for debutants, player-ID aliases/source revisions, changing
formats and opposition strength, and no external conditions or player
availability data. See [the proposed feature dictionary and schema](./prediction_feature_dictionary.md)
for the field contract.
