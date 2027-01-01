from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, status, HTTPException
from pymongo.asynchronous.database import AsyncDatabase

from app.api.deps.auth import get_current_user, get_settings
from app.core.config import Settings
from app.db.mongodb import get_database
from app.schemas.auth import UpdateProfileRequest, UserResponse
from app.services.auth import AuthService
from app.repositories.favorites import FavoriteRepository
from app.repositories.players import player_exists

router = APIRouter(prefix="/users", tags=["users"])

def _to_user_response(user: dict[str, Any]) -> UserResponse:
    return UserResponse(
        id=str(user.get("_id")),
        full_name=user.get("full_name", ""),
        email=user.get("email", ""),
        role=user.get("role", "user"),
        created_at=user.get("created_at"),
    )

@router.patch("/me", response_model=UserResponse)
async def update_me(
    payload: UpdateProfileRequest,
    current_user: Annotated[dict[str, Any], Depends(get_current_user)],
    database: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_database)],
) -> UserResponse:
    service = AuthService(database)
    user = await service.update_profile(str(current_user["_id"]), payload.full_name)
    return _to_user_response(user)


@router.get("/me/favorites")
async def list_favorites(
    current_user: Annotated[dict[str, Any], Depends(get_current_user)],
    database: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_database)],
) -> list[dict[str, Any]]:
    repo = FavoriteRepository(database)
    docs = await repo.list_by_user(current_user["_id"])
    result = []
    for doc in docs:
        player = await database["players"].find_one(
            {"player_id": doc["player_id"]},
            {"_id": False, "player_id": True, "source_names": True, "photo_url": True},
        )
        result.append({
            "player_id": doc["player_id"],
            "created_at": doc["created_at"],
            "player": player,
        })
    return result

@router.post("/me/favorites/{player_id}", status_code=status.HTTP_201_CREATED)
async def add_favorite(
    player_id: str,
    current_user: Annotated[dict[str, Any], Depends(get_current_user)],
    database: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_database)],
) -> dict[str, Any]:
    from pymongo.errors import DuplicateKeyError
    exists = await player_exists(database, player_id)
    if not exists:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Player not found")
    repo = FavoriteRepository(database)
    uid = current_user["_id"]
    try:
        doc = await repo.insert(uid, player_id)
    except DuplicateKeyError:
        existing = await repo.find_one(uid, player_id)
        return {"player_id": player_id, "created_at": existing["created_at"] if existing else None}
    return {"player_id": player_id, "created_at": doc["created_at"]}

@router.delete("/me/favorites/{player_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_favorite(
    player_id: str,
    current_user: Annotated[dict[str, Any], Depends(get_current_user)],
    database: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_database)],
) -> None:
    repo = FavoriteRepository(database)
    deleted = await repo.delete(current_user["_id"], player_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Favorite not found")
    return None
