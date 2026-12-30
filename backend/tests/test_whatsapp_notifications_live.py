"""Exercise WhatsApp workflows on PostgreSQL with simulated Meta responses."""

from __future__ import annotations

import hmac
import json
import os
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import UUID

import httpx
import pytest
from pydantic import SecretStr

from app.core.config import Settings, get_settings
from app.main import create_app
from app.services import automation_service, whatsapp_delivery_service
from test_ilyas_workflows_live import _register_cafe

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_PG_TESTS") != "1",
    reason="Set RUN_PG_TESTS=1 with an isolated live PostgreSQL database.",
)


async def test_three_whatsapp_workflows_are_dispatched_and_marked_delivered(
    api_client: httpx.AsyncClient, test_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = test_settings.model_copy(
        update={
            "whatsapp_business_account_id": "1234",
            "whatsapp_phone_number_id": "5678",
            "whatsapp_access_token": SecretStr("test-access-token"),
            "whatsapp_app_secret": SecretStr("test-app-secret"),
            "whatsapp_verify_token": SecretStr("test-verify-token"),
            "whatsapp_daily_report_template": "daily_report",
            "whatsapp_critical_stock_template": "critical_stock",
            "whatsapp_purchase_approval_template": "purchase_approval",
        }
    )
    monkeypatch.setattr(automation_service, "get_settings", lambda: settings)

    statuses = []
    sent_templates = set()

    def meta_response(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "graph.facebook.com"
        assert request.url.path.endswith("/5678/messages")
        payload = json.loads(request.content)
        assert payload["to"] == "212600000000"
        assert payload["template"]["language"] == {"code": "fr"}
        name = payload["template"]["name"]
        assert name not in sent_templates
        sent_templates.add(name)
        message_id = f"wamid.test-{name}"
        statuses.append(
            {
                "id": message_id,
                "status": "delivered",
                "biz_opaque_callback_data": payload["biz_opaque_callback_data"],
            }
        )
        return httpx.Response(200, json={"messages": [{"id": message_id}]})

    def meta_client(*, timeout: float, follow_redirects: bool) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            transport=httpx.MockTransport(meta_response),
            timeout=timeout,
            follow_redirects=follow_redirects,
        )

    monkeypatch.setattr(
        whatsapp_delivery_service, "httpx", SimpleNamespace(AsyncClient=meta_client)
    )

    headers, org_id, _, _ = await _register_cafe(api_client, phone_number="+212600000000")
    preferences = await api_client.put(
        "/api/v1/notifications/preferences",
        headers=headers,
        json={"whatsapp_opt_in": True, "frequency": "realtime", "language": "fr"},
    )
    assert preferences.status_code == 200, preferences.text
    assert preferences.json()["whatsapp_opted_in"] is True
    owner_id = UUID(preferences.json()["user_id"])

    cases = (
        ("daily_report", "scheduled", "generate_report", "info", "completed"),
        ("critical_stock", "low_inventory", "notify_owner", "critical", "completed"),
        (
            "purchase_approval",
            "low_inventory",
            "draft_purchase_order",
            "warning",
            "pending_approval",
        ),
    )
    for kind, trigger, action, severity, expected_status in cases:
        workflow = await api_client.post(
            "/api/v1/automations/workflows",
            headers=headers,
            json={
                "name": kind,
                "trigger_type": trigger,
                "action_type": action,
                "action_config": {
                    "channel": "whatsapp_business",
                    "whatsapp_template": kind,
                    "severity": severity,
                },
            },
        )
        assert workflow.status_code == 201, workflow.text
        run = await api_client.post(
            f"/api/v1/automations/workflows/{workflow.json()['id']}/trigger",
            headers=headers,
            json={"idempotency_key": f"whatsapp-{kind}"},
        )
        assert run.status_code == 200, run.text
        assert run.json()["status"] == expected_status

    attempts = await whatsapp_delivery_service.dispatch_queued_whatsapp(
        settings, organization_id=org_id, owner_id=owner_id, local_now=datetime.now(UTC)
    )
    assert attempts == 3
    assert sent_templates == {case[0] for case in cases}

    webhook_app = create_app(settings)
    webhook_app.dependency_overrides[get_settings] = lambda: settings
    body = json.dumps(
        {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "id": "1234",
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "metadata": {"phone_number_id": "5678"},
                                "statuses": statuses,
                            },
                        }
                    ],
                }
            ],
        }
    ).encode()
    signature = "sha256=" + hmac.digest(b"test-app-secret", body, "sha256").hex()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=webhook_app), base_url="http://testserver"
    ) as webhook:
        callback = await webhook.post(
            "/api/v1/webhooks/whatsapp", content=body, headers={"X-Hub-Signature-256": signature}
        )
    assert callback.status_code == 200, callback.text

    inbox = await api_client.get("/api/v1/notifications")
    assert inbox.status_code == 200, inbox.text
    whatsapp_statuses = [
        item["delivery_status"] for item in inbox.json() if item["channel"] == "whatsapp_business"
    ]
    assert whatsapp_statuses == ["delivered"] * 3
