from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from pymongo import ASCENDING, DESCENDING
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import InvalidDocument, PyMongoError, WriteError

logger = logging.getLogger(__name__)


class PredictionRepositoryError(Exception):
    """Base error for the prediction repository."""


class PredictionWriteError(PredictionRepositoryError):
    """Prediction document write failed or was not acknowledged."""


class PredictionReadError(PredictionRepositoryError):
    """Prediction history could not be read from MongoDB."""


COLLECTION_NAME = "predictions"

# Retention window applied to every persisted prediction. Documents are removed
# by MongoDB's TTL monitor once ``expires_at`` is reached.
RETENTION_DAYS = 90

# Fields exposed by personal prediction history. Internal model/provenance
# fields and the raw ``user_id`` are deliberately excluded.
HISTORY_PROJECTION = {
    "_id": False,
    "prediction_id": True,
    "player_id": True,
    "format": True,
    "match_start_date": True,
    "innings_number": True,
    "opposition_team_id": True,
    "venue_id": True,
    "venue_name": True,
    "predicted_runs": True,
    "generated_at": True,
    "expires_at": True,
}


def parse_user_object_id(user_id: Any) -> ObjectId | str:
    """Normalize an authenticated user's ``_id`` for storage/querying.

    Mirrors ``app.repositories.comparisons.parse_user_object_id``: users are
    stored with an ObjectId ``_id``, and legacy/test accounts seeded with a
    plain string ``_id`` are matched by that same string.
    """
    if isinstance(user_id, ObjectId):
        return user_id
    try:
        return ObjectId(str(user_id))
    except (InvalidId, TypeError, ValueError):
        return str(user_id)


def retired_before(now: datetime | None = None) -> datetime:
    """Return the retention cutoff for explicit expiration filtering.

    MongoDB TTL deletion is asynchronous, so history reads must exclude
    documents whose ``expires_at`` has already passed: ``expires_at > now``.
    """
    return now if now is not None else datetime.now(timezone.utc)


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
    # Owner-scoped, newest-first history listing. Documents that are anonymous
    # (``user_id: null``) sort under null and are never matched by an
    # authenticated user's query.
    await collection.create_index(
        [("user_id", ASCENDING), ("generated_at", DESCENDING)],
        name="user_id_generated_at",
    )
    await collection.create_index(
        [("user_id", ASCENDING), ("format", ASCENDING), ("generated_at", DESCENDING)],
        name="user_id_format_generated_at",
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

    def _owner_query(self, user_id: Any) -> dict[str, Any]:
        return {"user_id": parse_user_object_id(user_id)}

    async def list_history(
        self,
        user_id: Any,
        *,
        limit: int,
        offset: int,
        format_filter: str | None = None,
        now: datetime | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        """Return one page of a user's non-expired predictions, newest first.

        Owner scoping always filters on the stored ``user_id`` derived from the
        authenticated token; anonymous documents store ``user_id: null`` and can
        never match. Expiration is enforced explicitly (``expires_at > now``)
        in addition to the 90-day TTL index, whose deletion is asynchronous.
        """
        query: dict[str, Any] = {
            **self._owner_query(user_id),
            "expires_at": {"$gt": retired_before(now)},
        }
        if format_filter:
            query["format"] = format_filter
        collection = self._database[COLLECTION_NAME]
        try:
            cursor = (
                collection.find(query, HISTORY_PROJECTION)
                .sort([("generated_at", DESCENDING), ("_id", DESCENDING)])
                .skip(offset)
                .limit(limit)
            )
            documents = [document async for document in cursor]
            total = await collection.count_documents(query)
        except PyMongoError as error:
            logger.warning(
                "Prediction history query failed (%s)",
                type(error).__name__,
            )
            raise PredictionReadError from error
        return documents, int(total)

    async def count_active(
        self,
        user_id: Any,
        *,
        now: datetime | None = None,
    ) -> int:
        collection = self._database[COLLECTION_NAME]
        query = {
            **self._owner_query(user_id),
            "expires_at": {"$gt": retired_before(now)},
        }
        try:
            return int(await collection.count_documents(query))
        except PyMongoError as error:
            logger.warning(
                "Prediction active-count query failed (%s)",
                type(error).__name__,
            )
            raise PredictionReadError from error

    async def format_distribution(
        self,
        user_id: Any,
        *,
        now: datetime | None = None,
    ) -> dict[str, int]:
        """Count a user's active predictions per format (test/odi/t20i)."""
        collection = self._database[COLLECTION_NAME]
        query = {
            **self._owner_query(user_id),
            "expires_at": {"$gt": retired_before(now)},
        }
        pipeline = [
            {"$match": query},
            {"$group": {"_id": "$format", "count": {"$sum": 1}}},
        ]
        distribution: dict[str, int] = {}
        try:
            cursor = await collection.aggregate(pipeline)
            async for row in cursor:
                key = row.get("_id")
                if isinstance(key, str):
                    distribution[key] = int(row.get("count", 0))
        except PyMongoError as error:
            logger.warning(
                "Prediction format distribution query failed (%s)",
                type(error).__name__,
            )
            raise PredictionReadError from error
        return distribution
