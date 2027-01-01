"""Live PostgreSQL 18 regressions: tax-inclusive prices, stock, revenue, loyalty, fake orders."""

from __future__ import annotations

import os
import secrets
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient, Response

from app.services.order_effects import split_tax_inclusive

requires_live_pg = pytest.mark.skipif(
    os.environ.get("RUN_PG_TESTS") != "1",
    reason="Set RUN_PG_TESTS=1 with live PostgreSQL 18 to execute order tests.",
)


@pytest.mark.parametrize(
    ("total", "rate", "net", "tax"),
    [
        ("40.00", "20.00", "33.33", "6.67"),
        ("0.00", "20.00", "0.00", "0.00"),
        ("55.50", "0.00", "55.50", "0.00"),
        ("0.01", "10.00", "0.01", "0.00"),
    ],
)
def test_tax_is_extracted_from_the_displayed_price(
    total: str, rate: str, net: str, tax: str
) -> None:
    assert split_tax_inclusive(Decimal(total), Decimal(rate)) == (Decimal(net), Decimal(tax))


@dataclass
class Cafe:
    client: AsyncClient
    csrf: str
    slug: str
    branch_id: str
    product_id: str
    stock_id: str
    table_id: str
    qr_code: str

    async def send(self, method: str, path: str, body: dict[str, Any] | None = None) -> Response:
        return await self.client.request(
            method, f"/api/v1/{path}", json=body, headers={"X-CSRF-Token": self.csrf}
        )

    async def stock(self) -> Decimal:
        rows = (await self.client.get("/api/v1/inventory/items")).json()
        return Decimal(next(r["current_quantity"] for r in rows if r["id"] == self.stock_id))

    async def set_status(
        self, order_id: str, status: str, payment: str | None = None
    ) -> Response:
        body = {"status": status} | ({"payment_status": payment} if payment else {})
        return await self.send("PATCH", f"orders/{order_id}/status", body)

    async def qr_order(self, quantity: int = 1, **extra: Any) -> Response:
        return await self.client.post(
            "/api/v1/public/orders",
            json={
                "qr_code": self.qr_code,
                "items": [{"product_id": self.product_id, "quantity": quantity}],
            }
            | extra,
        )

    async def order_id(self, order_number: str) -> str:
        rows = (await self.client.get("/api/v1/orders")).json()
        return str(next(r["id"] for r in rows if r["order_number"] == order_number))


@pytest.fixture()
async def cafe(api_client: AsyncClient) -> AsyncGenerator[Cafe, None]:
    email = f"orders.{secrets.token_hex(6)}@cafe-orders.ma"
    password = "OrdersStrongPass!2026"
    await api_client.post(
        "/api/v1/auth/register",
        json={"full_name": "Orders Owner", "email": email, "password": password},
    )
    login = await api_client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    c = Cafe(api_client, str(login.json()["csrf_token"]), "", "", "", "", "", "")
    org = await c.send(
        "POST",
        "organizations",
        {"name": "Order Rules Cafe", "tax_rate_percent": "20.00", "currency": "MAD"},
    )
    c.slug = org.json()["slug"]
    c.branch_id = (await api_client.get("/api/v1/branches")).json()[0]["id"]
    c.product_id = (
        await c.send("POST", "products", {"sku": "L1", "name": "Latte", "price": "40.00"})
    ).json()["id"]
    c.stock_id = (
        await c.send(
            "POST",
            "inventory/items",
            {
                "branch_id": c.branch_id,
                "linked_product_id": c.product_id,
                "sku": "CUPS-1",
                "name": "Latte cups",
                "unit": "unit",
                "initial_quantity": "10",
                "min_stock_level": "0",
                "unit_cost": "5",
            },
        )
    ).json()["id"]
    c.table_id = (
        await c.send(
            "POST", "tables", {"branch_id": c.branch_id, "table_number": "T1", "capacity": 4}
        )
    ).json()["id"]
    c.qr_code = (
        await c.send(
            "POST",
            "qr-codes",
            {"branch_id": c.branch_id, "table_id": c.table_id, "label": "Table T1"},
        )
    ).json()["public_code"]
    yield c


@requires_live_pg
async def test_customer_pays_the_menu_price_and_stock_waits_for_staff(cafe: Cafe) -> None:
    placed = (await cafe.qr_order(3)).json()
    assert Decimal(placed["total_amount"]) == Decimal("120.00")
    assert Decimal(placed["subtotal_amount"]) + Decimal(placed["tax_amount"]) == Decimal("120.00")
    assert await cafe.stock() == Decimal("10")

    oid = await cafe.order_id(placed["order_number"])
    assert (await cafe.set_status(oid, "confirmed")).status_code == 200
    assert await cafe.stock() == Decimal("7")
    assert (await cafe.set_status(oid, "preparing")).status_code == 200
    assert await cafe.stock() == Decimal("7")

    assert (await cafe.set_status(oid, "cancelled")).status_code == 200
    assert await cafe.stock() == Decimal("10")
    assert (await cafe.set_status(oid, "cancelled")).status_code == 200
    assert await cafe.stock() == Decimal("10")
    assert (await cafe.set_status(oid, "confirmed")).status_code == 409


@requires_live_pg
async def test_staff_order_uses_stock_and_cancel_returns_only_what_was_taken(cafe: Cafe) -> None:
    body = {
        "branch_id": cafe.branch_id,
        "order_mode": "takeaway",
        "items": [{"product_id": cafe.product_id, "quantity": 12}],
    }
    order = (await cafe.send("POST", "orders", body)).json()
    assert await cafe.stock() == Decimal("0")
    assert (await cafe.set_status(order["id"], "cancelled")).status_code == 200
    assert await cafe.stock() == Decimal("10")


@requires_live_pg
async def test_fake_orders_are_refused(cafe: Cafe) -> None:
    items = [{"product_id": cafe.product_id, "quantity": 1}]
    no_qr = {"org_slug": cafe.slug, "table_number": "T1", "items": items}
    refused = await cafe.client.post("/api/v1/public/orders", json=no_qr)
    assert (refused.status_code, refused.json()["code"]) == (422, "table_qr_required")

    takeaway = await cafe.client.post(
        "/api/v1/public/orders", json=no_qr | {"order_mode": "takeaway"}
    )
    assert takeaway.status_code == 201
    assert takeaway.json()["table_number"] is None

    too_many = await cafe.qr_order(31)
    assert (too_many.status_code, too_many.json()["code"]) == (422, "order_too_large")
    sold_out = await cafe.qr_order(11)
    assert (sold_out.status_code, sold_out.json()["code"]) == (422, "insufficient_stock")
    assert await cafe.stock() == Decimal("10")

    guessed = (await cafe.client.get(f"/api/v1/public/menu/{cafe.slug}?table=T1")).json()
    assert guessed["cafe"]["table_number"] == "T1"
    assert guessed["cafe"]["qr_code"] is None


@requires_live_pg
async def test_only_paid_orders_count_as_revenue(cafe: Cafe) -> None:
    paid = (await cafe.qr_order(1)).json()
    await cafe.qr_order(2)
    paid_id = await cafe.order_id(paid["order_number"])
    assert (await cafe.set_status(paid_id, "confirmed", "paid")).status_code == 200

    ov = (await cafe.client.get("/api/v1/analytics/overview?period=today")).json()
    assert Decimal(ov["total_revenue"]) == Decimal("40.00")
    assert Decimal(ov["unpaid_revenue"]) == Decimal("80.00")
    assert Decimal(ov["average_basket"]) == Decimal("40.00")
    assert (ov["orders_count"], ov["qr_orders_count"]) == (2, 2)
    assert sum(Decimal(d["revenue"]) for d in ov["daily_series"]) == Decimal("40.00")

    fin = (await cafe.client.get("/api/v1/analytics/financial?period=today")).json()
    assert Decimal(fin["gross_sales_revenue"]) == Decimal("40.00")
    assert Decimal(fin["net_sales_ex_tax"]) == Decimal("33.33")
    assert Decimal(fin["unpaid_orders_revenue"]) == Decimal("80.00")

    daily = (await cafe.client.get("/api/v1/analytics/daily-report/preview")).json()
    assert Decimal(daily["total_revenue"]) == Decimal("40.00")
    assert daily["qr_orders_count"] == 2

    assert (await cafe.set_status(paid_id, "confirmed", "unpaid")).status_code == 409
    assert (await cafe.set_status(paid_id, "confirmed", "refunded")).status_code == 200
    ov = (await cafe.client.get("/api/v1/analytics/overview?period=today")).json()
    assert Decimal(ov["total_revenue"]) == Decimal("0.00")


@requires_live_pg
async def test_completed_orders_are_final_but_can_still_be_paid(cafe: Cafe) -> None:
    oid = await cafe.order_id((await cafe.qr_order(1)).json()["order_number"])
    assert (await cafe.set_status(oid, "completed")).status_code == 200
    assert (await cafe.set_status(oid, "pending")).status_code == 409
    assert (await cafe.set_status(oid, "cancelled")).status_code == 409
    assert (await cafe.set_status(oid, "completed", "paid")).status_code == 200
    assert await cafe.stock() == Decimal("9")


@requires_live_pg
async def test_loyalty_points_need_a_payment_and_are_taken_back(cafe: Cafe) -> None:
    placed = await cafe.qr_order(
        3, loyalty_identifier="0600000001", join_loyalty=True, customer_name="Salma"
    )
    assert placed.json()["points_earned"] == 12
    oid = await cafe.order_id(placed.json()["order_number"])

    async def member() -> dict[str, Any]:
        rows: list[dict[str, Any]] = (await cafe.client.get("/api/v1/customers")).json()
        return rows[0]

    assert (await member())["loyalty_points"] == 0
    assert (await cafe.set_status(oid, "confirmed", "paid")).status_code == 200
    assert (await cafe.set_status(oid, "preparing", "paid")).status_code == 200
    paid = await member()
    assert (paid["loyalty_points"], paid["visits_count"]) == (12, 1)
    assert Decimal(paid["total_spent"]) == Decimal("120.00")

    assert (await cafe.set_status(oid, "preparing", "refunded")).status_code == 200
    assert (await cafe.set_status(oid, "cancelled")).status_code == 200
    back = await member()
    assert (back["loyalty_points"], back["visits_count"]) == (0, 0)
    assert Decimal(back["total_spent"]) == Decimal("0.00")
