from __future__ import annotations

import logging
from typing import Literal
from typing import Any

from pymongo.errors import PyMongoError
from pymongo.asynchronous.database import AsyncDatabase

from app.repositories.player_statistics import list_player_statistics
from app.repositories.players import player_exists
from app.schemas.player_statistics import (
    PlayerFormat,
    PlayerStatisticsRecord,
    PlayerStatisticsResponse,
    StatisticsScope,
)

logger = logging.getLogger(__name__)

StatisticsEndpoint = Literal["career", "yearly", "opposition", "venue"]
STATISTICS_TABLES = {
    "career": "player_career_statistics",
    "format": "player_format_statistics",
    "yearly": "player_yearly_statistics",
    "opposition": "player_opposition_statistics",
    "venue": "player_venue_statistics",
}


class PlayerNotFoundError(Exception):
    pass


class PlayerStatisticsUnavailableError(Exception):
    pass


async def get_player_statistics(
    database: AsyncDatabase[dict[str, Any]],
    *,
    player_id: str,
    endpoint: StatisticsEndpoint,
    format_filter: PlayerFormat | None,
) -> PlayerStatisticsResponse:
    scope: StatisticsScope = endpoint
    source_type = endpoint
    if endpoint == "career" and format_filter is not None:
        scope = "format"
        source_type = "format"

    try:
        if not await player_exists(database, player_id):
            raise PlayerNotFoundError
        documents = await list_player_statistics(
            database,
            player_id=player_id,
            source_table=STATISTICS_TABLES[source_type],
            format_filter=format_filter
            if source_type != "career"
            else None,
        )
    except PlayerNotFoundError:
        raise
    except PyMongoError as error:
        logger.warning(
            "Player statistics query failed (%s)",
            type(error).__name__,
        )
        raise PlayerStatisticsUnavailableError from error

    return PlayerStatisticsResponse(
        player_id=player_id,
        scope=scope,
        format_filter=format_filter,
        items=[
            PlayerStatisticsRecord.model_validate(document)
            for document in documents
        ],
    )
