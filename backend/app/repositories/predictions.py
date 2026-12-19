from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from pymongo import ASCENDING
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import InvalidDocument, PyMongoError, WriteError

logger = logging.getLogger(__name__)


class PredictionRepositoryError(Exception):
    """Base error for the prediction repository."""


class PredictionWriteError(PredictionRepositoryError):
    """Prediction document write failed or was not acknowledged."""


COLLECTION_NAME = "predictions"

# Retention window applied to every persisted prediction. Documents are removed
# by MongoDB's TTL monitor once ``expires_at`` is reached.
RETENTION_DAYS = 90


async def insert_prediction(
    database: AsyncDatabase[dict[str, Any]],
    document: dict[str, Any],
) -> None:
    """Insert a prediction document and verify acknowledged write.

    Runs on the application event loop that owns the AsyncMongoClient.
    Raises PredictionWriteError if the write is not acknowledged or fails,
    including BSON serialization errors (e.g. InvalidDocument) without
    exposing internal exception details to callers.
    """
    collection = database[COLLECTION_NAME]

    try:
        result = await collection.insert_one(document)
    except InvalidDocument as e:
        # BSON serialization errors are data/persistence errors, not transient
        # database failures. Translate them into the repository error contract
        # without leaking the offending document or internal detail.
        logger.error("Prediction document is not BSON-encodable")
        raise PredictionWriteError("Prediction document is not BSON-encodable") from e
    except WriteError as e:
        logger.error("MongoDB write error inserting prediction")
        raise PredictionWriteError(f"Write failed: {e}") from e
    except PyMongoError as e:
        logger.error("MongoDB error inserting prediction")
        raise PredictionWriteError(f"Database error: {e}") from e

    if not result.acknowledged:
        raise PredictionWriteError("MongoDB write was not acknowledged")

    logger.debug("Inserted prediction %s", document.get("prediction_id"))


async def ensure_indexes(database: AsyncDatabase[dict[str, Any]]) -> None:
    """Create indexes for the predictions collection.

    Safe to call repeatedly; indexes are created idempotently. Includes the
    TTL index on ``expires_at`` that enforces the approved 90-day retention.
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
    await collection.create_index(
        [("expires_at", ASCENDING)],
        name="expires_at_ttl",
        expireAfterSeconds=0,
    )


async def ensure_predictions_ttl_index(
    database: AsyncDatabase[dict[str, Any]],
) -> None:
    """Guarantee the ``expires_at`` TTL index on the predictions collection.

    The index is created with the approved name ``expires_at_ttl`` on the
    ``expires_at`` field with ``expireAfterSeconds=0`` (90-day anonymous
    retention). It is idempotent and conflict-free:

    * If an index literally named ``expires_at_ttl`` already exists, nothing is
      done.
    * If a TTL index on ``expires_at`` exists under a different name (for
      example one created by an older ``scripts.init_mongodb`` run that did not
      specify a name), that index is dropped and replaced with
      ``expires_at_ttl`` so there is never more than one TTL index on the field
      and the approved name is always in effect.
    * Otherwise the index is created.

    This makes it safe to run at application startup against a collection
    whose indexes were created by a different routine without raising
    ``IndexOptionsConflict`` or creating duplicate indexes.
    """
    collection = database[COLLECTION_NAME]

    cursor = await collection.list_indexes()
    existing = await cursor.to_list(length=None)

    ttl_name = "expires_at_ttl"
    ttl_key = {"expires_at": 1}

    for index in existing:
        key = dict(index.get("key", {}))
        name = index.get("name")
        if key != ttl_key:
            continue
        if index.get("expireAfterSeconds") != 0:
            continue
        if name == ttl_name:
            # Approved index already in place.
            logger.debug("Prediction TTL index already present; nothing to do")
            return
        # Same keys/options but a different (legacy) name: normalize by
        # replacing it with the approved name so no duplicate TTL index exists.
        await collection.drop_index(name)
        logger.info(
            "Replaced legacy TTL index %s with %s", name, ttl_name
        )
        break

    await collection.create_index(
        [("expires_at", ASCENDING)],
        name=ttl_name,
        expireAfterSeconds=0,
    )
    logger.info("Created prediction TTL index on expires_at")


class PredictionRepository:
    """Repository for prediction persistence operations.

    Wraps the async database operations and provides a clean interface
    for the prediction service. All methods are async and must be awaited
    on the application event loop that owns the AsyncMongoClient.
    """

    def __init__(self, database: AsyncDatabase[dict[str, Any]]) -> None:
        self._database = database

    async def insert_prediction(self, document: dict[str, Any]) -> None:
        """Insert a prediction document and verify acknowledged write.

        Awaits the MongoDB insert directly on the application event loop.
        Never creates a new event loop and never uses asyncio.run().
        """
        await insert_prediction(self._database, document)

    def retention_delta(self) -> timedelta:
        """Return the approved retention window for prediction documents."""
        return timedelta(days=RETENTION_DAYS)
