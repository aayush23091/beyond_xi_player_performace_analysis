from __future__ import annotations

import logging
from typing import Any

from app.core.config import Settings
from app.data import (
    LoadedArtifacts,
    ModelMetadata,
    ModelRegistry,
    ModelRegistryError,
    get_model_registry,
    initialize_model_registry,
    shutdown_model_registry,
)

logger = logging.getLogger(__name__)


class ModelRegistryService:
    def __init__(self) -> None:
        self._registry: ModelRegistry | None = None

    def initialize(self, settings: Settings) -> dict[str, ModelMetadata]:
        if self._registry is not None:
            logger.warning("Model registry service already initialized")
            return self._registry.list_formats()

        try:
            self._registry = initialize_model_registry(settings)
            metadata = {fmt: self._registry.get_metadata(fmt) for fmt in self._registry.list_formats()}
            logger.info("Model registry service initialized with formats: %s", list(metadata.keys()))
            return metadata
        except Exception as e:
            logger.error("Failed to initialize model registry service: %s", type(e).__name__)
            self._registry = None
            raise

    def shutdown(self) -> None:
        if self._registry is not None:
            shutdown_model_registry()
            self._registry = None
            logger.info("Model registry service shut down")

    def is_ready(self) -> bool:
        return self._registry is not None and self._registry.is_loaded()

    def get_metadata(self, fmt: str) -> ModelMetadata:
        if not self.is_ready():
            raise ModelRegistryError("Model registry not ready")
        return self._registry.get_metadata(fmt)

    def list_formats(self) -> tuple[str, ...]:
        if not self.is_ready():
            return ()
        return self._registry.list_formats()

    def get_model_info(self) -> dict[str, dict[str, Any]]:
        if not self.is_ready():
            return {}
        return {
            fmt: {
                "model_type": meta.model_type,
                "model_version": meta.model_version,
                "artifact_sha256": meta.artifact_sha256[:16] + "...",
                "preprocessing_artifact_sha256": meta.preprocessing_artifact_sha256[:16] + "...",
                "transformed_feature_count": meta.transformed_feature_count,
                "training_period": {
                    "start": meta.training_period_start,
                    "end": meta.training_period_end,
                },
            }
            for fmt, meta in ((fmt, self._registry.get_metadata(fmt)) for fmt in self._registry.list_formats())
        }

    def transform(self, fmt: str, features: Any) -> Any:
        if not self.is_ready():
            raise ModelRegistryError("Model registry not ready")
        return self._registry.transform(fmt, features)

    def predict(self, fmt: str, features: Any) -> Any:
        if not self.is_ready():
            raise ModelRegistryError("Model registry not ready")
        return self._registry.predict(fmt, features)

    def get_artifacts(self, fmt: str) -> LoadedArtifacts:
        if not self.is_ready():
            raise ModelRegistryError("Model registry not ready")
        return self._registry.get_artifacts(fmt)


_model_registry_service: ModelRegistryService | None = None


def get_model_registry_service() -> ModelRegistryService:
    global _model_registry_service
    if _model_registry_service is None:
        _model_registry_service = ModelRegistryService()
    return _model_registry_service
