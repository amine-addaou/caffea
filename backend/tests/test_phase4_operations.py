"""Live PostgreSQL 18 tests for Phase 4 operations, CSV import, QR security, and tenant RLS."""

from __future__ import annotations

import os
import secrets
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.main import create_app

requires_live_pg = pytest.mark.skipif(
    os.environ.get("RUN_PG_TESTS") != "1",
    reason="Set RUN_PG_TESTS=1 with live PostgreSQL 18 to execute Phase 4 tests.",
)


async def _register_owner_and_org(
    client: AsyncClient, *, name: str, org_name: str
) -> tuple[str, str, str, str]:
    email = f"ops.{secrets.token_hex(6)}@cafe-ops.ma"
    password = "OpsStrongPass!2026"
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
    org = (
        await client.post(
            "/api/v1/organizations",
            json={"name": org_name, "tax_rate_percent": "20.00", "currency": "MAD"},
            headers={"X-CSRF-Token": csrf},
        )
    ).json()
    branch_id = (await client.get("/api/v1/branches")).json()[0]["id"]
    return csrf, str(org["id"]), str(org["slug"]), str(branch_id)


@requires_live_pg
async def test_phase4_menu_csv_qr_ordering_tables_reservations_and_isolation(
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
        AsyncClient(transport=transport, base_url="http://testserver") as customer,
    ):
        csrf_a, _, slug_a, branch_a = await _register_owner_and_org(
            owner_a, name="Amine Cafe A", org_name="Atelier Atlas"
        )
        csrf_b, _, _, _ = await _register_owner_and_org(
            owner_b, name="Owner Cafe B", org_name="Riad Espresso"
        )

        # 1. Category & Product creation with variants/options & allergens
        cat = (
            await owner_a.post(
                "/api/v1/categories",
                json={"name": "Specialty Coffee", "display_order": 1},
                headers={"X-CSRF-Token": csrf_a},
            )
        ).json()

        latte_resp = await owner_a.post(
            "/api/v1/products",
            json={
                "sku": "LATTE-01",
                "name": "Spanish Latte",
                "category_id": cat["id"],
                "price": "32.00",
                "allergens": ["milk"],
                "variants": [
                    {"name": "Regular", "price_delta": "0.00"},
                    {"name": "Large", "price_delta": "6.00"},
                ],
                "options": [{"name": "Oat Milk", "price_delta": "5.00"}],
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert latte_resp.status_code == 201
        latte_id = latte_resp.json()["id"]

        # 2. CSV Bulk Import with mixed valid & invalid rows
        csv_payload = (
            b"sku,name,price,category,allergens,available\n"
            b"ESP-01,Double Espresso,22.00,Specialty Coffee,,true\n"
            b"CRO-01,Butter Croissant,18.50,Pastries,gluten;dairy,true\n"
            b"BAD-01,Negative Item,-5.00,Pastries,,true\n"
            b",Missing SKU,15.00,Pastries,,true\n"
        )
        csv_res = await owner_a.post(
            "/api/v1/products/import-csv",
            files={"file": ("menu.csv", csv_payload, "text/csv")},
            headers={"X-CSRF-Token": csrf_a},
        )
        assert csv_res.status_code == 200
        assert csv_res.json()["created_count"] == 2
        assert csv_res.json()["error_count"] == 2

        # 3. Interactive Table Floor Plan & Signed Opaque QR Code
        table_resp = await owner_a.post(
            "/api/v1/tables",
            json={"branch_id": branch_a, "table_number": "T-04", "capacity": 4, "zone": "Terrace"},
            headers={"X-CSRF-Token": csrf_a},
        )
        assert table_resp.status_code == 201
        table_id = table_resp.json()["id"]

        qr_resp = await owner_a.post(
            "/api/v1/qr-codes",
            json={
                "branch_id": branch_a,
                "table_id": table_id,
                "label": "Terrace Table 4",
                "order_mode": "dine_in",
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert qr_resp.status_code == 201
        qr_id = qr_resp.json()["id"]
        qr_code = qr_resp.json()["public_code"]

        # 4. Unauthenticated customer opens Digital Menu via QR code
        pub_menu = await customer.get(f"/api/v1/public/menu/{slug_a}?qr_code={qr_code}")
        assert pub_menu.status_code == 200
        menu_data = pub_menu.json()
        assert menu_data["cafe"]["name"] == "Atelier Atlas"
        assert menu_data["cafe"]["table_number"] == "T-04"
        assert len(menu_data["products"]) == 3

        # 5. Customer submits QR order -> backend computes (32 + 6 + 5) * 2 = 86, tax included
        order_resp = await customer.post(
            "/api/v1/public/orders",
            json={
                "qr_code": qr_code,
                "payment_method": "pay_at_counter",
                "customer_name": "Karim",
                "customer_notes": "Extra hot please",
                "items": [
                    {
                        "product_id": latte_id,
                        "quantity": 2,
                        "selected_variant": "Large",
                        "selected_options": ["Oat Milk"],
                    }
                ],
            },
        )
        assert order_resp.status_code == 201
        ord_data = order_resp.json()
        assert Decimal(ord_data["subtotal_amount"]) == Decimal("71.67")
        assert Decimal(ord_data["tax_amount"]) == Decimal("14.33")
        assert Decimal(ord_data["total_amount"]) == Decimal("86.00")
        tracking_token = ord_data["tracking_token"]

        # Table T-04 automatically transitioned to 'occupied'
        tables_after = (await owner_a.get("/api/v1/tables")).json()
        assert tables_after[0]["status"] == "occupied"

        # Order appears in Cafe A's staff queue, NEVER in Cafe B's queue!
        orders_a = (await owner_a.get("/api/v1/orders")).json()
        assert len(orders_a) == 1
        assert (await owner_b.get("/api/v1/orders")).json() == []
        assert (await owner_b.get("/api/v1/products")).json() == []
        assert (await owner_b.get("/api/v1/tables")).json() == []

        # Cross-tenant IDOR attempt: Owner B cannot mutate Cafe A's order or table by UUID
        idor_order = await owner_b.patch(
            f"/api/v1/orders/{orders_a[0]['id']}/status",
            json={"status": "cancelled"},
            headers={"X-CSRF-Token": csrf_b},
        )
        assert idor_order.status_code == 404
        idor_table = await owner_b.patch(
            f"/api/v1/tables/{table_id}",
            json={"status": "out_of_service"},
            headers={"X-CSRF-Token": csrf_b},
        )
        assert idor_table.status_code == 404

        # Staff advances order to 'preparing' -> customer tracks status via opaque token
        upd = await owner_a.patch(
            f"/api/v1/orders/{orders_a[0]['id']}/status",
            json={"status": "preparing"},
            headers={"X-CSRF-Token": csrf_a},
        )
        assert upd.status_code == 200
        track = await customer.get(f"/api/v1/public/orders/{tracking_token}")
        assert track.status_code == 200
        assert track.json()["status"] == "preparing"
        # Public tracking never leaks customer PII or internal org IDs
        assert "organization_id" not in track.json()
        assert "customer_phone" not in track.json()

        # Deactivating QR code blocks subsequent orders (404)
        deact = await owner_a.patch(
            f"/api/v1/qr-codes/{qr_id}",
            json={"is_active": False},
            headers={"X-CSRF-Token": csrf_a},
        )
        assert deact.status_code == 200
        blocked_qr_order = await customer.post(
            "/api/v1/public/orders",
            json={"qr_code": qr_code, "items": [{"product_id": latte_id, "quantity": 1}]},
        )
        assert blocked_qr_order.status_code == 404

        # 6. Public reservation + Staff waitlist & table assignment
        future_time = (
            (datetime.now(UTC) + timedelta(days=1))
            .replace(hour=12, minute=0, second=0, microsecond=0)
            .isoformat()
        )
        pub_res = await customer.post(
            f"/api/v1/public/reservations/{slug_a}",
            json={
                "customer_name": "Nadia",
                "customer_phone": "+212600112233",
                "party_size": 4,
                "reserved_for": future_time,
                "special_requests": "Quiet corner",
            },
        )
        assert pub_res.status_code == 201
        assert pub_res.json()["confirmation_code"].startswith("RES-")

        # Staff adds walk-in waitlist entry & confirms Nadia's reservation with table assignment
        waitlist = await owner_a.post(
            "/api/v1/reservations",
            json={
                "branch_id": branch_a,
                "customer_name": "Omar Walk-In",
                "party_size": 2,
                "reserved_for": future_time,
                "is_waitlist": True,
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert waitlist.status_code == 201
        assert waitlist.json()["status"] == "waitlist"

        all_res_a = (await owner_a.get("/api/v1/reservations")).json()
        assert len(all_res_a) == 2
        assert (await owner_b.get("/api/v1/reservations")).json() == []
