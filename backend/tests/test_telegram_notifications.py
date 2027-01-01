"""Validate Telegram consent and the three workflow deliveries on isolated PostgreSQL."""

import os
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

import httpx
import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.integrations import telegram_bot
from app.integrations.whatsapp_cloud import SendResult
from app.services import automation_service, whatsapp_delivery_service
from test_ilyas_workflows_live import _register_cafe

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_PG_TESTS") != "1", reason="Requires isolated PostgreSQL."
)


async def test_telegram_link_dispatch_and_revocation(
    api_client: httpx.AsyncClient, test_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    secret = "test-telegram-webhook-secret-for-caffea"
    monkeypatch.setattr(test_settings, "telegram_bot_token", SecretStr("123456:fake_token"))
    monkeypatch.setattr(test_settings, "telegram_bot_username", "CaffeaTestBot")
    monkeypatch.setattr(test_settings, "telegram_webhook_secret", SecretStr(secret))
    monkeypatch.setattr(automation_service, "get_settings", lambda: test_settings)
    headers, org_id, _, _ = await _register_cafe(api_client)
    preferences = await api_client.get("/api/v1/notifications/preferences", headers=headers)
    owner_id = UUID(preferences.json()["user_id"])
    assert preferences.json()["telegram_linked"] is False

    link = await api_client.post("/api/v1/notifications/telegram/link", headers=headers)
    assert link.status_code == 200
    code = parse_qs(urlsplit(link.json()["url"]).query)["start"][0]
    signed = {"X-Telegram-Bot-Api-Secret-Token": secret}
    update = {"message": {"chat": {"type": "private", "id": 112233}, "text": f"/start {code}"}}
    webhook = "/api/v1/webhooks/telegram"
    assert (await api_client.post(webhook, json=update)).status_code == 403
    assert (await api_client.post(webhook, json=update, headers=signed)).status_code == 200
    preferences = await api_client.get("/api/v1/notifications/preferences", headers=headers)
    assert preferences.json()["telegram_linked"] is True
    assert "telegram_chat_id" not in preferences.json()

    deliveries = []

    def send(_token: str, chat_id: int, message: str) -> SendResult:
        assert chat_id == 112233
        deliveries.append(message)
        return SendResult("accepted", str(len(deliveries)))

    monkeypatch.setattr(telegram_bot, "_send", send)
    cases = (
        ("daily_report", "scheduled", "generate_report", "info"),
        ("critical_stock", "low_inventory", "notify_owner", "critical"),
        ("purchase_approval", "low_inventory", "draft_purchase_order", "warning"),
    )
    for kind, trigger, action, severity in cases:
        created = await api_client.post(
            "/api/v1/automations/workflows",
            headers=headers,
            json={
                "name": kind,
                "trigger_type": trigger,
                "action_type": action,
                "action_config": {
                    "channel": "telegram",
                    "telegram_template": kind,
                    "severity": severity,
                },
            },
        )
        assert created.status_code == 201, created.text
        run = await api_client.post(
            f"/api/v1/automations/workflows/{created.json()['id']}/trigger",
            headers=headers,
            json={"idempotency_key": f"telegram-{kind}"},
        )
        assert run.status_code == 200, run.text

    attempts = await whatsapp_delivery_service.dispatch_queued_whatsapp(
        test_settings,
        organization_id=org_id,
        owner_id=owner_id,
        local_now=datetime.now(UTC),
        channel="telegram",
    )
    assert attempts == 3
    assert len(set(deliveries)) == 3
    inbox = await api_client.get("/api/v1/notifications", headers=headers)
    assert [row["delivery_status"] for row in inbox.json() if row["channel"] == "telegram"] == [
        "accepted"
    ] * 3

    unlink = await api_client.delete("/api/v1/notifications/telegram/link", headers=headers)
    assert unlink.status_code == 200
    assert (await api_client.post(webhook, json=update, headers=signed)).status_code == 200
    preferences = await api_client.get("/api/v1/notifications/preferences", headers=headers)
    assert preferences.json()["telegram_linked"] is False
