from __future__ import annotations

import hashlib
import logging
from typing import Any

from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError

from app.repositories.comparisons import (
    ComparisonRepository,
    parse_comparison_id,
)
from app.repositories.player_comparison import get_players_by_ids
from app.schemas.comparison import (
    SavedComparisonPlayer,
    SavedComparisonResponse,
)
from app.services.player_comparison import (
    ComparisonValidationError,
    compare_players,
)

logger = logging.getLogger(__name__)

MAX_LABEL_LENGTH = 80
RECENT_COMPARISONS_LIMIT = 5


class SavedComparisonUnavailableError(Exception):
    """Raised when a persistence/serialization failure should be a 503."""


def comparison_signature(format_filter: str, player_ids: list[str]) -> str:
    """Deterministic duplicate-detection key.

    The signature includes the format *and* the ordered player selection,
    because Player A and Player B have distinct UI roles: ``[a, b]`` and
    ``[b, a]`` are different saved comparisons. The format is length-prefixed
    so the encoding is unambiguous for any player ID content.
    """
    payload = f"{len(format_filter)}|{format_filter}|" + "|".join(player_ids)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def normalize_label(label: str | None) -> str | None:
    if label is None:
        return None
    stripped = label.strip()
    if not stripped:
        return None
    if len(stripped) > MAX_LABEL_LENGTH:
        raise ComparisonValidationError(
            f"label must be at most {MAX_LABEL_LENGTH} characters"
        )
    return stripped


def _resolve_names(documents: list[dict[str, Any]]) -> dict[str, str | None]:
    names: dict[str, str | None] = {}
    for document in documents:
        source_names = document.get("source_names") or []
        names[document["player_id"]] = source_names[0] if source_names else None
    return names


async def _current_player_names(
    database: AsyncDatabase[dict[str, Any]],
    player_ids: list[str],
) -> dict[str, str | None]:
    """Resolve current player display names, tolerating missing records.

    Missing players (or a database hiccup here) resolve to ``None`` rather
    than failing the saved-comparison listing: the saved comparison keeps its
    ``player_ids`` even if the player record has since disappeared.
    """
    unique_ids = list(dict.fromkeys(player_ids))
    if not unique_ids:
        return {}
    try:
        documents = await get_players_by_ids(database, unique_ids)
    except PyMongoError as error:
        logger.warning(
            "Saved comparison player name lookup failed (%s)",
            type(error).__name__,
        )
        return {}
    return _resolve_names(documents)


def _to_response(
    document: dict[str, Any],
    name_map: dict[str, str | None],
) -> SavedComparisonResponse:
    player_ids = list(document.get("player_ids") or [])
    return SavedComparisonResponse(
        id=str(document["_id"]),
        format=document["format"],
        player_ids=player_ids,
        players=[
            SavedComparisonPlayer(
                player_id=player_id,
                name=name_map.get(player_id),
            )
            for player_id in player_ids
        ],
        label=document.get("label"),
        created_at=document["created_at"],
        updated_at=document.get("updated_at", document["created_at"]),
    )


async def save_comparison(
    database: AsyncDatabase[dict[str, Any]],
    *,
    user_id: Any,
    player_ids: list[str],
    format_filter: str = "all",
    label: str | None = None,
) -> tuple[SavedComparisonResponse, bool]:
    """Validate via the existing comparison service, then persist.

    The existing ``compare_players`` service performs all validation
    (2-5 players, unique non-blank IDs, valid format, players exist) and is
    reused verbatim rather than reimplemented. Its metrics are not returned
    by the saved-comparison response, but the call guarantees a saved
    comparison can always be re-opened through the public comparison
    endpoint.
    """
    # Validation + player existence + statistics lookup, reusing the
    # existing comparison service. Raises ComparisonValidationError /
    # UnknownPlayerError / PlayerComparisonUnavailableError.
    comparison = await compare_players(
        database,
        player_ids=player_ids,
        format_filter=format_filter,
    )

    normalized_label = normalize_label(label)
    signature = comparison_signature(format_filter, player_ids)

    repository = ComparisonRepository(database)
    try:
        document, created = await repository.insert_or_get(
            user_id=user_id,
            format_filter=format_filter,
            player_ids=player_ids,
            signature=signature,
            label=normalized_label,
        )
    except PyMongoError as error:
        logger.warning(
            "Saved comparison persistence failed (%s)",
            type(error).__name__,
        )
        raise SavedComparisonUnavailableError from error

    name_map = {
        entry.player_id: entry.name for entry in comparison.players
    }
    return _to_response(document, name_map), created


async def list_comparisons(
    database: AsyncDatabase[dict[str, Any]],
    *,
    user_id: Any,
) -> list[SavedComparisonResponse]:
    repository = ComparisonRepository(database)
    try:
        documents = await repository.list_by_user(user_id)
    except PyMongoError as error:
        logger.warning(
            "Saved comparison listing failed (%s)",
            type(error).__name__,
        )
        raise SavedComparisonUnavailableError from error

    if not documents:
        return []

    all_player_ids = [
        player_id
        for document in documents
        for player_id in (document.get("player_ids") or [])
    ]
    name_map = await _current_player_names(database, all_player_ids)
    return [_to_response(document, name_map) for document in documents]


async def list_recent_comparisons(
    database: AsyncDatabase[dict[str, Any]],
    *,
    user_id: Any,
    limit: int = RECENT_COMPARISONS_LIMIT,
) -> list[SavedComparisonResponse]:
    """Return the ``limit`` newest saved comparisons for ``user_id``.

    Mirrors :func:`list_comparisons` (same ordering, projection and batched
    player-name resolution) but reads only the newest ``limit`` documents.
    """
    repository = ComparisonRepository(database)
    try:
        documents = await repository.list_recent_by_user(user_id, limit=limit)
    except PyMongoError as error:
        logger.warning(
            "Recent saved comparison listing failed (%s)",
            type(error).__name__,
        )
        raise SavedComparisonUnavailableError from error

    if not documents:
        return []

    all_player_ids = [
        player_id
        for document in documents
        for player_id in (document.get("player_ids") or [])
    ]
    name_map = await _current_player_names(database, all_player_ids)
    return [_to_response(document, name_map) for document in documents]


async def delete_comparison(
    database: AsyncDatabase[dict[str, Any]],
    *,
    user_id: Any,
    comparison_id: str,
) -> bool:
    """Delete one comparison owned by ``user_id``.

    Returns ``False`` when the ID is malformed, does not exist, or is owned by
    another user -- callers map that to 404 so cross-user probing cannot
    distinguish "not found" from "not yours".
    """
    object_id = parse_comparison_id(comparison_id)
    if object_id is None:
        return False
    repository = ComparisonRepository(database)
    try:
        return await repository.delete(user_id, object_id)
    except PyMongoError as error:
        logger.warning(
            "Saved comparison deletion failed (%s)",
            type(error).__name__,
        )
        raise SavedComparisonUnavailableError from error
