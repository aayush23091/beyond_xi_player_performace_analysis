# Cricsheet normalized data dictionary

The pipeline writes Apache Parquet datasets to `data/processed/cricsheet/`.
Match-level tables are partitioned by format beneath `format=test`, `format=odi`,
and `format=t20i`. `teams` and `players` are shared lookup datasets. Parquet
columns that are not explicitly marked non-nullable may contain nulls. A missing
source value is not replaced with zero; source JSON columns retain whether an
optional property was omitted, set to null, or set to a value.

All match-derived tables include:

| Field | Meaning |
|---|---|
| `match_id` | Match ID taken from the source filename stem; never from `match_type_number`. |
| `format` | Raw folder name: `test`, `odi`, or `t20i`. |
| `data_version` | `meta.data_version` from Cricsheet. |
| `revision` | `meta.revision` from Cricsheet. |
| `source_filename` | Original JSON filename, including extension. |

Ordering columns are zero-based source positions unless stated otherwise.

## `matches`

One row per source match, keyed by (`format`, `match_id`).

| Field | Meaning |
|---|---|
| `match_type` | Source `info.match_type` (`Test`, `ODI`, or `T20`). |
| `created` | Source metadata creation date. |
| `dates` | Source ordered match dates. |
| `team_names` | Ordered source team names. |
| `gender` | Source gender. |
| `venue` | Source venue name. |
| `venue_id` | Venue's Cricsheet registry identifier when available. |
| `city` | Source city, if present. |
| `balls_per_over` | Source value; used when deriving `over_complete`. |
| `overs` | Source `info.overs`, retained as provided even when inconsistent with format. |
| `match_type_number` | Source match-type sequence number; not a unique identifier. |
| `innings_count` | Number of source innings. |
| `missing_annotations_json` | Source `info.missing` as compact JSON; null means the key was absent. |
| `source_info_json` | Complete source `info` object as compact JSON, including targets, outcome, toss, officials, and optional fields. |
| `source_meta_json` | Complete source `meta` object as compact JSON. |

## `teams`

One row per exact source team name. `team_id` is the case-sensitive source name:
Cricsheet supplies no team registry identifier in these files, so names are not
canonicalized or merged.

| Field | Meaning |
|---|---|
| `team_id` | Exact source team name used as the team key. |
| `team_name` | Exact source team name. |

## `players`

One row per Cricsheet people-registry identifier. Different IDs remain separate
even when the source names match. When one identifier has multiple source-name
spellings, `source_names` retains the distinct names seen in the input.

| Field | Meaning |
|---|---|
| `player_id` | Cricsheet `info.registry.people` identifier. |
| `source_names` | Sorted distinct source names mapped to that identifier. |

## `match_players`

One row per listed player in a match roster, in source team/roster order.

| Field | Meaning |
|---|---|
| `team_id`, `team_name` | Exact team name from the source roster. |
| `player_id` | Cricsheet registry identifier; null when the source mapping is unavailable. |
| `player_name` | Exact roster name. |
| `lineup_order` | Player position in that team's source roster. |

## `innings`

One row per innings, including declarations, targets, penalties, and super overs.

| Field | Meaning |
|---|---|
| `innings_order` | Position in the source `innings` array. |
| `team_id`, `team_name` | Source batting team name. |
| `declared` | Source declaration flag; null if absent. |
| `super_over` | Source super-over flag; null if absent. |
| `target_runs`, `target_overs` | Source target values, when present. `target_overs` retains numeric values such as `40.2` without interpreting or rounding them. |
| `penalty_runs_pre`, `penalty_runs_post` | Source innings penalty runs by timing; null when absent. |
| `source_annotations_json` | All source innings fields except the delivery-bearing `overs` array, preserving optional annotations. |

## `overs`

One row per source over object.

| Field | Meaning |
|---|---|
| `innings_order` | Parent innings position. |
| `over_order` | Position in the innings' source over array. |
| `over_number` | Source `over` value. |
| `over_number_source_json` | Original source value as JSON; null means the source key was absent. |
| `delivery_count` | Number of delivery objects recorded in the source over. |
| `legal_delivery_count` | Count excluding deliveries marked wide or no-ball. |
| `over_complete` | Whether the legal count equals source `balls_per_over`; null when that source value is unavailable or invalid. |

## `deliveries`

One row per recorded ball object. A recorded delivery is not necessarily a
legal ball.

| Field | Meaning |
|---|---|
| `innings_order`, `over_order`, `over_number` | Parent innings and source over. |
| `delivery_order_in_over` | Position in the source over's deliveries array. |
| `delivery_order_in_innings` | Position across the innings' source deliveries. |
| `actual_delivery` | Source `actual_delivery` label, when it is a string. |
| `batter_id`, `batter` | Striker's registry identifier and source name. |
| `bowler_id`, `bowler` | Bowler's registry identifier and source name. |
| `non_striker_id`, `non_striker` | Non-striker's registry identifier and source name. |
| `batter_runs` | `runs.batter`; not inferred from total runs. |
| `extras_runs` | `runs.extras`; null if missing, distinct from zero. |
| `total_runs` | `runs.total`; the source total, not recomputed. |
| `runs_json` | Complete source `runs` object as compact JSON. |
| `legal_delivery` | False for source `wides` or `noballs`, true for deliveries without those markers, null when extras are explicitly malformed/null. |
| `legal_ball_number_in_over` | One-based legal-ball position in that source over; null for illegal/unknown deliveries. |
| `legal_ball_number_in_innings` | One-based legal-ball position in that innings; null for illegal/unknown deliveries. |
| `extras_json`, `wickets_json` | Original optional source values as compact JSON; null means the source key was absent. |
| `additional_fields_json` | Other source delivery keys (for example reviews or replacements), as compact JSON. |

## `delivery_extras`

One row per extra type/value on a delivery. `extra_order` preserves key order
from the source extras object.

| Field | Meaning |
|---|---|
| `innings_order`, `over_order`, `over_number` | Parent innings and source over. |
| `delivery_order_in_over`, `delivery_order_in_innings` | Parent delivery position. |
| `extra_order` | Position in the source extras object. |
| `extra_type` | Source extra label, such as `wides`, `byes`, `legbyes`, `noballs`, or `penalty`. |
| `runs` | Integer source extra value; null if its value is not an integer. |
| `source_value_json` | Original extra value as compact JSON. |

## `wickets`

One row per source dismissal event. `bowler_credited` is true for bowled,
caught, caught and bowled, hit wicket, lbw, and stumped; false for the known
non-bowler-credit dismissal kinds; and null for an unrecognized kind. This
rule is covered by focused tests and is not a claim about unrelated scorecard
statistics.

| Field | Meaning |
|---|---|
| `innings_order`, `over_order`, `over_number` | Parent innings and source over. |
| `delivery_order_in_over`, `delivery_order_in_innings` | Parent delivery position. |
| `wicket_order` | Position in the source delivery's wickets array. |
| `kind` | Source dismissal kind. |
| `player_out_id`, `player_out` | Dismissed player's registry identifier and source name. |
| `bowler_credited` | Rule-based credit flag; null for unrecognized kinds. |
| `fielders_present` | Whether the source wicket object had a `fielders` key. |
| `fielders_json` | Original fielders value as compact JSON; null means the key was absent. |
| `source_wicket_json` | Complete source wicket object as compact JSON. |

## `wicket_fielders`

One row per listed fielder on a wicket, in source order. The original source
fielder object is retained to preserve any fields beyond its name.

| Field | Meaning |
|---|---|
| `innings_order`, `over_order`, `over_number` | Parent innings and source over. |
| `delivery_order_in_over`, `delivery_order_in_innings` | Parent delivery position. |
| `wicket_order`, `fielder_order` | Source positions within the wicket and its fielder list. |
| `fielder_id`, `fielder_name` | Registry identifier and exact source name, when available. |
| `source_fielder_json` | Original fielder entry as compact JSON. |

## `ingestion_summary.json`

The run manifest records completion time, input path, source-file count, row
counts, Parquet byte sizes, and counts of source missing-data annotations and
the 50-over metadata anomaly. It is generated separately from the normalized
tables and is replaced on each successful run.
