from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, status
from pymongo.asynchronous.database import AsyncDatabase

from app.api.deps.auth import get_current_user, get_settings
from app.core.config import Settings
from app.core.security import create_access_token
from app.db.mongodb import get_database
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    LogoutResponse,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from app.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])

# Logout is stateless: the endpoint discards the client's bearer token but does
# not revoke an already-issued JWT. Access tokens remain valid until they expire
# because there is no server-side token revocation or blocklist. Clients should
# delete the token on logout; short access-token expiry limits the exposure.


def _to_user_response(user: dict[str, Any]) -> UserResponse:
    return UserResponse(
        id=str(user.get("_id")),
        full_name=user.get("full_name", ""),
        email=user.get("email", ""),
        role=user.get("role", "user"),
        created_at=user.get("created_at"),
    )


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    database: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_database)],
) -> UserResponse:
    service = AuthService(database)
    user = await service.register(payload)
    return _to_user_response(user)


@router.post("/login", response_model=TokenResponse, status_code=status.HTTP_200_OK)
async def login(
    payload: LoginRequest,
    request: Request,
    database: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_database)],
) -> TokenResponse:
    settings = get_settings(request)
    service = AuthService(database)
    user = await service.authenticate(str(payload.email), payload.password)
    token, expires_in = create_access_token(
        user_id=str(user["_id"]),
        role=user.get("role", "user"),
        settings=settings,
    )
    return TokenResponse(access_token=token, expires_in=expires_in)


@router.get("/me", response_model=UserResponse)
async def me(
    current_user: Annotated[dict[str, Any], Depends(get_current_user)],
) -> UserResponse:
    return _to_user_response(current_user)


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    payload: ChangePasswordRequest,
    current_user: Annotated[dict[str, Any], Depends(get_current_user)],
    database: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_database)],
) -> None:
    service = AuthService(database)
    await service.change_password(str(current_user["_id"]), payload)


@router.post("/logout", response_model=LogoutResponse)
async def logout() -> LogoutResponse:
    return LogoutResponse()