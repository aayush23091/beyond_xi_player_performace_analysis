from __future__ import annotations

import re
from typing import Any

from pymongo import ASCENDING
from pymongo.asynchronous.database import AsyncDatabase

PLAYER_PROJECTION = {
    "_id": False,
    "player_id": True,
    "source_names": True,
}


async def list_players(
    database: AsyncDatabase[dict[str, Any]],
    *,
    search: str | None,
    limit: int,
    offset: int,
) -> tuple[list[dict[str, Any]], int]:
    query: dict[str, Any] = {}
    if search:
        query = {
            "source_names": {
                "$regex": re.escape(search),
                "$options": "i",
            }
        }

    collection = database["players"]
    cursor = (
        collection.find(query, PLAYER_PROJECTION)
        .sort("player_id", ASCENDING)
        .skip(offset)
        .limit(limit)
    )
    documents = [document async for document in cursor]
    total_items = await collection.count_documents(query)
    return documents, total_items


async def get_player(
    database: AsyncDatabase[dict[str, Any]],
    player_id: str,
) -> dict[str, Any] | None:
    return await database["players"].find_one(
        {"player_id": player_id},
        PLAYER_PROJECTION,
    )


async def player_exists(
    database: AsyncDatabase[dict[str, Any]],
    player_id: str,
) -> bool:
    document = await database["players"].find_one(
        {"player_id": player_id},
        {"_id": False, "player_id": True},
    )
    return document is not None
