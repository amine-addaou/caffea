"""WhatsApp Cloud transport, consent checks and replay-safe webhook updates."""

import hmac
import json
from contextlib import nullcontext
from datetime import UTC, datetime
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from pydantic import SecretStr
from sqlalchemy import create_mock_engine
from sqlalchemy.sql import ClauseElement

from app.api.v1 import whatsapp
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.integrations import whatsapp_cloud as cloud
from app.models.automation import (
    AutomationExecution,
    AutomationWorkflow,
    Notification,
    NotificationPreference,
)
from app.services import analytics_service
from app.services import automation_service as workflows
from app.services import whatsapp_delivery_service as delivery


@pytest.fixture()
def whatsapp_settings() -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        whatsapp_business_account_id="1234",
        whatsapp_phone_number_id="5678",
        whatsapp_access_token=SecretStr("test-access-token"),
        whatsapp_app_secret=SecretStr("test-app-secret"),
        whatsapp_verify_token=SecretStr("test-verify-token"),
        whatsapp_daily_report_template="daily_report",
    )


@pytest.mark.parametrize(
    ("scenario", "expected"),
    [("accepted", "accepted"), ("denied", "failed"), ("timeout", "delivery_unknown")],
)
async def test_template_transport_does_not_retry(
    whatsapp_settings: Settings, scenario: str, expected: str
) -> None:
    org_id, notification_id = uuid4(), uuid4()
    calls = 0

    def handle(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        assert request.url.host == "graph.facebook.com"
        assert request.url.path.endswith("/5678/messages")
        assert request.headers["Authorization"] == "Bearer test-access-token"
        assert json.loads(request.content) == {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": "212600000000",
            "type": "template",
            "template": {"name": "daily_report", "language": {"code": "ar"}},
            "biz_opaque_callback_data": f"caffea:{org_id.hex}:{notification_id.hex}",
        }
        if scenario == "timeout":
            raise httpx.ReadTimeout("test timeout")
        if scenario == "denied":
            return httpx.Response(400, json={"error": {"code": 132001}})
        return httpx.Response(200, json={"messages": [{"id": "wamid.fake"}]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        result = await cloud.send_template(
            client,
            whatsapp_settings,
            phone="+212600000000",
            name="daily_report",
            locale="ary",
            organization_id=org_id,
            notification_id=notification_id,
        )
    assert result.status == expected
    assert result.message_id == ("wamid.fake" if expected == "accepted" else None)
    assert calls == 1


async def test_webhook_authenticates_raw_payload_and_checks_sender(
    monkeypatch: pytest.MonkeyPatch, whatsapp_settings: Settings
) -> None:
    org_id, notification_id = uuid4(), uuid4()
    callback = f"caffea:{org_id.hex}:{notification_id.hex}"
    metadata = {"phone_number_id": "5678"}
    payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "1234",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "metadata": metadata,
                            "statuses": [
                                {
                                    "status": "delivered",
                                    "id": "wamid.fake",
                                    "biz_opaque_callback_data": callback,
                                }
                            ],
                        },
                    }
                ],
            }
        ],
    }
    body = json.dumps(payload).encode()
    signature = "sha256=" + hmac.digest(b"test-app-secret", body, "sha256").hex()
    apply = AsyncMock()
    monkeypatch.setattr(whatsapp, "apply_status_events", apply)
    app = FastAPI()
    app.include_router(whatsapp.router)
    register_exception_handlers(app)
    app.dependency_overrides[get_settings] = lambda: whatsapp_settings
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        verification = await client.get(
            "/webhooks/whatsapp",
            params={
                "hub.mode": "subscribe",
                "hub.verify_token": "test-verify-token",
                "hub.challenge": "4321",
            },
        )
        assert verification.text == "4321"
        invalid = await client.post(
            "/webhooks/whatsapp", content=body + b" ", headers={"X-Hub-Signature-256": signature}
        )
        assert invalid.status_code == 403
        apply.assert_not_awaited()
        valid = await client.post(
            "/webhooks/whatsapp", content=body, headers={"X-Hub-Signature-256": signature}
        )
        assert valid.status_code == 200
    apply.assert_awaited_once_with(
        [cloud.StatusEvent(org_id, notification_id, "wamid.fake", "delivered")]
    )
    metadata["phone_number_id"] = "9999"
    assert cloud.status_events(payload, whatsapp_settings) == []


@pytest.mark.parametrize(
    ("phone", "consented_phone", "opted_out", "expected"),
    [
        ("+212600000000", "+212600000000", False, delivery.DISPATCHING),
        ("+212611111111", "+212600000000", False, "suppressed_whatsapp_consent"),
        ("+212600000000", "+212600000000", True, "suppressed_whatsapp_consent"),
        ("+212600000000", None, False, "suppressed_whatsapp_consent"),
    ],
)
async def test_outbox_rechecks_phone_consent_even_for_critical_notifications(
    monkeypatch: pytest.MonkeyPatch,
    whatsapp_settings: Settings,
    phone: str,
    consented_phone: str | None,
    opted_out: bool,
    expected: str,
) -> None:
    org_id, owner_id = uuid4(), uuid4()
    now = datetime.now(UTC)
    notification = Notification(
        id=uuid4(),
        recipient_user_id=owner_id,
        created_at=now,
        whatsapp_template="daily_report",
        severity="critical",
        category="reports",
    )
    pref = NotificationPreference(
        opted_out=opted_out,
        whatsapp_opt_in_phone=consented_phone,
        channels={"whatsapp_business": True},
        language="fr",
    )
    queue = Mock()
    queue.all.return_value = [notification]
    target = Mock()
    target.one_or_none.return_value = (phone, pref, Mock(all_branches=True), "owner")
    scalars = AsyncMock(return_value=queue)
    db = Mock(execute=AsyncMock(side_effect=[None, target]), scalars=scalars)
    monkeypatch.setattr(delivery, "tenant_scoped_session", lambda *a, **kw: nullcontext(db))
    claims = await delivery._claim_deliveries(
        whatsapp_settings, organization_id=org_id, owner_id=owner_id, local_now=now
    )
    assert notification.delivery_status == expected
    assert bool(claims) == (expected == delivery.DISPATCHING)
    statement: ClauseElement = scalars.await_args_list[0].args[0]
    assert "FOR UPDATE SKIP LOCKED" in str(
        statement.compile(dialect=create_mock_engine("postgresql://", Mock()).dialect)
    )


async def test_repeated_and_out_of_order_webhooks_do_not_regress_delivery(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    org_id, notification_id = uuid4(), uuid4()
    notification = Notification(
        id=notification_id, delivery_status="delivery_unknown", whatsapp_provider_id=None
    )
    db = Mock(scalar=AsyncMock(return_value=notification))
    monkeypatch.setattr(delivery, "tenant_scoped_session", lambda *a, **kw: nullcontext(db))
    await delivery.apply_status_events(
        [
            cloud.StatusEvent(org_id, notification_id, "wamid.fake", state)
            for state in ["delivered", "delivered", "sent", "failed", "read"]
        ]
    )
    await delivery.apply_status_events(
        [cloud.StatusEvent(org_id, notification_id, "wamid.different", "failed")]
    )
    assert notification.delivery_status == "read"
    assert notification.whatsapp_provider_id == "wamid.fake"


async def test_daily_template_is_queued_only_after_report_is_generated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    org_id, user_id, report_id = uuid4(), uuid4(), uuid4()
    workflow = AutomationWorkflow(
        name="Daily report",
        trigger_type="scheduled",
        action_type="generate_report",
        action_config={"channel": "whatsapp_business", "whatsapp_template": "daily_report"},
    )
    db = Mock()
    generate = AsyncMock(return_value=Mock(id=report_id))
    queue = AsyncMock()
    monkeypatch.setattr(analytics_service, "generate_and_persist_report", generate)
    monkeypatch.setattr(workflows, "_queue_whatsapp_owner_template", queue)

    generate.side_effect = RuntimeError
    with pytest.raises(RuntimeError):
        await workflows._execute_workflow_action(
            db,
            workflow=workflow,
            trigger_payload={},
            principal=workflows._automation_principal(org_id, user_id),
        )
    queue.assert_not_awaited()

    generate.side_effect = None
    result = await workflows._execute_workflow_action(
        db,
        workflow=workflow,
        trigger_payload={},
        principal=workflows._automation_principal(org_id, user_id),
    )
    assert result["report_id"] == str(report_id)
    assert generate.await_args_list[-1].kwargs["session"] is db
    queue.assert_awaited_once_with(db, organization_id=org_id, branch_id=None, kind="daily_report")


async def test_purchase_template_follows_pending_approval_configuration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    notification_queue = AsyncMock()
    monkeypatch.setattr(workflows, "_queue_whatsapp_owner_template", notification_queue)
    org_id, branch_id = uuid4(), uuid4()
    db = Mock()
    workflow = AutomationWorkflow(
        trigger_type="low_inventory",
        action_type="draft_purchase_order",
        action_config={"channel": "whatsapp_business", "whatsapp_template": "purchase_approval"},
        requires_approval=True,
    )
    execution = AutomationExecution(organization_id=org_id, branch_id=branch_id)
    await workflows._queue_whatsapp_purchase_approval(db, workflow=workflow, execution=execution)
    notification_queue.assert_awaited_once_with(
        db, organization_id=org_id, branch_id=branch_id, kind="purchase_approval"
    )
    workflow.trigger_type = "scheduled"
    await workflows._queue_whatsapp_purchase_approval(db, workflow=workflow, execution=execution)
    notification_queue.assert_awaited_once()
