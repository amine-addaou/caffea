"""Shared pytest fixtures for backend unit and ASGI integration tests."""

from __future__ import annotations

from collections.abc import AsyncGenerator

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr

from app.core.config import Settings
from app.main import create_app


@pytest.fixture()
def test_settings() -> Settings:
    return Settings(
        app_env="test",
        secret_key=SecretStr("test-only-non-production-secret-key-at-least-40-chars"),
        session_cookie_secure=False,
        backend_cors_origins=["http://localhost:3000"],
        allowed_hosts=["testserver", "localhost", "127.0.0.1"],
    )


@pytest.fixture()
async def api_client(test_settings: Settings) -> AsyncGenerator[AsyncClient, None]:
    app = create_app(test_settings)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client
