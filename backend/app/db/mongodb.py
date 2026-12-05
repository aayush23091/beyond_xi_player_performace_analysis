from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import Settings
from app.repositories.health import ping_database


async def initialize_mongodb(app: FastAPI, settings: Settings) -> None:
    client = AsyncMongoClient(
        settings.mongodb_uri.get_secret_value(),
        serverSelectionTimeoutMS=settings.mongodb_server_selection_timeout_ms,
    )
    database: AsyncDatabase[dict[str, Any]] = client[settings.mongodb_database]
    app.state.mongodb_client = client
    app.state.mongodb_database = database


async def close_mongodb(app: FastAPI) -> None:
    client = getattr(app.state, "mongodb_client", None)
    if client is not None:
        await client.close()


async def verify_startup_connection(app: FastAPI) -> None:
    await ping_database(app.state.mongodb_database)


async def get_database(request: Request) -> AsyncDatabase[dict[str, Any]]:
    database = getattr(request.app.state, "mongodb_database", None)
    if database is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable",
        )
    return database
