"""PostgreSQL smoke tests for scheduler discovery and imported sales."""

from __future__ import annotations

import asyncio
import os
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import text, update

from app.database.session import db_session, tenant_scoped_session
from app.integrations.pos_csv import POS_CSV_HEADER
from app.models.automation import AutomationExecution, Notification
from app.services.automation_service import run_scheduled_automation_tick

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_PG_TESTS") != "1",
    reason="Set RUN_PG_TESTS=1 with an isolated live PostgreSQL database.",
)


async def _register_cafe(
    client: AsyncClient, *, phone_number: str | None = None
) -> tuple[dict[str, str], UUID, str, str]:
    credentials = {
        "email": f"ilyas-test-{secrets.token_hex(6)}@cafe-test.ma",
        "password": "LocalSmokeOnly!2026",
    }
    register = await client.post(
        "/api/v1/auth/register",
        json={**credentials, "full_name": "Local Test Owner", "phone_number": phone_number},
    )
    assert register.status_code == 201, register.text
    login = await client.post("/api/v1/auth/login", json=credentials)
    assert login.status_code == 200, login.text
    headers = {"X-CSRF-Token": login.json()["csrf_token"]}
    org = await client.post(
        "/api/v1/organizations",
        json={"name": "Local Test Cafe", "currency": "MAD"},
        headers=headers,
    )
    assert org.status_code == 201, org.text
    branches = await client.get("/api/v1/branches")
    assert branches.status_code == 200
    return headers, UUID(org.json()["id"]), org.json()["slug"], branches.json()[0]["id"]


async def test_scheduler_discovers_cafe_without_global_runtime_table_access(
    api_client: AsyncClient,
) -> None:
    _, org_id, _, _ = await _register_cafe(api_client)
    query = text("SELECT id FROM public.organizations WHERE id = :org_id")
    async with db_session() as db:
        unscoped = await db.scalar(query, {"org_id": org_id})
        discovered = await db.scalar(
            text(
                "SELECT organization_id FROM public.list_active_automation_tenants() "
                "WHERE organization_id = :org_id"
            ),
            {"org_id": org_id},
        )
        still_unscoped = await db.scalar(query, {"org_id": org_id})
        await db.execute(text("SELECT set_config('app.scheduler_discovery', 'on', true)"))
        with_forged_setting = await db.scalar(query, {"org_id": org_id})
    assert unscoped is None and still_unscoped is None and with_forged_setting is None
    assert discovered == org_id


async def test_reservation_hook_and_concurrent_pos_import_on_postgresql(
    api_client: AsyncClient,
) -> None:
    headers, _, slug, branch_id = await _register_cafe(api_client)
    workflow = await api_client.post(
        "/api/v1/automations/workflows",
        json={
            "name": "Reservation Smoke",
            "trigger_type": "new_reservation",
            "action_type": "notify_owner",
        },
        headers=headers,
    )
    assert workflow.status_code == 201, workflow.text
    reserved = await api_client.post(
        f"/api/v1/public/reservations/{slug}",
        json={
            "customer_name": "Local Test Guest",
            "customer_phone": "+212600000000",
            "party_size": 2,
            "reserved_for": "2030-12-01T12:00:00+01:00",
        },
    )
    assert reserved.status_code == 201, reserved.text
    executions = await api_client.get(
        "/api/v1/automations/executions", params={"workflow_id": workflow.json()["id"]}
    )
    assert executions.status_code == 200
    assert [row["status"] for row in executions.json()] == ["completed"]

    content = (
        ",".join(POS_CSV_HEADER)
        + "\ntest-ticket,1,2020-01-01T14:00:00+01:00,MAD,cash,paid,dine_in,Coffee,1,10,2,12\n"
    ).encode()

    async def import_sale() -> tuple[int, int]:
        response = await api_client.post(
            "/api/v1/pos/sales/import",
            headers=headers,
            data={"branch_id": branch_id, "register_ref": "test-register", "dry_run": "false"},
            files={"file": ("sales.csv", content, "text/csv")},
        )
        assert response.status_code == 200, response.text
        return response.json()["imported"], response.json()["duplicates"]

    assert sorted(await asyncio.gather(import_sale(), import_sale())) == [(0, 1), (1, 0)]
    orders = await api_client.get("/api/v1/orders")
    assert orders.status_code == 200
    assert len(orders.json()) == 1
    assert orders.json()[0]["total_amount"] == "12.00"
    assert orders.json()[0]["payment_status"] == "paid"


async def test_daily_briefing_and_digest_are_delivered_once(api_client: AsyncClient) -> None:
    headers, org_id, _, _ = await _register_cafe(api_client)
    preferences = await api_client.put(
        "/api/v1/notifications/preferences",
        json={"frequency": "hourly_digest"},
        headers=headers,
    )
    assert preferences.status_code == 200, preferences.text
    notification = await api_client.post(
        "/api/v1/notifications/dispatch",
        json={"title": "Old stock alert", "body": "Check the local test stock."},
        headers=headers,
    )
    assert notification.status_code == 201, notification.text
    assert notification.json()["delivery_status"] == "pending_digest"
    async with tenant_scoped_session(org_id) as db:
        await db.execute(
            update(Notification)
            .where(Notification.id == UUID(notification.json()["id"]))
            .values(created_at=datetime.now(UTC) - timedelta(hours=2))
        )
    workflow = await api_client.post(
        "/api/v1/automations/workflows",
        json={
            "name": "Daily Briefing Smoke",
            "trigger_type": "scheduled",
            "action_type": "notify_owner",
            "action_config": {"local_time": "00:00"},
        },
        headers=headers,
    )
    assert workflow.status_code == 201, workflow.text
    await run_scheduled_automation_tick()
    await run_scheduled_automation_tick()

    executions = await api_client.get(
        "/api/v1/automations/executions", params={"workflow_id": workflow.json()["id"]}
    )
    assert executions.status_code == 200
    assert [row["status"] for row in executions.json()] == ["completed"]
    inbox = await api_client.get("/api/v1/notifications")
    assert inbox.status_code == 200
    digests = [item for item in inbox.json() if item["title"] == "Récapitulatif des alertes (1)"]
    assert len(digests) == 1 and "Old stock alert" in digests[0]["body"]


async def test_concurrent_attempts_retry_one_failed_execution(api_client: AsyncClient) -> None:
    headers, org_id, _, branch_id = await _register_cafe(api_client)
    workflow = await api_client.post(
        "/api/v1/automations/workflows",
        json={
            "name": "Retry Smoke",
            "branch_id": branch_id,
            "trigger_type": "maintenance_due",
            "action_type": "create_task",
        },
        headers=headers,
    )
    assert workflow.status_code == 201, workflow.text
    async with tenant_scoped_session(org_id) as db:
        execution = AutomationExecution(
            organization_id=org_id,
            branch_id=UUID(branch_id),
            workflow_id=UUID(workflow.json()["id"]),
            idempotency_key="local-retry-smoke",
            mode="live",
            status="failed",
            trigger_payload={},
            action_result={"retryable": True},
            attempt_count=1,
        )
        db.add(execution)
        await db.flush()
        execution_id = execution.id

    async def retry() -> Response:
        return await api_client.post(
            f"/api/v1/automations/executions/{execution_id}/retry",
            json={"expected_attempt_count": 1},
            headers=headers,
        )

    responses = await asyncio.gather(retry(), retry())
    assert sorted(response.status_code for response in responses) == [200, 409]
    completed = next(response.json() for response in responses if response.status_code == 200)
    assert completed["status"] == "completed"
    assert completed["attempt_count"] == 2
    assert completed["idempotency_key"] == "local-retry-smoke"
