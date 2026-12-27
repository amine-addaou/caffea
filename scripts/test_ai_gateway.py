#!/usr/bin/env python3
"""Verify the configured AI Gateway (OpenRouter / Gemini / deterministic fallback).

Usage (from the repository root or backend/):
    python scripts/test_ai_gateway.py

Reads the same environment as the FastAPI backend (.env in cwd or parent).
Never prints API keys. Exits 0 when the configured external provider answers,
1 when the gateway falls back to deterministic_local.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.ai.gateway import GatewaySynthesisRequest, synthesize_via_gateway  # noqa: E402
from app.core.config import Settings  # noqa: E402


async def _check_openrouter_key(settings: Settings) -> None:
    if settings.ai_gateway_provider != "openai_compatible":
        return
    key_obj = settings.ai_gateway_api_key
    key = key_obj.get_secret_value().strip() if key_obj is not None else ""
    base_url = (settings.ai_gateway_base_url or "").rstrip("/")
    if not key or "openrouter.ai" not in base_url:
        return
    try:
        async with httpx.AsyncClient(timeout=settings.ai_request_timeout_seconds) as client:
            resp = await client.get(
                f"{base_url}/auth/key",
                headers={"Authorization": f"Bearer {key}"},
            )
        print(f"openrouter_auth_status={resp.status_code}")
        if resp.status_code == 200:
            data = resp.json().get("data", {})
            print(
                f"openrouter_key_label={data.get('label')} "
                f"limit={data.get('limit')} usage={data.get('usage')}"
            )
    except Exception as exc:
        print(f"openrouter_auth_check_error={type(exc).__name__}")


async def _main() -> int:
    settings = Settings()
    if settings.ai_gateway_provider == "gemini":
        key_obj = settings.gemini_api_key or settings.ai_gateway_api_key
    else:
        key_obj = settings.ai_gateway_api_key
    key_len = len(key_obj.get_secret_value().strip()) if key_obj is not None else 0
    print(
        f"ai_gateway_provider={settings.ai_gateway_provider} "
        f"base_url={settings.ai_gateway_base_url or '-'} "
        f"model={settings.ai_gateway_model} key_len={key_len}"
    )
    await _check_openrouter_key(settings)

    request = GatewaySynthesisRequest(
        user_message="Give me a short status update for the cafe.",
        agent_name="owner_assistant",
        locale="fr",
        currency="MAD",
        facts={"summary": "Cafe operations normal", "sales_today": "1200 MAD"},
        denied_permissions=[],
        security_flags=[],
    )
    result = await synthesize_via_gateway(request, settings=settings)
    print(f"provider_name={result.provider_name}")
    print(f"model_name={result.model_name}")
    print(f"fallback_used={result.fallback_used}")
    print(f"latency_ms={result.latency_ms}")
    preview = result.content[:240].replace("\n", " ")
    print(f"content_preview={preview.encode('ascii', 'replace').decode('ascii')}")

    configured = settings.ai_gateway_provider
    if configured == "deterministic_local":
        print("status=ok deterministic_local")
        return 0
    if result.provider_name == configured and not result.fallback_used:
        print("status=ok external_ai_provider_active")
        return 0
    print("status=fallback deterministic_local active (configure a valid AI key)")
    return 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_main()))
