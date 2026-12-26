"""Adversarial multi-tenant RLS isolation, RBAC, onboarding, and audit immutability tests."""

from __future__ import annotations

import os
import secrets
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.exc import ProgrammingError

from app.core.config import Settings
from app.database.session import tenant_scoped_session
from app.main import create_app
from app.models.tenant import OrganizationMembership, Role

requires_live_pg = pytest.mark.skipif(
    os.environ.get("RUN_PG_TESTS") != "1",
    reason="Set RUN_PG_TESTS=1 with live PostgreSQL 18 to execute RLS isolation tests.",
)


async def _register_and_login(
    client: AsyncClient, *, full_name: str, prefix: str
) -> tuple[str, uuid.UUID]:
    email = f"{prefix}.{secrets.token_hex(6)}@cafe-rls.ma"
    password = "TenantStrongPass!2026"
    reg = await client.post(
        "/api/v1/auth/register",
        json={"full_name": full_name, "email": email, "password": password},
    )
    assert reg.status_code == 201
    user_id = uuid.UUID(reg.json()["user_id"])

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    csrf = str(login.json()["csrf_token"])
    return csrf, user_id


@requires_live_pg
async def test_cross_tenant_isolation_rls_and_audit_immutability(
    test_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.core.config.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.database.session.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.dependencies.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.v1.auth.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.v1.health.get_settings", lambda: test_settings)

    app = create_app(test_settings)
    transport = ASGITransport(app=app)

    async with (
        AsyncClient(transport=transport, base_url="http://testserver") as client_a,
        AsyncClient(transport=transport, base_url="http://testserver") as client_b,
        AsyncClient(transport=transport, base_url="http://testserver") as client_cashier,
    ):
        # 1. Provision Cafe A (Owner A) and Cafe B (Owner B)
        csrf_a, user_a_id = await _register_and_login(
            client_a, full_name="Owner Atlas", prefix="owner_a"
        )
        csrf_b, _ = await _register_and_login(
            client_b, full_name="Owner Majorelle", prefix="owner_b"
        )

        org_a_resp = await client_a.post(
            "/api/v1/organizations",
            json={
                "name": "Cafe Atlas Casablanca",
                "city": "Casablanca",
                "first_branch_name": "Anfa Flagship",
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert org_a_resp.status_code == 201
        org_a_id = uuid.UUID(org_a_resp.json()["id"])

        org_b_resp = await client_b.post(
            "/api/v1/organizations",
            json={
                "name": "Cafe Majorelle Marrakech",
                "city": "Marrakech",
                "first_branch_name": "Gueliz Lounge",
            },
            headers={"X-CSRF-Token": csrf_b},
        )
        assert org_b_resp.status_code == 201
        org_b_id = uuid.UUID(org_b_resp.json()["id"])

        # 2. Verify Zero-Camera Core Onboarding Questionnaire on Cafe A
        onboarding = await client_a.put(
            "/api/v1/organizations/current/onboarding",
            json={
                "equipment": {
                    "pos_system": "none",
                    "cameras": "none",
                    "barcode_scanner": "none",
                    "receipt_printer": "none",
                    "kitchen_display": "none",
                    "payment_terminal": "none",
                    "refrigerator_sensors": "none",
                    "coffee_machines": "basic",
                    "network_equipment": "basic",
                },
                "desired_modules": {"smart_vision": True},
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert onboarding.status_code == 200
        enabled = onboarding.json()["enabled_modules"]
        assert enabled["digital_menu"] is True
        assert enabled["qr_ordering"] is True
        assert enabled["ai_assistant"] is True
        # Cameras == "none" => smart_vision remains False even if requested
        assert enabled["smart_vision"] is False
        assert onboarding.json()["onboarding_completed_at"] is not None

        # 3. Create a second branch in Cafe B
        branch_b_resp = await client_b.post(
            "/api/v1/branches",
            json={"name": "Hivernage Terrace", "code": "HIV01", "city": "Marrakech"},
            headers={"X-CSRF-Token": csrf_b},
        )
        assert branch_b_resp.status_code == 201
        branch_b_id = branch_b_resp.json()["id"]

        # 4. ATTACK: Owner A tries to switch active org to Cafe B -> 403 Forbidden
        switch_attack = await client_a.post(
            "/api/v1/auth/switch-organization",
            json={"organization_id": str(org_b_id)},
            headers={"X-CSRF-Token": csrf_a},
        )
        assert switch_attack.status_code == 403

        # 5. ATTACK: Owner A tries to modify Cafe B's branch by direct UUID -> 404 (RLS invisible)
        idor_attack = await client_a.patch(
            f"/api/v1/branches/{branch_b_id}",
            json={"name": "Hacked Branch"},
            headers={"X-CSRF-Token": csrf_a},
        )
        assert idor_attack.status_code == 404

        # Verify Cafe A never sees any branch or audit log belonging to Cafe B
        branches_a = (await client_a.get("/api/v1/branches")).json()
        assert len(branches_a) == 1
        assert all(b["organization_id"] == str(org_a_id) for b in branches_a)

        audits_a = (await client_a.get("/api/v1/audit-logs")).json()
        assert len(audits_a) >= 2
        assert all(a["organization_id"] == str(org_a_id) for a in audits_a)

        # Verify 9 standard roles were seeded for Cafe A
        roles_a = (await client_a.get("/api/v1/roles")).json()
        role_slugs = {r["slug"] for r in roles_a}
        assert {
            "owner",
            "general_manager",
            "branch_manager",
            "accountant",
            "inventory_manager",
            "cashier",
            "barista",
            "employee",
            "auditor",
        }.issubset(role_slugs)

        # 6. DIRECT POSTGRESQL RLS VERIFICATION (no WHERE clause in SQL!)
        async with tenant_scoped_session(org_a_id, user_id=user_a_id) as db:
            raw_branch_orgs = (
                (await db.execute(text("SELECT DISTINCT organization_id FROM branches")))
                .scalars()
                .all()
            )
            assert raw_branch_orgs == [org_a_id]

            # Attempting to insert a Cafe B row while scoped to Cafe A MUST fail at PG RLS level
            with pytest.raises(ProgrammingError):
                await db.execute(
                    text(
                        "INSERT INTO branches (id, organization_id, name, code, country, timezone, "
                        "opening_hours, table_capacity, is_primary, is_active) "
                        "VALUES (:id, :org_id, 'CrossTenant', 'X99', 'MA', 'Africa/Casablanca', "
                        "'{}'::jsonb, 5, false, true)"
                    ),
                    {"id": uuid.uuid4(), "org_id": org_b_id},
                )

        # 7. APPEND-ONLY AUDIT IMMUTABILITY VERIFICATION (UPDATE & DELETE blocked by PG!)
        with pytest.raises(ProgrammingError):
            async with tenant_scoped_session(org_a_id, user_id=user_a_id) as db:
                await db.execute(text("UPDATE audit_logs SET action = 'tampered'"))

        with pytest.raises(ProgrammingError):
            async with tenant_scoped_session(org_a_id, user_id=user_a_id) as db:
                await db.execute(text("DELETE FROM audit_logs"))

        # 8. RBAC GRANULAR PERMISSION ENFORCEMENT (Cashier cannot manage org or read audit logs)
        csrf_cashier, cashier_user_id = await _register_and_login(
            client_cashier, full_name="Cashier One", prefix="cashier_a"
        )
        async with tenant_scoped_session(org_a_id, user_id=user_a_id) as db:
            cashier_role = (
                await db.execute(select(Role).where(Role.slug == "cashier"))
            ).scalar_one()
            db.add(
                OrganizationMembership(
                    organization_id=org_a_id,
                    user_id=cashier_user_id,
                    role_id=cashier_role.id,
                    all_branches=True,
                    status="active",
                )
            )

        # Cashier binds to Cafe A via switch-organization (authorized because membership is active)
        sw = await client_cashier.post(
            "/api/v1/auth/switch-organization",
            json={"organization_id": str(org_a_id)},
            headers={"X-CSRF-Token": csrf_cashier},
        )
        assert sw.status_code == 200

        # Permitted reads succeed
        assert (await client_cashier.get("/api/v1/organizations/current")).status_code == 200
        assert (await client_cashier.get("/api/v1/branches")).status_code == 200

        # Unauthorized operations fail with 403 Forbidden
        assert (
            await client_cashier.patch(
                "/api/v1/organizations/current",
                json={"name": "Unauthorized Rename"},
                headers={"X-CSRF-Token": csrf_cashier},
            )
        ).status_code == 403
        assert (
            await client_cashier.post(
                "/api/v1/branches",
                json={"name": "Rogue Branch", "code": "ROG01"},
                headers={"X-CSRF-Token": csrf_cashier},
            )
        ).status_code == 403
        assert (await client_cashier.get("/api/v1/audit-logs")).status_code == 403
