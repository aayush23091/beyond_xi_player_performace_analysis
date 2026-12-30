from __future__ import annotations

import asyncio
import os
from datetime import datetime, timedelta, timezone
from typing import Any
from unittest.mock import patch

import httpx
import jwt
import pytest
from bson import ObjectId

os.environ.setdefault("MONGODB_URI", "mongodb://localhost:27017")
os.environ.setdefault("MONGODB_DATABASE", "beyond_xi_test")

from app.api.deps.auth import require_admin
from app.core.config import Settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.db.mongodb import AsyncMongoClient
from app.main import create_app


class _FakeCollection:
    def __init__(self) -> None:
        self._docs: list[dict[str, Any]] = []

    def _seed(self, doc: dict[str, Any]) -> dict[str, Any]:
        doc = dict(doc)
        if "_id" not in doc or doc["_id"] is None:
            doc["_id"] = ObjectId()
        self._docs.append(doc)
        return doc

    async def find_one(self, filter: dict[str, Any]) -> dict[str, Any] | None:
        for doc in self._docs:
            if all(doc.get(k) == v for k, v in filter.items()):
                return dict(doc)
        return None

    async def insert_one(self, document: dict[str, Any]) -> Any:
        doc = dict(document)
        if "_id" not in doc or doc["_id"] is None:
            doc["_id"] = ObjectId()
        self._docs.append(doc)

        class _Result:
            acknowledged = True
            inserted_id = doc["_id"]

        return _Result()

    async def create_index(self, *args: Any, **kwargs: Any) -> None:
        return None

    async def list_indexes(self) -> Any:
        class _Cursor:
            async def to_list(self, length: int = None) -> list[Any]:
                return []

        return _Cursor()

    async def drop_index(self, name: str) -> None:
        return None

    async def update_one(
        self, filter: dict[str, Any], update: dict[str, Any]
    ) -> Any:
        for doc in self._docs:
            if all(doc.get(k) == v for k, v in filter.items()):
                doc.update(update.get("$set", {}))
        class _Result:
            acknowledged = True
            matched_count = 1
            modified_count = 1
        return _Result()


class _FakeDatabase:
    def __init__(self) -> None:
        self.users = _FakeCollection()

    async def command(self, command: str) -> dict[str, int]:
        assert command == "ping"
        return {"ok": 1}

    def __getitem__(self, name: str) -> _FakeCollection:
        return self.users


class _FakeMongoClient:
    def __init__(self, database: _FakeDatabase) -> None:
        self.database = database
        self.closed = False

    def __getitem__(self, name: str) -> _FakeDatabase:
        return self.database

    async def close(self) -> None:
        self.closed = True


VALID_PASSWORD = "StrongPass1!"
WEAK_PASSWORD = "weakpass"
ADMIN_EMAIL = "admin@example.com"
ADMIN_PASSWORD = "AdminStrong1!"
USER_EMAIL = " User@Example.COM "  # whitespace + mixed case to test normalization


def _settings(**overrides: Any) -> Settings:
    base = dict(
        mongodb_uri="mongodb://localhost:27017",
        mongodb_database="beyond_xi_test",
        beyond_xi_env="test",
        jwt_secret_key="test-secret-at-least-thirty-two-chars!",
        jwt_algorithm="HS256",
        access_token_expire_minutes=30,
    )
    base.update(overrides)
    return Settings(**base)


async def _request(
    settings: Settings,
    fake_database: _FakeDatabase,
    method: str,
    path: str,
    **kwargs: Any,
) -> httpx.Response:
    application = create_app(settings)
    fake_client = _FakeMongoClient(fake_database)
    with patch(
        "app.db.mongodb.AsyncMongoClient", return_value=fake_client
    ):
        async with application.router.lifespan_context(application):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=application),
                base_url="http://test",
            ) as client:
                func = getattr(client, method.lower())
                return await func(path, **kwargs)


async def _seed_admin(fake_database: _FakeDatabase) -> str:
    admin_id = ObjectId()
    fake_database.users._seed(
        {
            "_id": admin_id,
            "full_name": "Site Administrator",
            "email": ADMIN_EMAIL,
            "password_hash": hash_password(ADMIN_PASSWORD),
            "role": "admin",
            "created_at": datetime.now(timezone.utc),
            "updated_at": datetime.now(timezone.utc),
        }
    )
    return str(admin_id)


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _valid_register_payload(email: str = USER_EMAIL) -> dict[str, Any]:
    return {
        "full_name": "Example User",
        "email": email,
        "password": VALID_PASSWORD,
        "confirm_password": VALID_PASSWORD,
    }


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def settings() -> Settings:
    return _settings()


@pytest.fixture
def fake_database() -> _FakeDatabase:
    return _FakeDatabase()


# ---------------------------------------------------------------------------
# Configuration / password / JWT security unit tests
# ---------------------------------------------------------------------------


def test_config_accepts_default_secret_in_non_production() -> None:
    settings = Settings(
        mongodb_uri="mongodb://localhost:27017",
        mongodb_database="beyond_xi_test",
        beyond_xi_env="development",
    )
    assert (
        settings.jwt_secret_key.get_secret_value()
        == "dev-insecure-secret-change-in-production"
    )


def test_config_rejects_default_secret_in_production() -> None:
    with pytest.raises(Exception):
        _settings(
            beyond_xi_env="production",
            jwt_secret_key="dev-insecure-secret-change-in-production",
        )


def test_config_rejects_short_secret_in_production() -> None:
    with pytest.raises(Exception):
        _settings(
            beyond_xi_env="production",
            jwt_secret_key="too-short",
        )


def test_config_loads_jwt_secret_from_environment() -> None:
    secret = "env-provided-secret-at-least-thirty-two-chars!"
    settings = _settings(beyond_xi_env="test", jwt_secret_key=secret)
    assert settings.jwt_secret_key.get_secret_value() == secret


def test_password_hashing_uses_bcrypt() -> None:
    hashed = hash_password("Password1!")
    assert hashed.startswith("$2b$")
    assert verify_password("Password1!", hashed) is True
    assert verify_password("WrongPassword1!", hashed) is False


def test_decode_access_token_only_accepts_configured_algorithm() -> None:
    settings = _settings()
    # The "none" algorithm is disallowed when a key is supplied; with key=None
    # it produces an unsigned token that must still be rejected because "none"
    # is not in the configured algorithms list.
    token = jwt.encode(
        {"sub": "user-1", "role": "user", "type": "access"},
        key=None,
        algorithm="none",
    )
    with pytest.raises(Exception):
        decode_access_token(token, settings)


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------


def test_successful_registration(settings, fake_database) -> None:
    response = asyncio.run(
        _request(
            settings,
            fake_database,
            "post",
            "/api/v1/auth/register",
            json=_valid_register_payload(),
        )
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["email"] == "user@example.com"
    assert body["role"] == "user"
    assert "password_hash" not in body
    assert "id" in body


def test_duplicate_email_rejection(settings, fake_database) -> None:
    asyncio.run(
        _request(
            settings,
            fake_database,
            "post",
            "/api/v1/auth/register",
            json=_valid_register_payload("user@example.com"),
        )
    )
    response = asyncio.run(
        _request(
            settings,
            fake_database,
            "post",
            "/api/v1/auth/register",
            json=_valid_register_payload("USER@EXAMPLE.COM"),
        )
    )
    assert response.status_code == 409, response.text
    assert response.json()["detail"] == "Email already registered"


def test_email_normalization(settings, fake_database) -> None:
    response = asyncio.run(
        _request(
            settings,
            fake_database,
            "post",
            "/api/v1/auth/register",
            json=_valid_register_payload(USER_EMAIL),
        )
    )
    assert response.status_code == 201, response.text
    stored = fake_database.users._docs[0]
    assert stored["email"] == "user@example.com"
    assert response.json()["email"] == "user@example.com"


def test_invalid_email_rejection(settings, fake_database) -> None:
    payload = _valid_register_payload("not-an-email")
    response = asyncio.run(
        _request(
            settings,
            fake_database,
            "post",
            "/api/v1/auth/register",
            json=payload,
        )
    )
    assert response.status_code == 422, response.text


def test_weak_password_rejection(settings, fake_database) -> None:
    payload = _valid_register_payload()
    payload["password"] = WEAK_PASSWORD
    payload["confirm_password"] = WEAK_PASSWORD
    response = asyncio.run(
        _request(
            settings,
            fake_database,
            "post",
            "/api/v1/auth/register",
            json=payload,
        )
    )
    assert response.status_code == 422, response.text


def test_user_cannot_register_as_admin(settings, fake_database) -> None:
    payload = _valid_register_payload()
    payload["role"] = "admin"  # signup has no role field; must be ignored
    response = asyncio.run(
        _request(
            settings,
            fake_database,
            "post",
            "/api/v1/auth/register",
            json=payload,
        )
    )
    assert response.status_code == 201, response.text
    assert response.json()["role"] == "user"
    assert fake_database.users._docs[0]["role"] == "user"


# ---------------------------------------------------------------------------
# Login
# ---------------------------------------------------------------------------


def test_successful_login(settings, fake_database) -> None:
    asyncio.run(
        _request(
            settings,
            fake_database,
            "post",
            "/api/v1/auth/register",
            json=_valid_register_payload("login@example.com"),
        )
    )
    response = asyncio.run(
        _request(
            settings,
            fake_database,
            "post",
            "/api/v1/auth/login",
            json={"email": "LOGIN@EXAMPLE.COM", "password": VALID_PASSWORD},
        )
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert "access_token" in body
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 30 * 60


def test_incorrect_password_rejection(settings, fake_database) -> None:
    asyncio.run(
        _request(
            settings,
            fake_database,
            "post",
            "/api/v1/auth/register",
            json=_valid_register_payload("login@example.com"),
        )
    )
    response = asyncio.run(
        _request(
            settings,
            fake_database,
            "post",
            "/api/v1/auth/login",
            json={"email": "login@example.com", "password": "WrongPass1!"},
        )
    )
    assert response.status_code == 401, response.text
    assert response.json()["detail"] == "Invalid credentials"


def test_unknown_email_rejection(settings, fake_database) -> None:
    response = asyncio.run(
        _request(
            settings,
            fake_database,
            "post",
            "/api/v1/auth/login",
            json={"email": "no-such-user@example.com", "password": VALID_PASSWORD},
        )
    )
    assert response.status_code == 401, response.text
    assert response.json()["detail"] == "Invalid credentials"


# ---------------------------------------------------------------------------
# /me
# ---------------------------------------------------------------------------


def test_authenticated_me(settings, fake_database) -> None:
    asyncio.run(
        _request(
            settings,
            fake_database,
            "post",
            "/api/v1/auth/register",
            json=_valid_register_payload("me@example.com"),
        )
    )
    login_response = asyncio.run(
        _request(
            settings,
            fake_database,
            "post",
            "/api/v1/auth/login",
            json={"email": "ME@EXAMPLE.COM", "password": VALID_PASSWORD},
        )
    )
    token = login_response.json()["access_token"]
    response = asyncio.run(
        _request(
            settings,
            fake_database,
            "get",
            "/api/v1/auth/me",
            headers=_bearer(token),
        )
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["email"] == "me@example.com"
    assert body["role"] == "user"
    assert "password_hash" not in body


def test_unauthenticated_me(settings, fake_database) -> None:
    response = asyncio.run(
        _request(settings, fake_database, "get", "/api/v1/auth/me")
    )
    assert response.status_code == 401, response.text


def test_me_verified_token_and_database_record(settings, fake_database) -> None:
    # A well-formed token for a user that does not exist in the database is
    # rejected; identity comes from the token AND a database record.
    token, _ = create_access_token(
        user_id=str(ObjectId()),
        role="user",
        settings=settings,
    )
    response = asyncio.run(
        _request(
            settings,
            fake_database,
            "get",
            "/api/v1/auth/me",
            headers=_bearer(token),
        )
    )
    assert response.status_code == 401, response.text
    assert response.json()["detail"] == "User not found"


# ---------------------------------------------------------------------------
# JWT rejection
# ---------------------------------------------------------------------------


def _signed_token(settings: Settings, **overrides: Any) -> str:
    payload = {
        "sub": "user-1",
        "role": "user",
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + timedelta(minutes=30),
        "type": "access",
    }
    payload.update(overrides)
    return jwt.encode(
        payload,
        settings.jwt_secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )


def test_malformed_jwt_rejection(settings, fake_database) -> None:
    response = asyncio.run(
        _request(
            settings,
            fake_database,
            "get",
            "/api/v1/auth/me",
            headers=_bearer("not-a-jwt"),
        )
    )
    assert response.status_code == 401, response.text


def test_invalid_signature_rejection(settings, fake_database) -> None:
    token = jwt.encode(
        {"sub": "user-1", "role": "user", "type": "access"},
        "wrong-secret",
        algorithm="HS256",
    )
    response = asyncio.run(
        _request(
            settings,
            fake_database,
            "get",
            "/api/v1/auth/me",
            headers=_bearer(token),
        )
    )
    assert response.status_code == 401, response.text


def test_expired_jwt_rejection(settings, fake_database) -> None:
    token = _signed_token(
        settings,
        exp=datetime.now(timezone.utc) - timedelta(minutes=5),
    )
    response = asyncio.run(
        _request(
            settings,
            fake_database,
            "get",
            "/api/v1/auth/me",
            headers=_bearer(token),
        )
    )
    assert response.status_code == 401, response.text
    assert response.json()["detail"] == "Token expired"


def test_unsupported_algorithm_rejection(settings, fake_database) -> None:
    token = jwt.encode(
        {"sub": "user-1", "role": "user", "type": "access"},
        settings.jwt_secret_key.get_secret_value(),
        algorithm="HS384",
    )
    response = asyncio.run(
        _request(
            settings,
            fake_database,
            "get",
            "/api/v1/auth/me",
            headers=_bearer(token),
        )
    )
    assert response.status_code == 401, response.text


# ---------------------------------------------------------------------------
# Authorization (require_admin)
# ---------------------------------------------------------------------------


def test_ordinary_user_cannot_access_admin_resources() -> None:
    user = {"_id": ObjectId(), "email": "user@example.com", "role": "user"}
    with pytest.raises(Exception) as exc_info:
        asyncio.run(require_admin(user))
    assert exc_info.value.status_code == 403
    assert exc_info.value.detail == "Admin privileges required"


def test_admin_can_pass_admin_authorization() -> None:
    admin = {"_id": ObjectId(), "email": ADMIN_EMAIL, "role": "admin"}
    result = asyncio.run(require_admin(admin))
    assert result is admin


def test_admin_authorization_integration(settings, fake_database) -> None:
    asyncio.run(
        _request(
            settings,
            fake_database,
            "post",
            "/api/v1/auth/register",
            json=_valid_register_payload("ordinary@example.com"),
        )
    )
    login_response = asyncio.run(
        _request(
            settings,
            fake_database,
            "post",
            "/api/v1/auth/login",
            json={"email": "ordinary@example.com", "password": VALID_PASSWORD},
        )
    )
    user_token = login_response.json()["access_token"]

    # The ordinary user's token authenticates them, but they are not an admin.
    me_response = asyncio.run(
        _request(
            settings,
            fake_database,
            "get",
            "/api/v1/auth/me",
            headers=_bearer(user_token),
        )
    )
    assert me_response.status_code == 200
    assert me_response.json()["role"] == "user"

    ordinary_user = {
        "_id": ObjectId(),
        "email": "ordinary@example.com",
        "role": "user",
    }
    with pytest.raises(Exception) as exc_info:
        asyncio.run(require_admin(ordinary_user))
    assert exc_info.value.status_code == 403

    admin_id = asyncio.run(_seed_admin(fake_database))
    admin_user = {
        "_id": ObjectId(admin_id),
        "email": ADMIN_EMAIL,
        "role": "admin",
    }
    assert asyncio.run(require_admin(admin_user)) is admin_user


# ---------------------------------------------------------------------------
# Logout
# ---------------------------------------------------------------------------


def test_logout_response_and_stateless_behavior(settings, fake_database) -> None:
    response = asyncio.run(
        _request(settings, fake_database, "post", "/api/v1/auth/logout")
    )
    assert response.status_code == 200, response.text
    assert response.json() == {"message": "logged out"}
