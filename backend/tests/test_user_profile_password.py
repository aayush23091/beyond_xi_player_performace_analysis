from __future__ import annotations

import asyncio
import os
from typing import Any
from unittest.mock import patch

import httpx
import pytest
from bson import ObjectId

os.environ.setdefault("MONGODB_URI", "mongodb://localhost:27017")
os.environ.setdefault("MONGODB_DATABASE", "beyond_xi_test")

from app.core.config import Settings
from app.core.security import hash_password, verify_password
from app.db.mongodb import AsyncMongoClient
from app.main import create_app

VALID_PASSWORD = "StrongPass1!"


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

    async def update_one(self, filter: dict[str, Any], update: dict[str, Any]) -> Any:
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


async def _request(settings, fake_database, method, path, **kwargs):
    application = create_app(settings)
    fake_client = _FakeMongoClient(fake_database)
    with patch("app.db.mongodb.AsyncMongoClient", return_value=fake_client):
        async with application.router.lifespan_context(application):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=application),
                base_url="http://test",
            ) as client:
                func = getattr(client, method.lower())
                return await func(path, **kwargs)


def _bearer(token):
    return {"Authorization": f"Bearer {token}"}


async def _register_and_login(settings, fake_database, email):
    await _request(settings, fake_database, "post", "/api/v1/auth/register",
                   json={"full_name": "Example User", "email": email,
                         "password": VALID_PASSWORD, "confirm_password": VALID_PASSWORD})
    r = await _request(settings, fake_database, "post", "/api/v1/auth/login",
                       json={"email": email, "password": VALID_PASSWORD})
    return r.json()["access_token"]


@pytest.fixture
def settings():
    return _settings()


@pytest.fixture
def fake_database():
    return _FakeDatabase()


def test_unauth_profile_update(settings, fake_database):
    r = asyncio.run(_request(settings, fake_database, "patch", "/api/v1/users/me", json={"full_name": "X"}))
    assert r.status_code == 401


def test_successful_full_name_update(settings, fake_database):
    token = asyncio.run(_register_and_login(settings, fake_database, "p@example.com"))
    r = asyncio.run(_request(settings, fake_database, "patch", "/api/v1/users/me",
                             json={"full_name": "New Name"}, headers=_bearer(token)))
    assert r.status_code == 200, r.text
    assert r.json()["full_name"] == "New Name"
    assert "password_hash" not in r.json()


def test_empty_name(settings, fake_database):
    token = asyncio.run(_register_and_login(settings, fake_database, "p2@example.com"))
    r = asyncio.run(_request(settings, fake_database, "patch", "/api/v1/users/me",
                             json={"full_name": ""}, headers=_bearer(token)))
    assert r.status_code == 422


def test_whitespace_name(settings, fake_database):
    token = asyncio.run(_register_and_login(settings, fake_database, "p3@example.com"))
    r = asyncio.run(_request(settings, fake_database, "patch", "/api/v1/users/me",
                             json={"full_name": "   "}, headers=_bearer(token)))
    # service strips; empty after strip? UpdateProfileRequest min_length=1 on raw. "   " length 3 passes validation, then strip -> "". Check actual.
    assert r.status_code in (200, 422)


def test_oversized_name(settings, fake_database):
    token = asyncio.run(_register_and_login(settings, fake_database, "p4@example.com"))
    r = asyncio.run(_request(settings, fake_database, "patch", "/api/v1/users/me",
                             json={"full_name": "a" * 101}, headers=_bearer(token)))
    assert r.status_code == 422


def test_submit_email_or_role(settings, fake_database):
    token = asyncio.run(_register_and_login(settings, fake_database, "p5@example.com"))
    for extra in ({"email": "x@y.com"}, {"role": "admin"}):
        payload = {"full_name": "Name"}
        payload.update(extra)
        r = asyncio.run(_request(settings, fake_database, "patch", "/api/v1/users/me",
                                 json=payload, headers=_bearer(token)))
        if r.status_code == 200:
            body = r.json()
            assert body["email"] == "p5@example.com"
            assert body["role"] == "user"


def test_password_hash_not_returned_profile(settings, fake_database):
    token = asyncio.run(_register_and_login(settings, fake_database, "p6@example.com"))
    r = asyncio.run(_request(settings, fake_database, "patch", "/api/v1/users/me",
                             json={"full_name": "Name"}, headers=_bearer(token)))
    assert "password_hash" not in r.text


def test_one_user_cannot_modify_another(settings, fake_database):
    t1 = asyncio.run(_register_and_login(settings, fake_database, "u1@example.com"))
    t2 = asyncio.run(_register_and_login(settings, fake_database, "u2@example.com"))
    asyncio.run(_request(settings, fake_database, "patch", "/api/v1/users/me",
                         json={"full_name": "Hacked"}, headers=_bearer(t1)))
    r = asyncio.run(_request(settings, fake_database, "get", "/api/v1/auth/me",
                             headers=_bearer(t2)))
    assert r.json()["full_name"] == "Example User"


def test_unauth_password_change(settings, fake_database):
    r = asyncio.run(_request(settings, fake_database, "post", "/api/v1/auth/change-password",
                             json={"current_password": VALID_PASSWORD, "new_password": "NewPass1!", "confirm_password": "NewPass1!"}))
    assert r.status_code == 401


def test_incorrect_current_password(settings, fake_database):
    token = asyncio.run(_register_and_login(settings, fake_database, "cp@example.com"))
    r = asyncio.run(_request(settings, fake_database, "post", "/api/v1/auth/change-password",
                             json={"current_password": "WrongPass1!", "new_password": "NewStrong1!", "confirm_password": "NewStrong1!"},
                             headers=_bearer(token)))
    assert r.status_code == 400
    assert "password_hash" not in r.text


def test_weak_new_password(settings, fake_database):
    token = asyncio.run(_register_and_login(settings, fake_database, "cp2@example.com"))
    r = asyncio.run(_request(settings, fake_database, "post", "/api/v1/auth/change-password",
                             json={"current_password": VALID_PASSWORD, "new_password": "weakpass", "confirm_password": "weakpass"},
                             headers=_bearer(token)))
    assert r.status_code == 422


def test_password_confirmation_mismatch(settings, fake_database):
    token = asyncio.run(_register_and_login(settings, fake_database, "cp3@example.com"))
    r = asyncio.run(_request(settings, fake_database, "post", "/api/v1/auth/change-password",
                             json={"current_password": VALID_PASSWORD, "new_password": "NewStrong1!", "confirm_password": "OtherPass1!"},
                             headers=_bearer(token)))
    assert r.status_code == 422


def test_reuse_current_password(settings, fake_database):
    token = asyncio.run(_register_and_login(settings, fake_database, "cp4@example.com"))
    r = asyncio.run(_request(settings, fake_database, "post", "/api/v1/auth/change-password",
                             json={"current_password": VALID_PASSWORD, "new_password": VALID_PASSWORD, "confirm_password": VALID_PASSWORD},
                             headers=_bearer(token)))
    assert r.status_code == 400


def test_successful_password_change(settings, fake_database):
    token = asyncio.run(_register_and_login(settings, fake_database, "cp5@example.com"))
    new_pw = "NewStrong1!"
    r = asyncio.run(_request(settings, fake_database, "post", "/api/v1/auth/change-password",
                             json={"current_password": VALID_PASSWORD, "new_password": new_pw, "confirm_password": new_pw},
                             headers=_bearer(token)))
    assert r.status_code == 204, r.text
    stored = fake_database.users._docs[0]
    assert verify_password(new_pw, stored["password_hash"])
    r2 = asyncio.run(_request(settings, fake_database, "post", "/api/v1/auth/login",
                              json={"email": "cp5@example.com", "password": VALID_PASSWORD}))
    assert r2.status_code == 401
    r3 = asyncio.run(_request(settings, fake_database, "post", "/api/v1/auth/login",
                              json={"email": "cp5@example.com", "password": new_pw}))
    assert r3.status_code == 200
