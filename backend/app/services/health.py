from __future__ import annotations

import logging
from typing import Any

from pymongo.errors import PyMongoError
from pymongo.asynchronous.database import AsyncDatabase

from app.repositories.health import ping_database

logger = logging.getLogger(__name__)


async def database_is_healthy(
    database: AsyncDatabase[dict[str, Any]],
) -> bool:
    try:
        await ping_database(database)
    except PyMongoError as error:
        logger.warning(
            "MongoDB health check failed (%s)",
            type(error).__name__,
        )
        return False
    return True
