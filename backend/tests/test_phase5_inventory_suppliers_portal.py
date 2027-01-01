"""Live PostgreSQL 18 tests for Phase 5 inventory, procurement, and supplier portal isolation."""

from __future__ import annotations

import base64
import json
import os
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from functools import partial

import pytest
from httpx import ASGITransport, AsyncClient, MockTransport, Request, Response
from pydantic import SecretStr
from sqlalchemy import text

from app.core.config import Settings, get_settings
from app.database.session import supplier_scoped_session
from app.main import create_app
from app.security.file_storage import MAX_INVOICE_DOCUMENT_BYTES

requires_live_pg = pytest.mark.skipif(
    os.environ.get("RUN_PG_TESTS") != "1",
    reason="Set RUN_PG_TESTS=1 with live PostgreSQL 18 to execute Phase 5 tests.",
)


async def _register_and_login(
    client: AsyncClient, *, name: str, email: str, password: str = "SupStrongPass!2026"
) -> tuple[str, str]:
    reg = await client.post(
        "/api/v1/auth/register",
        json={"full_name": name, "email": email, "password": password},
    )
    assert reg.status_code == 201
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    body = login.json()
    me = (await client.get("/api/v1/auth/me")).json()
    return str(body["csrf_token"]), str(me["user"]["id"])


async def _setup_cafe(client: AsyncClient, *, name: str, org_name: str) -> tuple[str, str, str]:
    email = f"inv.{secrets.token_hex(6)}@cafe-inv.ma"
    csrf, _ = await _register_and_login(client, name=name, email=email)
    org = (
        await client.post(
            "/api/v1/organizations",
            json={"name": org_name, "tax_rate_percent": "20.00", "currency": "MAD"},
            headers={"X-CSRF-Token": csrf},
        )
    ).json()
    branch_id = (await client.get("/api/v1/branches")).json()[0]["id"]
    return csrf, str(org["id"]), str(branch_id)


@requires_live_pg
async def test_invoice_ocr_prefills_a_reviewed_receipt_only(
    api_client: AsyncClient, test_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    csrf, _, branch = await _setup_cafe(api_client, name="OCR Owner", org_name="OCR local café")
    auth = {"X-CSRF-Token": csrf}
    supplier = await api_client.post(
        "/api/v1/suppliers", headers=auth,
        json={"supplier_code": "OCR", "company_name": "Atlas Roaster"},
    )
    assert supplier.status_code == 201
    item = await api_client.post(
        "/api/v1/inventory/items", headers=auth, json={
            "branch_id": branch, "sku": "OCR-BEANS", "name": "Coffee beans",
            "unit": "kg", "initial_quantity": "10.000",
        },
    )
    assert item.status_code == 201
    po_response = await api_client.post(
        "/api/v1/purchase-orders", headers=auth, json={
            "branch_id": branch, "supplier_id": supplier.json()["id"], "items": [{
                "inventory_item_id": item.json()["id"], "item_name": "Coffee beans",
                "unit": "kg", "quantity_ordered": "5.000", "unit_price": "120.00",
            }],
        },
    )
    assert po_response.status_code == 201
    po = po_response.json()
    assert (await api_client.post(
        f"/api/v1/purchase-orders/{po['id']}/decision", headers=auth, json={"decision": "approve"}
    )).status_code == 200

    url = f"/api/v1/inventory/invoices/extract?purchase_order_id={po['id']}"
    pdf = b"%PDF-1.7\n" + b" " * (MAX_INVOICE_DOCUMENT_BYTES - 9)
    invoice = {
        "is_supplier_invoice": True, "supplier_name": "Atlas Roaster", "invoice_number": "INV-1",
        "date": "2026-12-23", "confidence": 0.92, "items": [
            {"name": "COFFEE   BEANS", "quantity": 2.5, "unit": "kg", "unit_price": 150},
            {"name": "Other product", "quantity": None, "unit": None, "unit_price": None},
        ],
    }
    sends: list[int] = []
    response_mode = "valid"

    def gemini_mock(request: Request) -> Response:
        provider = json.loads(request.content)
        assert request.url.path.endswith(":generateContent")
        assert request.headers["x-goog-api-key"] == "local-mock-key"
        assert "tools" not in provider
        assert provider["generationConfig"]["responseMimeType"] == "application/json"
        inline = provider["contents"][0]["parts"][0]["inlineData"]
        assert inline["mimeType"] == "application/pdf"
        sends.append(len(base64.b64decode(inline["data"])))
        content = json.dumps(invoice) if response_mode == "valid" else "unstructured reply"
        if response_mode == "out_of_range":
            content = json.dumps({**invoice, "confidence": 1.1})
        return Response(200, json={
            "candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": content}]}}],
            "usageMetadata": {"promptTokenCount": 320, "candidatesTokenCount": 80},
        })

    monkeypatch.setattr(
        "app.ai.invoice_ocr.httpx.AsyncClient",
        partial(AsyncClient, transport=MockTransport(gemini_mock)),
    )
    files = {"file": ("invoice.pdf", pdf, "application/pdf")}
    assert (await api_client.post(url, headers=auth, files=files)).status_code == 503
    assert not sends
    test_settings.ai_gateway_provider = "openai_compatible"
    test_settings.ai_gateway_api_key = SecretStr("non-gemini-mock-key")
    assert (await api_client.post(url, headers=auth, files=files)).status_code == 503
    assert not sends
    test_settings.gemini_api_key = SecretStr("local-mock-key")

    mismatch = await api_client.post(
        url, headers=auth, files={"file": ("invoice.png", pdf, "image/png")}
    )
    assert mismatch.status_code == 415
    too_large = await api_client.post(
        url, headers=auth, files={"file": ("invoice.pdf", pdf + b"!", "application/pdf")}
    )
    assert too_large.status_code == 413
    assert not sends

    app = create_app(test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as other:
        other_csrf, _, _ = await _setup_cafe(
            other, name="Other OCR Owner", org_name="Other OCR café"
        )
        foreign = await other.post(url, headers={"X-CSRF-Token": other_csrf}, files=files)
        assert foreign.status_code == 404
    assert not sends

    extracted = await api_client.post(url, headers=auth, files=files)
    assert extracted.status_code == 200, extracted.text
    draft = extracted.json()
    assert sends == [MAX_INVOICE_DOCUMENT_BYTES]
    assert draft["requires_human_review"] is True
    assert draft["supplier_matches_purchase_order"] is True
    assert draft["invoice_number"] == "INV-1"
    assert draft["date"] == "2026-12-23"
    line_id = po["items"][0]["id"]
    assert draft["receipt_draft"] == [
        {
            "purchase_order_item_id": line_id, "quantity_received_now": "2.5",
            "quantity_received_before": "0.000",
        }
    ]
    assert (await api_client.get("/api/v1/supplier-invoices")).json() == []
    stock = (await api_client.get("/api/v1/inventory/items")).json()
    assert stock[0]["current_quantity"] == "10.000"
    usage = (await api_client.get("/api/v1/ai/usage")).json()
    assert usage["monthly_request_count"] == 1
    assert (usage["total_input_tokens"], usage["total_output_tokens"]) == (320, 80)

    response_mode = "malformed"
    bad = await api_client.post(url, headers=auth, files=files)
    assert bad.status_code == 502
    usage = (await api_client.get("/api/v1/ai/usage")).json()
    assert usage["monthly_request_count"] == 2
    assert (usage["total_input_tokens"], usage["total_output_tokens"]) == (640, 160)

    response_mode = "out_of_range"
    invalid = await api_client.post(url, headers=auth, files=files)
    assert invalid.status_code == 502
    assert invalid.json()["code"] == "invoice_ocr_failed"
    stock = (await api_client.get("/api/v1/inventory/items")).json()
    assert stock[0]["current_quantity"] == "10.000"

    receive_url = f"/api/v1/purchase-orders/{po['id']}/receive"
    excessive = await api_client.post(
        receive_url, headers=auth, json={"invoice_reviewed": True, "items": [
            {
                "purchase_order_item_id": line_id, "quantity_received_now": "6",
                "quantity_received_before": "0.000",
            },
        ]},
    )
    assert excessive.status_code == 409
    received = await api_client.post(
        receive_url, headers=auth, json={"invoice_reviewed": True, "items": draft["receipt_draft"]}
    )
    assert received.status_code == 200
    assert received.json()["status"] == "partially_received"
    repeated = await api_client.post(
        receive_url, headers=auth, json={"invoice_reviewed": True, "items": draft["receipt_draft"]}
    )
    assert repeated.status_code == 409
    stock = (await api_client.get("/api/v1/inventory/items")).json()
    assert stock[0]["current_quantity"] == "12.500"
    assert stock[0]["unit_cost"] == "120.00"


@requires_live_pg
async def test_phase5_inventory_transfers_procurement_and_supplier_portal_isolation(
    test_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.core.config.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.database.session.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.dependencies.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.v1.auth.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.v1.employees.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.v1.inventory.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.v1.health.get_settings", lambda: test_settings)

    app = create_app(test_settings)
    transport = ASGITransport(app=app)

    async with (
        AsyncClient(transport=transport, base_url="http://testserver") as owner_a,
        AsyncClient(transport=transport, base_url="http://testserver") as inv_mgr_a,
        AsyncClient(transport=transport, base_url="http://testserver") as owner_b,
        AsyncClient(transport=transport, base_url="http://testserver") as supplier_1_client,
    ):
        csrf_a, _, branch_a1 = await _setup_cafe(
            owner_a, name="Amine Owner A", org_name="Cafe Atlas Roastery"
        )
        csrf_b, _, _ = await _setup_cafe(owner_b, name="Owner B", org_name="Cafe Competitor B")

        # Create a 2nd branch for Cafe A to test atomic inter-branch stock transfers
        branch_a2_resp = await owner_a.post(
            "/api/v1/branches",
            json={"name": "Anfa Flagship", "code": "ANFA-02", "city": "Casablanca"},
            headers={"X-CSRF-Token": csrf_a},
        )
        assert branch_a2_resp.status_code == 201
        branch_a2 = str(branch_a2_resp.json()["id"])

        # Invite an Inventory Manager (has po.create + inventory.update, does NOT have po.approve)
        inv_mgr_email = f"invmgr.{secrets.token_hex(5)}@cafe-inv.ma"
        inv_invite = await owner_a.post(
            "/api/v1/invitations",
            json={
                "email": inv_mgr_email,
                "role_slug": "inventory_manager",
                "all_branches": True,
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert inv_invite.status_code == 201
        inv_mgr_token = inv_invite.json()["dev_invitation_token"]
        csrf_mgr, _ = await _register_and_login(
            inv_mgr_client := inv_mgr_a, name="Salma Stock", email=inv_mgr_email
        )
        assert (
            await inv_mgr_client.post(
                "/api/v1/invitations/accept",
                json={"token": inv_mgr_token},
                headers={"X-CSRF-Token": csrf_mgr},
            )
        ).status_code == 200

        # 1. Create inventory item + waste + overdraft rejection + branch transfer + alerts
        soon_expiry = (datetime.now(UTC).date() + timedelta(days=3)).isoformat()
        beans_resp = await inv_mgr_client.post(
            "/api/v1/inventory/items",
            json={
                "branch_id": branch_a1,
                "sku": "BEAN-ETH-01",
                "name": "Ethiopia Yirgacheffe Beans",
                "category": "coffee_beans",
                "item_type": "ingredient",
                "unit": "kg",
                "initial_quantity": "10.000",
                "min_stock_level": "6.000",
                "reorder_quantity": "15.000",
                "unit_cost": "180.00",
                "expiration_date": soon_expiry,
            },
            headers={"X-CSRF-Token": csrf_mgr},
        )
        assert beans_resp.status_code == 201
        beans_id = beans_resp.json()["id"]
        assert beans_resp.json()["is_expiring_soon"] is True
        assert beans_resp.json()["is_low_stock"] is False

        # Overdraft rejection (> 10 kg)
        bad_deduct = await inv_mgr_client.post(
            "/api/v1/inventory/movements",
            json={
                "inventory_item_id": beans_id,
                "movement_type": "waste",
                "quantity_delta": "25.000",
                "reason": "Impossible waste test",
            },
            headers={"X-CSRF-Token": csrf_mgr},
        )
        assert bad_deduct.status_code == 422

        # Record significant waste (-4.5 kg -> 5.5 kg left <= 6.0 min stock AND > 25% drop!)
        waste_resp = await inv_mgr_client.post(
            "/api/v1/inventory/movements",
            json={
                "inventory_item_id": beans_id,
                "movement_type": "waste",
                "quantity_delta": "4.500",
                "reason": "Humidity damage in storage",
            },
            headers={"X-CSRF-Token": csrf_mgr},
        )
        assert waste_resp.status_code == 201
        assert waste_resp.json()["unusual_change_flag"] is True
        assert Decimal(waste_resp.json()["quantity_after"]) == Decimal("5.500")

        # Verify alerts capture low_stock, expiring_soon, and unusual_change
        alerts = (await inv_mgr_client.get("/api/v1/inventory/alerts")).json()
        assert alerts["low_stock_count"] == 1
        assert alerts["expiring_soon_count"] == 1
        assert alerts["unusual_change_count"] == 1

        # Atomic branch transfer: 2.0 kg from Branch 1 -> Branch 2
        transfer_resp = await inv_mgr_client.post(
            "/api/v1/inventory/transfers",
            json={
                "source_inventory_item_id": beans_id,
                "destination_branch_id": branch_a2,
                "quantity": "2.000",
                "reason": "Weekend rush rebalancing",
            },
            headers={"X-CSRF-Token": csrf_mgr},
        )
        assert transfer_resp.status_code == 201
        assert len(transfer_resp.json()) == 2
        items_a = (await owner_a.get("/api/v1/inventory/items")).json()
        assert len(items_a) == 2
        qty_by_branch = {it["branch_id"]: Decimal(it["current_quantity"]) for it in items_a}
        assert qty_by_branch[branch_a1] == Decimal("3.500")
        assert qty_by_branch[branch_a2] == Decimal("2.000")

        # 2. Suppliers: Create Supplier 1 (portal) & Supplier 2 (separate supplier)
        sup1_resp = await owner_a.post(
            "/api/v1/suppliers",
            json={
                "supplier_code": "SUP-ATLAS-01",
                "company_name": "Atlas Specialty Roasters",
                "contact_name": "Youssef Roaster",
                "email": "orders@atlasroasters.ma",
                "portal_enabled": True,
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert sup1_resp.status_code == 201
        sup1_id = str(sup1_resp.json()["id"])

        sup2_resp = await owner_a.post(
            "/api/v1/suppliers",
            json={
                "supplier_code": "SUP-DAIRY-02",
                "company_name": "Casablanca Fresh Dairy",
                "portal_enabled": False,
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert sup2_resp.status_code == 201
        sup2_id = str(sup2_resp.json()["id"])

        # Invite Supplier 1 to the Restricted Supplier Portal
        sup1_email = f"sup1.{secrets.token_hex(5)}@atlasroasters.ma"
        sup_inv = await owner_a.post(
            f"/api/v1/suppliers/{sup1_id}/portal-invitations",
            json={"contact_email": sup1_email, "contact_name": "Youssef"},
            headers={"X-CSRF-Token": csrf_a},
        )
        assert sup_inv.status_code == 201
        sup_access_id = sup_inv.json()["id"]
        sup_raw_token = sup_inv.json()["dev_invitation_token"]

        csrf_sup1, sup1_user_id = await _register_and_login(
            supplier_1_client, name="Youssef Roaster", email=sup1_email
        )
        accept_resp = await supplier_1_client.post(
            "/api/v1/supplier-portal/invitations/accept",
            json={"token": sup_raw_token},
            headers={"X-CSRF-Token": csrf_sup1},
        )
        assert accept_resp.status_code == 200
        assert accept_resp.json()["supplier_id"] == sup1_id
        assert accept_resp.json()["cafe_display_name"] == "Cafe Atlas Roastery"

        # 3. ADVERSARIAL SUPPLIER ISOLATION CHECKS (API + Direct PostgreSQL RLS)
        # Supplier 1 MUST NOT access ANY internal cafe endpoint
        for forbidden_path in (
            "/api/v1/orders",
            "/api/v1/employees",
            "/api/v1/inventory/items",
            "/api/v1/suppliers",
            "/api/v1/audit-logs",
        ):
            r = await supplier_1_client.get(forbidden_path)
            assert r.status_code in (400, 403), (
                f"Expected block on {forbidden_path}, got {r.status_code}"
            )

        # Supplier 1 MUST NOT access Supplier 2's portal endpoints
        assert (
            await supplier_1_client.get(f"/api/v1/supplier-portal/{sup2_id}/profile")
        ).status_code == 403
        assert (
            await supplier_1_client.get(f"/api/v1/supplier-portal/{sup2_id}/purchase-orders")
        ).status_code == 403

        # Direct SQL RLS verification inside supplier_scoped_session(sup1)
        async with supplier_scoped_session(
            uuid.UUID(sup1_id), user_id=uuid.UUID(sup1_user_id)
        ) as db:
            inv_rows = (await db.execute(text("SELECT id FROM inventory_items"))).fetchall()
            mov_rows = (await db.execute(text("SELECT id FROM stock_movements"))).fetchall()
            emp_rows = (await db.execute(text("SELECT id FROM employee_profiles"))).fetchall()
            sup_rows = (await db.execute(text("SELECT id FROM suppliers"))).fetchall()
            assert inv_rows == []
            assert mov_rows == []
            assert emp_rows == []
            assert [str(row[0]) for row in sup_rows] == [sup1_id]

        # 4. Supplier catalogue -> Inventory Mgr drafts PO -> Owner approves -> Goods Receipt
        cat_item = await supplier_1_client.post(
            f"/api/v1/supplier-portal/{sup1_id}/catalogue",
            json={
                "supplier_sku": "ATLAS-YIRG-1KG",
                "item_name": "Ethiopia Yirgacheffe Washed 1kg",
                "unit": "kg",
                "unit_price": "175.00",
                "min_order_quantity": "5.000",
                "lead_time_days": 2,
            },
            headers={"X-CSRF-Token": csrf_sup1},
        )
        assert cat_item.status_code == 201
        cat_item_id = cat_item.json()["id"]

        # Inventory manager drafts a PO (10 kg * 175 = 1750 + 20% VAT = 2100 MAD)
        po_resp = await inv_mgr_client.post(
            "/api/v1/purchase-orders",
            json={
                "branch_id": branch_a1,
                "supplier_id": sup1_id,
                "submit_for_approval": True,
                "items": [
                    {
                        "inventory_item_id": beans_id,
                        "supplier_catalogue_item_id": cat_item_id,
                        "item_name": "Ethiopia Yirgacheffe Beans",
                        "unit": "kg",
                        "quantity_ordered": "10.000",
                    }
                ],
            },
            headers={"X-CSRF-Token": csrf_mgr},
        )
        assert po_resp.status_code == 201
        po_data = po_resp.json()
        po_id = po_data["id"]
        po_item_id = po_data["items"][0]["id"]
        assert po_data["status"] == "pending_approval"
        assert Decimal(po_data["total_amount"]) == Decimal("2100.00")

        # Unapproved PO is NOT visible to Supplier 1 yet!
        assert (
            await supplier_1_client.get(f"/api/v1/supplier-portal/{sup1_id}/purchase-orders")
        ).json() == []

        # Inventory Manager cannot self-approve financial purchase orders (po.approve -> 403)
        mgr_approve = await inv_mgr_client.post(
            f"/api/v1/purchase-orders/{po_id}/decision",
            json={"decision": "approve"},
            headers={"X-CSRF-Token": csrf_mgr},
        )
        assert mgr_approve.status_code == 403

        # Owner approves the PO -> sent_to_supplier
        own_approve = await owner_a.post(
            f"/api/v1/purchase-orders/{po_id}/decision",
            json={"decision": "approve", "approval_notes": "Approved for weekly roast"},
            headers={"X-CSRF-Token": csrf_a},
        )
        assert own_approve.status_code == 200
        assert own_approve.json()["status"] == "sent_to_supplier"

        # Supplier 1 sees approved PO, confirms it, updates delivery, and submits PDF invoice
        portal_pos = (
            await supplier_1_client.get(f"/api/v1/supplier-portal/{sup1_id}/purchase-orders")
        ).json()
        assert len(portal_pos) == 1
        assert portal_pos[0]["id"] == po_id

        conf = await supplier_1_client.post(
            f"/api/v1/supplier-portal/{sup1_id}/purchase-orders/{po_id}/confirm",
            headers={"X-CSRF-Token": csrf_sup1},
        )
        assert conf.status_code == 200
        assert conf.json()["status"] == "supplier_confirmed"

        deliv = await supplier_1_client.put(
            f"/api/v1/supplier-portal/{sup1_id}/purchase-orders/{po_id}/delivery",
            json={
                "tracking_reference": "TRK-CASA-998",
                "carrier_name": "Atlas Cold Van",
                "status": "in_transit",
            },
            headers={"X-CSRF-Token": csrf_sup1},
        )
        assert deliv.status_code == 200
        assert deliv.json()["status"] == "in_transit"

        # Supplier submits invoice + valid PDF attachment (HTML spoof rejected with 422)
        inv_resp = await supplier_1_client.post(
            f"/api/v1/supplier-portal/{sup1_id}/invoices",
            json={
                "purchase_order_id": po_id,
                "invoice_number": "INV-2026-0042",
                "issue_date": datetime.now(UTC).date().isoformat(),
                "amount": "2100.00",
                "currency": "MAD",
            },
            headers={"X-CSRF-Token": csrf_sup1},
        )
        assert inv_resp.status_code == 201
        invoice_id = inv_resp.json()["id"]

        bad_pdf = await supplier_1_client.post(
            f"/api/v1/supplier-portal/{sup1_id}/invoices/{invoice_id}/file",
            files={
                "file": ("evil.pdf", b"<html><script>alert(1)</script></html>", "application/pdf")
            },
            headers={"X-CSRF-Token": csrf_sup1},
        )
        assert bad_pdf.status_code == 422

        valid_pdf = await supplier_1_client.post(
            f"/api/v1/supplier-portal/{sup1_id}/invoices/{invoice_id}/file",
            files={
                "file": ("invoice.pdf", b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n", "application/pdf")
            },
            headers={"X-CSRF-Token": csrf_sup1},
        )
        assert valid_pdf.status_code == 200
        assert valid_pdf.json()["file_id"] is not None

        # Cafe A downloads the private PDF invoice cleanly; Cafe B is blocked (404)
        dl_a = await owner_a.get(f"/api/v1/supplier-invoices/{invoice_id}/file")
        assert dl_a.status_code == 200
        assert dl_a.headers["content-type"].startswith("application/pdf")
        assert dl_a.content.startswith(b"%PDF-1.7")
        assert (
            await owner_b.get(f"/api/v1/supplier-invoices/{invoice_id}/file")
        ).status_code == 404

        # Supplier <-> Cafe messaging works and stays scoped
        msg_sup = await supplier_1_client.post(
            f"/api/v1/supplier-portal/{sup1_id}/messages",
            json={"purchase_order_id": po_id, "body": "Arriving tomorrow at 09:00"},
            headers={"X-CSRF-Token": csrf_sup1},
        )
        assert msg_sup.status_code == 201
        cafe_msgs = (await owner_a.get(f"/api/v1/suppliers/{sup1_id}/messages")).json()
        assert len(cafe_msgs) == 1
        assert cafe_msgs[0]["sender_type"] == "supplier"

        # More than ordered is refused, in one line or split over two
        for quantities in (["11.000"], ["6.000", "6.000"]):
            too_much = await inv_mgr_client.post(
                f"/api/v1/purchase-orders/{po_id}/receive",
                json={
                    "items": [
                        {"purchase_order_item_id": po_item_id, "quantity_received_now": q}
                        for q in quantities
                    ]
                },
                headers={"X-CSRF-Token": csrf_mgr},
            )
            assert too_much.status_code == 409
            assert too_much.json()["code"] == "receipt_exceeds_order"

        # 5. Goods receipt atomically credits Branch 1 inventory (3.5 + 10.0 = 13.5 kg!)
        receipt = await inv_mgr_client.post(
            f"/api/v1/purchase-orders/{po_id}/receive",
            json={
                "notes": "All 10 bags verified",
                "items": [
                    {"purchase_order_item_id": po_item_id, "quantity_received_now": "10.000"}
                ],
            },
            headers={"X-CSRF-Token": csrf_mgr},
        )
        assert receipt.status_code == 200
        assert receipt.json()["status"] == "received"
        updated_items_a = (await owner_a.get("/api/v1/inventory/items")).json()
        beans_after = next(it for it in updated_items_a if it["id"] == beans_id)
        assert Decimal(beans_after["current_quantity"]) == Decimal("13.500")
        assert Decimal(beans_after["unit_cost"]) == Decimal("175.00")
        assert beans_after["is_low_stock"] is False

        # 6. Cross-tenant isolation: Cafe B sees ZERO Cafe A inventory, suppliers, POs, or invoices
        assert (await owner_b.get("/api/v1/inventory/items")).json() == []
        assert (await owner_b.get("/api/v1/suppliers")).json() == []
        assert (await owner_b.get("/api/v1/purchase-orders")).json() == []
        assert (await owner_b.get("/api/v1/supplier-invoices")).json() == []
        assert (
            await owner_b.post(
                f"/api/v1/purchase-orders/{po_id}/decision",
                json={"decision": "reject"},
                headers={"X-CSRF-Token": csrf_b},
            )
        ).status_code == 404

        # 7. Revoking supplier portal access immediately blocks further portal calls (403)
        rev = await owner_a.post(
            f"/api/v1/suppliers/{sup1_id}/portal-access/{sup_access_id}/revoke",
            headers={"X-CSRF-Token": csrf_a},
        )
        assert rev.status_code == 200
        assert (
            await supplier_1_client.get(f"/api/v1/supplier-portal/{sup1_id}/purchase-orders")
        ).status_code == 403
