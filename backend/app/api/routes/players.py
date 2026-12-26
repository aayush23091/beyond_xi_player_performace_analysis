from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pymongo.asynchronous.database import AsyncDatabase

from app.db.mongodb import get_database
from app.schemas.players import (
    PlayerCategory,
    PlayerDirectoryFormat,
    PlayerDirectoryResponse,
    PlayerResponse,
    PlayerSortOrder,
)
from app.services.players import (
    PlayerDataUnavailableError,
    PlayerQueryError,
    get_player,
    list_players,
)

router = APIRouter(prefix="/players", tags=["players"])


@router.get("", response_model=PlayerDirectoryResponse)
async def player_directory(
    database: Annotated[
        AsyncDatabase[dict[str, Any]],
        Depends(get_database),
    ],
    q: Annotated[str | None, Query(max_length=100)] = None,
    category: PlayerCategory = "batting",
    format_filter: Annotated[
        PlayerDirectoryFormat,
        Query(alias="format"),
    ] = "all",
    sort_by: Annotated[str | None, Query(max_length=32)] = None,
    sort_order: PlayerSortOrder = "desc",
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PlayerDirectoryResponse:
    """Search and rank players by stored statistics.

    Sorting uses actual statistics before pagination. ``category=batting``
    defaults to ``runs`` descending; ``category=bowling`` defaults to
    ``wickets`` descending. ``format=all`` uses career statistics and
    ``format=test|odi|t20i`` uses format-specific statistics. Super-over
    records are excluded. Players without a usable metric rank after players
    with one; they are never treated as zero.
    """
    try:
        return await list_players(
            database,
            search=q,
            limit=limit,
            offset=offset,
            category=category,
            format_filter=format_filter,
            sort_by=sort_by,
            sort_order=sort_order,
        )
    except PlayerQueryError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=error.detail,
        ) from error
    except PlayerDataUnavailableError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Player data unavailable",
        ) from error


@router.get(
    "/{player_id}",
    response_model=PlayerResponse,
    responses={404: {"description": "Player not found"}},
)
async def player_detail(
    player_id: str,
    database: Annotated[
        AsyncDatabase[dict[str, Any]],
        Depends(get_database),
    ],
) -> PlayerResponse:
    try:
        player = await get_player(database, player_id)
    except PlayerDataUnavailableError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Player data unavailable",
        ) from error
    if player is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Player not found",
        )
    return player
