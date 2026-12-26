# Beyond XI API contract

## Contract conventions

This `/api/v1` contract is derived from the inspected routes and components.
The Players directory, detail, statistics, and Matches endpoints are
implemented; other listed endpoints remain planned. JSON field names use
`snake_case`; dates use ISO 8601 (`YYYY-MM-DD` for cricket match dates, UTC
RFC 3339 for event timestamps); numeric values are JSON numbers. Missing source
values are `null` or omitted only where the schema explicitly says so, never
replaced with invented zeroes. Responses are not sample data.

General errors use:

```text
{
  "error": {
    "code": string,
    "message": string,
    "request_id": string,
    "details": object | null
  }
}
```

`details` contains safe field-validation information only. Standard statuses:
`400` malformed query, `404` unknown source entity, `409` incompatible or
unavailable selected model/data version, `422` Pydantic/domain validation,
`500` unexpected server failure, and `503` a required dependency is not ready.
Validation errors should identify the rejected field without echoing private
request contents. All routes, including health, are under `/api/v1` except the
FastAPI-generated OpenAPI document.

The API returns verified data from the checked-in Parquet/registry sources or
new successful model inference. It must not return current frontend mock
values. Where a screen asks for unsupported data, the gap is called out below;
the backend must not manufacture a substitute.

## Endpoint inventory

| Method and route | Purpose | Frontend consumer |
| --- | --- | --- |
| `GET /api/v1/meta` | Dataset, format, and serving capabilities | About page; explorer options; status labels |
| `GET /api/v1/overview` | KPIs, time series, and metric-ranked performers | Overview |
| `GET /api/v1/players` | Search, filter, sort, and paginate source players | Player Explorer and selectors |
| `GET /api/v1/players/{player_id}` | Player registry identity and aliases | Player Profile |
| `GET /api/v1/matches` | Filter, sort, and paginate source match records | Match discovery |
| `GET /api/v1/matches/{format}/{match_id}` | Match detail using its composite source identity | Match detail |
| `GET /api/v1/players/{player_id}/statistics` | Career and format-level statistics | Player Profile |
| `GET /api/v1/players/{player_id}/statistics/yearly` | Yearly player statistics | Player Profile |
| `GET /api/v1/players/{player_id}/statistics/opposition` | Opposition statistics | Player Profile |
| `GET /api/v1/players/{player_id}/statistics/venue` | Venue statistics | Player Profile |
| `GET /api/v1/players/compare` | Side-by-side batting/bowling statistics | Player Comparison |
| `POST /api/v1/predictions` | One point-in-time, single-innings score prediction | Performance Prediction |
| `GET /api/v1/analytics/historical` | Year/format/venue historical aggregates | Historical Analytics |
| `GET /api/v1/analytics/historical/dismissals` | Wicket-kind distribution | Historical Analytics |
| `GET /api/v1/health/live` | Process liveness | Deployment probes |
| `GET /api/v1/health/ready` | MongoDB/data/model readiness | Deployment probes; status indicators |

No endpoint is required for the inspected landing page. The About page's
technology labels are static product copy; only live dataset/model state should
come from `/meta`.

## Shared enumerations and source identifiers

- `format`: `test`, `odi`, `t20i` on API/data fields; UI labels map these to
  Test, ODI, T20I. `all` is an aggregate selector, not a model format.
- `player_id`: exact Cricsheet registry identifier, not a UI slug or name.
- `opposition_team_id`: despite the training column name, values are exact
  source team names. No separate canonical opposition ID is present.
- `venue_id` and `venue_name`: source match registry values; either may be
  missing for future/unresolved context and is then passed as null.
- Player aliases: `source_names` contains preserved source spellings.
  `display_name` is the deterministic lexicographically smallest alias after
  case-folding, with original spelling as the tie-breaker. It is not stored in
  the imported registry and is not returned by the Milestone 1 Players API.
  Never merge, autocomplete, or identify players by name alone.
- Player country/national team and playing role are populated by the verified
  enrichment process (Checkpoint 3.9C). Filters on those fields are not part of
  the directory contract; only `q`, `category`, `format`, `sort_by`,
  `sort_order`, `limit` and `offset` are accepted.

## `GET /api/v1/meta`

**Query:** none.

**Response fields:** `application` (configured application name),
`api_version`, `formats` (supported source format identifiers), `data_coverage`
(source start/end dates and source snapshot/revision when known),
`available_metrics` (statistics supported by the derived-statistics schema),
`model_status` (per-format selected model version/type/readiness),
`feature_schema_version`, and `known_limitations` copied from the registry.
Do not expose absolute filesystem paths, secrets, or arbitrary artifact
locations. Model status must distinguish loaded/ready from registry-declared
candidate; it is not a prediction quality claim.

**Validation:** no caller-controlled format/model values. If the registry or
data catalog is unavailable, respond `503` rather than claim readiness.

**Errors:** `500`, `503`.

**Consumer:** About page and capability/filter options. Existing UI text says
training is pending; later frontend wiring must display actual API state rather
than hard-coded demo status.

## `GET /api/v1/overview`

**Query parameters**

| Name | Type / allowed values | Validation |
| --- | --- | --- |
| `format` | `all` (default), `test`, `odi`, `t20i` | Lowercase API format |
| `discipline` | `batting` (default), `bowling` | Enumerated |
| `metric` | For batting: `average`, `strike_rate`, `runs`; for bowling: `average`, `economy_rate`, `strike_rate` | Must match `discipline` |
| `performer_metric` | `batting_average`, `batting_strike_rate`, `bowling_average`, `bowling_economy_rate` | Default `batting_average` |
| `limit` | integer, default 5 | 1–20 |

**Response fields:** `summary` with source-derived distinct player/match counts
and format coverage; `trend` as `{year, value}` points for the selected
discipline/metric/format; `top_performers` as player ID, source name(s), format,
metric name and metric value; and `data_coverage`. Counts and rates are
calculated from the existing normalized/derived data with correct numerator
and denominator aggregation. Null/incomplete statistics must not enter a
ranking as zero.

**Validation:** unsupported discipline/metric combinations return `422`;
`limit` outside range returns `422`. `all` is a clearly marked cross-format
aggregation; do not imply the formats are directly comparable.

**Errors:** `422`, `500`, `503`.

**Consumer:** Overview KPI cards, trends, top-performer table. Its existing
`overviewData.ts` values are illustrative placeholders, not source truth.

## `GET /api/v1/players`

**Query parameters**

| Name | Type / allowed values | Validation |
| --- | --- | --- |
| `q` | optional string | Trimmed; case-insensitive substring search across `source_names`; maximum 100 characters |
| `category` | `batting` (default), `bowling` | Enumerated |
| `format` | `all` (default), `test`, `odi`, `t20i` | Lowercase API format |
| `sort_by` | category-specific; see below | Defaults to the category metric |
| `sort_order` | `desc` (default), `asc` | Lowercase |
| `limit` | integer, default 20 | 1–100 |
| `offset` | integer, default 0 | At least 0 |

**Ranking semantics (Checkpoint 3.9C).** `category=batting` ranks by
`sort_by` defaulting to `runs`; `category=bowling` ranks by `sort_by` defaulting
to `wickets`. Allowed `sort_by` values are `runs`, `average`, `strike_rate`,
`innings`, `matches` for batting, and `wickets`, `average`, `economy_rate`,
`strike_rate`, `innings`, `matches` for bowling. An unknown or cross-category
`sort_by` returns `422`. Sorting happens in MongoDB **before** `skip`/`limit`,
with `player_id` ascending as a deterministic tie-break, so pages are slices of
a stable global ranking. `format=all` reads `player_career_statistics`
(`format="all"`) and `format=test|odi|t20i` reads `player_format_statistics`;
the two sources are never mixed and super-over records (`super_over=true`) are
excluded. Players with a valid metric rank ahead of players without one
(missing values sort last); a genuine zero stays a genuine zero. Missing values
are never coerced to zero and are never used as ranks.

**Response fields:** `items` containing the imported `player_id`, preserved
`source_names`, verified profile metadata (`country`, `date_of_birth`,
`playing_role`, `batting_style`, `bowling_style` — all nullable, the source
provenance fields `profile_source`, `profile_source_id`,
`profile_verified_at`), the verified Commons photograph fields (`photo_url`,
`photo_source`, `photo_source_url`, `photo_license`, `photo_license_url`,
`photo_attribution`, `photo_description`, `photo_verified_at` — all nullable,
`null` for players without a verified photo; Checkpoint 3.10A), the 1-based
`rank` in the current sorted result and `ranking: {metric, value}` (value null
when unavailable), plus `total_items`, `limit`, `offset`, and the echoed
`category`, `format`, `sort_by` and `sort_order`. Age is not returned — it is
derived from `date_of_birth` in the UI. MongoDB `_id` and import-only metadata
are not returned. Player statistics are served by the statistics subresources
below.

**Errors:** `422` invalid query, category, format, sort or pagination; `503`
player data unavailable.

**Consumer:** Explorer list/grid and player selectors. Search matches source
names and aliases by substring. Selectors that do not pass `category` receive
the default batting/runs ranking.

## `GET /api/v1/players/{player_id}`

**Path:** `player_id`, exact source registry ID.

**Query:** none.

**Response fields:** the imported `player_id`, preserved `source_names`, and the
verified profile metadata (`country`, `date_of_birth`, `playing_role`,
`batting_style`, `bowling_style`, nullable) plus source provenance
(`profile_source`, `profile_source_id`, `profile_verified_at`, nullable when no
verified data exists) and the verified photograph fields (`photo_url`,
`photo_source`, `photo_source_url`, `photo_license`, `photo_license_url`,
`photo_attribution`, `photo_description`, `photo_verified_at`, all nullable).
Metadata is populated by the repeatable
`backend/scripts/enrich_player_profiles.py` process from English Wikipedia
(CC BY-SA) resolved through the ID-only chain Cricsheet register → ESPNcricinfo
ID → Wikidata `P2697` → Wikipedia sitelink. Missing fields stay `null`; no
field is inferred from a name, venue or single appearance. A profile request
returns `404` when `player_id` is absent and `503` if the required source data
cannot be read.

**Player photograph (Checkpoint 3.10A).** Photos are populated only for players
that already have verified profile metadata, and only through the same ID
chain extended by one hop: Cricsheet register → ESPNcricinfo ID → Wikidata
`P2697` → Wikidata `P18` (image) → Wikimedia Commons file page/imageinfo. No
name matching, Google Images, or unverified URLs are used. `photo_url` is a
Wikimedia-hosted display URL (Commons thumbnail when available, otherwise the
original file); `photo_source` is `commons.wikimedia.org`; `photo_source_url`
is the Commons file page; `photo_license` and `photo_license_url` come from
Commons `extmetadata`; `photo_attribution` is the author/credit text where
provided; `photo_description` is the Commons image description; and
`photo_verified_at` is when the chain was verified. Photographs whose identity
or image could not be verified, or whose licence is not on the reviewed
allow-list (Creative Commons attribution/share-alike, CC0, public domain,
GFDL, GODL), are skipped and the fields remain `null`. Players without
photographs, or without any enriched metadata, return `null` photo fields and
the UI keeps the initials avatar.

**Validation:** `player_id` is an exact source ID; no name-based matching is
performed.

**Consumer:** Player Profile displays the registry identity, aliases and the
verified metadata. Profile statistics are served by the statistics
subresources below.

## `GET /api/v1/matches`

Returns source-backed match records from the MongoDB `matches` collection.
Each item preserves `format`, `match_id`, `match_type`, `data_version`,
`revision`, `source_filename`, `created`, `dates` in source order,
`team_names` in source order, `gender`, `venue`, `venue_id`, `city`,
`balls_per_over`, `overs`, `match_type_number`, `innings_count`, and
`missing_annotations_json`. Nullable source values remain `null`.
MongoDB `_id`, `source_snapshot`, `refreshed_at`, `source_info_json`, and
`source_meta_json` are not returned.

**Query parameters**

| Name | Type / allowed values | Validation |
| --- | --- | --- |
| `format` | optional `test`, `odi`, `t20i` | Lowercase source format |
| `team` | optional exact source team name | 1–100 characters |
| `venue_id` | optional exact source venue ID | 1–100 characters |
| `start_date` | optional `YYYY-MM-DD` | Inclusive match start date |
| `end_date` | optional `YYYY-MM-DD` | Inclusive match start date; cannot precede `start_date` |
| `limit` | integer, default 20 | 1–100 |
| `offset` | integer, default 0 | At least 0 |
| `sort_by` | `start_date` (default), `match_id` | Lowercase |
| `sort_order` | `desc` (default), `asc` | Lowercase |

`start_date` and `end_date` filter the first source date (`dates[0]`).
`sort_by=start_date` orders by that same date and breaks ties by `format`,
then `match_id`, ascending. `sort_by=match_id` sorts by match ID and then
format. Date query/sort fields are taken directly from `dates`; they are not
stored as separate indexed date fields in the current MongoDB collection.
The existing `{format: 1, match_id: 1}` unique index supports a format
predicate and composite detail lookup. Date/team/venue filters and date sorting
are not covered by current indexes and may require a collection scan or
in-memory sort; no indexes are changed by these routes.

**Response fields:** `items`, `total_items` (after filtering), `limit`, and
`offset`. An empty result is `200` with `items: []`.

**Errors:** `422` invalid filters, dates, pagination, or sort parameters;
`503` match data unavailable.

## `GET /api/v1/matches/{format}/{match_id}`

Returns one match with the source fields documented above. Match identity is
the exact composite `(format, match_id)`; a matching ID in another format is
not returned. Unsupported formats receive `422`; an unknown composite identity
receives `404`; unavailable database reads receive `503`.

## `GET /api/v1/players/{player_id}/statistics`

Returns records from `player_career_statistics` when `format` is omitted,
preserving separate `super_over` records. The overall records have
`format: "all"`. When `format=test|odi|t20i` is supplied, returns records from
`player_format_statistics` instead; the response `scope` is `"format"` and
`format_filter` identifies the requested format. An unfiltered response has
`scope: "career"` and `format_filter: null`.

## Player statistics subresources

- `GET /api/v1/players/{player_id}/statistics/yearly`
- `GET /api/v1/players/{player_id}/statistics/opposition`
- `GET /api/v1/players/{player_id}/statistics/venue`

Each accepts optional `format=test|odi|t20i`. Without a filter, rows from all
formats are returned, with the source `format` retained per row. Yearly rows
are ordered by year, then format and `super_over`; the grouped endpoints retain
null opposition/venue dimensions and distinct `super_over` rows.

All four endpoints return `player_id`, `scope`, `format_filter`, and `items`.
Each item preserves the source dimensions, every derived-statistics metric,
nulls, and completeness flags. The `scope` is `yearly`, `opposition`, or
`venue` for those endpoints. MongoDB `_id`, `source_table`, and import
provenance metadata are not exposed. An existing player with no matching
statistics receives `200` with an empty `items` array; an unknown player
receives `404`. Invalid formats receive `422`; unavailable database reads
receive `503`.

## `GET /api/v1/players/compare`

**Query parameters:** `player_ids` is a repeatable query parameter (2–5 unique
canonical source player IDs, in requested order); `format=all|test|odi|t20i`
(default `all`). The requested player order is preserved in the response.

**Response fields:** `format`, and `players` — one entry per requested player,
each with `player_id`, `name` (first `source_names` value, or null), and
`batting`, `bowling`, `fielding`, and `completeness` objects. Metrics are copied
verbatim from the stored derived-statistics record; nulls are preserved and
never replaced with zero.

- Batting: `matches`, `innings`, `runs`, `outs`, `average`, `balls_faced`,
  `strike_rate`, `highest_score`, `hundreds`, `fifties`, `fours`, `sixes`.
- Bowling: `matches`, `innings`, `balls_bowled`, `runs_conceded`, `wickets`,
  `average`, `economy`, `strike_rate`.
- Fielding: `catches`, `run_outs`, `stumpings`.
- Completeness: `batting_runs_complete`, `batting_balls_faced_complete`,
  `batting_boundaries_complete`, `bowling_legal_balls_complete`,
  `bowling_runs_conceded_complete`, `bowling_wickets_complete`.

Best bowling figures and five-wicket hauls are not present in the stored
schema and are not exposed or computed from incomplete data.

**Sources and filtering:** `format=all` reads `player_career_statistics`
(`format="all"`); `format=test|odi|t20i` reads `player_format_statistics` for
that format. Super-over records (`super_over=true`) are always excluded, and
career aggregates are never combined with per-format records.

**Validation and errors:** fewer than two or more than five IDs, duplicate IDs,
empty/whitespace-only IDs, and invalid format values return `422`; any unknown
player ID returns `404` with the missing IDs in `detail.missing_player_ids`; a
known player with no matching statistics is still returned with null metrics.
Database read failures return `503`.

## `POST /api/v1/predictions`

**Request body**

```text
{
  "player_id": string,
  "format": "test" | "odi" | "t20i",
  "match_start_date": "YYYY-MM-DD",
  "innings_number": integer,
  "opposition_team_id": string | null,
  "venue_id": string | null,
  "venue_name": string | null
}
```

The input is pre-innings match context. It does not accept a model name,
feature vector, user-supplied player history, pitch type, or predicted score.
`player_id`, format, match date, and one-based innings number are required.
`opposition_team_id`, `venue_id`, and `venue_name` can be null; the fitted
preprocessor handles missing/unseen categories according to its trained
configuration. Null must not be replaced with a made-up category.

**Validation:** player ID must exist in the source registry; format must have a
loaded selected model; date must be valid and later than the latest fully
ingested source date for ordinary future prediction; innings number must be
positive; strings must be bounded and match source conventions. Historical
backtesting is a separate capability and must not be enabled by silently
accepting past dates in this endpoint. The feature builder uses only
same-format, regulation innings with historical match end date strictly before
requested match start date, excludes all rows in the target match, and cannot
assert within-day ordering for same-date matches. If source history cannot be
reconstructed for a valid request, fail explicitly rather than use
full-dataset future aggregates.

**Response fields:** `prediction_id`, `player_id`, `format`,
`predicted_runs` (one floating-point raw regression prediction of observed
batter runs in one future innings), `generated_at`, `model` (`model_type`,
`model_version`, `artifact_sha256`, `feature_schema_version`),
`feature_provenance` (source revision/snapshot and history cutoff),
`explanation_status`
(`available` or `unavailable`), `explanation_error_code` (null or a stable
SHAP failure code), and `explanation` (`null`, or SHAP `expected_value`,
selected `{feature, feature_value, shap_value}` entries, and additivity
residual). SHAP contributions are in predicted-run units, not percent weights.
If model inference succeeds but SHAP calculation or additivity validation
fails, retain the successful point estimate and set explanation status to
`unavailable` plus `explanation: null`. Never return global or illustrative
SHAP fallback values.

There is no supported output for strike rate, calibrated prediction interval,
venue/pitch sensitivity, or the next three innings. These are not predicted by
the saved models. Do not return lower/upper bounds derived from an arbitrary
constant. Successful inference is stored in MongoDB with model and feature
provenance; persistence failure is a request failure, not a success response
without history.

Cold-start predictions are valid with zero prior same-format innings. The
response provenance must expose the zero history count and the UI must disclose
that no same-format history was found. Cross-format history must not be used.

Anonymous prediction storage is permitted. Predictions are retained for 90
days, are not associated with a user account, and no user-specific prediction
history or ownership is exposed in v1. Account fields remain unset until
authentication and access control exist.

**Errors:** `404` unknown player; `409` no compatible model/feature schema;
`422` invalid context; `500` inference/persistence failure;
`503` model/data/database unavailable.

**Consumer:** Performance Prediction after adapting its request/response
contract. The current form asks only for a mock player slug, broad opposition
name, and a coarse venue/pitch scenario, so it cannot make this request as-is.

No public `GET /api/v1/predictions/{prediction_id}` or prediction-history
route is part of v1. The persistence identifier is internal unless a future
authenticated revisit/share contract is approved.

## `GET /api/v1/analytics/historical`

**Query parameters:** `format=all|test|odi|t20i` (default `all`),
`start_year` and `end_year` (both optional, inclusive), optional `venue_id`,
`metric=batting_average|batting_strike_rate|batting_runs|bowling_average|
bowling_economy_rate|bowling_strike_rate` (where applicable).

**Response fields:** resolved `filters`, `coverage`, `summary` computed from
source counts/denominators, and `series` grouped by year (and format for
`all`) with numerator/denominator-backed supported metric values. Venue-level
results may be grouped by source `venue_id`/`venue` from
`player_venue_statistics`. Include no country grouping unless a canonical,
verified team/country map is introduced.

**Validation:** start year cannot exceed end year; selected metric must exist
for the selected discipline; reject years outside available coverage or return
an empty series with actual coverage clearly identified. The checked-in
prediction feature data starts in 2001; broader historical bounds must be
derived from the source catalog, not copied from the illustrative 1990–2024
UI periods.

**Errors:** `422`, `500`, `503`.

**Consumer:** Historical Analytics scoring trend, supported venue/history
statistics and summary cards.

## `GET /api/v1/analytics/historical/dismissals`

**Query:** `format=all|test|odi|t20i`, optional inclusive `start_year`,
`end_year`.

**Response fields:** resolved filters and `items` of source wicket `kind`,
count, and share computed from the normalized `wickets` dataset. Keep
unclassified/other kinds visible rather than silently allocating them to
known categories. The frontend's grouped categories must be defined against
actual source `kind` values before aggregation.

**Validation/errors:** same year/format validation as historical analytics;
`422`, `500`, `503`.

**Consumer:** Historical Analytics dismissal distribution.

## Frontend gaps affecting full page parity

The current Historical Analytics page presents illustrative era aggregates,
country baselines, opening/middle/closing phase rates, pace-vs-spin bowling,
and named player benchmarks. Existing source data supports date/format/player/
opposition/venue statistics and wicket kinds, but:

- `matches` does not identify a reliable host/home team or country mapping.
- `deliveries` do not identify bowler pace/spin style.
- Phase bands have no product definitions, particularly for Tests.
- The displayed historical benchmark rows and named player/era values are
  sample data, not verified historical outputs.

Do not claim these sections are served by the endpoints above until their
definitions and missing source mappings are agreed and tested. API metadata
should identify data coverage; this is not a substitute for missing source
dimensions.

## Page to endpoint coverage

| Page | API calls and coverage |
| --- | --- |
| Overview | `/overview`; supported from players/matches/derived-statistics, with aggregate semantics |
| Player Explorer | `/players` with `category`, `format`, `sort_by`, `sort_order`; ranked by runs/wickets before pagination |
| Player Profile | `/players/{id}` and its `/statistics` subresources; verified profile metadata and photo (Commons, nullable); no home/away, unsupported biography, or invented insights |
| Player Comparison | `/players/compare`; supported source batting/bowling statistics |
| Performance Prediction | `/predictions`; UI must collect exact source player and future match context, display a clearly labeled whole-run estimate and validated SHAP when available |
| Historical Analytics | `/analytics/historical` and `/dismissals`; country, pitch style and undefined phases blocked |
| About / metadata | `/meta` |

## Pagination, caching, and CORS

Use page/page_size with stable ordering for `/players`; response includes
total counts. Bound all list limits. Cache metadata and immutable historical
queries with a data-snapshot-aware key; do not cache prediction results across
different player/context/model provenance. Restrict CORS to configured
frontend origins. There is no evidence for authentication requirements in the
current UI; keep endpoints public only if the product owner approves that
exposure, especially prediction-history retrieval.
