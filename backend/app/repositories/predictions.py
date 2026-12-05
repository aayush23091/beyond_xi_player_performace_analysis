from __future__ import annotations

import logging
from typing import Any

from pymongo import ASCENDING
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError, WriteError

logger = logging.getLogger(__name__)


class PredictionRepositoryError(Exception):
    """Base error for the prediction repository."""


class PredictionWriteError(PredictionRepositoryError):
    """Prediction document write failed or was not acknowledged."""


COLLECTION_NAME = "predictions"


async def insert_prediction(
    database: AsyncDatabase[dict[str, Any]],
    document: dict[str, Any],
) -> None:
    """Insert a prediction document and verify acknowledged write.

    Raises PredictionWriteError if the write is not acknowledged or fails.
    """
    collection = database[COLLECTION_NAME]

    try:
        result = await collection.insert_one(document)
    except WriteError as e:
        logger.error("MongoDB write error inserting prediction: %s", e)
        raise PredictionWriteError(f"Write failed: {e}") from e
    except PyMongoError as e:
        logger.error("MongoDB error inserting prediction: %s", e)
        raise PredictionWriteError(f"Database error: {e}") from e

    if not result.acknowledged:
        raise PredictionWriteError("MongoDB write was not acknowledged")

    logger.debug("Inserted prediction %s", document.get("prediction_id"))


async def ensure_indexes(database: AsyncDatabase[dict[str, Any]]) -> None:
    """Create indexes for the predictions collection.

    Safe to call repeatedly; indexes are created idempotently.
    """
    collection = database[COLLECTION_NAME]

    await collection.create_index(
        [("player_id", ASCENDING), ("generated_at", ASCENDING)],
        name="player_id_generated_at",
    )
    await collection.create_index(
        [("format", ASCENDING), ("generated_at", ASCENDING)],
        name="format_generated_at",
    )
    await collection.create_index(
        [("prediction_id", ASCENDING)],
        name="prediction_id",
        unique=True,
    )


class PredictionRepository:
    """Repository for prediction persistence operations.

    Wraps the async database operations and provides a clean interface
    for the prediction service.
    """

    def __init__(self, database: AsyncDatabase[dict[str, Any]]) -> None:
        self._database = database

    def insert_prediction(self, document: dict[str, Any]) -> None:
        """Insert a prediction document synchronously.

        Note: This is a synchronous wrapper for the async operation.
        The actual insert is performed asynchronously when called from
        an async context. For sync contexts, a new event loop is created.

        In production, this should be called from an async context.
        For testing, we provide both sync and async interfaces.
        """
        import asyncio

        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        if loop and loop.is_running():
            raise PredictionRepositoryError(
                "Cannot call synchronous insert_prediction from running event loop. "
                "Use the async repository interface directly."
            )

        asyncio.run(self._insert_prediction_async(document))

    async def _insert_prediction_async(self, document: dict[str, Any]) -> None:
        await insert_prediction(self._database, document)