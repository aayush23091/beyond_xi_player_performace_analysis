# Beyond XI backend architecture

## Scope and evidence

This is a design for a future backend, not an implementation. The inspected
application is a React 19/Vite frontend with routes `/`, `/dashboard`, and
dashboard-page query parameters (`page=overview|explorer|profile|comparison|
prediction|history|about`). The page data is currently local illustrative
TypeScript data; `requestPrediction` waits briefly and returns a fixed demo
object. There is no backend, MongoDB client, backend dependency manifest, or
frontend API client yet.

The repository already has normalized Cricsheet Parquet, derived player
statistics Parquet, three format-specific prediction-feature Parquets, trained
model/preprocessor pairs, and
`data/processed/model_experiments/explainability/model_registry.json`. Keep
these source artifacts unchanged. The source and derived-statistics schemas are
defined in `ingestion/cricsheet.py` and `derived_statistics/engine.py`; the
prediction feature contract is defined in `prediction_features/engine.py`.

## Proposed package layout

```text
backend/
  pyproject.toml                 # FastAPI runtime dependencies and tooling
  app/
    main.py                      # app factory, lifespan, router registration
    api/v1/
      router.py
      routes/
        meta.py
        overview.py
        players.py
        comparisons.py
        predictions.py
        historical.py
      dependencies.py            # shared request-scoped dependencies
    core/
      config.py                  # validated environment configuration
      logging.py                 # structured logging and request IDs
      errors.py                  # API exception types and handlers
    schemas/                     # Pydantic request/response contracts
    services/
      overview.py
      players.py
      comparisons.py
      historical.py
      prediction.py
      feature_builder.py
      model_registry.py
      shap_explainer.py
    repositories/
      players.py
      statistics.py
      matches.py
      predictions.py
      model_metadata.py
    db/
      mongo.py                   # AsyncMongoClient lifecycle and indexes
    data/
      parquet_catalog.py         # read-only Arrow datasets and source manifest
      model_loader.py            # verified artifact loading/cache
tests/
```

Keep route handlers thin: validate/parse schemas, call one service, return the
response schema. Services own use cases and compose repositories, Parquet
access, feature construction, and model inference. Repositories own MongoDB
queries only. Do not put database calls, feature engineering, or model loading
in route modules.

## Request/data flow

1. FastAPI lifespan validates settings, establishes MongoDB connectivity,
   verifies required collections/indexes, reads the model registry, checks
   artifact digests and schema compatibility, and loads the three selected
   model/preprocessor pairs once per worker process.
2. Read-only Parquet catalog access serves source player/match/statistics data
   and constructs point-in-time prediction features. MongoDB stores the
   application-facing indexed documents, prediction history, and model
   metadata; it is not the delivery archive.
3. API routes validate requests with Pydantic v2 and invoke domain services.
   Errors are translated centrally into a stable JSON error envelope.
4. `GET /api/v1/health/live` reports process liveness only.
   `GET /api/v1/health/ready` verifies required MongoDB, Parquet, and model
   resources and returns 503 when a dependency required for serving is not
   ready.

Use the MongoDB async PyMongo client (`pymongo.AsyncMongoClient`) for new code
unless the team deliberately selects another supported client. Avoid starting
new code on Motor. Mongo collections should be accessed through repositories
so persistence can be tested independently from service logic.

## Data responsibilities

- **MongoDB:** player registry and curated/indexable player aggregates; match
  summaries; anonymous prediction records retained 90 days; optional account
  records after authentication; model metadata.
- **Parquet:** normalized delivery, wicket, innings, match and player datasets;
  prediction feature tables; raw historical analytical evidence. Keep
  delivery-level rows out of MongoDB. Use Arrow Dataset filters/projections
  and bounded reads; precompute repeatable aggregates only where measured
  latency requires it.
- **Model artifacts:** load the exact artifact and matching preprocessor named
  by the checked-in registry. Treat joblib files as trusted, executable
  pickle-based artifacts. Do not accept client-supplied artifact paths or
  dynamically download model files.
- **Frontend:** all mock values must be replaced with API-backed data in a
  later frontend task. This architecture task does not change those pages.

The full-dataset derived statistics are suitable for current career/profile
display, not historical point-in-time prediction features: the report confirms
that these aggregates include future innings relative to historical targets.
The prediction service must query/build strictly cutoff-safe histories instead.

## Configuration and environments

Use a typed settings object (Pydantic Settings) with required production
secrets supplied by deployment environment or a secret manager, never committed
to the repository.

| Setting | Purpose |
| --- | --- |
| `BEYOND_XI_ENV` | `development`, `test`, or `production`; controls safe diagnostics |
| `API_PREFIX` | API version prefix; default contract is `/api/v1` |
| `MONGODB_URI` | MongoDB connection string; required outside tests |
| `MONGODB_DATABASE` | Database name |
| `DATA_ROOT` | Root containing the existing `data/processed` datasets |
| `MODEL_REGISTRY_PATH` | Registry manifest path, defaulting to the checked-in manifest |
| `CORS_ORIGINS` | Explicit allowlist of deployed frontend origins |
| `LOG_LEVEL` | Structured application log threshold |
| `REQUEST_TIMEOUT_SECONDS` | Upper bound for API dependency/operation timeouts |
| `PREDICTION_RETENTION_DAYS` | Anonymous prediction retention; v1 default `90` |

Fail startup on missing required configuration, unreadable required Parquet,
registry/schema mismatch, model digest mismatch, or incompatible artifacts.
Do not silently fall back to illustrative data or another format's model.

## Logging and error handling

Emit structured logs with timestamp, severity, environment, request ID, route,
duration, status, and safe dependency/model identifiers. Do not log MongoDB
credentials, full prediction requests, player history rows, or SHAP vectors by
default. Central middleware attaches a request ID and includes it in both logs
and error responses. Add metrics for request latency, model-load status,
prediction count/failure, and MongoDB/Parquet dependency health without
recording identifying request content.

Use explicit domain errors (invalid query, player not found, selected model not
ready, data unavailable, persistence failure). Never turn a failed model call
into a demo response or store a prediction if inference fails. If inference
succeeds but SHAP calculation or additivity validation fails, return the
successful point estimate with `explanation: null` and record the explicit
explanation failure. Never substitute global or held-out SHAP. Persistence
remains mandatory for successful inference and accounts for anonymous v1 use.
Keep public error messages non-sensitive and preserve detailed exceptions only
in protected logs.

## Dependency and deployment plan

There is no backend dependency file. Add one only when implementation starts,
pin/test compatible versions for FastAPI, Pydantic v2/settings, PyMongo,
Uvicorn, PyArrow, scikit-learn, XGBoost, SHAP, joblib, and the model artifact's
Python runtime. The existing modeling and ingestion requirements are separate
experiment/ETL files, not a backend runtime specification.

Start with one FastAPI service, MongoDB, and local/read-only Parquet storage.
Use multiple API workers only after measuring memory: each worker loads its
own models and preprocessing objects. Put Parquet/model files on a versioned,
read-only deployment volume; deploy the backend and frontend with explicit
CORS configuration. Health checks must distinguish liveness from readiness.

## Frontend page mapping

| Existing page / view | Proposed API consumer |
| --- | --- |
| Overview | `GET /api/v1/overview` |
| Player Explorer | `GET /api/v1/players` and `GET /api/v1/meta` filter options |
| Player Profile | `GET /api/v1/players/{player_id}` |
| Player Comparison | `GET /api/v1/players/compare` |
| Performance Prediction | `POST /api/v1/predictions` |
| Historical Analytics | `GET /api/v1/analytics/historical` and subresources |
| About the Project / platform state | `GET /api/v1/meta` |
| Landing page | No data endpoint is required by the inspected page |

The screen-level mismatches and endpoint schemas are documented in
[api_contract.md](./api_contract.md). MongoDB collections and indexes are in
[mongodb_schema_design.md](./mongodb_schema_design.md); model serving and
point-in-time feature requirements are in
[ml_serving_architecture.md](./ml_serving_architecture.md).
