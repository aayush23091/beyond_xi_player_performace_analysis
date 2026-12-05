from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
import shap
from scipy import sparse
from sklearn.compose import ColumnTransformer

from app.data.model_loader import LoadedArtifacts, ModelMetadata, ModelRegistryError
from prediction_features.engine import PREDICTOR_COLUMNS

logger = logging.getLogger(__name__)

SHAP_ATOL = 1e-4
SHAP_RTOL = 1e-5


class ExplanationError(Exception):
    """Base error for the explanation service."""


class UnsupportedModelError(ExplanationError):
    """Model type does not support SHAP explanation."""


class SHAPCalculationError(ExplanationError):
    """SHAP calculation failed."""


class AdditivityValidationError(ExplanationError):
    """SHAP additivity check failed."""


class PreprocessorMismatchError(ExplanationError):
    """Preprocessor feature names do not match transformed matrix."""


@dataclass(frozen=True)
class SHAPContribution:
    """Single feature contribution to the prediction."""

    feature: str
    feature_value: float
    shap_value: float


@dataclass(frozen=True)
class SHAPExplanationResult:
    """Complete SHAP explanation for one prediction."""

    method: str
    output_scale: str
    expected_value: float
    additivity_residual: float
    contributions: tuple[SHAPContribution, ...]


@dataclass
class _CachedExplainer:
    """Container for a cached explainer with its synchronization primitives."""

    explainer: shap.TreeExplainer
    artifacts: LoadedArtifacts
    lock: threading.Lock
    # Generation counter for cache invalidation safety
    generation: int


class SHAPExplanationService:
    """SHAP explanation service for tree-based models.

    Generates SHAP explanations for predictions using the exact same
    fitted model and preprocessor that produced the prediction.
    Caches explainers per model format for reuse.
    Thread-safe: uses locks for cache initialization, invalidation,
    and per-explainer SHAP execution.
    """

    def __init__(self) -> None:
        self._cache_lock = threading.RLock()
        self._explainers: dict[str, _CachedExplainer] = {}
        self._generation = 0

    def _get_or_create_explainer(
        self, fmt: str, artifacts: LoadedArtifacts
    ) -> _CachedExplainer:
        """Get cached explainer or create new one for the format.

        The explainer is tied to the specific loaded artifacts (model +
        preprocessor). If artifacts change (e.g., model reload), a new
        explainer will be created. Thread-safe with check-then-act under lock.
        """
        with self._cache_lock:
            # Check cache under lock to prevent race conditions
            cached = self._explainers.get(fmt)
            if cached is not None and cached.artifacts is artifacts and cached.generation == self._generation:
                return cached

            # Create new explainer (still under lock to prevent duplicate creation)
            model = artifacts.model
            preprocessor = artifacts.preprocessor

            is_xgboost = model.__class__.__module__.startswith("xgboost")

            training_matrix = self._get_training_background(artifacts)

            explainer = shap.TreeExplainer(
                model,
                data=training_matrix,
                feature_perturbation="tree_path_dependent",
                model_output="raw",
                feature_names=list(preprocessor.get_feature_names_out()),
            )

            cached = _CachedExplainer(
                explainer=explainer,
                artifacts=artifacts,
                lock=threading.Lock(),
                generation=self._generation,
            )
            self._explainers[fmt] = cached
            logger.info("Created SHAP TreeExplainer for format %s (generation %d)", fmt, self._generation)
            return cached

    def _get_training_background(self, artifacts: LoadedArtifacts) -> Any:
        """Get background dataset for SHAP explainer initialization.

        Uses a small sample of the training data transformed by the
        preprocessor. This is needed for TreeExplainer initialization
        but not for individual explanations (which use the tree path
        dependent method).
        """
        return None

    def explain(
        self,
        fmt: str,
        raw_features: np.ndarray,
        artifacts: LoadedArtifacts,
        prediction: float,
    ) -> SHAPExplanationResult:
        """Generate SHAP explanation for a single prediction.

        Args:
            fmt: Match format (test, odi, t20i)
            raw_features: Raw 24-column feature array (shape: (1, 24))
            artifacts: Loaded model and preprocessor artifacts
            prediction: The model's prediction value to explain

        Returns:
            SHAPExplanationResult with contributions and validation

        Raises:
            UnsupportedModelError: Model type not supported
            SHAPCalculationError: SHAP computation failed
            AdditivityValidationError: Additivity check failed
        """
        model = artifacts.model
        preprocessor = artifacts.preprocessor

        is_xgboost = model.__class__.__module__.startswith("xgboost")

        if not (is_xgboost or model.__class__.__module__.startswith("sklearn.ensemble")):
            raise UnsupportedModelError(f"Unsupported model type for SHAP: {type(model)}")

        # Convert numpy array to DataFrame with canonical predictor columns
        # The fitted ColumnTransformer expects named columns
        if raw_features.ndim != 2 or raw_features.shape[1] != len(PREDICTOR_COLUMNS):
            raise SHAPCalculationError(
                f"Expected raw_features shape (1, {len(PREDICTOR_COLUMNS)}), got {raw_features.shape}"
            )
        raw_features_df = pd.DataFrame(raw_features, columns=PREDICTOR_COLUMNS)

        transformed = preprocessor.transform(raw_features_df)
        if not isinstance(transformed, (sparse.spmatrix, np.ndarray)):
            raise PreprocessorMismatchError(
                f"Preprocessor returned unexpected type: {type(transformed)}"
            )

        feature_names = list(preprocessor.get_feature_names_out())
        if transformed.shape[1] != len(feature_names):
            raise PreprocessorMismatchError(
                f"Transformed matrix has {transformed.shape[1]} columns, "
                f"but preprocessor provides {len(feature_names)} names"
            )

        if is_xgboost:
            evaluation_values = transformed
        else:
            evaluation_values = transformed.toarray() if sparse.issparse(transformed) else transformed

        # Get or create explainer (thread-safe)
        cached = self._get_or_create_explainer(fmt, artifacts)

        # Execute SHAP under per-explainer lock to ensure thread safety
        # TreeExplainer thread safety is not guaranteed by SHAP library
        with cached.lock:
            try:
                explanation = cached.explainer(evaluation_values, check_additivity=False)
            except Exception as e:
                raise SHAPCalculationError(f"SHAP calculation failed: {type(e).__name__}: {e}") from e

        shap_values = np.asarray(explanation.values, dtype=float)
        expected_values = np.asarray(explanation.base_values, dtype=float)

        if shap_values.shape != (1, len(feature_names)):
            raise SHAPCalculationError(
                f"Unexpected SHAP shape {shap_values.shape}; expected (1, {len(feature_names)})"
            )
        if expected_values.shape != (1,):
            raise SHAPCalculationError(
                f"Unexpected base_values shape {expected_values.shape}; expected (1,)"
            )

        expected_value = float(expected_values[0])
        contributions = shap_values[0]

        reconstructed = expected_value + float(contributions.sum())
        additivity_residual = abs(reconstructed - prediction)

        if not np.allclose(reconstructed, prediction, atol=SHAP_ATOL, rtol=SHAP_RTOL):
            raise AdditivityValidationError(
                f"SHAP additivity check failed: residual={additivity_residual:.8g}, "
                f"atol={SHAP_ATOL}, rtol={SHAP_RTOL}"
            )

        feature_values = self._extract_feature_values(evaluation_values, is_xgboost)

        contrib_objects = tuple(
            SHAPContribution(
                feature=feature_names[i],
                feature_value=float(feature_values[i]),
                shap_value=float(contributions[i]),
            )
            for i in range(len(feature_names))
        )

        return SHAPExplanationResult(
            method="shap_tree",
            output_scale="predicted_runs",
            expected_value=expected_value,
            additivity_residual=additivity_residual,
            contributions=contrib_objects,
        )

    def _extract_feature_values(
        self, evaluation_values: Any, is_xgboost: bool
    ) -> np.ndarray:
        """Extract feature values from transformed matrix for contributions."""
        if is_xgboost and sparse.issparse(evaluation_values):
            return evaluation_values.toarray().ravel()
        return np.asarray(evaluation_values).ravel()

    def clear_cache(self) -> None:
        """Clear cached explainers. Call when models are reloaded.

        Thread-safe: increments generation counter and clears cache under lock.
        Active explanation requests retain valid references to their explainers
        because the _CachedExplainer objects are not mutated, only dereferenced.
        New requests will create new explainers with the new generation.
        """
        with self._cache_lock:
            self._generation += 1
            self._explainers.clear()
            logger.info("SHAP explainer cache cleared (generation %d)", self._generation)


_explanation_service: SHAPExplanationService | None = None


def get_explanation_service() -> SHAPExplanationService:
    """Get the global SHAP explanation service instance."""
    global _explanation_service
    if _explanation_service is None:
        _explanation_service = SHAPExplanationService()
    return _explanation_service


def reset_explanation_service() -> None:
    """Reset the global explanation service. For testing."""
    global _explanation_service
    if _explanation_service is not None:
        _explanation_service.clear_cache()
        _explanation_service = None
