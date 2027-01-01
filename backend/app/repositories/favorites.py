from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError


COLLECTION = "favorites"


class FavoriteRepository:
    def __init__(self, database: AsyncDatabase[dict[str, Any]]) -> None:
        self._collection = database[COLLECTION]

    @staticmethod
    def _normalize_created_at(document: dict[str, Any]) -> dict[str, Any]:
        created_at = document.get("created_at")
        if isinstance(created_at, datetime) and created_at.tzinfo is None:
            document["created_at"] = created_at.replace(tzinfo=timezone.utc)
        return document

    async def list_by_user(self, user_id: Any) -> list[dict[str, Any]]:
        cursor = self._collection.find({"user_id": user_id}).sort("created_at", -1)
        return [self._normalize_created_at(doc) async for doc in cursor]

    async def find_one(self, user_id: Any, player_id: str) -> dict[str, Any] | None:
        document = await self._collection.find_one(
            {"user_id": user_id, "player_id": player_id}
        )
        return self._normalize_created_at(document) if document is not None else None

    async def insert(self, user_id: Any, player_id: str) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        now = now.replace(microsecond=now.microsecond - now.microsecond % 1000)
        doc = {
            "user_id": user_id,
            "player_id": player_id,
            "created_at": now,
        }
        result = await self._collection.insert_one(doc)
        doc["_id"] = result.inserted_id
        return doc

    async def delete(self, user_id: Any, player_id: str) -> bool:
        result = await self._collection.delete_one({"user_id": user_id, "player_id": player_id})
        return result.deleted_count > 0