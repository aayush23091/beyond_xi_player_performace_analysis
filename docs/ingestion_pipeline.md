# Cricsheet ingestion pipeline

The pipeline reads the supplied JSON files from `src/data/raw/test/`,
`src/data/raw/odi/`, and `src/data/raw/t20i/` in sorted filename order. It does
not modify, move, or delete source files. It writes normalized, format-partitioned
Parquet datasets to `data/processed/cricsheet/`.

## Environment and run commands

The project has no existing Python dependency manifest or Python application.
The isolated `requirements-ingestion.txt` adds PyArrow for Parquet output; the
React/Vite dependencies and frontend remain unchanged.

From the repository root, install the dependency and run ingestion:

```powershell
python -m pip install -r requirements-ingestion.txt
python -m ingestion.cricsheet
```

Optional paths and row-batch size:

```powershell
python -m ingestion.cricsheet --input src/data/raw --output data/processed/cricsheet --batch-size 10000
```

The program logs progress, warnings, and errors to the console and to
`data/processed/cricsheet.log`. Malformed or structurally invalid files are
reported and cause the run to fail without replacing the prior successful
output. A successful run stages all tables, replaces each Parquet file
atomically, then publishes `ingestion_summary.json` last. If file publication
fails, the previous output is restored. This makes reruns deterministic and
prevents duplicate records. The output folder is managed by this pipeline and
should not contain user-maintained files.

## Output layout

```text
data/processed/cricsheet/
  matches/format=test/part-00000.parquet
  matches/format=odi/part-00000.parquet
  matches/format=t20i/part-00000.parquet
  deliveries/format=test/part-00000.parquet
  ...
  teams/part-00000.parquet
  players/part-00000.parquet
  ingestion_summary.json
```

Parquet is written in bounded row batches using Zstandard compression. The
manifest contains per-dataset record counts and storage sizes. Readers such as
PyArrow can open a table directory as a Hive-partitioned dataset.

## Processing and validation rules

- The filename stem is the source `match_id`; the directory supplies `format`.
  The source `match_type_number` is retained as a field and is never used as a
  unique match identifier.
- Source match IDs, `meta.data_version`, `meta.revision`, filename, and
  zero-based source ordering are retained on match-derived rows.
- Players are keyed by `info.registry.people` IDs, never by name. Names seen
  for one registry ID are retained as a list. A missing registry mapping is
  logged and yields a null ID without dropping the associated source name.
  Cricsheet provides no team registry IDs in these files; team identity is the
  exact source team name, without alias canonicalization.
- Batter runs, extra runs, and total runs are separate source values. Missing
  values remain null; zero remains zero. `delivery_extras` keeps each extra
  type and amount, while innings `penalty_runs` are retained separately.
- Wides and no-balls are not legal deliveries. Their legal-ball ordinal is
  null; legal ordinals only advance for deliveries classified as legal.
  `balls_per_over` comes from match metadata and is used only to derive
  `over_complete`. The pipeline does not impose a 6-ball, 20-over, or 50-over
  assumption on an innings.
- Bowler credit is true for `bowled`, `caught`, `caught and bowled`,
  `hit wicket`, `lbw`, and `stumped`; known other dismissal kinds are false.
  An unrecognized kind remains in the output with null bowler credit and a
  warning.
- Innings order, declarations, targets, pre/post penalty runs, and super-over
  markers are stored independently. Innings metadata and delivery-level
  optional values are retained in JSON columns as well as normalized columns.
- `info.missing` is preserved as source JSON. The summary and log report the
  number of matches containing these annotations.
- The 11 supplied T20I files with `info.overs: 50` are warned about and retain
  that exact source value. The pipeline does not infer a corrected value or
  infer format from `info.overs`.
- Invalid input is logged. Any such file prevents the staged output from being
  published, so the prior successful dataset remains available.

## Automated tests

Run the focused Python test suite:

```powershell
python -m unittest discover -s tests -v
```

The tests cover normalization, run semantics, legal balls, wicket credit,
penalty runs, innings annotations, super overs, missing values, repeatable
ingestion, and all 11 supplied T20I overs anomalies.
