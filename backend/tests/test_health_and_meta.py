"""Tests for liveness, readiness, and public platform metadata endpoints."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from httpx import AsyncClient


async def test_liveness_probe_returns_ok(api_client: AsyncClient) -> None:
    response = await api_client.get("/api/v1/health/live")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "AI CAFE INTELLIGENCE"
    assert payload["version"] == "0.1.0"
    assert "X-Request-ID" in response.headers


async def test_readiness_probe_ready_when_db_ok(api_client: AsyncClient) -> None:
    with patch(
        "app.api.v1.health.check_database_health",
        new=AsyncMock(return_value=(True, "connected (role=app_runtime, rls_enforced=true)")),
    ):
        response = await api_client.get("/api/v1/health/ready")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ready"
    assert payload["checks"]["database"]["status"] == "ok"
    assert "rls_enforced=true" in payload["checks"]["database"]["detail"]


async def test_readiness_probe_returns_503_when_db_degraded(api_client: AsyncClient) -> None:
    with patch(
        "app.api.v1.health.check_database_health",
        new=AsyncMock(return_value=(False, "unavailable (ConnectionRefusedError)")),
    ):
        response = await api_client.get("/api/v1/health/ready")

    assert response.status_code == 503
    payload = response.json()
    assert payload["status"] == "not_ready"
    assert payload["checks"]["database"]["status"] == "degraded"


async def test_platform_metadata_exposes_locales_and_author(api_client: AsyncClient) -> None:
    response = await api_client.get("/api/v1/meta")
    assert response.status_code == 200
    payload = response.json()
    assert payload["author"] == "Amine ADDAOU"
    assert payload["camera_required"] is False
    assert payload["default_locale"] == "fr"
    assert payload["default_currency"] == "MAD"

    locale_directions = {item["code"]: item["direction"] for item in payload["locales"]}
    assert locale_directions == {
        "fr": "ltr",
        "en": "ltr",
        "ar": "rtl",
        "ary": "rtl",
    }
