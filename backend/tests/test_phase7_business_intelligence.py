"""Live PostgreSQL 18 tests for Phase 7 deterministic BI, financial RBAC & historical reports."""

from __future__ import annotations

import os
import secrets
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.main import create_app

requires_live_pg = pytest.mark.skipif(
    os.environ.get("RUN_PG_TESTS") != "1",
    reason="Set RUN_PG_TESTS=1 with live PostgreSQL 18 to execute Phase 7 tests.",
)


async def _register_cafe(client: AsyncClient, *, name: str, org_name: str) -> tuple[str, str]:
    email = f"bi.{secrets.token_hex(6)}@cafe-bi.ma"
    password = "BiStrongPass!2026"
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
            json={"name": org_name, "tax_rate_percent": "20.00", "currency": "MAD"},
            headers={"X-CSRF-Token": csrf},
        )
    ).status_code == 201
    branch_id = str((await client.get("/api/v1/branches")).json()[0]["id"])
    return csrf, branch_id


@requires_live_pg
async def test_phase7_deterministic_bi_financial_rbac_reports_and_isolation(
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
        AsyncClient(transport=transport, base_url="http://testserver") as mgr_a,
        AsyncClient(transport=transport, base_url="http://testserver") as owner_b,
    ):
        csrf_a, branch_a1 = await _register_cafe(
            owner_a, name="Amine BI", org_name="Atelier Atlas BI"
        )
        _, _ = await _register_cafe(owner_b, name="Owner B", org_name="Cafe Rival BI")

        # Invite Branch Manager (has reports.operational.read, lacks reports.financial.read!)
        mgr_email = f"bmgr.{secrets.token_hex(5)}@cafe-bi.ma"
        inv = (
            await owner_a.post(
                "/api/v1/invitations",
                json={"email": mgr_email, "role_slug": "branch_manager", "all_branches": True},
                headers={"X-CSRF-Token": csrf_a},
            )
        ).json()
        assert (
            await mgr_a.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "Karim Manager",
                    "email": mgr_email,
                    "password": "MgrStrongPass!2026",
                },
            )
        ).status_code == 201
        mgr_login = await mgr_a.post(
            "/api/v1/auth/login",
            json={"email": mgr_email, "password": "MgrStrongPass!2026"},
        )
        csrf_mgr = str(mgr_login.json()["csrf_token"])
        assert (
            await mgr_a.post(
                "/api/v1/invitations/accept",
                json={"token": inv["dev_invitation_token"]},
                headers={"X-CSRF-Token": csrf_mgr},
            )
        ).status_code == 200

        # Seed real operations, inventory waste, procurement PO & maintenance cost
        p1 = (
            await owner_a.post(
                "/api/v1/products",
                json={"sku": "LATTE-BI", "name": "Cinnamon Latte", "price": "48.00"},
                headers={"X-CSRF-Token": csrf_a},
            )
        ).json()
        _ = (
            await owner_a.post(
                "/api/v1/products",
                json={"sku": "HERB-BI", "name": "Unsold Herbal Tea", "price": "25.00"},
                headers={"X-CSRF-Token": csrf_a},
            )
        ).json()

        # Staff order, paid: 3 x 48 = 144.00 tax included (120.00 net + 24.00 VAT)
        ord_resp = await owner_a.post(
            "/api/v1/orders",
            json={
                "branch_id": branch_a1,
                "order_mode": "takeaway",
                "items": [{"product_id": p1["id"], "quantity": 3}],
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert ord_resp.status_code == 201
        assert (
            await owner_a.patch(
                f"/api/v1/orders/{ord_resp.json()['id']}/status",
                json={"status": "completed", "payment_status": "paid"},
                headers={"X-CSRF-Token": csrf_a},
            )
        ).status_code == 200

        # Inventory item + waste: 2 kg * 15.00 = 30.00 MAD waste cost
        inv_item = (
            await owner_a.post(
                "/api/v1/inventory/items",
                json={
                    "branch_id": branch_a1,
                    "sku": "MILK-BI",
                    "name": "Whole Milk",
                    "unit": "L",
                    "initial_quantity": "10.000",
                    "min_stock_level": "8.000",
                    "unit_cost": "15.00",
                },
                headers={"X-CSRF-Token": csrf_a},
            )
        ).json()
        assert (
            await owner_a.post(
                "/api/v1/inventory/movements",
                json={
                    "inventory_item_id": inv_item["id"],
                    "movement_type": "waste",
                    "quantity_delta": "2.000",
                    "reason": "Spoiled milk",
                },
                headers={"X-CSRF-Token": csrf_a},
            )
        ).status_code == 201

        # Equipment maintenance cost = 20.00 MAD
        eq = (
            await owner_a.post(
                "/api/v1/equipment",
                json={"branch_id": branch_a1, "asset_code": "EQ-BI-1", "name": "Grinder 1"},
                headers={"X-CSRF-Token": csrf_a},
            )
        ).json()
        assert (
            await owner_a.post(
                f"/api/v1/equipment/{eq['id']}/maintenance",
                json={
                    "record_type": "repair",
                    "severity": "low",
                    "status": "resolved",
                    "title": "Burr alignment",
                    "cost_amount": "20.00",
                },
                headers={"X-CSRF-Token": csrf_a},
            )
        ).status_code == 201

        # 1. Live Operational Overview verifies exact real DB figures (zero fabrication!)
        ov = (await owner_a.get("/api/v1/analytics/overview?period=today")).json()
        assert ov["provenance"]["data_source"] == "postgresql_live_ledger"
        assert ov["orders_count"] == 1
        assert Decimal(ov["total_revenue"]) == Decimal("144.00")
        assert Decimal(ov["average_basket"]) == Decimal("144.00")
        assert ov["top_products"][0]["product_name"] == "Cinnamon Latte"
        assert ov["underperforming_products"][0]["product_name"] == "Unsold Herbal Tea"
        assert ov["underperforming_products"][0]["units_sold"] == 0
        assert Decimal(ov["waste_estimated_cost"]) == Decimal("30.00")
        assert ov["low_stock_count"] == 1

        # 2. Financial Summary: strictly allowed for Owner, BLOCKED (403) for Branch Manager!
        assert (await mgr_a.get("/api/v1/analytics/financial")).status_code == 403
        fin = (await owner_a.get("/api/v1/analytics/financial?period=today")).json()
        assert Decimal(fin["gross_sales_revenue"]) == Decimal("144.00")
        assert Decimal(fin["net_sales_ex_tax"]) == Decimal("120.00")
        assert Decimal(fin["tax_collected"]) == Decimal("24.00")
        assert Decimal(fin["recorded_waste_cost"]) == Decimal("30.00")
        assert Decimal(fin["equipment_maintenance_cost"]) == Decimal("20.00")
        assert Decimal(fin["total_tracked_direct_costs"]) == Decimal("50.00")
        assert Decimal(fin["estimated_operating_margin_amount"]) == Decimal("70.00")
        assert len(fin["provenance"]["assumptions"]) >= 2

        # 3. Branch comparison
        comp = (await mgr_a.get("/api/v1/analytics/branches?period=today")).json()
        assert len(comp["branches"]) == 1
        assert Decimal(comp["branches"][0]["revenue"]) == Decimal("144.00")

        # 4. Persisted Historical Reports & CSV Export (with financial RBAC & formula safety)
        assert (
            await mgr_a.post(
                "/api/v1/reports",
                json={"report_type": "financial_summary", "period_preset": "today"},
                headers={"X-CSRF-Token": csrf_mgr},
            )
        ).status_code == 403

        fin_rep = await owner_a.post(
            "/api/v1/reports",
            json={
                "report_type": "financial_summary",
                "title": "=CMD|FormulaTest",
                "period_preset": "today",
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert fin_rep.status_code == 201
        fin_rep_id = fin_rep.json()["id"]

        # Branch manager cannot see financial reports in list or by direct ID
        assert (await mgr_a.get("/api/v1/reports")).json() == []
        assert (await mgr_a.get(f"/api/v1/reports/{fin_rep_id}")).status_code == 403

        # CSV export neutralizes leading '=' formula injection!
        csv_dl = await owner_a.get(f"/api/v1/reports/{fin_rep_id}/export.csv")
        assert csv_dl.status_code == 200
        assert "'=CMD|FormulaTest" in csv_dl.text

        # 5. Cross-tenant RLS isolation: Cafe B sees ZERO Cafe A revenue or reports
        ov_b = (await owner_b.get("/api/v1/analytics/overview?period=today")).json()
        assert ov_b["orders_count"] == 0
        assert Decimal(ov_b["total_revenue"]) == Decimal("0.00")
        fin_b = (await owner_b.get("/api/v1/analytics/financial?period=today")).json()
        assert fin_b["estimated_operating_margin_percent"] is None
        assert (await owner_b.get("/api/v1/reports")).json() == []
        assert (await owner_b.get(f"/api/v1/reports/{fin_rep_id}")).status_code == 404
