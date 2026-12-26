"""Shared pytest fixtures for backend unit and live PostgreSQL 18 integration tests."""

from __future__ import annotations

import os
from collections.abc import AsyncGenerator

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr

from app.api.dependencies import reset_rate_limiter
from app.core.config import Settings, get_settings
from app.database.session import dispose_engine
from app.main import create_app


@pytest.fixture()
def test_settings() -> Settings:
    db_url = os.environ.get(
        "DATABASE_URL",
        "postgresql+asyncpg://app_runtime:CHANGE_ME_APP_RUNTIME_PASSWORD@127.0.0.1:5432/ai_cafe_intelligence",
    )
    mig_url = os.environ.get(
        "DATABASE_MIGRATION_URL",
        "postgresql+asyncpg://db_migrator:CHANGE_ME_MIGRATOR_PASSWORD@127.0.0.1:5432/ai_cafe_intelligence",
    )
    return Settings(
        _env_file=None,
        app_env="test",
        secret_key=SecretStr("test-only-non-production-secret-key-at-least-40-chars"),
        session_cookie_secure=False,
        database_url=db_url,
        database_migration_url=mig_url,
        backend_cors_origins=["http://localhost:3000"],
        allowed_hosts=["testserver", "localhost", "127.0.0.1"],
    )


@pytest.fixture(autouse=True)
async def _isolate_async_db_pool() -> AsyncGenerator[None, None]:
    """Dispose cached asyncpg engine pools between test event loops."""
    reset_rate_limiter()
    await dispose_engine()
    yield
    await dispose_engine()


@pytest.fixture()
async def api_client(
    test_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> AsyncGenerator[AsyncClient, None]:
    get_settings.cache_clear()
    monkeypatch.setattr("app.core.config.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.database.session.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.dependencies.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.v1.auth.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.v1.employees.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.v1.health.get_settings", lambda: test_settings)

    app = create_app(test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client

    get_settings.cache_clear()
