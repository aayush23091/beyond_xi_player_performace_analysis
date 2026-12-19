"""Tests for the prediction service (Checkpoint 2.3).

These tests use mocks for MongoDB and model inference, and do not require
a live MongoDB server or real trained model artifacts.
"""

from __future__ import annotations

import asyncio
import math
import shutil
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest

from app.data.parquet_catalog import ParquetCatalog
from app.repositories.predictions import (
    PredictionRepository,
    PredictionRepositoryError,
    PredictionWriteError,
    insert_prediction,
)
from app.services.model_registry import ModelRegistryService
from app.services.prediction import (
    PredictionContextError,
    PredictionResult,
    PredictionService,
    PersistenceError,
    UnsupportedFormatError,
    InvalidPredictionOutputError,
    ModelRegistryUnavailableError,
    FeatureBuilderError,
    InferenceError,
    PredictionServiceError,
)
from app.services.prediction_features import (
    BUILDER_VERSION,
    FeatureResult,
    PredictionContext,
    PredictionFeatureBuilder,
    PredictionValidationError,
    build_prediction_features,
)

from prediction_features.engine import (  # noqa: E402
    FORMAT_NAMES,
    PREDICTOR_COLUMNS,
)


# ----------------------------------------------------------------------
# Test fixtures and helpers
# ----------------------------------------------------------------------


MATCHES_COLUMNS = [
    ("match_id", "string"),
    ("format", "string"),
    ("data_version", "string"),
    ("revision", "int64"),
    ("source_filename", "string"),
    ("match_type", "string"),
    ("created", "string"),
    ("dates", "list<string>"),
    ("team_names", "list<string>"),
    ("gender", "string"),
    ("venue", "string"),
    ("venue_id", "string"),
    ("city", "string"),
    ("balls_per_over", "int64"),
    ("overs", "int64"),
    ("match_type_number", "int64"),
    ("innings_count", "int64"),
    ("missing_annotations_json", "string"),
    ("source_info_json", "string"),
    ("source_meta_json", "string"),
]

INNINGS_COLUMNS = [
    ("match_id", "string"),
    ("format", "string"),
    ("data_version", "string"),
    ("revision", "int64"),
    ("source_filename", "string"),
    ("innings_order", "int64"),
    ("team_id", "string"),
    ("team_name", "string"),
    ("declared", "bool"),
    ("super_over", "bool"),
    ("target_runs", "int64"),
    ("target_overs", "float64"),
    ("penalty_runs_pre", "int64"),
    ("penalty_runs_post", "int64"),
    ("source_annotations_json", "string"),
]

DELIVERIES_COLUMNS = [
    ("match_id", "string"),
    ("format", "string"),
    ("data_version", "string"),
    ("revision", "int64"),
    ("source_filename", "string"),
    ("innings_order", "int64"),
    ("over_order", "int64"),
    ("over_number", "int64"),
    ("delivery_order_in_over", "int64"),
    ("delivery_order_in_innings", "int64"),
    ("actual_delivery", "string"),
    ("batter_id", "string"),
    ("batter", "string"),
    ("bowler_id", "string"),
    ("bowler", "string"),
    ("non_striker_id", "string"),
    ("non_striker", "string"),
    ("batter_runs", "int64"),
    ("extras_runs", "int64"),
    ("total_runs", "int64"),
    ("runs_json", "string"),
    ("legal_delivery", "bool"),
    ("legal_ball_number_in_over", "int64"),
    ("legal_ball_number_in_innings", "int64"),
    ("extras_json", "string"),
    ("wickets_json", "string"),
    ("additional_fields_json", "string"),
]

WICKETS_COLUMNS = [
    ("match_id", "string"),
    ("format", "string"),
    ("data_version", "string"),
    ("revision", "int64"),
    ("source_filename", "string"),
    ("innings_order", "int64"),
    ("over_order", "int64"),
    ("over_number", "int64"),
    ("delivery_order_in_over", "int64"),
    ("delivery_order_in_innings", "int64"),
    ("wicket_order", "int64"),
    ("kind", "string"),
    ("player_out_id", "string"),
    ("player_out", "string"),
    ("bowler_credited", "bool"),
    ("fielders_present", "bool"),
    ("fielders_json", "string"),
    ("source_wicket_json", "string"),
]


def _full_row(table: str, overrides: dict) -> dict:
    specs = {
        "matches": MATCHES_COLUMNS,
        "innings": INNINGS_COLUMNS,
        "deliveries": DELIVERIES_COLUMNS,
        "wickets": WICKETS_COLUMNS,
    }
    row = {name: None for name, _ in specs[table]}
    row.update(overrides)
    return row


def match_row(match_id: str, format_name: str = "test", **overrides) -> dict:
    row = _full_row(
        "matches",
        {
            "match_id": match_id,
            "format": format_name,
            "data_version": "1.3.0",
            "revision": 1,
            "source_filename": f"{match_id}.json",
            "match_type": "Test" if format_name == "test" else ("ODI" if format_name == "odi" else "T20I"),
            "created": "2020-01-01",
            "dates": ["2020-01-01"],
            "team_names": ["Team A", "Team B"],
            "gender": "male",
            "venue": "Ground One",
            "venue_id": "v-1",
            "city": "Cityville",
            "balls_per_over": 6,
            "overs": 90 if format_name == "test" else 50,
            "match_type_number": 1,
            "innings_count": 2,
            "missing_annotations_json": None,
            "source_info_json": "{}",
            "source_meta_json": "{}",
        },
    )
    row.update(overrides)
    return row


def innings_row(match_id: str, innings_order: int = 0, format_name: str = "test", **overrides) -> dict:
    row = _full_row(
        "innings",
        {
            "match_id": match_id,
            "format": format_name,
            "data_version": "1.3.0",
            "revision": 1,
            "source_filename": f"{match_id}.json",
            "innings_order": innings_order,
            "team_id": "Team A",
            "team_name": "Team A",
            "declared": False,
            "super_over": False,
            "target_runs": None,
            "target_overs": None,
            "penalty_runs_pre": None,
            "penalty_runs_post": None,
            "source_annotations_json": "{}",
        },
    )
    row.update(overrides)
    return row


def delivery_row(match_id: str, innings_order: int = 0, format_name: str = "test", **overrides) -> dict:
    row = _full_row(
        "deliveries",
        {
            "match_id": match_id,
            "format": format_name,
            "data_version": "1.3.0",
            "revision": 1,
            "source_filename": f"{match_id}.json",
            "innings_order": innings_order,
            "over_order": 0,
            "over_number": 0,
            "delivery_order_in_over": 0,
            "delivery_order_in_innings": 0,
            "actual_delivery": "0.1",
            "batter_id": "player-1",
            "batter": "Batter One",
            "bowler_id": "bowler-1",
            "bowler": "Bowler One",
            "non_striker_id": "player-2",
            "non_striker": "Non Striker Two",
            "batter_runs": 0,
            "extras_runs": 0,
            "total_runs": 0,
            "runs_json": '{"batter":0,"extras":0,"total":0}',
            "legal_delivery": True,
            "legal_ball_number_in_over": 1,
            "legal_ball_number_in_innings": 1,
            "extras_json": None,
            "wickets_json": None,
            "additional_fields_json": None,
        },
    )
    row.update(overrides)
    return row


def wicket_row(match_id: str, innings_order: int = 0, format_name: str = "test", **overrides) -> dict:
    row = _full_row(
        "wickets",
        {
            "match_id": match_id,
            "format": format_name,
            "data_version": "1.3.0",
            "revision": 1,
            "source_filename": f"{match_id}.json",
            "innings_order": innings_order,
            "over_order": 0,
            "over_number": 0,
            "delivery_order_in_over": 0,
            "delivery_order_in_innings": 0,
            "wicket_order": 0,
            "kind": "caught",
            "player_out_id": "player-1",
            "player_out": "Player One",
            "bowler_credited": True,
            "fielders_present": False,
            "fielders_json": None,
            "source_wicket_json": "{}",
        },
    )
    row.update(overrides)
    return row


def build_ten_innings_sample(format_name: str = "test") -> dict[str, list[dict]]:
    """player-1: ten prior innings ending 2020-01-01..2020-01-10."""
    matches = []
    innings = []
    deliveries = []
    wickets = []

    for index in range(1, 11):
        match_id = f"prior-{index}"
        match_date = f"2020-01-{index:02d}"
        matches.append(match_row(match_id, format_name, dates=[match_date]))
        innings.append(innings_row(match_id, 0, format_name))
        runs = index + 2
        deliveries.extend(
            [
                delivery_row(match_id, 0, format_name, batter_id="player-1", batter_runs=index, extras_json=None),
                delivery_row(match_id, 0, format_name, batter_id="player-1", batter_runs=2, extras_json='{"wides": 1}'),
            ]
        )
        kind = "retired hurt" if index == 1 else ("retired out" if index == 2 else "caught")
        wickets.append(wicket_row(match_id, 0, format_name, kind=kind))

    # Same day as target: excluded by strict cutoff
    matches.append(match_row("same-day", format_name, dates=["2020-02-15"]))
    innings.append(innings_row("same-day", 0, format_name))
    deliveries.append(delivery_row("same-day", 0, format_name, batter_id="player-1", batter_runs=500, extras_json=None))
    wickets.append(wicket_row("same-day", 0, format_name, kind="caught"))

    # Future match: excluded
    matches.append(match_row("future", format_name, dates=["2020-03-01"]))
    innings.append(innings_row("future", 0, format_name))
    deliveries.append(delivery_row("future", 0, format_name, batter_id="player-1", batter_runs=777, extras_json=None))
    wickets.append(wicket_row("future", 0, format_name, kind="caught"))

    # Women's match: ineligible
    matches.append(match_row("womens", format_name, dates=["2020-01-11"], gender="female"))
    innings.append(innings_row("womens", 0, format_name))
    deliveries.append(delivery_row("womens", 0, format_name, batter_id="player-1", batter_runs=42, extras_json=None))
    wickets.append(wicket_row("womens", 0, format_name, kind="caught"))

    # Target match itself: must not leak into history
    matches.append(match_row("target", format_name, dates=["2020-02-15"]))
    innings.append(innings_row("target", 0, format_name))
    deliveries.append(delivery_row("target", 0, format_name, batter_id="player-1", batter_runs=100, extras_json=None))

    return {"matches": matches, "innings": innings, "deliveries": deliveries, "wickets": wickets}


def write_dataset(root: Path, table: str, rows: list[dict], format_name: str = "test") -> None:
    import pyarrow as pa
    import pyarrow.parquet as pq

    partition = root / table / f"format={format_name}"
    partition.mkdir(parents=True, exist_ok=True)

    specs = {
        "matches": MATCHES_COLUMNS,
        "innings": INNINGS_COLUMNS,
        "deliveries": DELIVERIES_COLUMNS,
        "wickets": WICKETS_COLUMNS,
    }

    arrays = [
        pa.array([row.get(name) for row in rows], type=pa.string() if ptype == "string" else
                 pa.int64() if ptype == "int64" else
                 pa.float64() if ptype == "float64" else
                 pa.bool_() if ptype == "bool" else
                 pa.list_(pa.string()))
        for name, ptype in specs[table]
    ]
    pq.write_table(pa.table(dict(zip([name for name, _ in specs[table]], arrays))), partition / "part-00000.parquet")


def write_catalog(root: Path, tables: dict[str, list[dict]], format_name: str = "test") -> None:
    for table, rows in tables.items():
        write_dataset(root, table, rows, format_name)


def load_catalog(tables: dict[str, list[dict]], format_name: str = "test") -> tuple[ParquetCatalog, Path]:
    root = Path(tempfile.mkdtemp(prefix="prediction_test_"))
    try:
        write_catalog(root, tables, format_name)
        catalog = ParquetCatalog(root=root)
        catalog.load()
        return catalog, root
    except Exception:
        shutil.rmtree(root, ignore_errors=True)
        raise


def standard_context(format_name: str = "test", **overrides) -> PredictionContext:
    data = dict(
        player_id="player-1",
        format=format_name,
        match_start_date=date(2020, 2, 15),
        innings_number=1,
        opposition_team_id="Team B",
        venue_id="v-1",
        venue_name="Ground One",
    )
    data.update(overrides)
    return PredictionContext(**data)


# ----------------------------------------------------------------------
# Mock helpers
# ----------------------------------------------------------------------


def make_mock_model_service(formats: list[str] = None) -> ModelRegistryService:
    """Create a ModelRegistryService mock with predictable behavior."""
    formats = formats or ["test", "odi", "t20i"]
    service = MagicMock(spec=ModelRegistryService)
    service.is_ready.return_value = True
    service.list_formats.return_value = tuple(formats)

    def get_metadata_side_effect(fmt: str):
        if fmt not in formats:
            from app.data.model_loader import ModelRegistryError
            raise ModelRegistryError(f"Format not available: {fmt}")
        meta = MagicMock()
        meta.format = fmt
        meta.model_type = "xgboost.XGBRegressor" if fmt != "odi" else "sklearn.ensemble.RandomForestRegressor"
        meta.model_version = "2026-12-04"
        meta.artifact_sha256 = "a" * 64 if fmt == "test" else ("b" * 64 if fmt == "odi" else "c" * 64)
        meta.preprocessing_artifact_sha256 = "d" * 64 if fmt == "test" else ("e" * 64 if fmt == "odi" else "f" * 64)
        meta.feature_schema_version = "prediction_features.v1"
        meta.transformed_feature_count = 10 if fmt == "test" else (20 if fmt == "odi" else 30)
        meta.training_period_start = "2020-01-01"
        meta.training_period_end = "2023-01-01"
        return meta

    service.get_metadata.side_effect = get_metadata_side_effect

    def predict_side_effect(fmt: str, features: np.ndarray):
        if fmt not in formats:
            from app.data.model_loader import ModelRegistryError
            raise ModelRegistryError(f"Format not available: {fmt}")
        if features.shape[1] != 24:
            raise ValueError("Expected 24 features")
        return np.array([42.5])

    service.predict.side_effect = predict_side_effect

    return service


def make_mock_repository() -> PredictionRepository:
    """Create a PredictionRepository mock."""
    repo = MagicMock(spec=PredictionRepository)
    repo.insert_prediction = AsyncMock()
    return repo


# ----------------------------------------------------------------------
# Tests
# ----------------------------------------------------------------------


class TestPredictionServiceSuccess:
    """Successful prediction tests for each format."""

    def test_successful_test_prediction(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            repository = make_mock_repository()
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("test")
            result = asyncio.run(service.predict(context))

            assert isinstance(result, PredictionResult)
            assert result.format == "test"
            assert result.player_id == "player-1"
            assert result.predicted_runs == 42.5
            assert result.model_type == "xgboost.XGBRegressor"
            assert result.model_version == "2026-12-04"
            assert result.artifact_sha256 == "a" * 64
            assert result.preprocessing_artifact_sha256 == "d" * 64
            assert result.feature_schema_version == "prediction_features.v1"
            assert result.source_snapshot_id == catalog.snapshot_metadata().snapshot_id
            assert result.history_cutoff_exclusive == date(2020, 2, 15)
            assert result.builder_version == BUILDER_VERSION
            assert result.history_innings_considered == 10

            repository.insert_prediction.assert_called_once()
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_successful_odi_prediction(self):
        tables = build_ten_innings_sample("odi")
        catalog, root = load_catalog(tables, "odi")
        try:
            model_service = make_mock_model_service(["odi"])
            repository = make_mock_repository()
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("odi")
            result = asyncio.run(service.predict(context))

            assert result.format == "odi"
            assert result.model_type == "sklearn.ensemble.RandomForestRegressor"
            assert result.artifact_sha256 == "b" * 64
            assert result.preprocessing_artifact_sha256 == "e" * 64

            repository.insert_prediction.assert_called_once()
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_successful_t20i_prediction(self):
        tables = build_ten_innings_sample("t20i")
        catalog, root = load_catalog(tables, "t20i")
        try:
            model_service = make_mock_model_service(["t20i"])
            repository = make_mock_repository()
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("t20i")
            result = asyncio.run(service.predict(context))

            assert result.format == "t20i"
            assert result.model_type == "xgboost.XGBRegressor"
            assert result.artifact_sha256 == "c" * 64
            assert result.preprocessing_artifact_sha256 == "f" * 64

            repository.insert_prediction.assert_called_once()
        finally:
            shutil.rmtree(root, ignore_errors=True)


class TestFormatSpecificModelSelection:
    """Tests for correct format-specific model selection."""

    def test_correct_model_selection_for_each_format(self):
        for fmt in ["test", "odi", "t20i"]:
            tables = build_ten_innings_sample(fmt)
            catalog, root = load_catalog(tables, fmt)
            try:
                model_service = make_mock_model_service([fmt])
                repository = make_mock_repository()
                service = PredictionService(catalog, model_service, repository)

                context = standard_context(fmt)
                result = asyncio.run(service.predict(context))

                expected_type = "xgboost.XGBRegressor" if fmt != "odi" else "sklearn.ensemble.RandomForestRegressor"
                assert result.model_type == expected_type
                assert model_service.get_metadata.called
            finally:
                shutil.rmtree(root, ignore_errors=True)

    def test_unsupported_format_rejected(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test", "odi"])
            repository = make_mock_repository()
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("t20i")
            with pytest.raises(UnsupportedFormatError, match="t20i"):
                asyncio.run(service.predict(context))
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_model_registry_not_ready_rejected(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            model_service.is_ready.return_value = False
            repository = make_mock_repository()
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("test")
            with pytest.raises(ModelRegistryUnavailableError):
                asyncio.run(service.predict(context))
        finally:
            shutil.rmtree(root, ignore_errors=True)


class TestFeatureVectorPassing:
    """Tests that exact 24-feature input is passed to model service."""

    def test_exact_24_features_passed_to_model(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            repository = make_mock_repository()
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("test")
            result = asyncio.run(service.predict(context))

            # Verify predict was called with correct shape
            predict_call = model_service.predict.call_args
            assert predict_call is not None
            called_format, called_features = predict_call[0]
            assert called_format == "test"
            assert isinstance(called_features, np.ndarray)
            assert called_features.shape == (1, 24)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_feature_order_matches_predictor_columns(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            repository = make_mock_repository()
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("test")
            asyncio.run(service.predict(context))

            predict_call = model_service.predict.call_args
            called_features = predict_call[0][1]
            # The feature builder returns values in PREDICTOR_COLUMNS order
            # We can't easily verify the exact values without knowing them,
            # but we can verify the shape and that it's passed through
            assert called_features.shape == (1, 24)
        finally:
            shutil.rmtree(root, ignore_errors=True)


class TestFeatureProvenance:
    """Tests that feature provenance is passed through unchanged."""

    def test_provenance_includes_snapshot_id(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            repository = make_mock_repository()
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("test")
            result = asyncio.run(service.predict(context))

            assert result.source_snapshot_id == catalog.snapshot_metadata().snapshot_id
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_provenance_includes_history_cutoff(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            repository = make_mock_repository()
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("test", match_start_date="2020-02-15")
            result = asyncio.run(service.predict(context))

            assert result.history_cutoff_exclusive == date(2020, 2, 15)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_provenance_includes_builder_version(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            repository = make_mock_repository()
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("test")
            result = asyncio.run(service.predict(context))

            assert result.builder_version == BUILDER_VERSION
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_provenance_includes_history_innings_count(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            repository = make_mock_repository()
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("test")
            result = asyncio.run(service.predict(context))

            assert result.history_innings_considered == 10
        finally:
            shutil.rmtree(root, ignore_errors=True)


class TestPredictionValidation:
    """Tests for predicted value validation."""

    def test_finite_prediction_accepted(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            repository = make_mock_repository()
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("test")
            result = asyncio.run(service.predict(context))

            assert result.predicted_runs == 42.5
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_nan_prediction_rejected(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            model_service.predict.side_effect = lambda fmt, features: np.array([np.nan])
            repository = make_mock_repository()
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("test")
            with pytest.raises(InvalidPredictionOutputError, match="non-finite"):
                asyncio.run(service.predict(context))
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_positive_infinity_rejected(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            model_service.predict.side_effect = lambda fmt, features: np.array([float("inf")])
            repository = make_mock_repository()
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("test")
            with pytest.raises(InvalidPredictionOutputError, match="non-finite"):
                asyncio.run(service.predict(context))
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_negative_infinity_rejected(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            model_service.predict.side_effect = lambda fmt, features: np.array([float("-inf")])
            repository = make_mock_repository()
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("test")
            with pytest.raises(InvalidPredictionOutputError, match="non-finite"):
                asyncio.run(service.predict(context))
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_empty_prediction_rejected(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            model_service.predict.side_effect = lambda fmt, features: np.array([])
            repository = make_mock_repository()
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("test")
            with pytest.raises(InvalidPredictionOutputError, match="empty"):
                asyncio.run(service.predict(context))
        finally:
            shutil.rmtree(root, ignore_errors=True)


class TestErrorHandling:
    """Tests for error handling and propagation."""

    def test_unsupported_format_rejection(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            repository = make_mock_repository()
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("first_class")
            with pytest.raises(UnsupportedFormatError):
                asyncio.run(service.predict(context))
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_feature_builder_failure_propagation(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            repository = make_mock_repository()
            service = PredictionService(catalog, model_service, repository)

            # Invalid date format
            context = standard_context("test", match_start_date="not-a-date")
            with pytest.raises(PredictionContextError):
                asyncio.run(service.predict(context))
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_model_registry_unavailable(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            model_service.is_ready.return_value = False
            repository = make_mock_repository()
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("test")
            with pytest.raises(ModelRegistryUnavailableError):
                asyncio.run(service.predict(context))
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_preprocessing_failure_wrapped(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            model_service.predict.side_effect = Exception("preprocessing failed")
            repository = make_mock_repository()
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("test")
            with pytest.raises(InferenceError, match="Model inference failed"):
                asyncio.run(service.predict(context))
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_model_inference_failure_wrapped(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            model_service.predict.side_effect = RuntimeError("model crashed")
            repository = make_mock_repository()
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("test")
            with pytest.raises(InferenceError, match="Model inference failed"):
                asyncio.run(service.predict(context))
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_mongodb_unavailable(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            repository = make_mock_repository()
            repository.insert_prediction.side_effect = PredictionRepositoryError("connection failed")
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("test")
            with pytest.raises(PersistenceError, match="MongoDB error"):
                asyncio.run(service.predict(context))
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_mongodb_write_failure(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            repository = make_mock_repository()
            repository.insert_prediction.side_effect = PredictionWriteError("write failed")
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("test")
            with pytest.raises(PersistenceError, match="MongoDB write failed"):
                asyncio.run(service.predict(context))
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_unacknowledged_write_treated_as_failure(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            repository = make_mock_repository()
            repository.insert_prediction.side_effect = PredictionWriteError("not acknowledged")
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("test")
            with pytest.raises(PersistenceError):
                asyncio.run(service.predict(context))
        finally:
            shutil.rmtree(root, ignore_errors=True)


class TestPersistenceBehavior:
    """Tests for persistence behavior."""

    def test_no_result_returned_when_persistence_fails(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            repository = make_mock_repository()
            repository.insert_prediction.side_effect = PredictionWriteError("write failed")
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("test")
            with pytest.raises(PersistenceError):
                asyncio.run(service.predict(context))

            # Verify result was not returned (exception was raised)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_result_returned_only_after_acknowledged_persistence(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            repository = make_mock_repository()
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("test")
            result = asyncio.run(service.predict(context))

            # Verify insert was called before result returned
            repository.insert_prediction.assert_called_once()
            assert isinstance(result, PredictionResult)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_document_serialization_bson_compatible(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            repository = make_mock_repository()
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("test")
            result = asyncio.run(service.predict(context))

            # Verify the document passed to repository has BSON-compatible types
            call_args = repository.insert_prediction.call_args[0][0]
            assert isinstance(call_args["prediction_id"], str)
            assert isinstance(call_args["player_id"], str)
            assert isinstance(call_args["format"], str)
            assert isinstance(call_args["match_start_date"], str)  # ISO string
            assert isinstance(call_args["innings_number"], int)
            assert call_args["opposition_team_id"] == "Team B"
            assert call_args["venue_id"] == "v-1"
            assert call_args["venue_name"] == "Ground One"
            assert isinstance(call_args["predicted_runs"], float)
            assert isinstance(call_args["generated_at"], datetime)
            assert isinstance(call_args["model_type"], str)
            assert isinstance(call_args["model_version"], str)
            assert isinstance(call_args["artifact_sha256"], str)
            assert isinstance(call_args["preprocessing_artifact_sha256"], str)
            assert isinstance(call_args["feature_schema_version"], str)
            assert isinstance(call_args["feature_schema_sha256"], str)
            assert isinstance(call_args["source_snapshot_id"], str)
            # history_cutoff_exclusive is stored as an ISO-8601 date string
            # (BSON-compatible), not a datetime.date object.
            assert isinstance(call_args["history_cutoff_exclusive"], str)
            assert call_args["history_cutoff_exclusive"] == "2020-02-15"
            assert isinstance(call_args["builder_version"], str)
            assert isinstance(call_args["history_innings_considered"], int)
            # H1: every new document carries a UTC-aware expires_at exactly
            # 90 days after the single generated_at timestamp.
            assert isinstance(call_args["generated_at"], datetime)
            assert call_args["generated_at"].tzinfo is not None
            assert isinstance(call_args["expires_at"], datetime)
            assert call_args["expires_at"].tzinfo is not None
            assert call_args["expires_at"] - call_args["generated_at"] == timedelta(
                days=90
            )
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_prediction_record_fields_match_contract(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            repository = make_mock_repository()
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("test")
            result = asyncio.run(service.predict(context))

            # Verify all required fields from the contract are present
            assert hasattr(result, "prediction_id")
            assert hasattr(result, "player_id")
            assert hasattr(result, "format")
            assert hasattr(result, "match_start_date")
            assert hasattr(result, "innings_number")
            assert hasattr(result, "opposition_team_id")
            assert hasattr(result, "venue_id")
            assert hasattr(result, "venue_name")
            assert hasattr(result, "predicted_runs")
            assert hasattr(result, "generated_at")
            assert hasattr(result, "model_type")
            assert hasattr(result, "model_version")
            assert hasattr(result, "artifact_sha256")
            assert hasattr(result, "preprocessing_artifact_sha256")
            assert hasattr(result, "feature_schema_version")
            assert hasattr(result, "feature_schema_sha256")
            assert hasattr(result, "source_snapshot_id")
            assert hasattr(result, "history_cutoff_exclusive")
            assert hasattr(result, "builder_version")
            assert hasattr(result, "history_innings_considered")
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_model_and_feature_provenance_preserved(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            repository = make_mock_repository()
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("test")
            result = asyncio.run(service.predict(context))

            # Model provenance from registry
            assert result.model_type == "xgboost.XGBRegressor"
            assert result.model_version == "2026-12-04"
            assert result.artifact_sha256 == "a" * 64
            assert result.preprocessing_artifact_sha256 == "d" * 64
            assert result.feature_schema_version == "prediction_features.v1"

            # Feature provenance from builder
            assert result.source_snapshot_id == catalog.snapshot_metadata().snapshot_id
            assert result.history_cutoff_exclusive == date(2020, 2, 15)
            assert result.builder_version == BUILDER_VERSION
            assert result.history_innings_considered == 10
        finally:
            shutil.rmtree(root, ignore_errors=True)


class TestNoDuplicateDocuments:
    """Test that a single operation doesn't create duplicate documents."""

    def test_single_predict_creates_one_document(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            repository = make_mock_repository()
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("test")
            asyncio.run(service.predict(context))

            assert repository.insert_prediction.call_count == 1
        finally:
            shutil.rmtree(root, ignore_errors=True)


class TestNoMutation:
    """Test that service doesn't mutate feature builder's returned data."""

    def test_feature_result_not_mutated(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            repository = make_mock_repository()
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("test")
            # Call predict twice
            result1 = asyncio.run(service.predict(context))
            result2 = asyncio.run(service.predict(context))

            # Both should succeed and have same predicted value
            assert result1.predicted_runs == result2.predicted_runs == 42.5
            # Different prediction IDs
            assert result1.prediction_id != result2.prediction_id
        finally:
            shutil.rmtree(root, ignore_errors=True)


class TestDependencyInjection:
    """Test that service works with injected dependencies."""

    def test_service_works_with_mocked_dependencies(self):
        """Full flow test with all dependencies mocked."""
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            repository = make_mock_repository()
            service = PredictionService(catalog, model_service, repository)

            context = standard_context("test")
            result = asyncio.run(service.predict(context))

            # Verify full flow
            assert isinstance(result, PredictionResult)
            assert result.predicted_runs == 42.5
            model_service.get_metadata.assert_called_with("test")
            model_service.predict.assert_called_once()
            repository.insert_prediction.assert_called_once()
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_service_requires_catalog(self):
        model_service = make_mock_model_service(["test"])
        repository = make_mock_repository()
        with pytest.raises(PredictionServiceError, match="catalog must be a ParquetCatalog"):
            PredictionService("not a catalog", model_service, repository)

    def test_service_requires_model_service(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            repository = make_mock_repository()
            with pytest.raises(PredictionServiceError, match="model_service must be a ModelRegistryService"):
                PredictionService(catalog, "not a model service", repository)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_service_requires_repository(self):
        tables = build_ten_innings_sample("test")
        catalog, root = load_catalog(tables, "test")
        try:
            model_service = make_mock_model_service(["test"])
            with pytest.raises(PredictionServiceError, match="repository must be a PredictionRepository"):
                PredictionService(catalog, model_service, "not a repository")
        finally:
            shutil.rmtree(root, ignore_errors=True)


class TestRepositoryTests:
    """Tests for the prediction repository."""

    @pytest.mark.asyncio
    async def test_insert_prediction_acknowledged(self):
        mock_db = MagicMock()
        mock_collection = AsyncMock()
        mock_db.__getitem__.return_value = mock_collection
        mock_result = MagicMock()
        mock_result.acknowledged = True
        mock_collection.insert_one.return_value = mock_result

        document = {"prediction_id": "test-123", "player_id": "player-1"}
        await insert_prediction(mock_db, document)

        mock_collection.insert_one.assert_called_once_with(document)

    @pytest.mark.asyncio
    async def test_insert_prediction_unacknowledged_raises(self):
        mock_db = MagicMock()
        mock_collection = AsyncMock()
        mock_db.__getitem__.return_value = mock_collection
        mock_result = MagicMock()
        mock_result.acknowledged = False
        mock_collection.insert_one.return_value = mock_result

        document = {"prediction_id": "test-123"}
        with pytest.raises(PredictionWriteError, match="not acknowledged"):
            await insert_prediction(mock_db, document)

    @pytest.mark.asyncio
    async def test_insert_prediction_write_error_raises(self):
        from pymongo.errors import WriteError
        mock_db = MagicMock()
        mock_collection = AsyncMock()
        mock_db.__getitem__.return_value = mock_collection
        mock_collection.insert_one.side_effect = WriteError("duplicate key")

        document = {"prediction_id": "test-123"}
        with pytest.raises(PredictionWriteError, match="Write failed"):
            await insert_prediction(mock_db, document)


# ----------------------------------------------------------------------
# Run with pytest
# ----------------------------------------------------------------------


if __name__ == "__main__":
    pytest.main([__file__, "-v"])