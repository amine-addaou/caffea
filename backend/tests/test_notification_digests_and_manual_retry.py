"""Focused tests for notification digests and manual recovery of failed executions."""

from contextlib import nullcontext
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_mock_engine
from sqlalchemy.sql import ClauseElement

from app.api import dependencies
from app.api.v1.automations import router
from app.core.errors import AppError, ForbiddenError, register_exception_handlers
from app.models.automation import AutomationExecution, AutomationWorkflow, Notification
from app.services import automation_service as svc


@pytest.mark.parametrize(
    ("severity", "opted_out", "expected"),
    [
        ("info", False, "pending_digest"),
        ("info", True, "suppressed_opted_out"),
        ("critical", True, "delivered"),
    ],
)
async def test_notification_queue_preserves_critical_delivery(
    monkeypatch: pytest.MonkeyPatch, severity: str, opted_out: bool, expected: str
) -> None:
    pref = SimpleNamespace(
        frequency="hourly_digest",
        quiet_hours_start="00:00",
        quiet_hours_end="23:59",
        opted_out=opted_out,
        min_severity="info",
        language="fr",
        categories=["sales"],
    )
    monkeypatch.setattr(svc, "_get_or_create_pref", AsyncMock(return_value=pref))
    db = Mock(flush=AsyncMock())

    notification = await svc.create_notification_row(
        db,
        organization_id=uuid4(),
        recipient_user_id=uuid4(),
        branch_id=None,
        category="sales",
        severity=severity,
        channel="in_app",
        title="Stock",
        body="Niveau de stock bas",
        is_confidential=False,
        resource_route=None,
    )

    assert notification.delivery_status == expected


@pytest.mark.parametrize("frequency", ["hourly_digest", "daily_digest"])
async def test_digest_waits_for_quiet_hours_and_locks_recipient(frequency: str) -> None:
    organization_id, recipient_id = uuid4(), uuid4()
    pref = SimpleNamespace(
        user_id=recipient_id,
        language="fr",
        frequency=frequency,
        quiet_hours_start="22:00",
        quiet_hours_end="07:00",
        opted_out=False,
        min_severity="info",
        categories=["sales"],
    )
    membership = SimpleNamespace(branch_scopes=[], all_branches=True)
    result = Mock()
    result.all.return_value = [(pref, membership)]
    queued = [
        Notification(
            title=f"Alerte {index}",
            body="Détail",
            severity="warning",
            category="sales",
            delivery_status=svc.DIGEST_PENDING,
        )
        for index in range(2)
    ]
    notifications = Mock()
    notifications.all.return_value = queued
    execute = AsyncMock(return_value=result)
    db = Mock(
        execute=execute,
        get=AsyncMock(return_value=None),
        scalars=AsyncMock(return_value=notifications),
        flush=AsyncMock(),
    )

    async def deliver(hour: int, minute: int) -> int:
        return await svc._deliver_notification_digests(
            db,
            organization_id=organization_id,
            local_now=datetime(2026, 1, 2, hour, minute, tzinfo=UTC),
        )

    assert await deliver(6, 59) == 0
    db.add.assert_not_called()
    assert await deliver(7, 0) == 1
    digest = db.add.call_args.args[0]
    assert digest.recipient_user_id == recipient_id
    assert digest.channel == "in_app"
    assert digest.title == "Récapitulatif des alertes (2)"
    assert all(row.delivery_status == "included_in_digest" for row in queued)
    statement: ClauseElement = execute.await_args_list[-1].args[0]
    assert "FOR UPDATE OF notification_preferences SKIP LOCKED" in str(
        statement.compile(dialect=create_mock_engine("postgresql://", Mock()).dialect)
    )
    db.get.return_value = digest
    assert await deliver(7, 15) == 0
    db.add.assert_called_once()
    assert db.get.await_args.args[1] == digest.id


async def test_manual_retry_checks_scope_and_version_under_execution_lock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    org_id, user_id, workflow_id, branch_id = (uuid4() for _ in range(4))
    now = datetime.now(UTC)
    execution = AutomationExecution(
        id=uuid4(),
        organization_id=org_id,
        workflow_id=workflow_id,
        branch_id=branch_id,
        idempotency_key="existing-key",
        mode="live",
        status="failed",
        conditions_matched=True,
        trigger_payload={},
        attempt_count=2,
        action_result={"retryable": True},
        created_at=now,
    )
    workflow = AutomationWorkflow(
        id=workflow_id,
        branch_id=branch_id,
        status="active",
        action_type="create_task",
        action_config={},
        requires_approval=False,
    )
    selected = Mock()
    selected.one_or_none.return_value = (execution, workflow)
    execute = AsyncMock(return_value=selected)
    db = Mock(execute=execute, begin_nested=lambda: nullcontext())
    monkeypatch.setattr(svc, "tenant_scoped_session", lambda *args, **kw: nullcontext(db))
    action = AsyncMock(return_value={"task_id": str(uuid4())})
    monkeypatch.setattr(svc, "_execute_workflow_action", action)
    monkeypatch.setattr(svc, "record_audit_event", AsyncMock())
    scoped = svc._automation_principal(org_id, user_id)
    principal = replace(scoped, all_branches=False)

    with pytest.raises(ForbiddenError):
        await svc.retry_execution(execution.id, expected_attempt_count=2, principal=principal)
    with pytest.raises(AppError, match="Another attempt"):
        await svc.retry_execution(execution.id, expected_attempt_count=1, principal=scoped)
    execution.action_result = {"retryable": False}
    with pytest.raises(AppError, match="safely replayed"):
        await svc.retry_execution(execution.id, expected_attempt_count=2, principal=scoped)
    action.assert_not_awaited()

    execution.action_result = {"retryable": True}
    response = await svc.retry_execution(execution.id, expected_attempt_count=2, principal=scoped)
    assert response.status == "completed"
    assert response.attempt_count == 3
    assert response.idempotency_key == "existing-key"
    statement: ClauseElement = execute.await_args_list[-1].args[0]
    assert "FOR UPDATE OF automation_executions" in str(
        statement.compile(dialect=create_mock_engine("postgresql://", Mock()).dialect)
    )
    action.assert_awaited_once()


async def test_retry_route_requires_automation_manage(monkeypatch: pytest.MonkeyPatch) -> None:
    app = FastAPI()
    app.include_router(router)
    register_exception_handlers(app)
    principal = replace(svc._automation_principal(uuid4(), uuid4()), permissions=frozenset())
    app.dependency_overrides[dependencies.require_org_principal] = lambda: principal
    monkeypatch.setattr(dependencies, "db_session", lambda **kwargs: nullcontext(Mock()))
    monkeypatch.setattr(dependencies, "record_audit_event", AsyncMock())
    retry = AsyncMock()
    monkeypatch.setattr(svc, "retry_execution", retry)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.post(
            f"/automations/executions/{uuid4()}/retry", json={"expected_attempt_count": 1}
        )

    assert response.status_code == 403
    assert "automation.manage" in response.json()["detail"]
    retry.assert_not_awaited()
