"""Regressions: a QR order gets the best discount its customer really qualifies for."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from app.database.session import tenant_scoped_session
from app.models.customers import Customer, LoyaltyTransaction
from test_order_money_stock_loyalty import Cafe, cafe, requires_live_pg

__all__ = ["cafe"]

SALMA = {"loyalty_identifier": "0600000001", "customer_name": "Salma"}


async def _offer(cafe: Cafe, percent: int, **extra: Any) -> None:
    body = {
        "name": f"Offer {percent}",
        "headline": "Offer headline",
        "message_body": "Offer message",
        "discount_percent": str(percent),
        "auto_activate": True,
    }
    resp = await cafe.send("POST", "marketing/campaigns", body | extra)
    assert (resp.status_code, resp.json()["status"]) == (201, "active")


async def _total(cafe: Cafe, **extra: Any) -> Decimal:
    resp = await cafe.qr_order(1, **extra)
    assert resp.status_code == 201, resp.text
    return Decimal(resp.json()["total_amount"])


async def _refusal(cafe: Cafe, **extra: Any) -> tuple[int, str]:
    resp = await cafe.qr_order(1, **extra)
    return resp.status_code, resp.json()["code"]


async def _paid_visit(cafe: Cafe, **extra: Any) -> Decimal:
    placed = (await cafe.qr_order(1, **extra)).json()
    order_id = await cafe.order_id(placed["order_number"])
    assert (await cafe.set_status(order_id, "confirmed", "paid")).status_code == 200
    return Decimal(placed["total_amount"])


async def _segments(cafe: Cafe, phone: str) -> list[str]:
    resp = await cafe.client.post(
        f"/api/v1/public/menu/{cafe.slug}/loyalty-lookup", json={"identifier": phone}
    )
    segments: list[str] = resp.json()["offer_segments"]
    return segments


async def _member_last_seen(cafe: Cafe, phone: str, days_ago: int) -> None:
    """Add a member with one old visit; the loyalty ledger is append-only, so insert it."""
    branch = (await cafe.client.get("/api/v1/branches")).json()[0]
    org_id = uuid.UUID(branch["organization_id"])
    async with tenant_scoped_session(org_id) as db:
        member = Customer(
            organization_id=org_id, full_name="Member", phone_number=phone, visits_count=1
        )
        db.add(member)
        await db.flush()
        db.add(
            LoyaltyTransaction(
                organization_id=org_id,
                customer_id=member.id,
                transaction_type="earn",
                points_delta=4,
                balance_before=0,
                balance_after=4,
                created_at=datetime.now(UTC) - timedelta(days=days_ago),
            )
        )


@requires_live_pg
async def test_a_smaller_code_never_replaces_a_better_offer(cafe: Cafe) -> None:
    await _offer(cafe, 20)
    await _offer(cafe, 10, promo_code="TEN")
    await _offer(cafe, 30, promo_code="THIRTY")
    assert await _total(cafe) == Decimal("32.00")
    assert await _total(cafe, promo_code="TEN") == Decimal("32.00")
    assert await _total(cafe, promo_code="thirty") == Decimal("28.00")
    assert await _refusal(cafe, promo_code="NOPE") == (422, "invalid_promo_code")


@requires_live_pg
async def test_new_customer_offer_needs_an_account_without_a_paid_visit(cafe: Cafe) -> None:
    await _offer(cafe, 30, target_segment="new_customers")
    await _offer(cafe, 50, target_segment="new_customers", promo_code="NEW50")
    assert await _total(cafe) == Decimal("40.00")
    assert await _total(cafe, **SALMA) == Decimal("40.00")
    unreachable = {"loyalty_identifier": "abc", "join_loyalty": True}
    assert await _total(cafe, **unreachable) == Decimal("40.00")
    assert await _refusal(cafe, promo_code="NEW50") == (422, "offer_segment_ineligible")

    assert await _paid_visit(cafe, join_loyalty=True, **SALMA) == Decimal("28.00")
    assert await _segments(cafe, SALMA["loyalty_identifier"]) == []
    assert await _total(cafe, **SALMA) == Decimal("40.00")
    assert await _total(cafe) == Decimal("40.00")


@requires_live_pg
async def test_inactive_offer_uses_the_real_date_of_the_last_visit(cafe: Cafe) -> None:
    await _offer(cafe, 25, target_segment="inactive_30d")
    await _offer(cafe, 50, target_segment="inactive_30d", promo_code="BACK50")
    assert await _paid_visit(cafe, join_loyalty=True, **SALMA) == Decimal("40.00")
    assert await _total(cafe, **SALMA) == Decimal("40.00")
    assert await _refusal(cafe, promo_code="BACK50", **SALMA) == (422, "offer_segment_ineligible")
    assert await _refusal(cafe, promo_code="BACK50") == (422, "offer_segment_ineligible")

    for phone, days_ago in (("0600000029", 29), ("0600000031", 31)):
        await _member_last_seen(cafe, phone, days_ago)
    assert await _total(cafe, loyalty_identifier="0600000029") == Decimal("40.00")
    assert await _segments(cafe, "0600000029") == []
    back = {"loyalty_identifier": "0600000031"}
    assert await _segments(cafe, "0600000031") == ["inactive_30d"]
    assert await _total(cafe, promo_code="BACK50", **back) == Decimal("20.00")
    assert await _paid_visit(cafe, **back) == Decimal("30.00")
    assert await _total(cafe, **back) == Decimal("40.00")


@requires_live_pg
async def test_an_offer_with_a_condition_is_left_to_the_counter(cafe: Cafe) -> None:
    await _offer(cafe, 50, conditions_note="Pastries only")
    await _offer(cafe, 60, conditions_note="Before 11:00", promo_code="EARLY")
    assert await _total(cafe) == Decimal("40.00")
    assert await _refusal(cafe, promo_code="EARLY") == (422, "offer_needs_counter")
    # A blank condition is no condition.
    await _offer(cafe, 20, conditions_note="  ")
    assert await _total(cafe) == Decimal("32.00")
