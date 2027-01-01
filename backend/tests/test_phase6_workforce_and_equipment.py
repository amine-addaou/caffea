"""Live PostgreSQL 18 tests for Phase 6 workforce scheduling, equipment maintenance & RLS."""

from __future__ import annotations

import os
import secrets
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient, Response

from app.core.config import Settings
from app.main import create_app

requires_live_pg = pytest.mark.skipif(
    os.environ.get("RUN_PG_TESTS") != "1",
    reason="Set RUN_PG_TESTS=1 with live PostgreSQL 18 to execute Phase 6 tests.",
)


async def _register_cafe(client: AsyncClient, *, name: str, org_name: str) -> tuple[str, str]:
    email = f"wf.{secrets.token_hex(6)}@cafe-wf.ma"
    password = "WfStrongPass!2026"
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
    assert (
        await client.post(
            "/api/v1/organizations",
            json={"name": org_name, "currency": "MAD"},
            headers={"X-CSRF-Token": csrf},
        )
    ).status_code == 201
    branch_id = str((await client.get("/api/v1/branches")).json()[0]["id"])
    return csrf, branch_id


@requires_live_pg
async def test_phase6_workforce_equipment_reminders_attachments_and_rls(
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
        AsyncClient(transport=transport, base_url="http://testserver") as barista_a,
        AsyncClient(transport=transport, base_url="http://testserver") as owner_b,
    ):
        csrf_a, branch_a = await _register_cafe(owner_a, name="Amine Ops", org_name="Cafe Lumiere")
        csrf_b, _ = await _register_cafe(owner_b, name="Owner B", org_name="Cafe Rival B")

        # Create employee profile & invite a Barista (lacks workforce.manage & equipment.manage)
        emp_resp = await owner_a.post(
            "/api/v1/employees",
            json={
                "employee_code": "BAR-01",
                "full_name": "Mehdi Barista",
                "job_title": "Head Barista",
                "branch_id": branch_a,
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert emp_resp.status_code == 201
        emp_id = emp_resp.json()["id"]

        barista_email = f"bar.{secrets.token_hex(5)}@cafe-wf.ma"
        inv = (
            await owner_a.post(
                "/api/v1/invitations",
                json={"email": barista_email, "role_slug": "barista", "all_branches": True},
                headers={"X-CSRF-Token": csrf_a},
            )
        ).json()
        assert (
            await barista_a.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "Mehdi Barista",
                    "email": barista_email,
                    "password": "BarStrongPass!2026",
                },
            )
        ).status_code == 201
        bar_login = await barista_a.post(
            "/api/v1/auth/login",
            json={"email": barista_email, "password": "BarStrongPass!2026"},
        )
        csrf_bar = str(bar_login.json()["csrf_token"])
        assert (
            await barista_a.post(
                "/api/v1/invitations/accept",
                json={"token": inv["dev_invitation_token"]},
                headers={"X-CSRF-Token": csrf_bar},
            )
        ).status_code == 200

        # 1. Workforce Scheduling, Lawful Attendance, Tasks & Shift Handover
        today = datetime.now(UTC).date().isoformat()
        shift_resp = await owner_a.post(
            "/api/v1/workforce/shifts",
            json={
                "branch_id": branch_a,
                "employee_profile_id": emp_id,
                "shift_date": today,
                "start_time": "07:00:00",
                "end_time": "15:00:00",
                "role_label": "Opening Barista",
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert shift_resp.status_code == 201
        shift_id = shift_resp.json()["id"]

        # The same person cannot be planned twice at once; back-to-back shifts are fine
        async def plan(start: str, end: str) -> Response:
            return await owner_a.post(
                "/api/v1/workforce/shifts",
                json={
                    "branch_id": branch_a,
                    "employee_profile_id": emp_id,
                    "shift_date": tomorrow,
                    "start_time": start,
                    "end_time": end,
                },
                headers={"X-CSRF-Token": csrf_a},
            )

        async def edit_shift(target: str, **changes: str) -> int:
            resp = await owner_a.patch(
                f"/api/v1/workforce/shifts/{target}",
                json=changes,
                headers={"X-CSRF-Token": csrf_a},
            )
            return resp.status_code

        tomorrow = (datetime.now(UTC) + timedelta(days=1)).date().isoformat()
        morning = (await plan("07:00:00", "15:00:00")).json()["id"]
        overlap = await plan("14:00:00", "20:00:00")
        assert (overlap.status_code, overlap.json()["code"]) == (409, "shift_overlap")
        evening = await plan("15:00:00", "22:00:00")
        assert evening.status_code == 201
        assert await edit_shift(evening.json()["id"], start_time="14:30:00") == 409
        assert await edit_shift(evening.json()["id"], notes="Closing") == 200
        assert await edit_shift(morning, status="cancelled") == 200
        assert await edit_shift(evening.json()["id"], start_time="14:30:00") == 200
        assert await edit_shift(morning, status="scheduled") == 409

        # Barista can view branch shifts, but CANNOT create shifts or inspect equipment (403)
        assert len((await barista_a.get("/api/v1/workforce/shifts")).json()) == 3
        assert (
            await barista_a.post(
                "/api/v1/workforce/shifts",
                json={
                    "branch_id": branch_a,
                    "employee_profile_id": emp_id,
                    "shift_date": today,
                    "start_time": "15:00:00",
                    "end_time": "22:00:00",
                },
                headers={"X-CSRF-Token": csrf_bar},
            )
        ).status_code == 403
        assert (await barista_a.get("/api/v1/equipment")).status_code == 403

        # Attendance clock-in, duplicate clock-in guard (409), and clock-out worked_minutes
        clock_in_time = datetime.now(UTC) - timedelta(hours=4)
        att_in = await owner_a.post(
            "/api/v1/workforce/attendance/clock-in",
            json={
                "branch_id": branch_a,
                "employee_profile_id": emp_id,
                "shift_id": shift_id,
                "clock_in_at": clock_in_time.isoformat(),
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert att_in.status_code == 201
        att_id = att_in.json()["id"]

        dup_in = await owner_a.post(
            "/api/v1/workforce/attendance/clock-in",
            json={"branch_id": branch_a, "employee_profile_id": emp_id},
            headers={"X-CSRF-Token": csrf_a},
        )
        assert dup_in.status_code == 409

        att_out = await owner_a.post(
            f"/api/v1/workforce/attendance/{att_id}/clock-out",
            json={"break_minutes": 30, "notes": "Completed morning shift"},
            headers={"X-CSRF-Token": csrf_a},
        )
        assert att_out.status_code == 200
        assert att_out.json()["status"] == "clocked_out"
        assert att_out.json()["worked_minutes"] >= 200

        # A second clock-out must not rewrite the recorded hours
        again = await owner_a.post(
            f"/api/v1/workforce/attendance/{att_id}/clock-out",
            json={"break_minutes": 0},
            headers={"X-CSRF-Token": csrf_a},
        )
        assert (again.status_code, again.json()["code"]) == (409, "already_clocked_out")

        # Operational Task & Shift Handover
        task_resp = await owner_a.post(
            "/api/v1/workforce/tasks",
            json={
                "branch_id": branch_a,
                "assigned_employee_id": emp_id,
                "title": "Calibrate espresso grind and flush steam wands",
                "category": "opening",
                "priority": "high",
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert task_resp.status_code == 201
        task_id = task_resp.json()["id"]
        done_task = await owner_a.patch(
            f"/api/v1/workforce/tasks/{task_id}",
            json={"status": "completed"},
            headers={"X-CSRF-Token": csrf_a},
        )
        assert done_task.status_code == 200
        assert done_task.json()["completed_at"] is not None

        ho_resp = await owner_a.post(
            "/api/v1/workforce/handovers",
            json={
                "branch_id": branch_a,
                "outgoing_employee_id": emp_id,
                "handover_date": today,
                "shift_label": "morning",
                "summary": "Busy breakfast rush; 4 kg beans left on bar.",
                "equipment_note": "Grouphead 2 pressure gauge fluctuated briefly.",
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert ho_resp.status_code == 201
        ho_ack = await owner_a.post(
            f"/api/v1/workforce/handovers/{ho_resp.json()['id']}/acknowledge",
            headers={"X-CSRF-Token": csrf_a},
        )
        assert ho_ack.status_code == 200
        assert ho_ack.json()["acknowledged_at"] is not None

        # 2. Equipment Registry, Preventive Reminders, Recurring Incidents & Private Attachment
        overdue_date = (datetime.now(UTC).date() - timedelta(days=2)).isoformat()
        warranty_soon = (datetime.now(UTC).date() + timedelta(days=15)).isoformat()
        eq_resp = await owner_a.post(
            "/api/v1/equipment",
            json={
                "branch_id": branch_a,
                "asset_code": "ESP-LM-01",
                "name": "La Marzocco Linea PB 3-Group",
                "equipment_type": "espresso_machine",
                "brand": "La Marzocco",
                "model": "Linea PB",
                "warranty_expires_on": warranty_soon,
                "maintenance_interval_days": 30,
                "next_maintenance_due": overdue_date,
                "service_provider_name": "Casa Espresso Tech",
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert eq_resp.status_code == 201
        eq_id = eq_resp.json()["id"]
        assert eq_resp.json()["is_maintenance_due"] is True
        assert eq_resp.json()["is_warranty_expiring"] is True

        # Log 2 incidents -> triggers open_incident + recurring_incidents pattern recommendation!
        inc1 = await owner_a.post(
            f"/api/v1/equipment/{eq_id}/maintenance",
            json={
                "record_type": "incident",
                "severity": "high",
                "status": "open",
                "title": "Steam boiler pressure drop",
                "cost_amount": "450.00",
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert inc1.status_code == 201
        inc1_id = inc1.json()["id"]

        inc2 = await owner_a.post(
            f"/api/v1/equipment/{eq_id}/maintenance",
            json={
                "record_type": "incident",
                "severity": "medium",
                "status": "resolved",
                "title": "Grouphead gasket leak",
                "cost_amount": "220.00",
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert inc2.status_code == 201

        reminders = (await owner_a.get("/api/v1/equipment/reminders")).json()
        assert reminders["overdue_count"] == 1
        assert reminders["open_incidents_count"] == 1
        assert reminders["recurring_pattern_count"] == 1

        # Private technician report PDF attachment (spoofed HTML blocked 422, valid PDF downloaded)
        bad_att = await owner_a.post(
            f"/api/v1/equipment/maintenance/{inc1_id}/attachment",
            files={"file": ("bad.pdf", b"<script>alert(1)</script>", "application/pdf")},
            headers={"X-CSRF-Token": csrf_a},
        )
        assert bad_att.status_code == 422

        good_att = await owner_a.post(
            f"/api/v1/equipment/maintenance/{inc1_id}/attachment",
            files={
                "file": ("tech-report.pdf", b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n", "application/pdf")
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert good_att.status_code == 200
        dl_a = await owner_a.get(f"/api/v1/equipment/maintenance/{inc1_id}/attachment")
        assert dl_a.status_code == 200
        assert dl_a.content.startswith(b"%PDF-1.7")

        # Complete preventive maintenance -> automatically shifts next_maintenance_due forward +30d!
        prev_done = await owner_a.post(
            f"/api/v1/equipment/{eq_id}/maintenance",
            json={
                "record_type": "preventive",
                "severity": "low",
                "status": "closed",
                "title": "Monthly descaling and water filter swap",
                "performed_by": "Casa Espresso Tech",
                "cost_amount": "600.00",
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert prev_done.status_code == 201
        eq_after = (await owner_a.get("/api/v1/equipment")).json()[0]
        assert eq_after["is_maintenance_due"] is False

        # 3. Cross-tenant RLS isolation: Cafe B sees ZERO Cafe A shifts, tasks, equipment, or files
        assert (await owner_b.get("/api/v1/workforce/shifts")).json() == []
        assert (await owner_b.get("/api/v1/workforce/tasks")).json() == []
        assert (await owner_b.get("/api/v1/equipment")).json() == []
        assert (
            await owner_b.get(f"/api/v1/equipment/maintenance/{inc1_id}/attachment")
        ).status_code == 404
        assert (
            await owner_b.patch(
                f"/api/v1/equipment/{eq_id}",
                json={"status": "retired"},
                headers={"X-CSRF-Token": csrf_b},
            )
        ).status_code == 404
