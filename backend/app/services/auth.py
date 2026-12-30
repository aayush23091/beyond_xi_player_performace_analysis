from __future__ import annotations

from typing import Any

from fastapi import HTTPException, status
from pymongo.asynchronous.database import AsyncDatabase

from app.core.security import (
    create_access_token,
    hash_password,
    verify_password,
)
from app.repositories.users import UserRepository
from app.schemas.auth import RegisterRequest, UserResponse


class AuthService:
    def __init__(self, database: AsyncDatabase[dict[str, Any]]) -> None:
        self._repo = UserRepository(database)

    async def register(self, payload: RegisterRequest) -> dict[str, Any]:
        email = str(payload.email).strip().lower()
        if payload.password != payload.confirm_password:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Passwords do not match")
        existing = await self._repo.find_by_email(email)
        if existing is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")
        password_hash = hash_password(payload.password)
        user = await self._repo.create_user(
            full_name=payload.full_name.strip(),
            email=email,
            password_hash=password_hash,
        )
        return user

    async def authenticate(self, email: str, password: str) -> dict[str, Any]:
        normalized = email.strip().lower()
        user = await self._repo.find_by_email(normalized)
        if user is None or not verify_password(password, user.get("password_hash", "")):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
        return user

    async def get_user_by_id(self, user_id: str) -> dict[str, Any] | None:
        return await self._repo.find_by_id(user_id)