from __future__ import annotations

import asyncio
import os
from unittest.mock import patch

import httpx
from pymongo.errors import ConnectionFailure

os.environ.setdefault("MONGODB_URI", "mongodb://localhost:27017")
os.environ.setdefault("MONGODB_DATABASE", "beyond_xi_test")

from app.core.config import Settings
from app.main import create_app


class FakeDatabase:
    def __init__(self, ping_error: Exception | None = None) -> None:
        self.ping_error = ping_error
        self.ping_calls = 0

    async def command(self, command: str) -> dict[str, int]:
        assert command == "ping"
        self.ping_calls += 1
        if self.ping_error is not None:
            raise self.ping_error
        return {"ok": 1}


class FakeMongoClient:
    def __init__(self, database: FakeDatabase) -> None:
        self.database = database
        self.closed = False

    def __getitem__(self, name: str) -> FakeDatabase:
        assert name == "beyond_xi_test"
        return self.database

    async def close(self) -> None:
        self.closed = True


def test_health_endpoints_and_client_lifecycle() -> None:
    database = FakeDatabase()
    client = FakeMongoClient(database)
    settings = Settings(
        mongodb_uri="mongodb://localhost:27017",
        mongodb_database="beyond_xi_test",
        beyond_xi_env="test",
        cors_origins="https://frontend.example,http://localhost:5173",
    )

    async def request_endpoints() -> tuple[httpx.Response, httpx.Response, httpx.Response]:
        application = create_app(settings)
        async with application.router.lifespan_context(application):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=application),
                base_url="http://test",
            ) as test_client:
                health_response = await test_client.get("/api/v1/health")
                database_response = await test_client.get(
                    "/api/v1/health/database"
                )
                cors_response = await test_client.get(
                    "/api/v1/health",
                    headers={"Origin": "http://localhost:5173"},
                )
        return health_response, database_response, cors_response

    with patch("app.db.mongodb.AsyncMongoClient", return_value=client):
        health_response, database_response, cors_response = asyncio.run(
            request_endpoints()
        )

    assert client.closed is True
    assert health_response.status_code == 200
    assert health_response.json() == {"status": "ok"}
    assert database_response.status_code == 200
    assert database_response.json() == {"status": "ok"}
    assert cors_response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert database.ping_calls == 2


def test_database_health_returns_safe_503_when_unavailable() -> None:
    database = FakeDatabase(
        ConnectionFailure("connection failed with a private connection string")
    )
    client = FakeMongoClient(database)
    settings = Settings(
        mongodb_uri="mongodb://localhost:27017",
        mongodb_database="beyond_xi_test",
        beyond_xi_env="test",
    )

    async def request_endpoints() -> tuple[httpx.Response, httpx.Response]:
        application = create_app(settings)
        async with application.router.lifespan_context(application):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=application),
                base_url="http://test",
            ) as test_client:
                health_response = await test_client.get("/api/v1/health")
                database_response = await test_client.get(
                    "/api/v1/health/database"
                )
        return health_response, database_response

    with patch("app.db.mongodb.AsyncMongoClient", return_value=client):
        health_response, database_response = asyncio.run(request_endpoints())

    assert health_response.status_code == 200
    assert database_response.status_code == 503
    assert database_response.json() == {"status": "unavailable"}
    assert "private connection string" not in database_response.text
    assert client.closed is True
    assert database.ping_calls == 2


def test_database_dependency_returns_503_before_initialization() -> None:
    settings = Settings(
        mongodb_uri="mongodb://localhost:27017",
        mongodb_database="beyond_xi_test",
        beyond_xi_env="test",
    )
    application = create_app(settings)

    async def request_without_database() -> httpx.Response:
        async with application.router.lifespan_context(application):
            application.state.mongodb_database = None
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=application),
                base_url="http://test",
            ) as test_client:
                return await test_client.get("/api/v1/health/database")

    client = FakeMongoClient(FakeDatabase())
    with patch("app.db.mongodb.AsyncMongoClient", return_value=client):
        response = asyncio.run(request_without_database())

    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}
