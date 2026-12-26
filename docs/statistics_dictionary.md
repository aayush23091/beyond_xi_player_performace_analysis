# Derived cricket statistics dictionary

The reusable engine in `derived_statistics/` reads the normalized datasets
under `data/processed/cricsheet/` and writes five independent Parquet datasets
under `data/processed/statistics/`. It does not change the ingestion output or
the Cricsheet JSON files. Run it from the repository root with:

```powershell
python -m derived_statistics
```

Optional `--input`, `--output`, and `--batch-size` arguments select the input
and output directories and delivery scan batch size. A
`statistics_summary.json` records consumed input and output row counts, warnings,
and source-to-derived reconciliation checks. A consumed input table whose row
count differs from the ingestion manifest stops the run before publishing
output.

For the supplied historical snapshot, the five physical output datasets contain
5,754 career, 8,164 format, 26,463 yearly, 50,734 opposition, and 66,653 venue
rows: **157,768 rows combined**. These are row counts across five distinct
aggregation grains, not a count of unique players or non-overlapping
observations. The per-dataset counts match `statistics_summary.json`; the
combined total is their arithmetic sum.

## Output tables and dimensions

Every row contains a player ID, the dimensions below, and separately prefixed
batting, bowling, and fielding metrics. The `super_over` boolean always
separates regulation innings (`false`) from super-over innings (`true`). Use
`super_over = false` for regulation career totals; super-over data is retained
in the corresponding `true` rows rather than included in those totals.

| Dataset | Grouping |
|---|---|
| `player_career_statistics` | Player and super-over status across all formats (`format = "all"`). |
| `player_format_statistics` | Player, source format, and super-over status. |
| `player_yearly_statistics` | Player, source format, first source match-date year, and super-over status. |
| `player_opposition_statistics` | Player, source format, listed opposing team, and super-over status. |
| `player_venue_statistics` | Player, source format, source venue ID/name, and super-over status. |

`matches` is the distinct number of matches with an observed delivery role or
identified dismissal/fielder involvement in that group. It is not a roster
count. Missing opposition is retained as a null dimension when the player's
team cannot be resolved from that match's listed lineups and exactly two
source teams. Missing dates and venues remain null; the engine does not infer
them. No home/away split is emitted because these normalized records do not
provide a consistently reliable home-team definition.

The role-specific innings count is incremented when the player is recorded as
striker/non-striker (`batting_innings`), bowler (`bowling_innings`), or
identified fielder (`fielding_innings`). An identified dismissed player also
counts as a batting innings. Test innings remain distinct. The `*_complete`
fields identify statistics
whose totals are incomplete because required source values were unknown; the
associated metric is null rather than a guessed partial total. Zero is emitted
when the relevant source records establish a zero.

## Batting metrics

| Metric | Definition, denominator, and exclusions |
|---|---|
| `batting_innings` | Distinct innings in which the player appears as striker or non-striker, or is identified as dismissed. |
| `batting_runs` | Sum of source `batter_runs` while the player is striker. Byes, leg-byes, wides, no-balls, and innings penalty runs are not batter runs. Null if any included batter-run value is missing. |
| `batting_balls_faced` | Recorded deliveries faced as striker excluding wides. No-balls count as balls faced; byes and leg-byes do not remove a faced ball. This is not the bowler's legal-ball count. Null if the delivery's wide status cannot be established. |
| `batting_outs` | Number of the player's batting innings with an identified dismissal. A known dismissal counts even if its kind is not classified for bowler credit. |
| `batting_not_outs` | `batting_innings - batting_outs`, floored at zero to avoid a negative value from malformed source records. |
| `batting_average` | `batting_runs / batting_outs`. Null when there are no outs or the run total is incomplete. |
| `batting_strike_rate` | `100 * batting_runs / batting_balls_faced`. Null for zero balls or incomplete runs/balls. |
| `batting_highest_score` | Highest known player score in one innings. Null if any included innings score is incomplete, since the unknown innings could be higher. |
| `batting_fifties` | Number of innings scores from 50 through 99 inclusive. Null if any included innings score is incomplete. |
| `batting_hundreds` | Number of innings scores of 100 or more. Null if any included innings score is incomplete. |
| `batting_ducks` | Number of innings with zero batter runs and a dismissal. A not-out zero is not a duck. Null if any included innings score is incomplete. |
| `batting_fours`, `batting_sixes` | Count of source batter scores exactly 4 or 6, excluding records marked `non_boundary`. Null if a boundary decision cannot be established. |
| `batting_runs_complete`, `batting_balls_faced_complete`, `batting_boundaries_complete` | `false` when a source value needed for the corresponding total is missing or indeterminate; that total is then null. These flags are true for complete zero totals. |

## Bowling metrics

| Metric | Definition, denominator, and exclusions |
|---|---|
| `bowling_innings` | Distinct innings in which the player is recorded as bowler. |
| `bowling_legal_balls` | Number of deliveries marked legal by the normalized source. Wides and no-balls are excluded. Internal calculations use integer legal balls, never decimal overs. |
| `bowling_runs_conceded` | Source delivery total runs minus byes, leg-byes, and delivery penalty extras. Wides and no-ball extras remain charged to the bowler. Innings-level pre/post penalties are not attributed to a bowler. Null if a required delivery total or excluded-extra amount is unknown. |
| `bowling_wickets` | Dismissals with normalized `bowler_credited = true` (bowled, caught, caught and bowled, hit wicket, lbw, or stumped). Run-outs and other non-credit dismissals are excluded. Null if any dismissal in the group has unclassified bowler credit. |
| `bowling_unclassified_dismissals` | Dismissal events whose source kind did not provide a known bowler-credit classification, when the bowler is identified. These are not added to `bowling_wickets`. |
| `bowling_average` | `bowling_runs_conceded / bowling_wickets`. Null when there are no credited wickets, runs are incomplete, or any dismissal's bowler credit is unclassified. |
| `bowling_economy_rate` | `6 * bowling_runs_conceded / bowling_legal_balls`. Null for zero legal balls or incomplete runs/balls. The factor of six expresses runs per six legal balls; it does not convert an overs decimal. |
| `bowling_strike_rate` | `bowling_legal_balls / bowling_wickets`. Null when there are no credited wickets, legal balls are incomplete, or any dismissal's bowler credit is unclassified. |
| `bowling_maidens` | Count of source-complete overs with exactly the match's known `balls_per_over`, all legal status known, one identified bowler, and zero runs conceded to that bowler. Byes/leg-byes do not prevent a maiden; wides/no-balls do. Unknown over metadata or runs make the count null rather than a zero. |
| `bowling_legal_balls_complete`, `bowling_runs_conceded_complete`, `bowling_wickets_complete`, `bowling_maidens_complete` | Indicate whether the corresponding totals can be derived completely from normalized source values. A null/unrecognized bowler-credit classification makes `bowling_wickets_complete` false. |

Declarations and incomplete innings do not add hypothetical balls, runs, outs,
or overs. Only recorded source deliveries contribute.

## Fielding metrics

| Metric | Definition, denominator, and exclusions |
|---|---|
| `fielding_innings` | Distinct innings with at least one identified fielder on a dismissal. |
| `fielding_dismissals` | Dismissal events with the player identified as a listed fielder; each player is counted once per wicket. |
| `fielding_catches` | `caught` and `caught and bowled` events attributed to identified fielder IDs. For caught-and-bowled, the identified bowler is also credited as the catcher; a duplicate source fielder entry does not double-count that wicket for the same player. |
| `fielding_run_outs` | `run out` dismissals attributed to each identified source fielder. |
| `fielding_stumpings` | `stumped` dismissals attributed to each identified source fielder. |

No fielder is inferred from a missing name/ID except the bowler for the
explicit `caught and bowled` dismissal kind. Unidentified fielders are counted
in summary warnings and are not assigned to a player.

## Completeness, warnings, and reconciliation

Missing normalized player IDs are not resolved from names or guessed. Source
rows that cannot be attributed remain visible in warning counters and cause the
relevant source-to-derived check to fail when attribution is required.
Unrecognized dismissal kinds remain excluded from credited bowler wickets and
are reported in warnings; bowling averages and strike rates are null when that
makes the wicket denominator incomplete. The summary checks delivery,
batter-run, legal-ball, bowler-run-conceded, dismissal, and bowler-credit totals
against the normalized source records.

The checks establish consistency with the normalized input; a metric is not
independently verified against raw JSON merely because a summary check passes.
The focused automated reconciliation test separately recomputes selected
player-innings directly from original Cricsheet JSON and compares them with the
derived result.

## Historical analytics aggregates (Checkpoint 3.11B)

The Historical Analytics endpoints serve cross-player aggregates derived from the
tables above and the normalized wickets dataset. They do not introduce new
collections or Parquet files.

### Yearly trends (`GET /api/v1/analytics/historical`)

- **Source:** `player_yearly_statistics` rows in MongoDB (`player_statistics`
  collection, `source_table = "player_yearly_statistics"`), filtered to the
  requested format(s) and `super_over = false`.
- **Grouping:** one point per year. `format=all` groups the three source formats
  together in one aggregation, so it is a genuine combined aggregate, not an
  average of Test, ODI and T20I results.
- **Totals:** `runs = sum(batting_runs)`, `wickets = sum(bowling_wickets)`,
  `matches =` the distinct match count for that year/format from the
  authoritative `matches` collection (player match counts are never summed).
- **Ratios (from summed numerators and denominators, never averaged per player):**
  `batting_average = sum(batting_runs) / sum(batting_outs)`,
  `batting_strike_rate = 100 * sum(batting_runs) / sum(batting_balls_faced)`,
  `bowling_average = sum(bowling_runs_conceded) / sum(bowling_wickets)`,
  `bowling_economy_rate = 6 * sum(bowling_runs_conceded) / sum(bowling_legal_balls)`,
  `bowling_strike_rate = sum(bowling_legal_balls) / sum(bowling_wickets)`.
- **Nullability:** a ratio is `null` when its denominator is zero or any
  contributing record's `*_complete` flag is false (incomplete source value).
  Missing values are never converted to zero.
- **Super-over handling:** `super_over = true` records are excluded.
- **Partial year:** the latest covered year is marked `partial: true` when the
  latest source match date (or the current date when no catalog snapshot is
  loaded) falls inside that year.

### Dismissal distribution (`GET /api/v1/analytics/historical/dismissals`)

- **Source:** the normalized `wickets` Parquet dataset via the Parquet catalog,
  joined to `innings` on `(match_id, format, innings_order)` and to `matches` on
  `(match_id, format)` for the match year (first `dates` element).
- **Categories:** all 14 source `kind` values are preserved and never merged:
  `bowled`, `caught`, `caught and bowled`, `lbw`, `stumped`, `hit wicket`,
  `run out`, `retired hurt`, `retired out`, `retired not out`,
  `obstructing the field`, `hit the ball twice`, `handled the ball`, `timed out`.
- **Bowler credit:** `bowler_credited = true` for `bowled`, `caught`,
  `caught and bowled`, `hit wicket`, `lbw`, `stumped`; all other kinds are
  non-bowler-credited. This distinguishes bowler-credited wickets from
  non-bowler-credited dismissals.
- **Share:** `count / total_dismissals`, `null` when `total_dismissals` is 0.
- **Super-over handling:** dismissals in super-over innings are excluded.
- **Caching:** the year-by-kind count matrix is cached in-process by
  `(catalog snapshot_id, format)`; a changed dataset snapshot changes the
  snapshot id and cannot reuse stale cached counts.

### Known limitations

- Yearly trends are only as complete as the derived `player_yearly_statistics`
  grain; the earliest covered year depends on the ingested Cricsheet snapshot
  and is reported in `coverage`, not assumed.
- The dismissal distribution does not identify pace/spin or fielder attributes
  beyond the source `kind` and bowler-credit classification.
- Venue, country and phase breakdowns remain unavailable for Historical
  Analytics because the normalized source has no reliable host/country field,
  no bowler pace/spin style, and no agreed phase definitions.
