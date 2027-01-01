"""Regressions: booking rules, POS connector access, and a menu import that never guesses."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest

from app.schemas.phase4 import AiMenuProductDraft
from app.security.rbac import ALL_PERMISSION_CODES, ROLE_TEMPLATES
from app.services.cafe_hours import is_open_at
from app.services.menu_ai_import_service import _enrich_product_draft
from test_order_money_stock_loyalty import Cafe, cafe, requires_live_pg

__all__ = ["cafe"]

LATE = {
    "fri": {"open": "18:00", "close": "02:00", "closed": False},
    "sat": {"open": "00:00", "close": "00:00", "closed": True},
}


@pytest.mark.parametrize(
    ("hours", "moment", "expected"),
    [
        (None, datetime(2030, 1, 7, 12, tzinfo=UTC), True),
        (None, datetime(2030, 1, 7, 3, tzinfo=UTC), False),
        (None, datetime(2030, 1, 7, 23, tzinfo=UTC), False),
        # Friday night service runs into Saturday even though Saturday itself is closed.
        (LATE, datetime(2030, 1, 4, 23, tzinfo=UTC), True),
        (LATE, datetime(2030, 1, 5, 1, tzinfo=UTC), True),
        (LATE, datetime(2030, 1, 5, 12, tzinfo=UTC), False),
        (LATE, datetime(2030, 1, 4, 1, tzinfo=UTC), False),
    ],
)
def test_is_open_at(hours: dict[str, Any] | None, moment: datetime, expected: bool) -> None:
    assert is_open_at(hours, "UTC", moment) is expected


def test_pos_connector_uses_a_permission_that_owner_and_manager_really_have() -> None:
    assert "branches.manage" in ALL_PERMISSION_CODES
    holders = {
        slug
        for slug, role in ROLE_TEMPLATES.items()
        if "branches.manage" in tuple(role["permissions"])  # type: ignore[arg-type]
    }
    assert holders == {"owner", "general_manager"}


def test_menu_import_flags_missing_facts_instead_of_guessing() -> None:
    draft = _enrich_product_draft(
        AiMenuProductDraft(
            name="قهوة نص نص",
            category_name="Cafés",
            price=Decimal("0"),
            ai_enriched_fields=["price", "allergens", "description"],
        ),
        default_currency="MAD",
    )
    assert draft.name == "قهوة نص نص"
    assert draft.price == Decimal("0.00")
    assert (draft.ingredients, draft.allergens) == ([], [])
    assert draft.needs_review_fields == ["price", "ingredients", "allergens"]
    assert draft.ai_enriched_fields == ["description", "preparation_notes"]


def _slot(hour: int = 12, days: int = 2) -> datetime:
    day = datetime.now(UTC) + timedelta(days=days)
    return day.replace(hour=hour, minute=0, second=0, microsecond=0)


@requires_live_pg
async def test_staff_reservations_respect_time_capacity_and_conflicts(cafe: Cafe) -> None:
    async def book(at: datetime, **extra: Any) -> tuple[int, dict[str, Any]]:
        resp = await cafe.send(
            "POST",
            "reservations",
            {
                "branch_id": cafe.branch_id,
                "table_id": cafe.table_id,
                "customer_name": "Nadia",
                "party_size": 2,
                "reserved_for": at.isoformat(),
            }
            | extra,
        )
        return resp.status_code, resp.json()

    status, body = await book(datetime.now(UTC) - timedelta(days=1))
    assert (status, body["code"]) == (422, "reservation_in_past")
    status, body = await book(_slot(hour=3))
    assert (status, body["code"]) == (422, "reservation_outside_hours")
    status, body = await book(_slot(), party_size=5)
    assert (status, body["code"]) == (422, "table_too_small")

    status, first = await book(_slot())
    assert status == 201
    status, body = await book(_slot(hour=13))
    assert (status, body["code"]) == (409, "table_already_reserved")
    status, second = await book(_slot(hour=14))
    assert status == 201

    moved = await cafe.send(
        "PATCH", f"reservations/{second['id']}", {"reserved_for": _slot(hour=13).isoformat()}
    )
    assert moved.status_code == 409
    renamed = await cafe.send("PATCH", f"reservations/{second['id']}", {"customer_name": "Omar"})
    assert renamed.status_code == 200

    cancelled = await cafe.send("PATCH", f"reservations/{first['id']}", {"status": "cancelled"})
    assert cancelled.status_code == 200
    status, _ = await book(_slot(hour=12))
    assert status == 201
    back = await cafe.send("PATCH", f"reservations/{first['id']}", {"status": "confirmed"})
    assert back.status_code == 409


@requires_live_pg
async def test_public_booking_stops_when_the_room_is_full(cafe: Cafe) -> None:
    async def book(at: datetime, size: int) -> tuple[int, dict[str, Any]]:
        resp = await cafe.client.post(
            f"/api/v1/public/reservations/{cafe.slug}",
            json={"customer_name": "Sara", "party_size": size, "reserved_for": at.isoformat()},
        )
        return resp.status_code, resp.json()

    status, body = await book(datetime.now(UTC) - timedelta(hours=3), 2)
    assert (status, body["code"]) == (422, "reservation_in_past")
    assert (await book(_slot(), 3))[0] == 201
    status, body = await book(_slot(hour=13), 2)
    assert (status, body["code"]) == (409, "reservation_full")
    assert (await book(_slot(hour=16), 4))[0] == 201


@requires_live_pg
async def test_pos_connector_opens_and_csv_never_invents_a_price(cafe: Cafe) -> None:
    assert (await cafe.client.get("/api/v1/operations/pos-connector")).status_code == 200
    configured = await cafe.send(
        "POST", "operations/pos-connector/configure", {"branch_id": cafe.branch_id}
    )
    assert configured.status_code == 200

    csv_file = (
        "order_number,table_number,item_name,quantity,unit_price\n"
        "Z-1,,Latte,2,40.00\nZ-2,,Mystery cake,1,\nZ-3,,Tea,1,abc\n"
    )
    imported = await cafe.client.post(
        "/api/v1/operations/pos-connector/import-csv",
        files={"file": ("z.csv", csv_file.encode(), "text/csv")},
        headers={"X-CSRF-Token": cafe.csrf},
    )
    assert imported.status_code == 200
    assert (imported.json()["orders_imported"], imported.json()["skipped_rows"]) == (1, 2)
    orders = (await cafe.client.get("/api/v1/orders")).json()
    assert [Decimal(o["total_amount"]) for o in orders] == [Decimal("80.00")]
    assert await cafe.stock() == Decimal("8")

    async def ticket(name: str) -> int:
        resp = await cafe.send(
            "POST", "operations/pos-connector/test-ticket", {"items": [{"name": name}]}
        )
        return resp.status_code

    assert await ticket("Latte") == 201
    assert await ticket("Unknown") == 422
