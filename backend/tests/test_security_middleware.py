"""Tests for OWASP security headers, request correlation IDs, body limits, and safe errors."""

from __future__ import annotations

from fastapi import APIRouter
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr

from app.core.config import Settings
from app.core.errors import ForbiddenError
from app.main import create_app


async def test_security_headers_attached_to_api_responses(api_client: AsyncClient) -> None:
    response = await api_client.get("/api/v1/health/live", headers={"X-Request-ID": "trace-42"})
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "trace-42"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Cross-Origin-Opener-Policy"] == "same-origin"


async def test_payload_size_limit_returns_413() -> None:
    settings = Settings(
        app_env="test",
        secret_key=SecretStr("x" * 48),
        max_request_body_bytes=1024,
        allowed_hosts=["testserver"],
    )
    app = create_app(settings)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.post(
            "/api/v1/health/live",
            content=b"0" * 2048,
            headers={"Content-Length": "2048"},
        )
    assert response.status_code == 413
    assert response.json()["code"] == "payload_too_large"


async def test_domain_and_unhandled_errors_never_leak_tracebacks() -> None:
    settings = Settings(
        app_env="test",
        secret_key=SecretStr("x" * 48),
        allowed_hosts=["testserver"],
    )
    app = create_app(settings)
    test_router = APIRouter()

    @test_router.get("/api/v1/_test/forbidden")
    async def _forbidden() -> None:
        raise ForbiddenError("Cross-tenant access denied.")

    @test_router.get("/api/v1/_test/crash")
    async def _crash() -> None:
        raise RuntimeError("secret internal sql string")

    app.include_router(test_router)

    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://testserver",
    ) as client:
        r_forbidden = await client.get("/api/v1/_test/forbidden")
        assert r_forbidden.status_code == 403
        assert r_forbidden.headers["content-type"].startswith("application/problem+json")
        assert r_forbidden.json()["code"] == "permission_denied"

        r_crash = await client.get("/api/v1/_test/crash")
        assert r_crash.status_code == 500
        assert "secret internal sql string" not in r_crash.text
        assert r_crash.json()["code"] == "internal_server_error"
