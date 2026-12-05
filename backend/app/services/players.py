from __future__ import annotations

import logging
from typing import Any

from pymongo.errors import PyMongoError
from pymongo.asynchronous.database import AsyncDatabase

from app.repositories.players import get_player as get_player_document
from app.repositories.players import list_players as list_player_documents
from app.schemas.players import PlayerDirectoryResponse, PlayerResponse

logger = logging.getLogger(__name__)


class PlayerDataUnavailableError(Exception):
    pass


async def list_players(
    database: AsyncDatabase[dict[str, Any]],
    *,
    search: str | None,
    limit: int,
    offset: int,
) -> PlayerDirectoryResponse:
    normalized_search = search.strip() if search else None
    try:
        documents, total_items = await list_player_documents(
            database,
            search=normalized_search or None,
            limit=limit,
            offset=offset,
        )
    except PyMongoError as error:
        logger.warning(
            "Player directory query failed (%s)",
            type(error).__name__,
        )
        raise PlayerDataUnavailableError from error

    return PlayerDirectoryResponse(
        items=[PlayerResponse.model_validate(document) for document in documents],
        total_items=total_items,
        limit=limit,
        offset=offset,
    )


async def get_player(
    database: AsyncDatabase[dict[str, Any]],
    player_id: str,
) -> PlayerResponse | None:
    try:
        document = await get_player_document(database, player_id)
    except PyMongoError as error:
        logger.warning(
            "Player detail query failed (%s)",
            type(error).__name__,
        )
        raise PlayerDataUnavailableError from error

    if document is None:
        return None
    return PlayerResponse.model_validate(document)
