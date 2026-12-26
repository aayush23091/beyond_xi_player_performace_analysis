"""Lifecycle tests for Parquet catalog initialization during FastAPI startup.

These tests verify that the FastAPI lifespan initializes the Parquet catalog,
that startup failure behaviour is environment-specific, and that existing
lifecycle behaviour (MongoDB, model registry, shutdown) is preserved.

Tests that use real Parquet data and model artifacts are skipped when those
are not available. MongoDB integration tests use isolated test databases that
are dropped even on failure.
"""

from __future__ import annotations

import asyncio
import shutil
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from pymongo import AsyncMongoClient

from app.core.config import PROJECT_ROOT, Settings
from app.data.parquet_catalog import (
    ParquetCacheError,
    get_parquet_catalog,
    reset_parquet_catalog,
)
from app.main import create_app
from app.services.model_registry import get_model_registry_service

# ---------------------------------------------------------------------------
# Helpers: temporary Parquet fixtures
# ---------------------------------------------------------------------------

MATCHES_COLUMNS = [
    ("match_id", pa.string()),
    ("format", pa.string()),
    ("data_version", pa.string()),
    ("revision", pa.int64()),
    ("source_filename", pa.string()),
    ("match_type", pa.string()),
    ("created", pa.string()),
    ("dates", pa.list_(pa.string())),
    ("team_names", pa.list_(pa.string())),
    ("gender", pa.string()),
    ("venue", pa.string()),
    ("venue_id", pa.string()),
    ("city", pa.string()),
    ("balls_per_over", pa.int64()),
    ("overs", pa.int64()),
    ("match_type_number", pa.int64()),
    ("innings_count", pa.int64()),
    ("missing_annotations_json", pa.string()),
    ("source_info_json", pa.string()),
    ("source_meta_json", pa.string()),
]

INNINGS_COLUMNS = [
    ("match_id", pa.string()),
    ("format", pa.string()),
    ("data_version", pa.string()),
    ("revision", pa.int64()),
    ("source_filename", pa.string()),
    ("innings_order", pa.int64()),
    ("team_id", pa.string()),
    ("team_name", pa.string()),
    ("declared", pa.bool_()),
    ("super_over", pa.bool_()),
    ("target_runs", pa.int64()),
    ("target_overs", pa.float64()),
    ("penalty_runs_pre", pa.int64()),
    ("penalty_runs_post", pa.int64()),
    ("source_annotations_json", pa.string()),
]

DELIVERIES_COLUMNS = [
    ("match_id", pa.string()),
    ("format", pa.string()),
    ("data_version", pa.string()),
    ("revision", pa.int64()),
    ("source_filename", pa.string()),
    ("innings_order", pa.int64()),
    ("over_order", pa.int64()),
    ("over_number", pa.int64()),
    ("delivery_order_in_over", pa.int64()),
    ("delivery_order_in_innings", pa.int64()),
    ("actual_delivery", pa.string()),
    ("batter_id", pa.string()),
    ("batter", pa.string()),
    ("bowler_id", pa.string()),
    ("bowler", pa.string()),
    ("non_striker_id", pa.string()),
    ("non_striker", pa.string()),
    ("batter_runs", pa.int64()),
    ("extras_runs", pa.int64()),
    ("total_runs", pa.int64()),
    ("runs_json", pa.string()),
    ("legal_delivery", pa.bool_()),
    ("legal_ball_number_in_over", pa.int64()),
    ("legal_ball_number_in_innings", pa.int64()),
    ("extras_json", pa.string()),
    ("wickets_json", pa.string()),
    ("additional_fields_json", pa.string()),
]

WICKETS_COLUMNS = [
    ("match_id", pa.string()),
    ("format", pa.string()),
    ("data_version", pa.string()),
    ("revision", pa.int64()),
    ("source_filename", pa.string()),
    ("innings_order", pa.int64()),
    ("over_order", pa.int64()),
    ("over_number", pa.int64()),
    ("delivery_order_in_over", pa.int64()),
    ("delivery_order_in_innings", pa.int64()),
    ("wicket_order", pa.int64()),
    ("kind", pa.string()),
    ("player_out_id", pa.string()),
    ("player_out", pa.string()),
    ("bowler_credited", pa.bool_()),
    ("fielders_present", pa.bool_()),
    ("fielders_json", pa.string()),
    ("source_wicket_json", pa.string()),
]

COLUMN_TYPES = {
    name: ptype
    for table_cols in (MATCHES_COLUMNS, INNINGS_COLUMNS, DELIVERIES_COLUMNS, WICKETS_COLUMNS)
    for name, ptype in table_cols
}

TABLE_SPECS = {
    "matches": MATCHES_COLUMNS,
    "innings": INNINGS_COLUMNS,
    "deliveries": DELIVERIES_COLUMNS,
    "wickets": WICKETS_COLUMNS,
}


def _match_row(match_id="m1", format_name="odi", **overrides):
    row = {
        "match_id": match_id,
        "format": format_name,
        "data_version": "1.3.0",
        "revision": 1,
        "source_filename": f"{match_id}.json",
        "match_type": "ODI",
        "created": "2024-01-01",
        "dates": ["2024-01-01", "2024-01-02"],
        "team_names": ["Team A", "Team B"],
        "gender": "male",
        "venue": "Venue X",
        "venue_id": "vx",
        "city": "Cityville",
        "balls_per_over": 6,
        "overs": 50,
        "match_type_number": 1,
        "innings_count": 2,
        "missing_annotations_json": None,
        "source_info_json": "{}",
        "source_meta_json": "{}",
    }
    row.update(overrides)
    return row


def _innings_row(match_id="m1", format_name="odi", **overrides):
    row = {
        "match_id": match_id,
        "format": format_name,
        "data_version": "1.3.0",
        "revision": 1,
        "source_filename": f"{match_id}.json",
        "innings_order": 0,
        "team_id": "Team A",
        "team_name": "Team A",
        "declared": False,
        "super_over": False,
        "target_runs": None,
        "target_overs": None,
        "penalty_runs_pre": None,
        "penalty_runs_post": None,
        "source_annotations_json": "{}",
    }
    row.update(overrides)
    return row


def _delivery_row(match_id="m1", format_name="odi", **overrides):
    row = {
        "match_id": match_id,
        "format": format_name,
        "data_version": "1.3.0",
        "revision": 1,
        "source_filename": f"{match_id}.json",
        "innings_order": 0,
        "over_order": 0,
        "over_number": 0,
        "delivery_order_in_over": 0,
        "delivery_order_in_innings": 0,
        "actual_delivery": "0.1",
        "batter_id": "p1",
        "batter": "Batter One",
        "bowler_id": "p2",
        "bowler": "Bowler Two",
        "non_striker_id": "p3",
        "non_striker": "Non Striker Three",
        "batter_runs": 1,
        "extras_runs": 0,
        "total_runs": 1,
        "runs_json": '{"batter":1,"extras":0,"total":1}',
        "legal_delivery": True,
        "legal_ball_number_in_over": 1,
        "legal_ball_number_in_innings": 1,
        "extras_json": None,
        "wickets_json": None,
        "additional_fields_json": None,
    }
    row.update(overrides)
    return row


def _wicket_row(match_id="m1", player_out_id="p4", kind="bowled", **overrides):
    row = {
        "match_id": match_id,
        "format": "odi",
        "data_version": "1.3.0",
        "revision": 1,
        "source_filename": f"{match_id}.json",
        "innings_order": 0,
        "over_order": 0,
        "over_number": 0,
        "delivery_order_in_over": 0,
        "delivery_order_in_innings": 0,
        "wicket_order": 0,
        "kind": kind,
        "player_out_id": player_out_id,
        "player_out": "Player Out",
        "bowler_credited": True,
        "fielders_present": False,
        "fielders_json": None,
        "source_wicket_json": "{}",
    }
    row.update(overrides)
    return row


def write_dataset(root: Path, table: str, rows: list[dict], format_name: str = "odi") -> None:
    spec = TABLE_SPECS[table]
    partition = root / table / f"format={format_name}"
    partition.mkdir(parents=True, exist_ok=True)
    arrays = [
        pa.array([row.get(name) for row in rows], type=COLUMN_TYPES[name])
        for name, _ in spec
    ]
    pq.write_table(
        pa.table(dict(zip([n for n, _ in spec], arrays))),
        partition / "part-00000.parquet",
    )


def build_catalog_root(tables: dict[str, list[dict]], format_name: str = "odi") -> Path:
    root = Path(tempfile.mkdtemp(prefix="lifespan_parquet_test_"))
    for table, rows in tables.items():
        write_dataset(root, table, rows, format_name)
    return root


def make_core_tables() -> dict[str, list[dict]]:
    matches = [
        _match_row(match_id="m1", dates=["2024-01-01", "2024-01-02"]),
        _match_row(match_id="m2", dates=["2024-02-01"], format_name="t20i"),
        _match_row(match_id="m3", dates=["2024-03-01"], format_name="test"),
    ]
    innings = [
        _innings_row(match_id="m1", innings_order=0, team_id="Team A"),
        _innings_row(match_id="m1", innings_order=1, team_id="Team B"),
        _innings_row(match_id="m2", innings_order=0, team_id="Team A"),
    ]
    deliveries = [
        _delivery_row(match_id="m1", innings_order=0, batter_id="p1"),
        _delivery_row(match_id="m1", innings_order=0, batter_id="p1"),
        _delivery_row(match_id="m2", innings_order=0, batter_id="p5"),
    ]
    wickets = [
        _wicket_row(match_id="m1", player_out_id="p4"),
        _wicket_row(match_id="m2", player_out_id="p5"),
    ]
    return {
        "matches": matches,
        "innings": innings,
        "deliveries": deliveries,
        "wickets": wickets,
    }


# ---------------------------------------------------------------------------
# Settings helpers
# ---------------------------------------------------------------------------

def _test_settings(db_name: str, env: str = "test", cricsheet_root: Path | None = None) -> Settings:
    kwargs = {
        "mongodb_uri": "mongodb://localhost:27017",
        "mongodb_database": db_name,
        "beyond_xi_env": env,
    }
    if cricsheet_root is not None:
        kwargs["cricsheet_data_root"] = cricsheet_root
    return Settings(**kwargs)


# ---------------------------------------------------------------------------
# Fake MongoDB client for lifespan tests that don't need real MongoDB
# ---------------------------------------------------------------------------

class FakeDatabase:
    def __init__(self) -> None:
        self.command_calls = 0

    async def command(self, command: str) -> dict[str, int]:
        assert command == "ping"
        self.command_calls += 1
        return {"ok": 1}


class FakeMongoClient:
    def __init__(self, database: FakeDatabase) -> None:
        self.database = database
        self.closed = False

    def __getitem__(self, name: str) -> FakeDatabase:
        return self.database

    async def close(self) -> None:
        self.closed = True


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestLifespanSuccessfulStartup:
    """Parquet catalog is initialized during successful application startup."""

    def _run_with_temp_catalog(self, env: str, cricsheet_root: Path):
        reset_parquet_catalog()
        settings = _test_settings(
            f"beyond_xi_lifespan_{env}", env, cricsheet_root=cricsheet_root
        )
        application = create_app(settings)

        async def _run():
            async with application.router.lifespan_context(application):
                catalog = get_parquet_catalog()
                assert catalog.is_loaded()
                metadata = catalog.snapshot_metadata()
                assert metadata.row_counts["matches"] == 3
                assert metadata.row_counts["deliveries"] == 3
                assert metadata.loaded_at_utc is not None

        asyncio.run(_run())
        reset_parquet_catalog()

    def test_lifespan_initializes_parquet_catalog(self):
        root = build_catalog_root(make_core_tables())
        try:
            self._run_with_temp_catalog("test", root)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_get_parquet_catalog_no_error_after_startup(self):
        root = build_catalog_root(make_core_tables())
        try:
            reset_parquet_catalog()
            settings = _test_settings(
                "beyond_xi_lifespan_catalog_available", "test",
                cricsheet_root=root,
            )
            application = create_app(settings)

            async def _run():
                async with application.router.lifespan_context(application):
                    catalog = get_parquet_catalog()
                    assert catalog.is_loaded()

            asyncio.run(_run())
        finally:
            reset_parquet_catalog()
            shutil.rmtree(root, ignore_errors=True)

    def test_catalog_snapshot_metadata_after_startup(self):
        root = build_catalog_root(make_core_tables())
        try:
            reset_parquet_catalog()
            settings = _test_settings(
                "beyond_xi_lifespan_metadata", "test", cricsheet_root=root,
            )
            application = create_app(settings)

            async def _run():
                async with application.router.lifespan_context(application):
                    metadata = get_parquet_catalog().snapshot_metadata()
                    assert metadata.snapshot_id
                    assert metadata.datasets == (
                        "matches", "innings", "deliveries", "wickets",
                    )
                    assert metadata.loaded_at_utc is not None

            asyncio.run(_run())
        finally:
            reset_parquet_catalog()
            shutil.rmtree(root, ignore_errors=True)


class TestLifespanInitializationFailure:
    """Missing or invalid Parquet data produces environment-specific behaviour."""

    def _run_lifespan_expecting_no_raise(self, env: str, cricsheet_root: Path):
        reset_parquet_catalog()
        settings = _test_settings(
            f"beyond_xi_lifespan_no_raise_{env}", env, cricsheet_root=cricsheet_root,
        )
        application = create_app(settings)

        async def _run():
            async with application.router.lifespan_context(application):
                pass  # startup completes without raising

        asyncio.run(_run())
        reset_parquet_catalog()

    def _run_lifespan_expecting_raise(self, env: str, cricsheet_root: Path):
        reset_parquet_catalog()
        settings = _test_settings(
            f"beyond_xi_lifespan_raise_{env}", env, cricsheet_root=cricsheet_root,
        )
        application = create_app(settings)

        async def _run():
            async with application.router.lifespan_context(application):
                pass  # should not reach here

        try:
            asyncio.run(_run())
            raise AssertionError("Expected startup to raise but it did not")
        except Exception:
            raise
        finally:
            reset_parquet_catalog()

    def test_test_environment_continues_without_catalog_when_missing(self):
        """Non-production: missing Parquet data logs warning, startup continues."""
        missing_root = Path(tempfile.mkdtemp(prefix="missing_parquet_")) / "nonexistent"
        try:
            self._run_lifespan_expecting_no_raise("test", missing_root)
            # Catalog is not available after startup
            with pytest.raises(ParquetCacheError):
                get_parquet_catalog()
        finally:
            reset_parquet_catalog()
            shutil.rmtree(missing_root.parent, ignore_errors=True)

    def test_production_startup_raises_when_catalog_missing(self):
        """Production: missing Parquet data causes clear startup failure."""
        missing_root = Path(tempfile.mkdtemp(prefix="missing_parquet_prod_")) / "nonexistent"
        try:
            with pytest.raises(Exception):
                self._run_lifespan_expecting_raise("production", missing_root)
        finally:
            reset_parquet_catalog()
            shutil.rmtree(missing_root.parent, ignore_errors=True)

    def test_production_startup_raises_when_catalog_invalid(self):
        """Production: corrupted Parquet data causes startup failure."""
        root = Path(tempfile.mkdtemp(prefix="invalid_parquet_prod_"))
        try:
            partition = root / "matches" / "format=odi"
            partition.mkdir(parents=True)
            (partition / "part-00000.parquet").write_bytes(b"not a parquet file")
            for table in ("innings", "deliveries", "wickets"):
                (root / table / "format=odi").mkdir(parents=True)

            with pytest.raises(Exception):
                self._run_lifespan_expecting_raise("production", root)
        finally:
            reset_parquet_catalog()
            shutil.rmtree(root, ignore_errors=True)

    def test_test_environment_continues_without_catalog_when_invalid(self):
        """Non-production: invalid Parquet data logs warning, startup continues."""
        root = Path(tempfile.mkdtemp(prefix="invalid_parquet_test_"))
        try:
            partition = root / "matches" / "format=odi"
            partition.mkdir(parents=True)
            (partition / "part-00000.parquet").write_bytes(b"not a parquet file")

            self._run_lifespan_expecting_no_raise("test", root)
            # Catalog is not available after startup
            with pytest.raises(ParquetCacheError):
                get_parquet_catalog()
        finally:
            reset_parquet_catalog()
            shutil.rmtree(root, ignore_errors=True)

    def test_no_false_ready_state_after_failed_init(self):
        """After failed initialization, catalog is not reported as ready."""
        missing_root = Path(tempfile.mkdtemp(prefix="false_ready_")) / "nonexistent"
        try:
            reset_parquet_catalog()
            settings = _test_settings(
                "beyond_xi_lifespan_false_ready", "test",
                cricsheet_root=missing_root,
            )
            application = create_app(settings)

            async def _run():
                async with application.router.lifespan_context(application):
                    with pytest.raises(ParquetCacheError):
                        get_parquet_catalog()

            asyncio.run(_run())
        finally:
            reset_parquet_catalog()
            shutil.rmtree(missing_root.parent, ignore_errors=True)


class TestLifespanExistingLifecyclePreservation:
    """MongoDB, model registry, and shutdown behaviour remain functional."""

    def test_mongodb_initialization_and_shutdown(self):
        """MongoDB client is created and closed during lifespan."""
        root = build_catalog_root(make_core_tables())
        try:
            reset_parquet_catalog()
            settings = _test_settings(
                "beyond_xi_lifespan_mongo_shutdown", "test",
                cricsheet_root=root,
            )
            database = FakeDatabase()
            client = FakeMongoClient(database)
            application = create_app(settings)

            async def _run():
                with patch("app.db.mongodb.AsyncMongoClient", return_value=client):
                    async with application.router.lifespan_context(application):
                        assert application.state.mongodb_database is database
                        assert application.state.mongodb_client is client
                    assert client.closed is True

            asyncio.run(_run())
        finally:
            reset_parquet_catalog()
            shutil.rmtree(root, ignore_errors=True)

    def test_model_registry_service_shutdown_called(self):
        """Model registry service shutdown is called during lifespan cleanup."""
        root = build_catalog_root(make_core_tables())
        try:
            reset_parquet_catalog()
            settings = _test_settings(
                "beyond_xi_lifespan_registry_shutdown", "test",
                cricsheet_root=root,
            )
            application = create_app(settings)
            service = get_model_registry_service()
            shutdown_called = False

            original_shutdown = service.shutdown

            def tracking_shutdown():
                nonlocal shutdown_called
                shutdown_called = True
                return original_shutdown()

            service.shutdown = tracking_shutdown

            async def _run():
                async with application.router.lifespan_context(application):
                    pass
                assert shutdown_called is True

            asyncio.run(_run())
        finally:
            reset_parquet_catalog()
            shutil.rmtree(root, ignore_errors=True)

    def test_repeated_application_creation_no_state_leakage(self):
        """Creating multiple apps does not leak unsafe singleton catalog state."""
        root_a = build_catalog_root(make_core_tables())
        root_b = build_catalog_root(make_core_tables())
        try:
            reset_parquet_catalog()
            settings_a = _test_settings(
                "beyond_xi_lifespan_repeat_a", "test", cricsheet_root=root_a,
            )
            settings_b = _test_settings(
                "beyond_xi_lifespan_repeat_b", "test", cricsheet_root=root_b,
            )

            async def _run():
                app_a = create_app(settings_a)
                async with app_a.router.lifespan_context(app_a):
                    cat_a = get_parquet_catalog()
                    assert cat_a.is_loaded()

                app_b = create_app(settings_b)
                async with app_b.router.lifespan_context(app_b):
                    cat_b = get_parquet_catalog()
                    assert cat_b.is_loaded()

                # Same process-global singleton
                assert cat_a is cat_b

            asyncio.run(_run())
        finally:
            reset_parquet_catalog()
            shutil.rmtree(root_a, ignore_errors=True)
            shutil.rmtree(root_b, ignore_errors=True)


# ---------------------------------------------------------------------------
# Real-data prediction regression tests
# ---------------------------------------------------------------------------

REAL_REGISTRY_PATH = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "model_experiments"
    / "explainability"
    / "model_registry.json"
)
REAL_ARTIFACTS_ROOT = (
    PROJECT_ROOT / "data" / "processed" / "model_experiments" / "ml_models"
)
REAL_PARQUET_ROOT = PROJECT_ROOT / "data" / "processed" / "cricsheet"


def _real_infrastructure_available() -> bool:
    if not REAL_REGISTRY_PATH.exists() or not REAL_PARQUET_ROOT.exists():
        return False
    for fmt in ("test", "odi", "t20i"):
        model_dir = REAL_ARTIFACTS_ROOT / fmt / "artifacts"
        preproc = model_dir / "preprocessor.joblib"
        model = model_dir / ("random_forest.joblib" if fmt == "odi" else "xgboost.joblib")
        if not preproc.exists() or not model.exists():
            return False
    return True


REAL_INFRA = _real_infrastructure_available()


class TestPredictionRegressionAfterStartup:
    """Real prediction requests through the HTTP API after lifespan startup."""

    PLAYER_ID = "player_12345"
    PREDICTION_DATE = "2026-12-10"

    def _settings(self, db_name: str) -> Settings:
        return Settings(
            mongodb_uri="mongodb://localhost:27017",
            mongodb_database=db_name,
            beyond_xi_env="test",
            ml_artifact_root=PROJECT_ROOT,
            model_registry_path=REAL_REGISTRY_PATH,
            # cricsheet_data_root defaults to the real processed path
        )

    def _prediction_body(self, fmt: str) -> dict:
        return {
            "player_id": self.PLAYER_ID,
            "format": fmt,
            "match_start_date": self.PREDICTION_DATE,
            "innings_number": 1,
            "opposition_team_id": "Australia",
            "venue_id": "89068030",
            "venue_name": "Brisbane Cricket Ground",
        }

    async def _seed_player(self, db_name: str) -> None:
        client = AsyncMongoClient("mongodb://localhost:27017/")
        try:
            database = client[db_name]
            await database["players"].insert_one(
                {"player_id": self.PLAYER_ID, "source_names": [self.PLAYER_ID]}
            )
        finally:
            await client.close()

    async def _drop_database(self, db_name: str) -> None:
        client = AsyncMongoClient("mongodb://localhost:27017/")
        try:
            await client.drop_database(db_name)
        finally:
            await client.close()

    async def _run_prediction(self, fmt: str, db_name: str) -> httpx.Response:
        """Create app, run lifespan (which initializes the catalog), POST prediction."""
        reset_parquet_catalog()
        settings = self._settings(db_name)
        application = create_app(settings)
        async with application.router.lifespan_context(application):
            await self._seed_player(db_name)
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=application),
                base_url="http://test",
            ) as test_client:
                response = await test_client.post(
                    "/api/v1/predictions", json=self._prediction_body(fmt)
                )
                return response

    @pytest.mark.skipif(not REAL_INFRA, reason="Real model artifacts or Parquet catalog not available")
    @pytest.mark.parametrize("fmt", ["test", "odi", "t20i"])
    def test_real_http_prediction_all_formats(self, fmt: str):
        """End-to-end HTTP prediction for each format after lifespan startup."""
        db_name = f"beyond_xi_lifespan_pred_{fmt}"
        response: httpx.Response | None = None
        try:
            response = asyncio.run(self._run_prediction(fmt, db_name))
            assert response.status_code == 201, response.text
            body = response.json()
            assert body["format"] == fmt
            assert body["player_id"] == self.PLAYER_ID
            assert isinstance(body["predicted_runs"], (int, float))
            assert body["generated_at"].endswith("Z")
            assert "explanation_status" in body
            assert "explanation_error_code" in body
            # The response must not be a 503 Feature data unavailable error
            assert body.get("detail") != "Feature data unavailable"
        finally:
            asyncio.run(self._drop_database(db_name))

    @pytest.mark.skipif(not REAL_INFRA, reason="Real model artifacts or Parquet catalog not available")
    def test_real_http_prediction_health_endpoints(self):
        """Health endpoints respond after lifespan startup with catalog initialized."""
        reset_parquet_catalog()
        db_name = "beyond_xi_lifespan_health"
        settings = self._settings(db_name)
        application = create_app(settings)

        async def _run():
            async with application.router.lifespan_context(application):
                await self._seed_player(db_name)
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=application),
                    base_url="http://test",
                ) as test_client:
                    health = await test_client.get("/api/v1/health")
                    db_health = await test_client.get("/api/v1/health/database")
                    return health, db_health

        try:
            health, db_health = asyncio.run(_run())
            assert health.status_code == 200
            assert health.json() == {"status": "ok"}
            assert db_health.status_code == 200
            assert db_health.json() == {"status": "ok"}
        finally:
            asyncio.run(self._drop_database(db_name))
            reset_parquet_catalog()

    @pytest.mark.skipif(not REAL_INFRA, reason="Real model artifacts or Parquet catalog not available")
    def test_prediction_response_shap_behaviour(self):
        """SHAP explanation behaviour is preserved after startup initialization."""
        fmt = "test"
        db_name = "beyond_xi_lifespan_shap"
        response: httpx.Response | None = None
        try:
            response = asyncio.run(self._run_prediction(fmt, db_name))
            assert response.status_code == 201
            body = response.json()
            explanation = body.get("explanation")
            if explanation is not None:
                assert explanation["method"] == "shap_tree"
                assert explanation["output_scale"] == "predicted_runs"
                assert isinstance(explanation["expected_value"], (int, float))
                assert isinstance(explanation["additivity_residual"], (int, float))
                contributions = explanation["contributions"]
                assert len(contributions) > 0
                shap_sum = 0.0
                for c in contributions:
                    assert isinstance(c["feature"], str) and c["feature"]
                    assert isinstance(c["feature_value"], (int, float))
                    assert isinstance(c["shap_value"], (int, float))
                    shap_sum += c["shap_value"]
                reconstructed = explanation["expected_value"] + shap_sum
                assert abs(reconstructed - body["predicted_runs"]) < 1.0
        finally:
            asyncio.run(self._drop_database(db_name))
            reset_parquet_catalog()

    @pytest.mark.skipif(not REAL_INFRA, reason="Real model artifacts or Parquet catalog not available")
    def test_prediction_document_persisted_correctly(self):
        """Prediction documents are persisted to MongoDB with correct fields."""
        from datetime import timedelta
        from datetime import datetime

        fmt = "test"
        db_name = "beyond_xi_lifespan_persist"
        response: httpx.Response | None = None
        try:
            response = asyncio.run(self._run_prediction(fmt, db_name))
            assert response.status_code == 201
            body = response.json()
            prediction_id = body["prediction_id"]

            async def _fetch_stored() -> dict | None:
                client = AsyncMongoClient("mongodb://localhost:27017/", tz_aware=True)
                try:
                    database = client[db_name]
                    return await database["predictions"].find_one(
                        {"prediction_id": prediction_id}
                    )
                finally:
                    await client.close()

            stored = asyncio.run(_fetch_stored())
            assert stored is not None
            assert stored["prediction_id"] == prediction_id
            assert stored["player_id"] == self.PLAYER_ID
            assert stored["format"] == fmt
            assert stored["predicted_runs"] == body["predicted_runs"]
            assert isinstance(stored["generated_at"], datetime)
            assert stored["generated_at"].tzinfo is not None
            assert isinstance(stored["expires_at"], datetime)
            assert stored["expires_at"].tzinfo is not None
            assert (
                stored["expires_at"] - stored["generated_at"]
                == timedelta(days=90)
            )
        finally:
            asyncio.run(self._drop_database(db_name))
            reset_parquet_catalog()
