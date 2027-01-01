from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import FastAPI
from pydantic import ValidationError
from pymongo import ASCENDING, DESCENDING
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import Settings
from app.core.logging import configure_logging
from app.db.mongodb import close_mongodb, initialize_mongodb

DATABASE_NAME = "beyond_xi"
COLLECTION_NAMES = (
    "users",
    "players",
    "matches",
    "player_statistics",
    "predictions",
    "model_metadata",
    "favorites",
    "comparisons",
)

logger = logging.getLogger(__name__)


async def initialize_collections(
    database: AsyncDatabase[dict[str, Any]],
) -> None:
    existing_collections = set(await database.list_collection_names())
    for collection_name in COLLECTION_NAMES:
        if collection_name not in existing_collections:
            await database.create_collection(collection_name)

    await database["users"].create_index(
        [("email", ASCENDING)],
        unique=True,
    )
    await database["players"].create_index(
        [("player_id", ASCENDING)],
        unique=True,
    )
    await database["matches"].create_index(
        [("format", ASCENDING), ("match_id", ASCENDING)],
        unique=True,
    )
    await database["player_statistics"].create_index(
        [("player_id", ASCENDING), ("format", ASCENDING)],
    )
    await _ensure_predictions_indexes(database["predictions"])
    await database["model_metadata"].create_index(
        [("format", ASCENDING), ("model_version", ASCENDING)],
        unique=True,
    )
    await database["favorites"].create_index(
        [("user_id", ASCENDING), ("player_id", ASCENDING)],
        unique=True,
    )
    await database["favorites"].create_index(
        [("user_id", ASCENDING), ("created_at", ASCENDING)],
    )
    # Saved comparisons: one row per (owner, signature). The signature is a
    # deterministic hash of the format and the *ordered* player selection, so
    # a duplicate submission collides on this unique index instead of storing
    # the same comparison twice, while [A, B] and [B, A] stay distinct.
    await database["comparisons"].create_index(
        [("user_id", ASCENDING), ("signature", ASCENDING)],
        unique=True,
    )
    await database["comparisons"].create_index(
        [("user_id", ASCENDING), ("created_at", ASCENDING)],
    )


async def _ensure_predictions_indexes(
    collection: Any,
) -> None:
    """Create the predictions indexes idempotently.

    Mirrors the startup-time ``ensure_predictions_ttl_index`` behavior so the
    standalone initializer and the application lifespan agree on the TTL index
    name (``expires_at_ttl``) and never create duplicate indexes or conflict
    with indexes created by another routine.
    """
    await collection.create_index([("generated_at", ASCENDING)])
    await collection.create_index(
        [("player_id", ASCENDING), ("format", ASCENDING)],
    )
    # Personal prediction history: owner-scoped, newest-first, optional format
    # filter. Anonymous documents store ``user_id: null`` and never match.
    await collection.create_index(
        [("user_id", ASCENDING), ("generated_at", DESCENDING)],
    )
    await collection.create_index(
        [("user_id", ASCENDING), ("format", ASCENDING), ("generated_at", DESCENDING)],
    )

    ttl_name = "expires_at_ttl"
    ttl_key = {"expires_at": 1}

    try:
        cursor = await collection.list_indexes()
    except Exception:
        # Test doubles (and non-async collections) may not expose async index
        # listing; just create the TTL index idempotently.
        await collection.create_index(
            [("expires_at", ASCENDING)],
            name=ttl_name,
            expireAfterSeconds=0,
        )
        return

    existing = await cursor.to_list(length=None)

    for index in existing:
        key = dict(index.get("key", {}))
        name = index.get("name")
        if key != ttl_key:
            continue
        if index.get("expireAfterSeconds") != 0:
            continue
        if name == ttl_name:
            # Approved index already in place.
            return
        # Same keys/options but a different (legacy) name: normalize by
        # replacing it with the approved name so no duplicate TTL index exists.
        await collection.drop_index(name)
        break

    await collection.create_index(
        [("expires_at", ASCENDING)],
        name=ttl_name,
        expireAfterSeconds=0,
    )


async def run_initialization(settings: Settings | None = None) -> int:
    app: FastAPI | None = None
    result = 1
    try:
        resolved_settings = settings or Settings()
        configure_logging(resolved_settings.log_level)
        if resolved_settings.mongodb_database != DATABASE_NAME:
            logger.error("MONGODB_DATABASE must be set to '%s'.", DATABASE_NAME)
        else:
            app = FastAPI()
            await initialize_mongodb(app, resolved_settings)
            await initialize_collections(app.state.mongodb_database)
            result = 0
    except ValidationError as error:
        for detail in error.errors(
            include_input=False,
            include_context=False,
            include_url=False,
        ):
            field_name = ".".join(str(part) for part in detail["loc"])
            logger.error(
                "MongoDB initialization settings validation failed for '%s': "
                "%s (%s)",
                field_name,
                detail["msg"],
                detail["type"],
            )
    except Exception as error:
        logger.error("MongoDB initialization failed (%s).", type(error).__name__)
    finally:
        if app is not None:
            try:
                await close_mongodb(app)
            except Exception as error:
                logger.error(
                    "Failed to close MongoDB client (%s).",
                    type(error).__name__,
                )
                result = 1
    if result == 0:
        logger.info("MongoDB database '%s' is initialized.", DATABASE_NAME)
    return result


def main() -> None:
    raise SystemExit(asyncio.run(run_initialization()))


if __name__ == "__main__":
    main()
