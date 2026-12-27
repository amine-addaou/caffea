"""Tests for production config invariants, log redaction, and PostgreSQL RLS tenant scoping."""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock

import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import Settings
from app.core.errors import TenantContextMissingError
from app.core.logging import REDACTED, sanitize_log_payload
from app.database.session import apply_rls_tenant_scope, tenant_scoped_session


def test_production_rejects_placeholder_secret_and_insecure_cookies() -> None:
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(
            app_env="production",
            secret_key=SecretStr("CHANGE_ME_MIN_64_CHAR_RANDOM_SECRET"),
            session_cookie_secure=True,
            database_url="postgresql+asyncpg://app_runtime:realpass@db.internal:5432/prod",
        )

    with pytest.raises(ValidationError, match="SESSION_COOKIE_SECURE"):
        Settings(
            app_env="production",
            secret_key=SecretStr("a" * 48),
            session_cookie_secure=False,
            database_url="postgresql+asyncpg://app_runtime:realpass@db.internal:5432/prod",
        )

    with pytest.raises(ValidationError, match="Wildcard CORS"):
        Settings(
            app_env="production",
            secret_key=SecretStr("a" * 48),
            session_cookie_secure=True,
            backend_cors_origins=["*"],
            database_url="postgresql+asyncpg://app_runtime:realpass@db.internal:5432/prod",
        )


def test_production_hides_openapi_docs() -> None:
    prod = Settings(
        app_env="production",
        secret_key=SecretStr("b" * 48),
        session_cookie_secure=True,
        backend_cors_origins=["https://app.aicafeintelligence.ma"],
        database_url="postgresql+asyncpg://app_runtime:realpass@db.internal:5432/prod",
    )
    assert prod.expose_openapi is False
    assert prod.is_production is True
    assert "realpass" not in repr(prod)
    assert "[REDACTED]@" in repr(prod)

    preview = Settings(app_env="preview")
    assert preview.expose_openapi is False


def test_log_sanitizer_redacts_nested_secrets() -> None:
    payload = {
        "user": "owner@cafe.ma",
        "password": "secret-value",
        "headers": {
            "Authorization": "Bearer abc",
            "X-Vision-Edge-Token": "vis_secret_123",
            "X-Request-ID": "req-1",
        },
        "nested": [
            {"api_key": "sk-123", "safe": "ok"},
            {"error": "failed connecting to postgresql+asyncpg://app_runtime:supersecret@db:5432/db"},
        ],
    }
    cleaned = sanitize_log_payload(payload)
    assert cleaned["user"] == "owner@cafe.ma"
    assert cleaned["password"] == REDACTED
    assert cleaned["headers"]["Authorization"] == REDACTED
    assert cleaned["headers"]["X-Vision-Edge-Token"] == REDACTED
    assert cleaned["headers"]["X-Request-ID"] == "req-1"
    assert cleaned["nested"][0]["api_key"] == REDACTED
    assert cleaned["nested"][0]["safe"] == "ok"
    assert "supersecret" not in cleaned["nested"][1]["error"]
    assert "[REDACTED]@" in cleaned["nested"][1]["error"]


async def test_tenant_scoped_session_refuses_missing_org_id() -> None:
    with pytest.raises(TenantContextMissingError):
        async with tenant_scoped_session(None):
            pass


async def test_apply_rls_tenant_scope_executes_transaction_local_set_config() -> None:
    org_id = uuid.uuid4()
    fake_session = AsyncMock()
    await apply_rls_tenant_scope(fake_session, org_id)

    fake_session.execute.assert_awaited_once()
    stmt, params = fake_session.execute.call_args.args
    assert "set_config('app.current_org_id', :org_id, true)" in str(stmt)
    assert params == {"org_id": str(org_id)}
