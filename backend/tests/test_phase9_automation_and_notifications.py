"""Live PG 18 tests for Phase 9 idempotent automations, approvals & notifications."""

from __future__ import annotations

import os
import secrets

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.main import create_app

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
