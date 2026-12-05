from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pymongo.asynchronous.database import AsyncDatabase

from app.db.mongodb import get_database
from app.schemas.players import PlayerDirectoryResponse, PlayerResponse
from app.services.players import (
    PlayerDataUnavailableError,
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
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PlayerDirectoryResponse:
    try:
        return await list_players(
            database,
            search=q,
            limit=limit,
            offset=offset,
        )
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
