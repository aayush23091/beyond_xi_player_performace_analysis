from __future__ import annotations

from typing import Any

from pymongo.asynchronous.database import AsyncDatabase


async def ping_database(database: AsyncDatabase[dict[str, Any]]) -> None:
    await database.command("ping")
