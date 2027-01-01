from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

COLLECTION = "comparisons"

# Only these fields are ever read back from the collection. ``_id`` is
# projected out because the public identifier is the stringified ``_id``
# handed back to the route layer, never the raw document.
PROJECTION = {
    "_id": True,
    "user_id": True,
    "format": True,
    "player_ids": True,
    "signature": True,
    "label": True,
    "created_at": True,
    "updated_at": True,
}


def parse_user_object_id(user_id: Any) -> ObjectId | str:
    """Return the value stored in the ``user_id`` field for owner scoping.

    Authenticated users are stored with an ObjectId ``_id`` (see
    ``UserRepository.find_by_id``), and the comparison document stores that
    ObjectId so ownership can be compared directly. Legacy/test accounts that
    were seeded with a plain string ``_id`` are matched by that same string.
    """
    if isinstance(user_id, ObjectId):
        return user_id
    try:
        return ObjectId(str(user_id))
    except (InvalidId, TypeError, ValueError):
        return str(user_id)


def parse_comparison_id(comparison_id: str) -> ObjectId | None:
    """Parse a path comparison ID. Returns ``None`` when malformed."""
    if not isinstance(comparison_id, str) or not comparison_id.strip():
        return None
    try:
        return ObjectId(comparison_id)
    except (InvalidId, TypeError, ValueError):
        return None


class ComparisonRepository:
    def __init__(self, database: AsyncDatabase[dict[str, Any]]) -> None:
        self._collection = database[COLLECTION]

    @staticmethod
    def _normalize_timestamps(document: dict[str, Any]) -> dict[str, Any]:
        for field in ("created_at", "updated_at"):
            value = document.get(field)
            if isinstance(value, datetime) and value.tzinfo is None:
                document[field] = value.replace(tzinfo=timezone.utc)
        return document

    async def list_by_user(self, user_id: Any) -> list[dict[str, Any]]:
        cursor = (
            self._collection.find(
                {"user_id": parse_user_object_id(user_id)},
                PROJECTION,
            )
            .sort([("created_at", -1), ("_id", -1)])
        )
        return [
            self._normalize_timestamps(document)
            async for document in cursor
        ]

    async def count_by_user(self, user_id: Any) -> int:
        """Count saved comparisons owned by ``user_id`` via a MongoDB count."""
        return int(
            await self._collection.count_documents(
                {"user_id": parse_user_object_id(user_id)}
            )
        )

    async def list_recent_by_user(
        self,
        user_id: Any,
        *,
        limit: int,
    ) -> list[dict[str, Any]]:
        """Return the ``limit`` newest saved comparisons for ``user_id``.

        Same ordering as :meth:`list_by_user` so the dashboard's recent list
        is a prefix of the full listing.
        """
        cursor = (
            self._collection.find(
                {"user_id": parse_user_object_id(user_id)},
                PROJECTION,
            )
            .sort([("created_at", -1), ("_id", -1)])
            .limit(limit)
        )
        return [
            self._normalize_timestamps(document)
            async for document in cursor
        ]

    async def find_by_signature(
        self,
        user_id: Any,
        signature: str,
    ) -> dict[str, Any] | None:
        document = await self._collection.find_one(
            {
                "user_id": parse_user_object_id(user_id),
                "signature": signature,
            },
            PROJECTION,
        )
        return (
            self._normalize_timestamps(document)
            if document is not None
            else None
        )

    async def insert(
        self,
        *,
        user_id: Any,
        format_filter: str,
        player_ids: list[str],
        signature: str,
        label: str | None = None,
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        # MongoDB stores millisecond precision; truncate before insert so the
        # returned document and the stored document are identical.
        now = now.replace(microsecond=now.microsecond - now.microsecond % 1000)
        document: dict[str, Any] = {
            "user_id": parse_user_object_id(user_id),
            "format": format_filter,
            "player_ids": list(player_ids),
            "signature": signature,
            "created_at": now,
            "updated_at": now,
        }
        if label is not None:
            document["label"] = label
        result = await self._collection.insert_one(document)
        document["_id"] = result.inserted_id
        return self._normalize_timestamps(document)

    async def insert_or_get(
        self,
        *,
        user_id: Any,
        format_filter: str,
        player_ids: list[str],
        signature: str,
        label: str | None = None,
    ) -> tuple[dict[str, Any], bool]:
        """Insert a comparison, tolerating a duplicate-key race.

        Returns ``(document, created)``. When the unique
        ``(user_id, signature)`` index raises ``DuplicateKeyError`` the
        existing document is returned with ``created=False`` so concurrent
        submissions collapse onto a single stored comparison.
        """
        try:
            document = await self.insert(
                user_id=user_id,
                format_filter=format_filter,
                player_ids=player_ids,
                signature=signature,
                label=label,
            )
        except DuplicateKeyError:
            existing = await self.find_by_signature(user_id, signature)
            if existing is None:
                # The competing insert was deleted between the failed insert
                # and this lookup. Retry once so the caller still gets a
                # persisted comparison (or a second, terminal race error).
                document = await self.insert(
                    user_id=user_id,
                    format_filter=format_filter,
                    player_ids=player_ids,
                    signature=signature,
                    label=label,
                )
                return document, True
            return existing, False
        return document, True

    async def delete(self, user_id: Any, comparison_id: ObjectId) -> bool:
        result = await self._collection.delete_one(
            {
                "_id": comparison_id,
                "user_id": parse_user_object_id(user_id),
            }
        )
        return result.deleted_count > 0
