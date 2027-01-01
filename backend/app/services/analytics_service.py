"""Phase 7 deterministic Business Intelligence, financial summaries & historical reports.

All metrics are computed strictly from real PostgreSQL tenant-scoped records. Missing or
zero-revenue denominators return explicit zeros or None rather than fabricated estimates.
"""

from __future__ import annotations

import csv
import io
import uuid
from collections.abc import Iterable
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import Date, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.dependencies import AuthPrincipal
from app.core.errors import AppError, ForbiddenError
from app.database.session import tenant_scoped_session
from app.models.analytics import BusinessReport
from app.models.employees import EmployeeProfile
from app.models.inventory import (
    InventoryItem,
    PurchaseOrder,
    StockMovement,
    SupplierInvoice,
)
from app.models.operations import Order, Product, Reservation
from app.models.tenant import Branch, Organization
from app.models.workforce_equipment import (
    EquipmentAsset,
    MaintenanceRecord,
    WorkforceShift,
    WorkforceTask,
)
from app.schemas.phase7 import (
    AnalyticsOverviewResponse,
    BranchComparisonResponse,
    BranchComparisonRow,
    BusinessReportCreateRequest,
    BusinessReportResponse,
    DailySalesPoint,
    FinancialSummaryResponse,
    PeriodPreset,
    ProductPerformanceRow,
    ReportProvenance,
)
from app.services.audit_service import record_audit_event

TWO_DP = Decimal("0.01")
EXPIRY_WARNING_DAYS = 7
FORECAST_LOOKBACK_DAYS = 30


@dataclass(frozen=True)
class ForecastSalesHistory:
    business_date: date
    timezone: str
    currency: str
    active_days: list[DailySalesPoint]


def _q2(val: Decimal) -> Decimal:
    return val.quantize(TWO_DP, rounding=ROUND_HALF_UP)


def _safe_csv_cell(value: object) -> str:
    """Prevent spreadsheet CSV formula injection by prefixing dangerous leading chars."""
    text_val = str(value)
    if text_val and text_val[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{text_val}"
    return text_val


def _resolve_period(
    preset: PeriodPreset, start_date: date | None, end_date: date | None
) -> tuple[date, date, datetime, datetime]:
    today = datetime.now(UTC).date()
    if preset == "today":
        p_start, p_end = today, today
    elif preset == "7d":
        p_start, p_end = today - timedelta(days=6), today
    elif preset == "30d":
        p_start, p_end = today - timedelta(days=29), today
    else:
        if start_date is None or end_date is None:
            raise AppError(
                code="invalid_period",
                title="Custom Period Required",
                detail="Custom period requires both start_date and end_date.",
                status_code=422,
            )
        if end_date < start_date:
            raise AppError(
                code="invalid_period",
                title="Invalid Date Range",
                detail="end_date cannot precede start_date.",
                status_code=422,
            )
        if (end_date - start_date).days > 366:
            raise AppError(
                code="period_too_wide",
                title="Date Range Too Large",
                detail="Reporting period cannot exceed 366 days.",
                status_code=422,
            )
        p_start, p_end = start_date, end_date

    start_dt = datetime.combine(p_start, time.min, tzinfo=UTC)
    end_dt = datetime.combine(p_end, time.max, tzinfo=UTC)
    return p_start, p_end, start_dt, end_dt


def _ensure_branch_scope(principal: AuthPrincipal, branch_id: uuid.UUID | None) -> None:
    if branch_id is None or principal.all_branches:
        return
    if branch_id not in principal.allowed_branch_ids:
        raise ForbiddenError("You do not have access to this branch.")


def _allowed_branch_filter(
    principal: AuthPrincipal, branch_id: uuid.UUID | None
) -> set[uuid.UUID] | None:
    """Return explicit branch UUID filter set, or None for all org branches."""
    _ensure_branch_scope(principal, branch_id)
    if branch_id is not None:
        return {branch_id}
    if principal.all_branches:
        return None
    return set(principal.allowed_branch_ids)


async def get_forecast_sales_history(
    principal: AuthPrincipal, *, branch_id: uuid.UUID | None = None,
) -> ForecastSalesHistory:
    """Group fulfilled, non-refunded orders by completed café-local calendar days."""
    assert principal.organization_id is not None
    branch_filter = _allowed_branch_filter(principal, branch_id)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        org = (await db.execute(
            select(Organization).where(Organization.id == principal.organization_id)
        )).scalar_one()
        try:
            zone = ZoneInfo(org.timezone)
        except (ValueError, ZoneInfoNotFoundError):
            zone = ZoneInfo("UTC")
        business_date = datetime.now(zone).date()
        start_date = business_date - timedelta(days=FORECAST_LOOKBACK_DAYS)
        local_day = cast(func.timezone(zone.key, Order.created_at), Date)
        stmt = (
            select(local_day, func.count(Order.id), func.sum(Order.total_amount))
            .where(
                Order.organization_id == org.id,
                Order.currency == org.currency,
                Order.status.in_(("served", "completed")),
                Order.payment_status != "refunded",
                Order.created_at >= datetime.combine(start_date, time.min, zone),
                Order.created_at < datetime.combine(business_date, time.min, zone),
            )
            .group_by(local_day)
            .order_by(local_day)
        )
        if branch_filter is not None:
            stmt = stmt.where(Order.branch_id.in_(branch_filter))
        rows = await db.execute(stmt)
        days = [DailySalesPoint(
            day=day, orders_count=count, revenue=revenue, average_basket=_q2(revenue / count),
        ) for day, count, revenue in rows]
        return ForecastSalesHistory(business_date, zone.key, org.currency, days)


def _unpaid_total(orders: Iterable[Order]) -> Decimal:
    return _q2(
        sum((o.total_amount for o in orders if o.payment_status == "unpaid"), Decimal("0.00"))
    )


async def get_analytics_overview(
    principal: AuthPrincipal,
    *,
    period_preset: PeriodPreset = "7d",
    start_date: date | None = None,
    end_date: date | None = None,
    branch_id: uuid.UUID | None = None,
) -> AnalyticsOverviewResponse:
    """Compute live deterministic operational KPIs, daily series, product rankings & alerts."""
    p_start, p_end, start_dt, end_dt = _resolve_period(period_preset, start_date, end_date)
    branch_filter = _allowed_branch_filter(principal, branch_id)
    now = datetime.now(UTC)
    today = now.date()

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one()

        if branch_filter is not None and len(branch_filter) == 0:
            return _empty_overview(org.currency, p_start, p_end, period_preset, now)

        # Orders in period
        ord_stmt = (
            select(Order)
            .options(selectinload(Order.items))
            .where(Order.created_at >= start_dt, Order.created_at <= end_dt)
        )
        inv_stmt = select(InventoryItem).where(InventoryItem.is_active.is_(True))
        waste_stmt = select(StockMovement).where(
            StockMovement.movement_type == "waste",
            StockMovement.created_at >= start_dt,
            StockMovement.created_at <= end_dt,
        )
        po_stmt = select(PurchaseOrder).where(PurchaseOrder.status == "pending_approval")
        res_stmt = select(Reservation).where(
            Reservation.reserved_for >= start_dt, Reservation.reserved_for <= end_dt
        )
        eq_stmt = select(EquipmentAsset).where(EquipmentAsset.status != "retired")
        inc_stmt = select(MaintenanceRecord).where(
            MaintenanceRecord.record_type == "incident",
            MaintenanceRecord.status.in_(("open", "in_progress")),
        )
        task_stmt = select(WorkforceTask).where(
            WorkforceTask.status.in_(("pending", "in_progress"))
        )

        if branch_filter is not None:
            ord_stmt = ord_stmt.where(Order.branch_id.in_(branch_filter))
            inv_stmt = inv_stmt.where(InventoryItem.branch_id.in_(branch_filter))
            waste_stmt = waste_stmt.where(StockMovement.branch_id.in_(branch_filter))
            po_stmt = po_stmt.where(PurchaseOrder.branch_id.in_(branch_filter))
            res_stmt = res_stmt.where(Reservation.branch_id.in_(branch_filter))
            eq_stmt = eq_stmt.where(EquipmentAsset.branch_id.in_(branch_filter))
            inc_stmt = inc_stmt.where(MaintenanceRecord.branch_id.in_(branch_filter))
            task_stmt = task_stmt.where(WorkforceTask.branch_id.in_(branch_filter))

        orders = (await db.execute(ord_stmt)).scalars().all()
        products = (
            (await db.execute(select(Product).where(Product.is_available.is_(True))))
            .scalars()
            .all()
        )
        inv_items = (await db.execute(inv_stmt)).scalars().all()
        waste_moves = (await db.execute(waste_stmt)).scalars().all()
        pending_pos = (await db.execute(po_stmt)).scalars().all()
        reservations = (await db.execute(res_stmt)).scalars().all()
        equipment = (await db.execute(eq_stmt)).scalars().all()
        open_incidents = (await db.execute(inc_stmt)).scalars().all()
        pending_tasks = (await db.execute(task_stmt)).scalars().all()

        # Sales metrics (excluding cancelled orders from revenue & active order counts)
        active_orders = [o for o in orders if o.status != "cancelled"]
        cancelled_count = len(orders) - len(active_orders)
        completed_count = sum(1 for o in active_orders if o.status in ("served", "completed"))
        # Revenue is money actually collected; unpaid orders are reported separately.
        paid_orders = [o for o in active_orders if o.payment_status == "paid"]
        total_revenue = _q2(sum((o.total_amount for o in paid_orders), Decimal("0.00")))
        unpaid_total = _unpaid_total(active_orders)
        avg_basket = (
            _q2(total_revenue / Decimal(len(paid_orders))) if paid_orders else Decimal("0.00")
        )
        qr_orders = sum(1 for o in active_orders if o.source == "qr_menu")
        pos_orders = len(active_orders) - qr_orders

        orders_by_mode: dict[str, int] = {"dine_in": 0, "takeaway": 0, "delivery": 0}
        for o in active_orders:
            orders_by_mode[o.order_mode] = orders_by_mode.get(o.order_mode, 0) + 1

        # Daily series spanning every day of [p_start, p_end]
        day_buckets: dict[date, tuple[int, int, Decimal]] = {}
        cur = p_start
        while cur <= p_end:
            day_buckets[cur] = (0, 0, Decimal("0.00"))
            cur += timedelta(days=1)
        for o in active_orders:
            d = o.created_at.astimezone(UTC).date()
            if d in day_buckets:
                cnt, paid_cnt, rev = day_buckets[d]
                is_paid = o.payment_status == "paid"
                day_buckets[d] = (
                    cnt + 1,
                    paid_cnt + is_paid,
                    rev + (o.total_amount if is_paid else Decimal("0.00")),
                )
        daily_series = [
            DailySalesPoint(
                day=d,
                orders_count=cnt,
                revenue=_q2(rev),
                average_basket=(
                    _q2(rev / Decimal(paid_cnt)) if paid_cnt > 0 else Decimal("0.00")
                ),
            )
            for d, (cnt, paid_cnt, rev) in sorted(day_buckets.items())
        ]

        # Product performance (actual order_items + active zero-sale products for underperforming)
        prod_stats: dict[str, tuple[uuid.UUID | None, str, int, Decimal]] = {}
        for o in active_orders:
            for it in o.items:
                key = str(it.product_id) if it.product_id else f"snap:{it.product_name_snapshot}"
                line_revenue = it.line_total if o.payment_status == "paid" else Decimal("0.00")
                prev = prod_stats.get(key)
                if prev is None:
                    prod_stats[key] = (
                        it.product_id,
                        it.product_name_snapshot,
                        it.quantity,
                        line_revenue,
                    )
                else:
                    prod_stats[key] = (
                        prev[0],
                        prev[1],
                        prev[2] + it.quantity,
                        prev[3] + line_revenue,
                    )

        sold_rows = [
            ProductPerformanceRow(
                product_id=pid,
                product_name=pname,
                units_sold=units,
                revenue=_q2(rev),
                order_share_percent=(
                    _q2((rev / total_revenue) * Decimal("100"))
                    if total_revenue > 0
                    else Decimal("0.00")
                ),
            )
            for pid, pname, units, rev in prod_stats.values()
        ]
        top_products = sorted(sold_rows, key=lambda r: (r.revenue, r.units_sold), reverse=True)[:8]

        # Underperforming = active catalogue products sorted by lowest sales (including 0 units)
        under_pool: list[ProductPerformanceRow] = list(sold_rows)
        seen_ids = {r.product_id for r in sold_rows if r.product_id is not None}
        for p in products:
            if p.id not in seen_ids:
                under_pool.append(
                    ProductPerformanceRow(
                        product_id=p.id,
                        product_name=p.name,
                        units_sold=0,
                        revenue=Decimal("0.00"),
                        order_share_percent=Decimal("0.00"),
                    )
                )
        underperforming_products = sorted(
            under_pool, key=lambda r: (r.units_sold, r.revenue, r.product_name)
        )[:8]

        # Inventory & waste
        inv_value = _q2(
            sum((it.current_quantity * it.unit_cost for it in inv_items), Decimal("0.00"))
        )
        low_stock_count = sum(1 for it in inv_items if it.current_quantity <= it.min_stock_level)
        expiring_count = sum(
            1
            for it in inv_items
            if it.expiration_date is not None
            and it.expiration_date <= today + timedelta(days=EXPIRY_WARNING_DAYS)
        )
        waste_cost = _q2(
            sum(
                (abs(mv.quantity_delta) * mv.unit_cost_snapshot for mv in waste_moves), Decimal("0")
            )
        )
        overdue_eq = sum(
            1
            for a in equipment
            if a.next_maintenance_due is not None and a.next_maintenance_due < today
        )

        return AnalyticsOverviewResponse(
            provenance=ReportProvenance(
                period_start=p_start,
                period_end=p_end,
                period_preset=period_preset,
                currency=org.currency,
                generated_at=now,
                measurement_basis="actual",
                assumptions=[
                    "Revenue and average basket count paid orders only; unpaid is shown apart.",
                    "Inventory valuation equals current_quantity * unit_cost from live stock rows.",
                ],
            ),
            total_revenue=total_revenue,
            unpaid_revenue=unpaid_total,
            orders_count=len(active_orders),
            completed_orders_count=completed_count,
            cancelled_orders_count=cancelled_count,
            average_basket=avg_basket,
            qr_orders_count=qr_orders,
            pos_orders_count=pos_orders,
            orders_by_mode=orders_by_mode,
            daily_series=daily_series,
            top_products=top_products,
            underperforming_products=underperforming_products,
            inventory_sku_count=len(inv_items),
            inventory_estimated_value=inv_value,
            low_stock_count=low_stock_count,
            expiring_soon_count=expiring_count,
            waste_events_count=len(waste_moves),
            waste_estimated_cost=waste_cost,
            pending_po_approvals_count=len(pending_pos),
            reservations_count=len(reservations),
            open_maintenance_incidents_count=len(open_incidents),
            overdue_equipment_count=overdue_eq,
            pending_tasks_count=len(pending_tasks),
        )


def _empty_overview(
    currency: str, p_start: date, p_end: date, preset: PeriodPreset, now: datetime
) -> AnalyticsOverviewResponse:
    return AnalyticsOverviewResponse(
        provenance=ReportProvenance(
            period_start=p_start,
            period_end=p_end,
            period_preset=preset,
            currency=currency,
            generated_at=now,
            measurement_basis="actual",
            assumptions=["No branches accessible within current user scope."],
        ),
        total_revenue=Decimal("0.00"),
        orders_count=0,
        completed_orders_count=0,
        cancelled_orders_count=0,
        average_basket=Decimal("0.00"),
        qr_orders_count=0,
        pos_orders_count=0,
        orders_by_mode={"dine_in": 0, "takeaway": 0, "delivery": 0},
        daily_series=[],
        top_products=[],
        underperforming_products=[],
        inventory_sku_count=0,
        inventory_estimated_value=Decimal("0.00"),
        low_stock_count=0,
        expiring_soon_count=0,
        waste_events_count=0,
        waste_estimated_cost=Decimal("0.00"),
        pending_po_approvals_count=0,
        reservations_count=0,
        open_maintenance_incidents_count=0,
        overdue_equipment_count=0,
        pending_tasks_count=0,
    )


async def get_financial_summary(
    principal: AuthPrincipal,
    *,
    period_preset: PeriodPreset = "30d",
    start_date: date | None = None,
    end_date: date | None = None,
    branch_id: uuid.UUID | None = None,
) -> FinancialSummaryResponse:
    """Compute verified financial summary (strictly requires reports.financial.read)."""
    p_start, p_end, start_dt, end_dt = _resolve_period(period_preset, start_date, end_date)
    branch_filter = _allowed_branch_filter(principal, branch_id)
    now = datetime.now(UTC)

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one()

        ord_stmt = select(Order).where(
            Order.status != "cancelled",
            Order.created_at >= start_dt,
            Order.created_at <= end_dt,
        )
        po_stmt = select(PurchaseOrder).where(
            PurchaseOrder.status.in_(
                (
                    "approved",
                    "sent_to_supplier",
                    "supplier_confirmed",
                    "in_transit",
                    "partially_received",
                    "received",
                )
            ),
            PurchaseOrder.created_at >= start_dt,
            PurchaseOrder.created_at <= end_dt,
        )
        inv_stmt = select(SupplierInvoice).where(
            SupplierInvoice.issue_date >= p_start,
            SupplierInvoice.issue_date <= p_end,
        )
        waste_stmt = select(StockMovement).where(
            StockMovement.movement_type == "waste",
            StockMovement.created_at >= start_dt,
            StockMovement.created_at <= end_dt,
        )
        maint_stmt = select(MaintenanceRecord).where(
            MaintenanceRecord.created_at >= start_dt,
            MaintenanceRecord.created_at <= end_dt,
        )

        if branch_filter is not None:
            if len(branch_filter) == 0:
                orders: list[Order] = []
                pos: list[PurchaseOrder] = []
                invoices: list[SupplierInvoice] = []
                wastes: list[StockMovement] = []
                maints: list[MaintenanceRecord] = []
            else:
                orders = list(
                    (await db.execute(ord_stmt.where(Order.branch_id.in_(branch_filter))))
                    .scalars()
                    .all()
                )
                pos = list(
                    (await db.execute(po_stmt.where(PurchaseOrder.branch_id.in_(branch_filter))))
                    .scalars()
                    .all()
                )
                invoices = list((await db.execute(inv_stmt)).scalars().all())
                wastes = list(
                    (await db.execute(waste_stmt.where(StockMovement.branch_id.in_(branch_filter))))
                    .scalars()
                    .all()
                )
                maints = list(
                    (
                        await db.execute(
                            maint_stmt.where(MaintenanceRecord.branch_id.in_(branch_filter))
                        )
                    )
                    .scalars()
                    .all()
                )
        else:
            orders = list((await db.execute(ord_stmt)).scalars().all())
            pos = list((await db.execute(po_stmt)).scalars().all())
            invoices = list((await db.execute(inv_stmt)).scalars().all())
            wastes = list((await db.execute(waste_stmt)).scalars().all())
            maints = list((await db.execute(maint_stmt)).scalars().all())

        paid_orders = [o for o in orders if o.payment_status == "paid"]
        gross_rev = _q2(sum((o.total_amount for o in paid_orders), Decimal("0.00")))
        net_rev = _q2(sum((o.subtotal_amount for o in paid_orders), Decimal("0.00")))
        tax_total = _q2(sum((o.tax_amount for o in paid_orders), Decimal("0.00")))
        unpaid_rev = _unpaid_total(orders)

        po_spend = _q2(sum((p.total_amount for p in pos), Decimal("0.00")))
        invoices_total = _q2(sum((i.amount for i in invoices), Decimal("0.00")))
        invoices_paid = _q2(
            sum((i.amount for i in invoices if i.status == "paid"), Decimal("0.00"))
        )
        waste_cost = _q2(
            sum((abs(w.quantity_delta) * w.unit_cost_snapshot for w in wastes), Decimal("0.00"))
        )
        maint_cost = _q2(sum((m.cost_amount for m in maints), Decimal("0.00")))

        direct_costs = _q2(po_spend + waste_cost + maint_cost)
        est_margin_amt = _q2(net_rev - direct_costs)
        est_margin_pct: Decimal | None = (
            _q2((est_margin_amt / net_rev) * Decimal("100")) if net_rev > 0 else None
        )

        return FinancialSummaryResponse(
            provenance=ReportProvenance(
                period_start=p_start,
                period_end=p_end,
                period_preset=period_preset,
                currency=org.currency,
                generated_at=now,
                measurement_basis="actual_with_documented_estimates",
                assumptions=[
                    (
                        "Sales revenue, tax, procurement POs, waste, and maintenance costs "
                        "are actual recorded ledger sums; only paid orders count as sales."
                    ),
                    (
                        "Estimated operating margin = Net sales ex-tax minus "
                        "(approved/received POs + logged waste + maintenance costs)."
                    ),
                    (
                        "Payroll, rent, utilities, and recipe-level COGS are excluded "
                        "until accounting integration is configured."
                    ),
                ],
            ),
            gross_sales_revenue=gross_rev,
            net_sales_ex_tax=net_rev,
            tax_collected=tax_total,
            paid_orders_revenue=gross_rev,
            unpaid_orders_revenue=unpaid_rev,
            approved_procurement_spend=po_spend,
            supplier_invoices_total=invoices_total,
            supplier_invoices_paid=invoices_paid,
            recorded_waste_cost=waste_cost,
            equipment_maintenance_cost=maint_cost,
            total_tracked_direct_costs=direct_costs,
            estimated_operating_margin_amount=est_margin_amt,
            estimated_operating_margin_percent=est_margin_pct,
        )


async def get_branch_comparison(
    principal: AuthPrincipal,
    *,
    period_preset: PeriodPreset = "30d",
    start_date: date | None = None,
    end_date: date | None = None,
) -> BranchComparisonResponse:
    """Compare live operational metrics across all permitted branches."""
    p_start, p_end, start_dt, end_dt = _resolve_period(period_preset, start_date, end_date)
    now = datetime.now(UTC)

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one()

        br_stmt = select(Branch).where(Branch.is_active.is_(True)).order_by(Branch.name.asc())
        if not principal.all_branches:
            if not principal.allowed_branch_ids:
                return BranchComparisonResponse(
                    provenance=ReportProvenance(
                        period_start=p_start,
                        period_end=p_end,
                        period_preset=period_preset,
                        currency=org.currency,
                        generated_at=now,
                    ),
                    branches=[],
                )
            br_stmt = br_stmt.where(Branch.id.in_(principal.allowed_branch_ids))

        branches = (await db.execute(br_stmt)).scalars().all()
        branch_ids = [b.id for b in branches]

        orders = (
            (
                await db.execute(
                    select(Order).where(
                        Order.branch_id.in_(branch_ids),
                        Order.status != "cancelled",
                        Order.created_at >= start_dt,
                        Order.created_at <= end_dt,
                    )
                )
            )
            .scalars()
            .all()
        )
        inv_items = (
            (
                await db.execute(
                    select(InventoryItem).where(
                        InventoryItem.branch_id.in_(branch_ids),
                        InventoryItem.is_active.is_(True),
                    )
                )
            )
            .scalars()
            .all()
        )
        incidents = (
            (
                await db.execute(
                    select(MaintenanceRecord).where(
                        MaintenanceRecord.branch_id.in_(branch_ids),
                        MaintenanceRecord.record_type == "incident",
                        MaintenanceRecord.status.in_(("open", "in_progress")),
                    )
                )
            )
            .scalars()
            .all()
        )
        employees = (
            (
                await db.execute(
                    select(EmployeeProfile).where(
                        EmployeeProfile.branch_id.in_(branch_ids),
                        EmployeeProfile.employment_status == "active",
                    )
                )
            )
            .scalars()
            .all()
        )
        shifts = (
            (
                await db.execute(
                    select(WorkforceShift).where(
                        WorkforceShift.branch_id.in_(branch_ids),
                        WorkforceShift.shift_date >= p_start,
                        WorkforceShift.shift_date <= p_end,
                    )
                )
            )
            .scalars()
            .all()
        )

        rows: list[BranchComparisonRow] = []
        for b in branches:
            b_orders = [o for o in orders if o.branch_id == b.id]
            b_paid = [o for o in b_orders if o.payment_status == "paid"]
            b_rev = _q2(sum((o.total_amount for o in b_paid), Decimal("0.00")))
            rows.append(
                BranchComparisonRow(
                    branch_id=b.id,
                    branch_name=b.name,
                    branch_code=b.code,
                    orders_count=len(b_orders),
                    revenue=b_rev,
                    average_basket=(
                        _q2(b_rev / Decimal(len(b_paid))) if b_paid else Decimal("0.00")
                    ),
                    low_stock_count=sum(
                        1
                        for it in inv_items
                        if it.branch_id == b.id and it.current_quantity <= it.min_stock_level
                    ),
                    open_maintenance_incidents_count=sum(
                        1 for inc in incidents if inc.branch_id == b.id
                    ),
                    active_employees_count=sum(1 for e in employees if e.branch_id == b.id),
                    scheduled_shifts_count=sum(1 for s in shifts if s.branch_id == b.id),
                )
            )

        return BranchComparisonResponse(
            provenance=ReportProvenance(
                period_start=p_start,
                period_end=p_end,
                period_preset=period_preset,
                currency=org.currency,
                generated_at=now,
                measurement_basis="actual",
                assumptions=["Comparison includes only active branches permitted for caller."],
            ),
            branches=rows,
        )


# ---------------------------------------------------------------------------
# Persisted Historical Reports & Formula-Safe CSV Export
# ---------------------------------------------------------------------------


async def generate_and_persist_report(
    payload: BusinessReportCreateRequest,
    *,
    principal: AuthPrincipal,
    session: AsyncSession | None = None,
) -> BusinessReportResponse:
    """Generate and persist a deterministic point-in-time report snapshot."""
    assert principal.organization_id is not None
    if payload.report_type == "financial_summary" and (
        "reports.financial.read" not in principal.permissions
    ):
        raise ForbiddenError(
            "Generating financial summary reports requires reports.financial.read."
        )

    preset = payload.period_preset
    if payload.report_type == "daily":
        preset = "today"
    elif payload.report_type == "weekly":
        preset = "7d"
    elif payload.report_type == "monthly":
        preset = "30d"

    snapshot_data: dict[str, Any]
    if payload.report_type == "financial_summary":
        fin = await get_financial_summary(
            principal,
            period_preset=preset,
            start_date=payload.start_date,
            end_date=payload.end_date,
            branch_id=payload.branch_id,
        )
        prov = fin.provenance
        snapshot_data = fin.model_dump(mode="json")
    elif payload.report_type == "branch_comparison":
        comp = await get_branch_comparison(
            principal,
            period_preset=preset,
            start_date=payload.start_date,
            end_date=payload.end_date,
        )
        prov = comp.provenance
        snapshot_data = comp.model_dump(mode="json")
    else:
        ov = await get_analytics_overview(
            principal,
            period_preset=preset,
            start_date=payload.start_date,
            end_date=payload.end_date,
            branch_id=payload.branch_id,
        )
        prov = ov.provenance
        snapshot_data = ov.model_dump(mode="json")

    default_title = (
        f"{payload.report_type.replace('_', ' ').title()} "
        f"({prov.period_start.isoformat()} -> {prov.period_end.isoformat()})"
    )

    async with (
        nullcontext(session)
        if session is not None
        else tenant_scoped_session(principal.organization_id, user_id=principal.user_id)
    ) as db:
        rep = BusinessReport(
            organization_id=principal.organization_id,
            branch_id=payload.branch_id,
            report_type=payload.report_type,
            title=(payload.title.strip() if payload.title else default_title)[:180],
            period_start=prov.period_start,
            period_end=prov.period_end,
            locale=payload.locale,
            currency=prov.currency,
            data_source=prov.data_source,
            measurement_basis=prov.measurement_basis,
            assumptions=prov.assumptions,
            payload=snapshot_data,
            generated_by_user_id=principal.user_id,
            generated_at=prov.generated_at,
        )
        db.add(rep)
        await db.flush()
        await record_audit_event(
            db,
            action="report.generated",
            resource_type="business_report",
            resource_id=str(rep.id),
            organization_id=principal.organization_id,
            branch_id=rep.branch_id,
            actor_user_id=principal.user_id,
            details={
                "report_type": rep.report_type,
                "period": f"{rep.period_start}..{rep.period_end}",
            },
        )
        return BusinessReportResponse.model_validate(rep)


async def list_reports(
    principal: AuthPrincipal, *, limit: int = 30
) -> list[BusinessReportResponse]:
    safe_limit = min(max(limit, 1), 100)
    can_fin = "reports.financial.read" in principal.permissions
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        stmt = select(BusinessReport).order_by(BusinessReport.generated_at.desc()).limit(safe_limit)
        if not can_fin:
            stmt = stmt.where(BusinessReport.report_type != "financial_summary")
        rows = (await db.execute(stmt)).scalars().all()
        return [BusinessReportResponse.model_validate(r) for r in rows]


async def get_report(report_id: uuid.UUID, *, principal: AuthPrincipal) -> BusinessReportResponse:
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        rep = (
            await db.execute(select(BusinessReport).where(BusinessReport.id == report_id))
        ).scalar_one_or_none()
        if rep is None:
            raise AppError(
                code="report_not_found",
                title="Report Not Found",
                detail="Business report does not exist in your organization.",
                status_code=404,
            )
        if (
            rep.report_type == "financial_summary"
            and "reports.financial.read" not in principal.permissions
        ):
            raise ForbiddenError("Viewing financial reports requires reports.financial.read.")
        return BusinessReportResponse.model_validate(rep)


async def export_report_csv(report_id: uuid.UUID, *, principal: AuthPrincipal) -> tuple[bytes, str]:
    """Export a persisted report snapshot as formula-injection-safe UTF-8 CSV."""
    rep = await get_report(report_id, principal=principal)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["section", "metric", "value"])
    writer.writerow(["provenance", "title", _safe_csv_cell(rep.title)])
    writer.writerow(["provenance", "report_type", _safe_csv_cell(rep.report_type)])
    writer.writerow(["provenance", "period_start", rep.period_start.isoformat()])
    writer.writerow(["provenance", "period_end", rep.period_end.isoformat()])
    writer.writerow(["provenance", "currency", rep.currency])
    writer.writerow(["provenance", "data_source", rep.data_source])
    writer.writerow(["provenance", "measurement_basis", rep.measurement_basis])
    writer.writerow(["provenance", "generated_at", rep.generated_at.isoformat()])

    for key, val in rep.payload.items():
        if key == "provenance":
            continue
        if isinstance(val, (str, int, float, bool)) or val is None:
            writer.writerow(["summary", _safe_csv_cell(key), _safe_csv_cell(val)])
        elif isinstance(val, list):
            for idx, item in enumerate(val):
                writer.writerow([_safe_csv_cell(key), f"row_{idx + 1}", _safe_csv_cell(item)])
        elif isinstance(val, dict):
            for sub_k, sub_v in val.items():
                writer.writerow([_safe_csv_cell(key), _safe_csv_cell(sub_k), _safe_csv_cell(sub_v)])

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        await record_audit_event(
            db,
            action="report.exported_csv",
            resource_type="business_report",
            resource_id=str(rep.id),
            organization_id=principal.organization_id,
            actor_user_id=principal.user_id,
            details={"report_type": rep.report_type},
        )

    filename = f"report-{rep.report_type}-{rep.period_start.isoformat()}.csv"
    return buf.getvalue().encode("utf-8-sig"), filename
