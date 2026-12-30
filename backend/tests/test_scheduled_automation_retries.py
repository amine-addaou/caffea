"""Focused tests for local briefings and the automated execution retry ledger."""

from __future__ import annotations

from contextlib import nullcontext
from datetime import UTC, datetime, time, timedelta, tzinfo
from typing import Self
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from sqlalchemy import create_mock_engine
from sqlalchemy.sql import ClauseElement

from app.models.automation import AutomationExecution, AutomationWorkflow
from app.services import automation_service


@pytest.mark.parametrize(("month", "expected_hour"), [(1, 8), (3, 7)])
async def test_scheduler_uses_casablanca_local_time(
    monkeypatch: pytest.MonkeyPatch, month: int, expected_hour: int
) -> None:
    now = datetime(2026, month, 1, 7, 15, tzinfo=UTC)

    class FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> Self:
            return cls.fromtimestamp(now.timestamp(), tz or UTC)

    tenant_query = Mock()
    organization_id, owner_id = uuid4(), uuid4()
    tenant_query.all.return_value = [(organization_id, owner_id, "Africa/Casablanca")]
    empty_query = Mock()
    empty_query.scalars.return_value.all.return_value = []
    tenant_db = Mock(execute=AsyncMock(return_value=empty_query))
    discovery_db = Mock(execute=AsyncMock(return_value=tenant_query))
    monkeypatch.setattr(automation_service, "datetime", FrozenDatetime)
    monkeypatch.setattr(automation_service, "db_session", lambda: nullcontext(discovery_db))
    monkeypatch.setattr(
        automation_service, "tenant_scoped_session", lambda *args, **kw: nullcontext(tenant_db)
    )
    emit = AsyncMock(return_value=0)
    monkeypatch.setattr(automation_service, "emit_business_event", emit)
    monkeypatch.setattr(
        automation_service, "_process_failed_executions", AsyncMock(return_value=(0, 0))
    )
    monkeypatch.setattr(
        automation_service, "_deliver_notification_digests", AsyncMock(return_value=0)
    )
    monkeypatch.setattr(
        "app.ai.anomalies.scan_organization", AsyncMock(return_value=Mock(already_scanned=True))
    )

    await automation_service.run_scheduled_automation_tick()

    scheduled_call = next(
        call for call in emit.await_args_list if call.kwargs["trigger_type"] == "scheduled"
    )
    assert scheduled_call.kwargs["scheduled_local_time"] == time(expected_hour, 15)
    assert scheduled_call.kwargs["idempotency_key"] == f"daily:2026-{month:02d}-01"
    assert automation_service._briefing_time(AutomationWorkflow(action_config={})) == time(8)
    assert automation_service._briefing_time(
        AutomationWorkflow(action_config={"local_time": "09:30"})
    ) == time(9, 30)


@pytest.mark.parametrize(
    ("local_time", "already_executed", "expected"),
    [(time(7, 59), False, 0), (time(8, 15), False, 1), (time(8, 30), True, 0)],
)
async def test_daily_briefing_is_due_once(
    monkeypatch: pytest.MonkeyPatch, local_time: time, already_executed: bool, expected: int
) -> None:
    organization_id, owner_id, workflow_id = uuid4(), uuid4(), uuid4()
    workflow = AutomationWorkflow(
        id=workflow_id, action_config={}, conditions={}, requires_approval=False
    )
    workflows = Mock()
    workflows.scalars.return_value.all.return_value = [workflow]
    duplicate = Mock()
    duplicate.scalar_one_or_none.return_value = uuid4() if already_executed else None
    db = Mock(execute=AsyncMock(side_effect=[workflows, duplicate]), flush=AsyncMock())
    attempt = AsyncMock()
    monkeypatch.setattr(automation_service, "_attempt_automated_execution", attempt)

    count = await automation_service.emit_business_event(
        db,
        organization_id=organization_id,
        actor_user_id=owner_id,
        trigger_type="scheduled",
        idempotency_key="daily:2026-01-01",
        trigger_payload={"date": "2026-01-01"},
        scheduled_local_time=local_time,
    )

    assert count == attempt.await_count == expected
    if expected:
        execution = attempt.await_args_list[0].kwargs["execution"]
        assert execution.idempotency_key == f"{workflow_id.hex[:12]}:daily:2026-01-01"


@pytest.mark.parametrize(
    ("channel", "retryable"), [("in_app", True), ("email", False), ("whatsapp_business", False)]
)
async def test_failed_attempt_records_backoff_only_for_transactional_actions(
    monkeypatch: pytest.MonkeyPatch, channel: str, retryable: bool
) -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    execution = AutomationExecution(id=uuid4(), attempt_count=2, trigger_payload={})
    workflow = AutomationWorkflow(
        action_type="notify_owner", action_config={"channel": channel}, requires_approval=False
    )
    db = Mock(begin_nested=lambda: nullcontext())
    principal = automation_service._automation_principal(uuid4(), uuid4())
    monkeypatch.setattr(
        automation_service, "_execute_workflow_action", AsyncMock(side_effect=RuntimeError)
    )

    await automation_service._attempt_automated_execution(
        db, execution=execution, workflow=workflow, principal=principal, now=now
    )

    assert execution.status == "failed"
    assert execution.action_result["retryable"] is retryable
    if retryable:
        assert execution.action_result["retry_after"] == (now + timedelta(minutes=30)).isoformat()
    else:
        assert "retry_after" not in execution.action_result


@pytest.mark.parametrize("succeeds", [True, False])
async def test_retry_reuses_locked_execution_and_alerts_on_exhaustion(
    monkeypatch: pytest.MonkeyPatch, succeeds: bool
) -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    organization_id, owner_id = uuid4(), uuid4()
    execution = AutomationExecution(
        id=uuid4(),
        idempotency_key="existing-key",
        status="failed",
        attempt_count=1,
        action_result={"retryable": True},
        trigger_payload={},
    )
    workflow = AutomationWorkflow(
        max_retries=1, requires_approval=False, action_type="create_task", action_config={}
    )
    selected = Mock()
    selected.all.return_value = [(execution, workflow)]
    execute = AsyncMock(return_value=selected)
    db = Mock(execute=execute, begin_nested=lambda: nullcontext())
    action = AsyncMock(
        return_value={"task_id": str(uuid4())}, side_effect=None if succeeds else RuntimeError
    )
    notify = AsyncMock()
    monkeypatch.setattr(automation_service, "_execute_workflow_action", action)
    monkeypatch.setattr(automation_service, "create_notification_row", notify)

    counts = await automation_service._process_failed_executions(
        db, organization_id=organization_id, owner_user_id=owner_id, now=now
    )

    statement: ClauseElement = execute.await_args_list[0].args[0]
    assert "FOR UPDATE OF automation_executions SKIP LOCKED" in str(
        statement.compile(dialect=create_mock_engine("postgresql://", Mock()).dialect)
    )
    assert execution.attempt_count == 2
    assert execution.idempotency_key == "existing-key"
    action.assert_awaited_once()
    if succeeds:
        assert counts == (1, 0)
        assert execution.status == "completed"
        notify.assert_not_awaited()
    else:
        assert counts == (1, 1)
        assert execution.status == "failed"
        assert execution.action_result["failure_alerted"] is True
        assert notify.await_args_list[0].kwargs["recipient_user_id"] == owner_id
