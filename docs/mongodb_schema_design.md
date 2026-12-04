# Beyond XI MongoDB schema design

## Design principles

This is a proposed persistence design, not a claim that MongoDB collections
already exist. MongoDB holds indexed application entities and prediction
history. Keep normalized delivery-level history, wickets, and other large
analytical Parquet tables in their existing Parquet storage. Store stable source
IDs and references rather than copying full match/player histories into every
document.

The normalized player registry contains `player_id` and `source_names`; it does
not contain nationality/country or playing role. Match records contain source
team names, venue, venue ID, and match dates, but do not assert home/away.
Never populate country, role, player bio, home/away, batting hand, or pitch
conditions from inference or display placeholders. Add those only from an
approved, versioned authoritative source.

Use MongoDB `ObjectId` as internal `_id` where the source has no natural key.
Store source identity as explicit fields and enforce uniqueness with indexes.
Store UTC timestamps as BSON dates. Numeric statistics should be integers for
counts and doubles for calculated rates, with null retained when the source
does not support a value. Include source revision/provenance when materialized
from source data.

## Collections

### `players`

One document per Cricsheet player ID.

```text
{
  _id: ObjectId,
  player_id: string,                 // players.parquet.player_id
  source_names: [string],            // players.parquet.source_names
  display_name: string,              // deterministic case-folded alias policy
  first_seen_at: date,               // derived from first source match, if materialized
  last_seen_at: date,                // derived from last source match, if materialized
  source_revision: int,              // highest incorporated source revision
  refreshed_at: date
}
```

`first_seen_at`, `last_seen_at`, and refresh metadata are explicitly
materialization metadata; they are not source registry columns. Do not use a
frontend slug such as `virat-kohli` as `player_id`. If names vary, retain all
source names and require a product decision about canonical display name.

### `matches`

One document per `(format, match_id)`, projected from normalized
`matches.parquet`.

```text
{
  _id: ObjectId,
  format: "test" | "odi" | "t20i",
  match_id: string,
  match_type: string,
  dates: [string],                   // source dates in source order
  match_start_date: date,            // parsed dates[0], for indexed querying
  match_end_date: date,              // parsed dates[-1], for cutoff checks
  team_names: [string],
  gender: string,
  venue: string | null,
  venue_id: string | null,
  city: string | null,
  innings_count: int | null,
  revision: int,
  source_filename: string,
  missing_annotations_json: string | null,
  source_info_json: string | null,
  source_meta_json: string | null,
  refreshed_at: date
}
```

Flattened date values are indexes for querying; retain the original date list
and order for source provenance. Do not put delivery arrays or full innings
aggregates inside match documents.

### `player_statistics`

Materialized projections of the existing derived-statistics tables. A
document represents one row at a defined aggregation grain. Keep the source
table's grain explicit:

- `player_career_statistics`: player (and source `super_over` dimension).
- `player_format_statistics`: player, format, and `super_over`.
- `player_yearly_statistics`: player, format, year, and `super_over`.
- `player_opposition_statistics`: player, format, opposition, and
  `super_over`.
- `player_venue_statistics`: player, format, venue ID/name, and `super_over`.

Store dimensions `player_id`, `format`, `year`, `opposition`, `venue_id`,
`venue`, and `super_over` only where present in that source table's schema.
Store the metric fields emitted by `derived_statistics/engine.py`, including
completeness flags where applicable:

```text
matches, batting_innings, batting_runs, batting_runs_complete,
batting_balls_faced, batting_balls_faced_complete, batting_outs,
batting_not_outs, batting_average, batting_strike_rate,
batting_highest_score, batting_fifties, batting_hundreds, batting_ducks,
batting_fours, batting_sixes, batting_boundaries_complete,
bowling_innings, bowling_legal_balls, bowling_legal_balls_complete,
bowling_runs_conceded, bowling_runs_conceded_complete, bowling_wickets,
bowling_wickets_complete, bowling_unclassified_dismissals,
bowling_average, bowling_economy_rate, bowling_strike_rate,
bowling_maidens, bowling_maidens_complete, fielding_innings,
fielding_dismissals, fielding_catches, fielding_run_outs, fielding_stumpings
```

Add `source_table`, `source_snapshot`, and `refreshed_at` as materialization
metadata. Do not combine different source table grains into a single
ambiguous record. These full-dataset aggregates are for present-day profile and
analytics display only; they are not valid point-in-time model features.

### `predictions`

One immutable record per successful prediction request.

```text
{
  _id: ObjectId,
  player_id: string,
  format: "test" | "odi" | "t20i",
  match_start_date: date,
  innings_number: int,
  opposition_team_id: string | null,
  venue_id: string | null,
  venue_name: string | null,
  predicted_runs: double,
  model_format: string,
  model_type: string,
  model_version: string,
  artifact_sha256: string,
  feature_schema_version: string,
  feature_schema_sha256: string,
  preprocessing_artifact: string,
  preprocessing_artifact_sha256: string,
  explanation_status: "available" | "unavailable",
  explanation_error_code: string | null,
  source_revision: int | null,
  generated_at: date,
  explanation: {
    expected_value: double,
    additivity_residual: double,
    contributions: [{
      feature: string,
      feature_value: number | string | null,
      shap_value: double
    }]
  } | null,
  user_id: ObjectId | null             // omit/unset for anonymous use
}
```

`explanation_status="available"` requires a non-null individual SHAP result;
`explanation_status="unavailable"` requires `explanation=null` and a stable
`explanation_error_code`. Never store global or illustrative SHAP. Store only
top contributions needed by product/API policy. Do not store unsupported
prediction intervals or fabricated strike rates. Never store raw delivery
histories or an unbounded full transformed feature vector in this collection.
If exact replay is required, define a versioned compact raw predictor snapshot
plus source snapshot separately.

In v1, anonymous records have `user_id` unset/null and expire after 90 days
using a dated TTL field or scheduled deletion. No API exposes user-specific
prediction history or ownership. Account linkage and public retrieval require
authentication and access-control implementation.

### `model_metadata`

One document per `(format, model_version, artifact_sha256)` deployment/registry
entry. Populate it from the registry manifest and deployment validation:

```text
{
  _id: ObjectId,
  format: "test" | "odi" | "t20i",
  model_version: string,
  model_type: string,
  artifact: string,
  artifact_sha256: string,
  configuration: string,
  preprocessing_artifact: string,
  feature_schema_version: string,
  feature_schema_sha256: string,
  raw_predictor_columns: [string],
  transformed_feature_count: int,
  training_period: { start: string, end: string, matches: int },
  evaluation: object,                 // manifest evaluation fields, unchanged
  known_limitations: [string],
  loaded_at: date | null,
  active: bool
}
```

Keep evaluation data exactly as represented in the model registry; a new
registry schema should version any change to `evaluation`. Artifact paths are
deployment-local metadata and must not be used as client-controlled paths.

### `users` (conditional)

No authentication or persisted user profile is present in the inspected
frontend. Create this collection only if authentication, saved user state, or
personal prediction history is approved. A minimal future account record may
contain a stable authentication-provider subject, email only if required,
created/updated timestamps, and account status. Do not implement password
storage or invent profile fields until the identity provider and privacy/
retention requirements are selected. Predictions can remain anonymous with
`user_id` absent/null; if authenticated, reference `users._id`.

## Indexes

Create indexes from a versioned migration/bootstrap routine and verify them at
readiness:

| Collection | Index | Purpose |
| --- | --- | --- |
| `players` | unique `{ player_id: 1 }` | Source player identity |
| `players` | `{ source_names: 1 }` | Name lookup; exact/case-insensitive strategy decided in implementation |
| `matches` | unique `{ format: 1, match_id: 1 }` | Source match identity |
| `matches` | `{ format: 1, match_start_date: 1 }` | Format/date range |
| `matches` | `{ match_end_date: 1 }` | Point-in-time history cutoff |
| `matches` | `{ venue_id: 1, match_start_date: 1 }` | Venue/date queries |
| `player_statistics` | unique compound key matching `source_table` and its source dimensions | Idempotent materialization; dimensions vary by table |
| `player_statistics` | `{ player_id: 1, format: 1 }` | Profile/format lookup |
| `player_statistics` | `{ format: 1, year: 1 }` | Year/format analytics |
| `player_statistics` | `{ format: 1, opposition: 1 }` | Opposition aggregation |
| `player_statistics` | `{ format: 1, venue_id: 1 }` | Venue aggregation |
| `predictions` | `{ player_id: 1, generated_at: -1 }` | Internal monitoring/retention aggregation; no public history route |
| `predictions` | `{ user_id: 1, generated_at: -1 }` | User history, only if accounts are later enabled |
| `predictions` | `{ format: 1, generated_at: -1 }` | Format monitoring |
| `model_metadata` | unique `{ format: 1, model_version: 1, artifact_sha256: 1 }` | Registry identity |
| `model_metadata` | `{ format: 1, active: 1 }` | Active-model lookup |
| `users` | unique provider subject; unique email only if policy requires it | Authentication lookup, conditional |

Because `player_statistics` has multiple source grains, either add a
`source_table` discriminator and a unique key per table's actual dimensions or
use separate collections per table. Do not create a compound unique index with
missing dimensions that could collapse distinct records.

## Relationships and consistency

- `player_statistics.player_id` and `predictions.player_id` reference
  `players.player_id`.
- Match-level lookups reference `(format, match_id)`; a player-in-match
  relationship can be derived from `match_players.parquet` when needed. Do not
  infer that a player represented their country outside observed team names.
- `predictions` captures the selected model version and artifact digest at
  creation; later model activation does not rewrite it.
- `model_metadata` mirrors registry provenance; the checked-in registry remains
  the model-selection source until an explicit model deployment workflow is
  designed.
- Refresh player and statistic documents idempotently by source snapshot and
  source revision. Do not mix partial refreshes with a current flag that makes
  stale rows look current.

Predictions are anonymous in v1 and retained for 90 days; account identity and
materialization of all derived-statistics tables remain future deployment
decisions. Parquet can remain the initial read source for historical data while
MongoDB holds prediction writes. No public prediction retrieval or user history
is supported until authentication and access control are implemented.
