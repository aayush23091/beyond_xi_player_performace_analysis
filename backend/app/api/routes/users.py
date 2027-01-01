from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, status
from pymongo.asynchronous.database import AsyncDatabase

from app.api.deps.auth import get_current_user, get_settings
from app.core.config import Settings
from app.db.mongodb import get_database
from app.schemas.auth import UpdateProfileRequest, UserResponse
from app.services.auth import AuthService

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
