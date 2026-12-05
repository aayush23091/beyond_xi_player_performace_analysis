# Beyond XI backend

The backend foundation was verified with Python 3.13.5, FastAPI 0.165.1,
Pydantic 2.14.4, Pydantic Settings 2.16.4, PyMongo 4.20.2, and Uvicorn 0.55.0.
Test tooling was verified with HTTPX 0.29.0 and pytest 8.4.2. These exact
versions are pinned in `requirements.txt`. The API does not load model
artifacts or implement prediction/analytics endpoints. A separate historical
importer reads the existing Parquet datasets and additionally uses
`pyarrow>=18.0.0`, matching the data pipeline dependency.

## Local setup (Windows PowerShell)

From the repository root:

```powershell
py -3.13 -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
Copy-Item backend\.env.example backend\.env
```

Edit `backend\.env` for your MongoDB URI and database name. The example uses a
local MongoDB server and contains no credentials. Keep credentials in local
environment configuration or a secret manager; `backend\.env` is ignored by
Git.

Start the API from the repository root:

```powershell
backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload
```

The API is available at `http://127.0.0.1:8000`. Health endpoints are
`GET /api/v1/health` and `GET /api/v1/health/database`. The API health check
does not depend on MongoDB; database health returns HTTP 503 if its ping fails.
The application attempts a MongoDB ping on startup and closes the async client
on shutdown.

Run the backend tests from the repository root:

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m pytest tests
Pop-Location
```

Initialize the MongoDB database from the repository root after configuring
`backend\.env` with your MongoDB URI and `MONGODB_DATABASE=beyond_xi`:

```powershell
Push-Location backend
try {
    .\.venv\Scripts\python.exe -m scripts.init_mongodb
}
finally {
    Pop-Location
}
```

The initializer creates missing collections and indexes without inserting,
updating, or deleting documents. Collection validators are intentionally not
configured until existing data can be checked for compatibility; validator
design and rollout remain a later task.

## Historical data import

From the `backend` directory, the importer validates all five statistics
datasets, the player registry, match metadata, and match roster references.
It uses the checked-in ingestion/statistics schemas and reports duplicate
keys, unresolved player references, format errors, the known T20I roster
anomaly, and planned index changes. The default mode is a dry-run; it performs
source validation and read-only MongoDB inspection, without database writes:

```powershell
.\.venv\Scripts\python.exe -m scripts.import_historical
```

After reviewing a successful dry-run, explicitly request the import and index
migration:

```powershell
.\.venv\Scripts\python.exe -m scripts.import_historical --execute --migrate-indexes
```

The importer preserves the source values and adds `source_snapshot=7cb8762`.
It upserts in bounded batches and never replaces whole documents or deletes
stale records. After acknowledged writes, it reconciles snapshot-scoped counts,
keys, and importer-owned fields against Parquet; unrelated documents are not
counted. Database errors are reported by safe error type and code, without raw
driver tracebacks. The explicit migration checks duplicate business keys, creates
the `(format, match_id)` match index and five source-table-specific statistics
indexes and verifies their catalog specifications before removing only the
exact obsolete unique indexes on `match_id` and `(player_id, format)`. It never
drops or recreates a collection. Do not run `--execute` against the live
database until the dry-run and import have been approved.

## Configuration

| Environment variable | Purpose |
| --- | --- |
| `BEYOND_XI_ENV` | `development`, `test`, or `production` (default: `development`) |
| `MONGODB_URI` | Required MongoDB connection string |
| `MONGODB_DATABASE` | Required database name |
| `CORS_ORIGINS` | Comma-separated browser origins (default: `http://localhost:5173`) |
| `LOG_LEVEL` | Python logging level (default: `INFO`) |
| `MONGODB_SERVER_SELECTION_TIMEOUT_MS` | MongoDB server selection timeout (default: `5000`) |

Never put MongoDB credentials in source code or commit an actual `.env` file.
