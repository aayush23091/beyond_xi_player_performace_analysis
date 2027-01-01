from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pymongo.errors import PyMongoError

from app.api.routes.analytics import router as analytics_router
from app.api.routes.auth import router as auth_router
from app.api.routes.users import router as users_router
from app.api.routes.health import router as health_router
from app.api.routes.matches import router as matches_router
from app.api.routes.overview import router as overview_router
from app.api.routes.players import router as players_router
from app.api.routes.player_statistics import router as player_statistics_router
from app.api.routes.player_comparison import router as player_comparison_router
from app.api.routes.predictions import router as predictions_router
from app.core.config import Settings
from app.core.logging import configure_logging
from app.data.parquet_catalog import initialize_parquet_catalog
from app.db.mongodb import (
    close_mongodb,
    initialize_mongodb,
    verify_startup_connection,
)
from app.services.model_registry import get_model_registry_service
from app.repositories.predictions import ensure_predictions_ttl_index

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved_settings = settings or Settings()
    configure_logging(resolved_settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        await initialize_mongodb(app, resolved_settings)
        model_service = get_model_registry_service()
        try:
            try:
                await verify_startup_connection(app)
            except PyMongoError as error:
                logger.warning(
                    "MongoDB startup connectivity check failed (%s)",
                    type(error).__name__,
                )

            try:
                await ensure_predictions_ttl_index(app.state.mongodb_database)
                logger.info("Prediction TTL index ensured")
            except Exception as error:
                logger.error(
                    "Prediction TTL index initialization failed (%s)",
                    type(error).__name__,
                )
                if resolved_settings.beyond_xi_env == "production":
                    raise
                logger.warning(
                    "Continuing startup without prediction TTL index "
                    "(non-production)"
                )

            try:
                model_service.initialize(resolved_settings)
                logger.info("Model registry initialized successfully")
            except Exception as error:
                logger.error(
                    "Model registry initialization failed (%s)", type(error).__name__
                )
                if resolved_settings.beyond_xi_env == "production":
                    raise
                logger.warning("Continuing startup without model registry (non-production)")

            try:
                initialize_parquet_catalog(settings=resolved_settings)
                logger.info("Parquet catalog initialized successfully")
            except Exception as error:
                logger.error(
                    "Parquet catalog initialization failed (%s)", type(error).__name__
                )
                if resolved_settings.beyond_xi_env == "production":
                    raise
                logger.warning("Continuing startup without Parquet catalog (non-production)")

            yield
        finally:
            model_service.shutdown()
            await close_mongodb(app)

    application = FastAPI(
        title="Beyond XI API",
        version="1.0.0",
        lifespan=lifespan,
    )
    application.state.settings = resolved_settings
    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.include_router(health_router, prefix="/api/v1")
    application.include_router(auth_router, prefix="/api/v1")
    application.include_router(users_router, prefix="/api/v1")
    application.include_router(analytics_router, prefix="/api/v1")
    application.include_router(matches_router, prefix="/api/v1")
    application.include_router(overview_router, prefix="/api/v1")
    application.include_router(player_comparison_router, prefix="/api/v1")
    application.include_router(players_router, prefix="/api/v1")
    application.include_router(player_statistics_router, prefix="/api/v1")
    application.include_router(predictions_router, prefix="/api/v1")
    return application


app = create_app()
