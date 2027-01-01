from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def _validate_password_strength(cls, value: str) -> str:
        if not any(c.isupper() for c in value):
            raise ValueError("password must contain an uppercase letter")
        if not any(c.islower() for c in value):
            raise ValueError("password must contain a lowercase letter")
        if not any(c.isdigit() for c in value):
            raise ValueError("password must contain a digit")
        if not any(not c.isalnum() for c in value):
            raise ValueError("password must contain a special character")
        return value

    @field_validator("confirm_password")
    @classmethod
    def _validate_confirm_password(cls, value: str, info) -> str:
        if "password" in info.data and value != info.data["password"]:
            raise ValueError("passwords do not match")
        return value


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class UserResponse(BaseModel):
    id: str
    full_name: str
    email: str
    role: Literal["user", "admin"]
    created_at: datetime | None = None


class LogoutResponse(BaseModel):
    message: str = "logged out"

class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def _validate_password_strength(cls, value: str) -> str:
        if not any(c.isupper() for c in value):
            raise ValueError("password must contain an uppercase letter")
        if not any(c.islower() for c in value):
            raise ValueError("password must contain a lowercase letter")
        if not any(c.isdigit() for c in value):
            raise ValueError("password must contain a digit")
        if not any(not c.isalnum() for c in value):
            raise ValueError("password must contain a special character")
        return value

    @field_validator("confirm_password")
    @classmethod
    def _validate_confirm_password(cls, value: str, info) -> str:
        if "new_password" in info.data and value != info.data["new_password"]:
            raise ValueError("passwords do not match")
        return value


class UpdateProfileRequest(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=100)
