"""Live PostgreSQL 18 verification of all Phase 3 & Section 26 employee-removal criteria."""

from __future__ import annotations

import os
import secrets
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from app.core.config import Settings
from app.database.session import tenant_scoped_session
from app.main import create_app

requires_live_pg = pytest.mark.skipif(
    os.environ.get("RUN_PG_TESTS") != "1",
    reason="Set RUN_PG_TESTS=1 with live PostgreSQL 18 to execute Phase 3 tests.",
)

# Minimal valid 1x1 transparent PNG binary signature
VALID_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
    b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


async def _signup_and_login(
    client: AsyncClient, *, name: str, prefix: str, password: str = "StrongPass!2026"
) -> tuple[str, str, uuid.UUID]:
    email = f"{prefix}.{secrets.token_hex(6)}@cafe-emp.ma"
    reg = await client.post(
        "/api/v1/auth/register",
        json={"full_name": name, "email": email, "password": password},
    )
    assert reg.status_code == 201
    user_id = uuid.UUID(reg.json()["user_id"])

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    return email, str(login.json()["csrf_token"]), user_id


@requires_live_pg
async def test_phase3_employees_invitations_photos_and_all_10_removal_criteria(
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
        AsyncClient(transport=transport, base_url="http://testserver") as owner_b,
        AsyncClient(transport=transport, base_url="http://testserver") as staff_in_a,
        AsyncClient(transport=transport, base_url="http://testserver") as staff_in_b,
    ):
        owner_a_pass = "OwnerAPass!2026"
        owner_a_email, csrf_a, owner_a_id = await _signup_and_login(
            owner_a, name="Amine Owner A", prefix="ownera", password=owner_a_pass
        )
        _, csrf_b, _ = await _signup_and_login(owner_b, name="Owner B", prefix="ownerb")

        # Create Cafe A and Cafe B
        org_a = (
            await owner_a.post(
                "/api/v1/organizations",
                json={"name": "Cafe A Anfa", "first_branch_name": "Anfa Main"},
                headers={"X-CSRF-Token": csrf_a},
            )
        ).json()
        org_a_id = uuid.UUID(org_a["id"])
        branch_a_id = (await owner_a.get("/api/v1/branches")).json()[0]["id"]

        org_b = (
            await owner_b.post(
                "/api/v1/organizations",
                json={"name": "Cafe B Gueliz", "first_branch_name": "Gueliz Main"},
                headers={"X-CSRF-Token": csrf_b},
            )
        ).json()
        org_b_id = uuid.UUID(org_b["id"])

        # 1. Create an employee WITHOUT a platform login account (Section 5.1)
        no_login_emp = await owner_a.post(
            "/api/v1/employees",
            json={
                "employee_code": "EMP-001",
                "full_name": "Youssef Barista",
                "job_title": "Head Barista",
                "department": "Coffee Bar",
                "branch_id": branch_a_id,
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert no_login_emp.status_code == 201
        emp_no_login_id = no_login_emp.json()["id"]
        assert no_login_emp.json()["has_login_account"] is False

        # 2. Private photo security: reject spoofed SVG/XSS payload, accept real PNG
        svg_xss = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
        bad_upload = await owner_a.post(
            f"/api/v1/employees/{emp_no_login_id}/photo",
            files={"file": ("../../evil.png", svg_xss, "image/png")},
            headers={"X-CSRF-Token": csrf_a},
        )
        assert bad_upload.status_code == 422

        good_upload = await owner_a.post(
            f"/api/v1/employees/{emp_no_login_id}/photo",
            files={"file": ("barista.png", VALID_PNG_BYTES, "image/png")},
            headers={"X-CSRF-Token": csrf_a},
        )
        assert good_upload.status_code == 200
        assert good_upload.json()["photo_file_id"] is not None

        # Owner A can download photo; Owner B gets 404 (strict tenant isolation!)
        photo_a = await owner_a.get(f"/api/v1/employees/{emp_no_login_id}/photo")
        assert photo_a.status_code == 200
        assert photo_a.headers["content-type"] == "image/png"
        photo_b = await owner_b.get(f"/api/v1/employees/{emp_no_login_id}/photo")
        assert photo_b.status_code == 404

        # 3. Create multi-org employee who legitimately works at BOTH Cafe A and Cafe B
        staff_pass = "StaffMultiOrg!2026"
        staff_email, csrf_staff_a, staff_user_id = await _signup_and_login(
            staff_in_a, name="Salma Multi-Org", prefix="salma", password=staff_pass
        )
        # Second independent session for the exact same global user logged into Cafe B
        login_b_sess = await staff_in_b.post(
            "/api/v1/auth/login",
            json={"email": staff_email, "password": staff_pass},
        )
        assert login_b_sess.status_code == 200
        csrf_staff_b = str(login_b_sess.json()["csrf_token"])

        emp_a_resp = await owner_a.post(
            "/api/v1/employees",
            json={
                "employee_code": "EMP-002",
                "full_name": "Salma Multi-Org",
                "job_title": "Cashier",
                "email": staff_email,
                "branch_id": branch_a_id,
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert emp_a_resp.status_code == 201
        emp_salma_id = emp_a_resp.json()["id"]

        # Invite Salma to Cafe A (cashier) AND to Cafe B (barista)
        inv_a = await owner_a.post(
            "/api/v1/invitations",
            json={
                "email": staff_email,
                "role_slug": "cashier",
                "employee_profile_id": emp_salma_id,
                "branch_id": branch_a_id,
                "all_branches": True,
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert inv_a.status_code == 201
        token_a = inv_a.json()["dev_invitation_token"]

        # Also create an extra pending invitation for Salma in Cafe A to verify removal cancels it
        inv_a_extra = await owner_a.post(
            "/api/v1/invitations",
            json={
                "email": staff_email,
                "role_slug": "barista",
                "employee_profile_id": emp_salma_id,
                "all_branches": True,
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert inv_a_extra.status_code == 201
        token_a_extra = inv_a_extra.json()["dev_invitation_token"]

        inv_b = await owner_b.post(
            "/api/v1/invitations",
            json={"email": staff_email, "role_slug": "barista", "all_branches": True},
            headers={"X-CSRF-Token": csrf_b},
        )
        assert inv_b.status_code == 201
        token_b = inv_b.json()["dev_invitation_token"]

        # Salma accepts Cafe A invite on session A (replay must fail!)
        acc_a = await staff_in_a.post(
            "/api/v1/invitations/accept",
            json={"token": token_a},
            headers={"X-CSRF-Token": csrf_staff_a},
        )
        assert acc_a.status_code == 200
        assert (
            await staff_in_a.post(
                "/api/v1/invitations/accept",
                json={"token": token_a},
                headers={"X-CSRF-Token": csrf_staff_a},
            )
        ).status_code == 400

        # Salma accepts Cafe B invite on session B
        acc_b = await staff_in_b.post(
            "/api/v1/invitations/accept",
            json={"token": token_b},
            headers={"X-CSRF-Token": csrf_staff_b},
        )
        assert acc_b.status_code == 200
        # Bind session B explicitly to Cafe B
        sw_b = await staff_in_b.post(
            "/api/v1/auth/switch-organization",
            json={"organization_id": str(org_b_id)},
            headers={"X-CSRF-Token": csrf_staff_b},
        )
        assert sw_b.status_code == 200

        # Confirm Salma currently has active access in BOTH Cafe A and Cafe B
        assert (await staff_in_a.get("/api/v1/organizations/current")).status_code == 200
        assert (await staff_in_b.get("/api/v1/organizations/current")).status_code == 200

        # 4. CRITERION: Unauthorized users CANNOT remove employees or read removal history
        unauth_remove = await staff_in_a.post(
            f"/api/v1/employees/{emp_no_login_id}/remove",
            json={
                "reason_code": "end_of_employment",
                "justification": "Unauthorized cashier attempting removal of colleague.",
                "confirmed": True,
                "confirm_password": staff_pass,
            },
            headers={"X-CSRF-Token": csrf_staff_a},
        )
        assert unauth_remove.status_code == 403
        assert (await staff_in_a.get("/api/v1/employees/removal-history")).status_code == 403

        # Owner B cannot remove Cafe A's employee (cross-tenant -> 404)
        cross_tenant_remove = await owner_b.post(
            f"/api/v1/employees/{emp_salma_id}/remove",
            json={
                "reason_code": "security_concern",
                "justification": "Cross-tenant attacker attempting unauthorized removal.",
                "confirmed": True,
            },
            headers={"X-CSRF-Token": csrf_b},
        )
        assert cross_tenant_remove.status_code == 404

        # 5. CRITERION: Blank, whitespace, short, or meaningless justifications REJECTED (422)
        for bad_justification in ("", "       ", "short", "aaaaaaaaaaaaaa", "............"):
            bad_req = await owner_a.post(
                f"/api/v1/employees/{emp_salma_id}/remove",
                json={
                    "reason_code": "resignation",
                    "justification": bad_justification,
                    "confirmed": True,
                    "confirm_password": owner_a_pass,
                },
                headers={"X-CSRF-Token": csrf_a},
            )
            assert bad_req.status_code == 422

        # Unconfirmed request rejected (422)
        unconfirmed = await owner_a.post(
            f"/api/v1/employees/{emp_salma_id}/remove",
            json={
                "reason_code": "resignation",
                "justification": "Employee submitted formal written resignation letter.",
                "confirmed": False,
                "confirm_password": owner_a_pass,
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert unconfirmed.status_code == 422

        # Wrong re-authentication password rejected (401)
        bad_step_up = await owner_a.post(
            f"/api/v1/employees/{emp_salma_id}/remove",
            json={
                "reason_code": "resignation",
                "justification": "Employee submitted formal written resignation letter.",
                "confirmed": True,
                "confirm_password": "WrongPassword!999",
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert bad_step_up.status_code == 401

        # 6. CRITERION: Authorized Owner removes Salma with mandatory justification
        valid_justification = (
            "End of seasonal contract effective 25 Dec 2026 following mutual handover."
        )
        removed = await owner_a.post(
            f"/api/v1/employees/{emp_salma_id}/remove",
            json={
                "reason_code": "end_of_employment",
                "justification": valid_justification,
                "confirmed": True,
                "confirm_password": owner_a_pass,
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert removed.status_code == 200
        rem_body = removed.json()
        assert rem_body["status"] == "removed"
        rec = rem_body["removal_record"]
        assert rec["reason_code"] == "end_of_employment"
        assert rec["justification_text"] == valid_justification
        assert rec["previous_membership_status"] == "active"
        assert rec["new_membership_status"] == "revoked"
        assert rec["revoked_sessions_count"] >= 1
        assert rec["revoked_invitations_count"] >= 1
        assert rec["global_user_preserved"] is True

        # 7. CRITERION: Cafe A session is IMMEDIATELY invalidated (401) & invite cancelled
        assert (await staff_in_a.get("/api/v1/organizations/current")).status_code == 401
        assert (await staff_in_a.get("/api/v1/auth/me")).status_code == 401

        # Outstanding extra invitation in Cafe A can NO LONGER be accepted
        assert (
            await staff_in_b.post(
                "/api/v1/invitations/accept",
                json={"token": token_a_extra},
                headers={"X-CSRF-Token": csrf_staff_b},
            )
        ).status_code == 400

        # 8. CRITERION: Global user account & Cafe B access remain 100% UNAFFECTED!
        me_b = await staff_in_b.get("/api/v1/auth/me")
        assert me_b.status_code == 200
        assert me_b.json()["user"]["id"] == str(staff_user_id)
        assert (await staff_in_b.get("/api/v1/organizations/current")).status_code == 200
        # Trying to switch back to Cafe A fails with 403 Forbidden
        assert (
            await staff_in_b.post(
                "/api/v1/auth/switch-organization",
                json={"organization_id": str(org_a_id)},
                headers={"X-CSRF-Token": csrf_staff_b},
            )
        ).status_code == 403

        # 9. CRITERION: Historical records remain intact & immutable removal audit recorded
        emp_after = await owner_a.get(f"/api/v1/employees/{emp_salma_id}")
        assert emp_after.status_code == 200
        assert emp_after.json()["employment_status"] == "removed"

        history = await owner_a.get("/api/v1/employees/removal-history")
        assert history.status_code == 200
        assert len(history.json()) == 1
        assert history.json()[0]["justification_text"] == valid_justification
        # Owner B sees zero removal records from Cafe A
        assert (await owner_b.get("/api/v1/employees/removal-history")).json() == []

        # Direct PostgreSQL check: UPDATE and DELETE on employee_removal_records MUST FAIL!
        with pytest.raises(ProgrammingError):
            async with tenant_scoped_session(org_a_id, user_id=owner_a_id) as db:
                await db.execute(
                    text(
                        "UPDATE employee_removal_records "
                        "SET justification_text = 'altered reason'"
                    )
                )
        with pytest.raises(ProgrammingError):
            async with tenant_scoped_session(org_a_id, user_id=owner_a_id) as db:
                await db.execute(text("DELETE FROM employee_removal_records"))

        # 10. CRITERION: Last active owner & self-removal strictly protected (409)
        owner_profile_resp = await owner_a.post(
            "/api/v1/employees",
            json={
                "employee_code": "OWN-001",
                "full_name": "Amine Owner A",
                "job_title": "Founder & Owner",
                "email": owner_a_email,
                "branch_id": branch_a_id,
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert owner_profile_resp.status_code == 201
        owner_emp_id = uuid.UUID(owner_profile_resp.json()["id"])

        # Link owner employee profile to owner's user/membership
        async with tenant_scoped_session(org_a_id, user_id=owner_a_id) as db:
            await db.execute(
                text(
                    "UPDATE employee_profiles SET user_id = :uid, membership_id = ("
                    "SELECT id FROM organization_memberships WHERE user_id = :uid LIMIT 1"
                    ") WHERE id = :eid"
                ),
                {"uid": owner_a_id, "eid": owner_emp_id},
            )

        self_remove = await owner_a.post(
            f"/api/v1/employees/{owner_emp_id}/remove",
            json={
                "reason_code": "account_no_longer_needed",
                "justification": "Testing self-removal protection on active sole owner.",
                "confirmed": True,
                "confirm_password": owner_a_pass,
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert self_remove.status_code == 409
        assert self_remove.json()["code"] == "self_removal_forbidden"
