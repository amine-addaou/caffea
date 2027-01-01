"""Regressions: till imports must record every sale once, at the amount really paid."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from test_order_money_stock_loyalty import Cafe, cafe, requires_live_pg

__all__ = ["cafe"]

POS = "operations/pos-connector"


async def _configure(cafe: Cafe) -> str:
    resp = await cafe.send("POST", f"{POS}/configure", {"branch_id": cafe.branch_id})
    assert resp.status_code == 200
    return next(
        v
        for v in resp.json().values()
        if isinstance(v, str) and v.startswith("pos_") and len(v) > 20
    )


async def _import(cafe: Cafe, content: str) -> tuple[int, dict[str, Any]]:
    resp = await cafe.client.post(
        f"/api/v1/{POS}/import-csv",
        files={"file": ("z.csv", content.encode(), "text/csv")},
        headers={"X-CSRF-Token": cafe.csrf},
    )
    return resp.status_code, resp.json()


async def _totals(cafe: Cafe) -> list[Decimal]:
    orders = (await cafe.client.get("/api/v1/orders")).json()
    return sorted(Decimal(o["total_amount"]) for o in orders)


async def _hook(cafe: Cafe, secret: str, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    resp = await cafe.client.post(
        f"/api/v1/{POS}/webhook/{cafe.slug}",
        json=body,
        headers={"X-POS-Webhook-Secret": secret},
    )
    return resp.status_code, resp.json()


def _receipt(number: str, price: int = 40, **extra: Any) -> dict[str, Any]:
    line = {"item_name": "Latte", "quantity": 1, "price": price}
    return {"receipt_number": number, "line_items": [line]} | extra


@requires_live_pg
async def test_two_days_without_ticket_numbers_are_both_kept(cafe: Cafe) -> None:
    await _configure(cafe)
    day_one = "produit,qte,prix\nLatte,1,40\n"
    assert (await _import(cafe, day_one))[1]["orders_imported"] == 1
    assert (await _import(cafe, "produit,qte,prix\nLatte,1,55\n"))[1]["orders_imported"] == 1
    assert await _totals(cafe) == [Decimal("40.00"), Decimal("55.00")]
    assert await cafe.stock() == Decimal("8")

    _, again = await _import(cafe, day_one)
    assert (again["orders_imported"], again["orders_already_imported"]) == (0, 1)
    assert again["items_imported"] == 0
    assert await _totals(cafe) == [Decimal("40.00"), Decimal("55.00")]
    assert await cafe.stock() == Decimal("8")


@requires_live_pg
async def test_line_total_columns_are_never_multiplied(cafe: Cafe) -> None:
    await _configure(cafe)
    await _import(cafe, "ticket,produit,qte,total\nA1,Latte,3,120\n")
    await _import(cafe, "ticket;produit;qte;montant\nA2;Latte;3;100,00\n")
    # A unit price still wins when the file has both columns.
    await _import(cafe, "ticket,produit,qte,prix,total\nA3,Latte,2,40,80\n")
    assert await _totals(cafe) == [Decimal("80.00"), Decimal("100.00"), Decimal("120.00")]


@requires_live_pg
async def test_too_many_tickets_are_refused_instead_of_cut(cafe: Cafe) -> None:
    await _configure(cafe)
    status, body = await _import(cafe, "produit,qte,prix\n" + "Latte,1,40\n" * 101)
    assert (status, body["code"]) == (422, "pos_import_too_many_tickets")
    assert await _totals(cafe) == []


@requires_live_pg
async def test_live_till_without_price_uses_the_menu_or_is_refused(cafe: Cafe) -> None:
    secret = await _configure(cafe)
    menu = (await cafe.client.get("/api/v1/products")).json()
    latte = next(Decimal(p["price"]) for p in menu if p["name"] == "Latte")

    status, body = await _hook(cafe, secret, {"ticket": "N1", "items": [{"name": "Latte"}]})
    assert (status, Decimal(body["total_amount"])) == (201, latte)
    status, body = await _hook(cafe, secret, {"ticket": "N2", "items": [{"name": "Mystery"}]})
    assert (status, body["code"]) == (422, "pos_price_missing")
    # A price of zero that the till really sent (a free item) stays zero.
    free = {"ticket": "N3", "items": [{"name": "Latte", "price": 0}]}
    status, body = await _hook(cafe, secret, free)
    assert (status, Decimal(body["total_amount"])) == (201, Decimal("0"))
    assert await _totals(cafe) == [Decimal("0.00"), latte]


@requires_live_pg
async def test_loyverse_saves_every_receipt_and_no_refund(cafe: Cafe) -> None:
    secret = await _configure(cafe)
    batch = {"receipts": [_receipt("L1"), _receipt("L2", 55)]}
    assert (await _hook(cafe, secret, batch))[0] == 201
    assert await _totals(cafe) == [Decimal("40.00"), Decimal("55.00")]
    # The till sends the same call again when it got no answer.
    assert (await _hook(cafe, secret, batch))[1]["already_imported"] is True

    refund = {"receipts": [_receipt("L3", receipt_type="REFUND")]}
    status, body = await _hook(cafe, secret, refund)
    assert (status, body) == (201, {"status": "ignored", "reason": "not_a_sale"})
    cancelled = {"receipts": [_receipt("L4", cancelled_at="2027-01-01T10:00:00Z")]}
    assert (await _hook(cafe, secret, cancelled))[1]["status"] == "ignored"
    mixed = {"receipts": [_receipt("L5", receipt_type="REFUND"), _receipt("L6", 30)]}
    assert (await _hook(cafe, secret, mixed))[1]["order_number"] == "L6"
    assert await _totals(cafe) == [Decimal("30.00"), Decimal("40.00"), Decimal("55.00")]


@requires_live_pg
async def test_one_bad_receipt_leaves_nothing_half_recorded(cafe: Cafe) -> None:
    secret = await _configure(cafe)
    bad = {"receipt_number": "B2", "line_items": [{"item_name": "Mystery", "quantity": 1}]}
    status, body = await _hook(cafe, secret, {"receipts": [_receipt("B1"), bad]})
    assert (status, body["code"]) == (422, "pos_price_missing")
    assert await _totals(cafe) == []
