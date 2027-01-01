"""Money, stock and loyalty side effects shared by every order entry point."""

from __future__ import annotations

import uuid
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.customers import Customer, LoyaltyTransaction
from app.models.inventory import InventoryItem, StockMovement
from app.models.operations import Order, OrderItem

TWO_DP = Decimal("0.01")
ZERO_QTY = Decimal("0.000")
LOYALTY_PENDING_REASON = "Points en attente du paiement"

# Forward-only kitchen flow. Completed and cancelled orders are final.
_STATUS_RANK = {
    "pending": 0,
    "confirmed": 1,
    "preparing": 2,
    "ready": 3,
    "served": 4,
    "completed": 5,
}
_PAYMENT_TRANSITIONS = {"unpaid": {"paid"}, "paid": {"refunded"}, "refunded": set[str]()}


def split_tax_inclusive(total: Decimal, tax_rate_percent: Decimal) -> tuple[Decimal, Decimal]:
    """Split a tax-inclusive (TTC) amount into (net, tax); net + tax always equals total."""
    tax = (total * tax_rate_percent / (Decimal("100") + tax_rate_percent)).quantize(
        TWO_DP, rounding=ROUND_HALF_UP
    )
    return total - tax, tax


def ensure_status_transition(current: str, target: str) -> None:
    if current == target:
        return
    allowed = (
        current not in ("completed", "cancelled")
        if target == "cancelled"
        else current in _STATUS_RANK and _STATUS_RANK[target] > _STATUS_RANK[current]
    )
    if not allowed:
        raise AppError(
            code="invalid_order_transition",
            title="Invalid Order Status Change",
            detail=f"An order cannot move from '{current}' to '{target}'.",
            status_code=409,
        )


def ensure_payment_transition(current: str, target: str, *, order_status: str) -> None:
    if current == target:
        return
    if target not in _PAYMENT_TRANSITIONS.get(current, set()) or (
        target == "paid" and order_status == "cancelled"
    ):
        raise AppError(
            code="invalid_payment_transition",
            title="Invalid Payment Status Change",
            detail=f"Payment cannot move from '{current}' to '{target}' on this order.",
            status_code=409,
        )


def _quantities_by_product(items: list[OrderItem]) -> dict[uuid.UUID, int]:
    totals: dict[uuid.UUID, int] = {}
    for item in items:
        if item.product_id is not None:
            totals[item.product_id] = totals.get(item.product_id, 0) + item.quantity
    return totals


async def _linked_stock(
    db: AsyncSession, *, branch_id: uuid.UUID, product_ids: list[uuid.UUID], lock: bool
) -> list[InventoryItem]:
    if not product_ids:
        return []
    stmt = (
        select(InventoryItem)
        .where(
            InventoryItem.branch_id == branch_id,
            InventoryItem.is_active.is_(True),
            InventoryItem.linked_product_id.in_(product_ids),
        )
        .order_by(InventoryItem.id)
    )
    if lock:
        stmt = stmt.with_for_update()
    return list((await db.execute(stmt)).scalars().all())


async def ensure_stock_available(
    db: AsyncSession, *, branch_id: uuid.UUID, items: list[OrderItem]
) -> None:
    """Refuse a customer order that asks for more than the linked stock holds."""
    wanted = _quantities_by_product(items)
    names = {i.product_id: i.product_name_snapshot for i in items}
    for inv in await _linked_stock(
        db, branch_id=branch_id, product_ids=list(wanted), lock=False
    ):
        if inv.linked_product_id is None:
            continue
        if Decimal(wanted[inv.linked_product_id]) > inv.current_quantity:
            raise AppError(
                code="insufficient_stock",
                title="Insufficient Stock",
                detail=f"'{names[inv.linked_product_id]}' is not available in this quantity.",
                status_code=422,
            )


async def deduct_order_stock(
    db: AsyncSession,
    order: Order,
    items: list[OrderItem],
    *,
    reference_type: str,
    reason: str,
    actor_user_id: uuid.UUID | None,
) -> int:
    """Consume linked stock once per order; returns the number of stock items updated.

    Staff may sell beyond the recorded stock (the shelf is the truth), so the ledger stops at
    zero and records only what was really removed. This keeps a later cancellation exact.
    """
    already = (
        await db.execute(
            select(StockMovement.id).where(StockMovement.reference_id == order.id).limit(1)
        )
    ).scalar_one_or_none()
    if already is not None:
        return 0
    wanted = _quantities_by_product(items)
    updated = 0
    for inv in await _linked_stock(
        db, branch_id=order.branch_id, product_ids=list(wanted), lock=True
    ):
        if inv.linked_product_id is None:
            continue
        before = inv.current_quantity
        after = max(ZERO_QTY, before - Decimal(wanted[inv.linked_product_id]))
        if after == before:
            continue
        inv.current_quantity = after
        db.add(
            StockMovement(
                organization_id=order.organization_id,
                branch_id=order.branch_id,
                inventory_item_id=inv.id,
                movement_type="sale_consumption",
                quantity_delta=after - before,
                quantity_before=before,
                quantity_after=after,
                unit_cost_snapshot=inv.unit_cost,
                reason=reason,
                reference_type=reference_type,
                reference_id=order.id,
                recorded_by_user_id=actor_user_id,
            )
        )
        updated += 1
    return updated


async def restore_order_stock(
    db: AsyncSession, order: Order, *, actor_user_id: uuid.UUID | None
) -> None:
    """Give back exactly what this order removed from stock. Running it twice changes nothing."""
    movements = (
        (await db.execute(select(StockMovement).where(StockMovement.reference_id == order.id)))
        .scalars()
        .all()
    )
    net: dict[uuid.UUID, Decimal] = {}
    for mv in movements:
        # before/after are exact even on older rows whose delta ignored the floor at zero.
        net[mv.inventory_item_id] = net.get(mv.inventory_item_id, ZERO_QTY) + (
            mv.quantity_after - mv.quantity_before
        )
    to_restore = {item_id: -qty for item_id, qty in net.items() if qty < 0}
    if not to_restore:
        return
    rows = (
        (
            await db.execute(
                select(InventoryItem)
                .where(InventoryItem.id.in_(list(to_restore)))
                .order_by(InventoryItem.id)
                .with_for_update()
            )
        )
        .scalars()
        .all()
    )
    for inv in rows:
        before = inv.current_quantity
        inv.current_quantity = before + to_restore[inv.id]
        db.add(
            StockMovement(
                organization_id=order.organization_id,
                branch_id=order.branch_id,
                inventory_item_id=inv.id,
                movement_type="adjustment",
                quantity_delta=to_restore[inv.id],
                quantity_before=before,
                quantity_after=inv.current_quantity,
                unit_cost_snapshot=inv.unit_cost,
                reason=f"Annulation commande {order.order_number}",
                reference_type="order_cancelled",
                reference_id=order.id,
                recorded_by_user_id=actor_user_id,
            )
        )


def compute_loyalty_tier(points: int) -> str:
    if points >= 700:
        return "vip"
    if points >= 300:
        return "gold"
    if points >= 100:
        return "silver"
    return "bronze"


def points_for_total(total: Decimal) -> int:
    return max(1, int(total // Decimal("10")))


def reserve_loyalty(db: AsyncSession, order: Order, customer: Customer) -> None:
    """Link the order to a member with a zero-point entry; points are credited on payment."""
    db.add(
        LoyaltyTransaction(
            organization_id=order.organization_id,
            customer_id=customer.id,
            order_id=order.id,
            transaction_type="earn",
            points_delta=0,
            balance_before=customer.loyalty_points,
            balance_after=customer.loyalty_points,
            reason=LOYALTY_PENDING_REASON,
        )
    )


async def settle_loyalty(
    db: AsyncSession, order: Order, *, credit: bool, actor_user_id: uuid.UUID | None
) -> None:
    """Credit points when an order is paid, or take them back when it is cancelled/refunded."""
    entries = (
        (
            await db.execute(
                select(LoyaltyTransaction).where(LoyaltyTransaction.order_id == order.id)
            )
        )
        .scalars()
        .all()
    )
    if not entries:
        return
    net = sum(e.points_delta for e in entries)
    if (credit and any(e.points_delta for e in entries)) or (not credit and net <= 0):
        return
    customer = (
        await db.execute(
            select(Customer).where(Customer.id == entries[0].customer_id).with_for_update()
        )
    ).scalar_one_or_none()
    if customer is None:
        return
    before = customer.loyalty_points
    delta = points_for_total(order.total_amount) if credit else -min(net, before)
    customer.loyalty_points = before + delta
    customer.loyalty_tier = compute_loyalty_tier(customer.loyalty_points)
    sign = 1 if credit else -1
    customer.visits_count = max(0, customer.visits_count + sign)
    customer.total_spent = max(
        Decimal("0.00"), customer.total_spent + sign * order.total_amount
    )
    db.add(
        LoyaltyTransaction(
            organization_id=order.organization_id,
            customer_id=customer.id,
            order_id=order.id,
            transaction_type="earn" if credit else "adjustment",
            points_delta=delta,
            balance_before=before,
            balance_after=customer.loyalty_points,
            reason=(
                f"Commande QR {order.order_number}"
                if credit
                else f"Annulation commande {order.order_number}"
            ),
            recorded_by_user_id=actor_user_id,
        )
    )
