"""Live PG 18 tests for Phase 9 idempotent automations, approvals & notifications."""

from __future__ import annotations

import os
import secrets
import uuid
from asyncio import gather
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import select

from app.ai.anomalies import SCAN_ACTION, scan_organization
from app.core.config import Settings
from app.database.session import db_session, tenant_scoped_session
from app.main import create_app
from app.models.audit import AuditLog
from app.models.inventory import (
    InventoryItem,
    PurchaseOrder,
    PurchaseOrderItem,
    StockMovement,
    Supplier,
    SupplierCatalogueItem,
)
from app.models.operations import Order, OrderItem, Product
from app.models.tenant import Organization
from app.models.workforce_equipment import EquipmentAsset, MaintenanceRecord

requires_live_pg = pytest.mark.skipif(
    os.environ.get("RUN_PG_TESTS") != "1",
    reason="Set RUN_PG_TESTS=1 with live PostgreSQL 18 to execute Phase 9 tests.",
)


async def _register_cafe(client: AsyncClient, *, name: str, org_name: str) -> tuple[str, str, str]:
    email = f"auto.{secrets.token_hex(6)}@cafe-auto.ma"
    password = "AutoStrongPass!2026"
    assert (
        await client.post(
            "/api/v1/auth/register",
            json={"full_name": name, "email": email, "password": password},
        )
    ).status_code == 201
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    csrf = str(login.json()["csrf_token"])
    me = (await client.get("/api/v1/auth/me")).json()
    assert (
        await client.post(
            "/api/v1/organizations",
            json={"name": org_name, "currency": "MAD"},
            headers={"X-CSRF-Token": csrf},
        )
    ).status_code == 201
    branch_id = str((await client.get("/api/v1/branches")).json()[0]["id"])
    return csrf, branch_id, str(me["user"]["id"])


@requires_live_pg
@pytest.mark.parametrize("via_scheduler", [False, True], ids=["manual", "scheduled"])
async def test_daily_anomaly_scan_with_local_ledgers(
    api_client: AsyncClient, test_settings: Settings, via_scheduler: bool,
) -> None:
    csrf, branch, user = await _register_cafe(
        api_client, name="Anomaly Owner", org_name="Anomaly Local Test"
    )
    me = (await api_client.get("/api/v1/auth/me")).json()
    tenant_id = uuid.UUID(me["active_organization_id"])
    branch_id, user_id = uuid.UUID(branch), uuid.UUID(user)
    clock = datetime.now(UTC) if via_scheduler else datetime(2026, 12, 23, 12, tzinfo=UTC)
    before = clock - timedelta(days=10)
    after = clock - timedelta(days=3)
    prefs = await api_client.put(
        "/api/v1/notifications/preferences", json={"language": "ary"},
        headers={"X-CSRF-Token": csrf},
    )
    assert prefs.status_code == 200

    async with tenant_scoped_session(tenant_id, user_id=user_id) as db:
        product = Product(organization_id=tenant_id, sku="SCAN-ESP", name="Espresso", price=25)
        stock = InventoryItem(
            organization_id=tenant_id, branch_id=branch_id, sku="BEANS", name="Beans"
        )
        supplier = Supplier(
            organization_id=tenant_id, supplier_code="SCAN-SUP", company_name="Roaster"
        )
        asset = EquipmentAsset(
            organization_id=tenant_id, branch_id=branch_id,
            asset_code="SCAN-EQ", name="Espresso machine",
        )
        db.add_all([product, stock, supplier, asset])
        await db.flush()
        offer = SupplierCatalogueItem(
            organization_id=tenant_id, supplier_id=supplier.id, supplier_sku="SCAN-BEANS",
            item_name="Beans", unit_price=Decimal("125.00"),
        )
        po = PurchaseOrder(
            organization_id=tenant_id, supplier_id=supplier.id, branch_id=branch_id,
            po_number="SCAN-PO", status="approved", requested_by_user_id=user_id,
            approved_at=before, subtotal_amount=100, tax_amount=0, total_amount=100,
        )
        db.add_all([offer, po])
        await db.flush()
        db.add(PurchaseOrderItem(
            organization_id=tenant_id, supplier_id=supplier.id, purchase_order_id=po.id,
            supplier_catalogue_item_id=offer.id, item_name="Beans", quantity_ordered=1,
            unit_price=100, line_total=100,
        ))
        for label, at, sold, wasted in (("baseline", before, 30, 10), ("current", after, 9, 14)):
            order = Order(
                organization_id=tenant_id, branch_id=branch_id, order_number=f"SCAN-{label}",
                status="completed", subtotal_amount=sold * 25, tax_amount=0,
                total_amount=sold * 25, tracking_token_hash=secrets.token_hex(32), created_at=at,
            )
            order.items.append(OrderItem(
                organization_id=tenant_id, product_id=product.id, product_name_snapshot="Espresso",
                unit_price=25, quantity=sold, line_total=sold * 25,
            ))
            db.add(order)
            db.add(StockMovement(
                organization_id=tenant_id, branch_id=branch_id, inventory_item_id=stock.id,
                movement_type="waste", quantity_delta=-wasted, quantity_before=50,
                quantity_after=50 - wasted, unit_cost_snapshot=10, created_at=at,
            ))
        for offset, status in ((16, "completed"), (11, "completed"), (2, "open")):
            db.add(MaintenanceRecord(
                organization_id=tenant_id, branch_id=branch_id, equipment_id=asset.id,
                record_type="incident", title="Pressure fault", status=status,
                recorded_at=clock - timedelta(days=offset),
            ))

    dry_run = await scan_organization(tenant_id, now=clock)
    assert (dry_run.findings, dry_run.notifications) == (4, 0)
    assert (await api_client.get("/api/v1/notifications")).json() == []

    if via_scheduler:
        async with AsyncClient(
            transport=ASGITransport(app=create_app(test_settings)), base_url="http://testserver"
        ) as opted_out:
            await _register_cafe(opted_out, name="Opted-out Owner", org_name="Anomaly Opt-out")
            opted_out_id = uuid.UUID(
                (await opted_out.get("/api/v1/auth/me")).json()["active_organization_id"]
            )
        async with tenant_scoped_session(opted_out_id) as db:
            disabled_org = await db.get(Organization, opted_out_id)
            assert disabled_org is not None
            disabled_org.enabled_modules = {
                **disabled_org.enabled_modules, "automation_engine": False,
            }

        # Scheduler discovery does not let the runtime read tenant rows directly.
        async with db_session() as db:
            visible_org = await db.scalar(
                select(Organization.id).where(Organization.id == tenant_id)
            )
            assert visible_org is None

        explicit_secret = "test-only-scheduler"
        test_settings.cron_secret = SecretStr(explicit_secret)
        tick_path = "/api/v1/internal/scheduler/tick"
        assert (await api_client.post(tick_path)).status_code == 401
        rejected = await api_client.get(tick_path, headers={"Authorization": "Bearer bad"})
        assert rejected.status_code == 401
        assert (await api_client.get("/api/v1/notifications")).json() == []

        headers = {"Authorization": f"Bearer {explicit_secret}"}
        tick = await api_client.post(tick_path, headers=headers)
        assert tick.status_code == 200, tick.text
        assert tick.json()["anomaly_scans"] >= 1
        assert tick.json()["anomaly_findings"] >= 4
        assert tick.json()["anomaly_notifications"] >= 4
        assert tick.json()["anomaly_scan_errors"] == 0
        replay = await api_client.get(tick_path, headers=headers)
        assert replay.status_code == 200, replay.text
        assert replay.json()["anomaly_scans_skipped"] >= 1
        assert replay.json()["anomaly_notifications"] == 0
        async with tenant_scoped_session(tenant_id, user_id=user_id) as db:
            org = await db.get(Organization, tenant_id)
            assert org is not None
            assert await db.scalar(
                select(AuditLog.resource_id).where(AuditLog.action == SCAN_ACTION)
            ) == clock.astimezone(ZoneInfo(org.timezone)).date().isoformat()
        async with tenant_scoped_session(opted_out_id) as db:
            scan_id = await db.scalar(select(AuditLog.id).where(AuditLog.action == SCAN_ACTION))
            assert scan_id is None
    else:
        first, duplicate = await gather(*(
            scan_organization(tenant_id, now=clock, publish=True) for _ in range(2)
        ))
        assert sorted((first.notifications, duplicate.notifications)) == [0, 4]
        assert first.already_scanned or duplicate.already_scanned
        next_day = await scan_organization(tenant_id, now=clock + timedelta(days=1), publish=True)
        assert (next_day.findings, next_day.notifications) == (4, 0)

    inbox = (await api_client.get("/api/v1/notifications")).json()
    by_kind = {item["category"]: item for item in inbox}
    assert len(inbox) == 4
    assert set(by_kind) == {
        "waste_spike", "sales_drop", "supplier_price_increase", "recurring_breakdown"
    }
    assert all(item["is_confidential"] and item["channel"] == "in_app" for item in inbox)
    assert by_kind["waste_spike"]["title"] == "طلع الضياع فالسطوك"
    assert "100.00 → 140.00 MAD" in by_kind["waste_spike"]["body"]
    assert "30 → 9" in by_kind["sales_drop"]["body"]
    assert "SCAN-PO" in by_kind["supplier_price_increase"]["body"]
    assert "3/90 · 1" in by_kind["recurring_breakdown"]["body"]

    async with AsyncClient(
        transport=ASGITransport(app=create_app(test_settings)), base_url="http://testserver"
    ) as other:
        await _register_cafe(other, name="Other Owner", org_name="Other Anomaly Local Test")
        other_org = uuid.UUID((await other.get("/api/v1/auth/me")).json()["active_organization_id"])
        isolated = await scan_organization(other_org, now=clock, publish=True)
        assert (isolated.findings, isolated.notifications) == (0, 0)
        assert (await other.get("/api/v1/notifications")).json() == []


@requires_live_pg
async def test_phase9_idempotent_automations_approval_gates_and_notifications(
    test_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.core.config.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.database.session.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.dependencies.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.v1.auth.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.v1.employees.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.v1.health.get_settings", lambda: test_settings)

    app = create_app(test_settings)
    transport = ASGITransport(app=app)

    async with (
        AsyncClient(transport=transport, base_url="http://testserver") as owner_a,
        AsyncClient(transport=transport, base_url="http://testserver") as cashier_a,
        AsyncClient(transport=transport, base_url="http://testserver") as owner_b,
    ):
        csrf_a, branch_a, _ = await _register_cafe(
            owner_a, name="Amine Auto", org_name="Cafe Auto A"
        )
        _, _, owner_b_uid = await _register_cafe(owner_b, name="Owner B", org_name="Cafe Auto B")

        # Invite Cashier (unauthorized for confidential notifications & automation.manage)
        cash_email = f"cash.{secrets.token_hex(5)}@cafe-auto.ma"
        inv = (
            await owner_a.post(
                "/api/v1/invitations",
                json={"email": cash_email, "role_slug": "cashier", "all_branches": True},
                headers={"X-CSRF-Token": csrf_a},
            )
        ).json()
        assert (
            await cashier_a.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "Omar Cashier",
                    "email": cash_email,
                    "password": "CashStrongPass!2026",
                },
            )
        ).status_code == 201
        lg = await cashier_a.post(
            "/api/v1/auth/login",
            json={"email": cash_email, "password": "CashStrongPass!2026"},
        )
        csrf_cash = str(lg.json()["csrf_token"])
        cashier_uid = str((await cashier_a.get("/api/v1/auth/me")).json()["user"]["id"])
        assert (
            await cashier_a.post(
                "/api/v1/invitations/accept",
                json={"token": inv["dev_invitation_token"]},
                headers={"X-CSRF-Token": csrf_cash},
            )
        ).status_code == 200

        # Cashier cannot access automation management (403)
        assert (await cashier_a.get("/api/v1/automations/workflows")).status_code == 403

        # 1. Create workflow: low_inventory (stock <= 5) -> create_task
        wf_task = (
            await owner_a.post(
                "/api/v1/automations/workflows",
                json={
                    "branch_id": branch_a,
                    "name": "Low Beans Restock Task",
                    "trigger_type": "low_inventory",
                    "conditions": {"max_stock_quantity": "5.000"},
                    "action_type": "create_task",
                    "action_config": {"task_title": "Verify bean stock & draft PO"},
                    "requires_approval": False,
                },
                headers={"X-CSRF-Token": csrf_a},
            )
        ).json()
        wf_id = wf_task["id"]

        # Dry-run mode simulates cleanly without creating any real task!
        dry = await owner_a.post(
            f"/api/v1/automations/workflows/{wf_id}/trigger",
            json={
                "idempotency_key": "dry-run-001",
                "mode": "dry_run",
                "trigger_payload": {"stock_quantity": "2.000"},
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert dry.status_code == 200
        assert dry.json()["status"] == "dry_run_passed"
        assert (await owner_a.get("/api/v1/workforce/tasks")).json() == []

        # Condition mismatch skips cleanly
        skipped = await owner_a.post(
            f"/api/v1/automations/workflows/{wf_id}/trigger",
            json={
                "idempotency_key": "skip-001",
                "mode": "live",
                "trigger_payload": {"stock_quantity": "12.000"},
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert skipped.status_code == 200
        assert skipped.json()["status"] == "skipped_conditions"

        # Live execution creates exactly 1 task; retry with SAME idempotency_key deduplicates!
        live1 = await owner_a.post(
            f"/api/v1/automations/workflows/{wf_id}/trigger",
            json={
                "idempotency_key": "live-low-stock-001",
                "mode": "live",
                "trigger_payload": {"stock_quantity": "2.000"},
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert live1.status_code == 200
        assert live1.json()["status"] == "completed"
        assert live1.json()["deduplicated"] is False

        live_retry = await owner_a.post(
            f"/api/v1/automations/workflows/{wf_id}/trigger",
            json={
                "idempotency_key": "live-low-stock-001",
                "mode": "live",
                "trigger_payload": {"stock_quantity": "2.000"},
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert live_retry.status_code == 200
        assert live_retry.json()["deduplicated"] is True
        assert live_retry.json()["id"] == live1.json()["id"]
        # Strictly 1 task created despite retry!
        assert len((await owner_a.get("/api/v1/workforce/tasks")).json()) == 1

        # Pause workflow -> live trigger blocked with 409!
        assert (
            await owner_a.patch(
                f"/api/v1/automations/workflows/{wf_id}",
                json={"status": "paused"},
                headers={"X-CSRF-Token": csrf_a},
            )
        ).status_code == 200
        assert (
            await owner_a.post(
                f"/api/v1/automations/workflows/{wf_id}/trigger",
                json={"idempotency_key": "paused-001", "trigger_payload": {"stock_quantity": "1"}},
                headers={"X-CSRF-Token": csrf_a},
            )
        ).status_code == 409

        # 2. Approval-gated workflow (draft_purchase_order forces requires_approval=True!)
        wf_po = (
            await owner_a.post(
                "/api/v1/automations/workflows",
                json={
                    "branch_id": branch_a,
                    "name": "Auto Reorder Proposal",
                    "trigger_type": "low_inventory",
                    "action_type": "draft_purchase_order",
                    "requires_approval": False,  # backend MUST force True!
                },
                headers={"X-CSRF-Token": csrf_a},
            )
        ).json()
        assert wf_po["requires_approval"] is True

        pending_exec = await owner_a.post(
            f"/api/v1/automations/workflows/{wf_po['id']}/trigger",
            json={"idempotency_key": "po-approval-001", "trigger_payload": {}},
            headers={"X-CSRF-Token": csrf_a},
        )
        assert pending_exec.status_code == 200
        assert pending_exec.json()["status"] == "pending_approval"
        exec_id = pending_exec.json()["id"]

        approved_exec = await owner_a.post(
            f"/api/v1/automations/executions/{exec_id}/decision",
            json={"decision": "approve", "note": "Verified low bean stock"},
            headers={"X-CSRF-Token": csrf_a},
        )
        assert approved_exec.status_code == 200
        assert approved_exec.json()["status"] == "completed"

        # 3. Notifications: Confidential report BLOCKED for Cashier & external user (403)!
        bad_conf_cashier = await owner_a.post(
            "/api/v1/notifications/dispatch",
            json={
                "recipient_user_id": cashier_uid,
                "category": "reports",
                "severity": "info",
                "title": "Confidential Financial Margin",
                "body": "Net margin report",
                "is_confidential": True,
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert bad_conf_cashier.status_code == 403

        bad_ext_user = await owner_a.post(
            "/api/v1/notifications/dispatch",
            json={
                "recipient_user_id": owner_b_uid,
                "category": "sales",
                "title": "Leak Attempt",
                "body": "Should never cross tenants",
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert bad_ext_user.status_code == 403

        # External WhatsApp Business channel reports honest queued_external_unconfigured status
        wa_notif = await owner_a.post(
            "/api/v1/notifications/dispatch",
            json={
                "category": "reports",
                "severity": "warning",
                "channel": "whatsapp_business",
                "title": "Daily Summary Ready",
                "body": "Review today's revenue report.",
                "is_confidential": True,
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert wa_notif.status_code == 201
        assert wa_notif.json()["delivery_status"] == "queued_external_unconfigured"

        # Preferences update + Inbox read + Cross-tenant RLS isolation
        pref_upd = await owner_a.put(
            "/api/v1/notifications/preferences",
            json={
                "language": "ary",
                "min_severity": "warning",
                "quiet_hours_start": "23:00",
                "quiet_hours_end": "06:00",
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert pref_upd.status_code == 200
        assert pref_upd.json()["language"] == "ary"

        inbox_a = (await owner_a.get("/api/v1/notifications")).json()
        assert len(inbox_a) >= 2
        read_res = await owner_a.post(
            f"/api/v1/notifications/{inbox_a[0]['id']}/read",
            headers={"X-CSRF-Token": csrf_a},
        )
        assert read_res.status_code == 200
        assert read_res.json()["is_read"] is True

        # Cafe B sees ZERO Cafe A workflows, executions, or notifications
        assert (await owner_b.get("/api/v1/automations/workflows")).json() == []
        assert (await owner_b.get("/api/v1/automations/executions")).json() == []
        assert (await owner_b.get("/api/v1/notifications")).json() == []
