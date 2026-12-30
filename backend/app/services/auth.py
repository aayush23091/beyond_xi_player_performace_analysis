from __future__ import annotations

from typing import Any

from fastapi import HTTPException, status
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.core.security import (
    create_access_token,
    hash_password,
    verify_password,
)
from app.repositories.users import UserRepository
from app.schemas.auth import RegisterRequest, UserResponse


# Hash of a dummy password that is never a real user password. Used so that
# authentication always runs bcrypt.checkpw, even when the email is unknown,
# preventing the response timing from revealing whether an account exists.
_DUMMY_PASSWORD_HASH = hash_password("__beyond_xi_never_use_this_as_a_password__")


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
        try:
            user = await self._repo.create_user(
                full_name=payload.full_name.strip(),
                email=email,
                password_hash=password_hash,
            )
        except DuplicateKeyError:
            # Unique email index guarantees at most one account per normalized
            # email; convert the race into the same 409 as the explicit check.
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered") from None
        return user

    async def authenticate(self, email: str, password: str) -> dict[str, Any]:
        normalized = email.strip().lower()
        user = await self._repo.find_by_email(normalized)
        # Always run bcrypt so the timing profile does not leak whether the
        # email exists (user-enumeration resistance).
        password_hash = user.get("password_hash", "") if user is not None else _DUMMY_PASSWORD_HASH
        password_ok = verify_password(password, password_hash)
        if user is None or not password_ok:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
        return user

    async def get_user_by_id(self, user_id: str) -> dict[str, Any] | None:
        return await self._repo.find_by_id(user_id)