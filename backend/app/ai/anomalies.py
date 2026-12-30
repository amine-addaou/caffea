"""Detect operational anomalies from the tenant's own ledgers and notify owners."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import and_, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import tenant_scoped_session
from app.models.audit import AuditLog
from app.models.identity import User
from app.models.inventory import (
    InventoryItem,
    PurchaseOrder,
    PurchaseOrderItem,
    StockMovement,
    Supplier,
)
from app.models.inventory import SupplierCatalogueItem as CatalogueItem
from app.models.operations import Order, OrderItem, Product
from app.models.tenant import Branch, Organization, OrganizationMembership, Role
from app.models.workforce_equipment import EquipmentAsset, MaintenanceRecord
from app.services.audit_service import record_audit_event
from app.services.automation_service import create_notification_row
from app.services.workforce_equipment_service import RECURRING_INCIDENT_WINDOW_DAYS

SCAN_ACTION = "ai.anomaly_scan"
ALERT_ACTION = "ai.anomaly_detected"
_FULFILLED = ("served", "completed")
_ACCEPTED_PO = (
    "approved",
    "sent_to_supplier",
    "supplier_confirmed",
    "partially_received",
    "received",
)


@dataclass(frozen=True)
class Anomaly:
    kind: str
    subject_id: uuid.UUID
    name: str
    branch_id: uuid.UUID | None
    route: str
    evidence: str
    title: dict[str, str]


@dataclass(frozen=True)
class ScanResult:
    organization_id: uuid.UUID
    business_day: date
    findings: int = 0
    notifications: int = 0
    already_scanned: bool = False


_TITLES = {
    "waste_spike": {
        "fr": "Hausse des pertes de stock",
        "en": "Stock waste spike",
        "ar": "ارتفاع هدر المخزون",
        "ary": "طلع الضياع فالسطوك",
    },
    "sales_drop": {
        "fr": "Baisse des ventes d'un produit phare",
        "en": "Best-seller sales drop",
        "ar": "تراجع مبيعات منتج رائج",
        "ary": "نقص البيع ديال منتوج رائج",
    },
    "supplier_price_increase": {
        "fr": "Hausse du tarif fournisseur",
        "en": "Supplier price increase",
        "ar": "ارتفاع سعر المورّد",
        "ary": "طلع الثمن ديال الفورنيسور",
    },
    "recurring_breakdown": {
        "fr": "Pannes récurrentes",
        "en": "Recurring equipment breakdowns",
        "ar": "أعطال متكرّرة في المعدات",
        "ary": "العطب كيتعاود فنفس الماكينة",
    },
}

_SOURCES = {
    "waste_spike": {
        "fr": "Valeur des pertes enregistrées, semaine précédente puis dernière semaine.",
        "en": "Recorded waste value, previous week followed by latest week.",
        "ar": "قيمة الهدر المسجّلة، من الأسبوع السابق إلى الأسبوع الأخير.",
        "ary": "قيمة الضياع المسجّل من السيمانة اللي قبل لآخر سيمانة.",
    },
    "sales_drop": {
        "fr": "Quantités des commandes servies, semaine précédente puis dernière semaine.",
        "en": "Fulfilled order quantities, previous week followed by latest week.",
        "ar": "كميات الطلبات المقدّمة، من الأسبوع السابق إلى الأسبوع الأخير.",
        "ary": "الكمية فالطلبيات اللي تْقدّمات، من السيمانة اللي قبل لآخر سيمانة.",
    },
    "supplier_price_increase": {
        "fr": "Dernier bon de commande approuvé puis tarif catalogue actuel pour la même unité.",
        "en": "Last approved purchase price followed by the current catalogue price, same unit.",
        "ar": "سعر آخر أمر شراء معتمد ثم سعر الكتالوج الحالي للوحدة نفسها.",
        "ary": "الثمن فآخر بون مصادق عليه ومن بعد ثمن الكاطالوگ دابا بنفس الوحدة.",
    },
    "recurring_breakdown": {
        "fr": "Registre de maintenance. Nombre de pannes / jours observés, puis pannes ouvertes.",
        "en": "Maintenance records. Incidents / days observed, followed by unresolved incidents.",
        "ar": "سجل الصيانة. عدد الأعطال / أيام المتابعة، ثم الأعطال المفتوحة.",
        "ary": "سجل الصيانة. عدد الأعطاب / الأيام اللي تراجعو، ومن بعد الأعطاب اللي باقين محلولين.",
    },
}


def _window(start_day: date, end_day: date) -> str:
    return f"{start_day.isoformat()} / {(end_day - timedelta(days=1)).isoformat()}"


async def _waste_spikes(
    db: AsyncSession,
    *,
    previous: datetime,
    recent: datetime,
    end: datetime,
    currency: str,
    windows: str,
) -> list[Anomaly]:
    cost = -StockMovement.quantity_delta * StockMovement.unit_cost_snapshot
    before = func.sum(case((StockMovement.created_at < recent, cost), else_=0))
    after = func.sum(case((StockMovement.created_at >= recent, cost), else_=0))
    rows = await db.execute(
        select(Branch.id, Branch.name, before, after)
        .join(StockMovement, StockMovement.branch_id == Branch.id)
        .join(InventoryItem, InventoryItem.id == StockMovement.inventory_item_id)
        .where(
            InventoryItem.currency == currency,
            StockMovement.movement_type == "waste",
            StockMovement.quantity_delta < 0,
            StockMovement.unit_cost_snapshot > 0,
            StockMovement.created_at >= previous,
            StockMovement.created_at < end,
        )
        .group_by(Branch.id, Branch.name)
        .having(before > 0, after > before * Decimal("1.30"))
    )
    return [
        Anomaly(
            "waste_spike",
            branch_id,
            name,
            branch_id,
            "/inventory",
            f"{windows}\n{base:.2f} → {current:.2f} {currency}",
            _TITLES["waste_spike"],
        )
        for branch_id, name, base, current in rows
    ]


async def _sales_drops(
    db: AsyncSession,
    *,
    previous: datetime,
    recent: datetime,
    end: datetime,
    windows: str,
) -> list[Anomaly]:
    units = func.sum(OrderItem.quantity)
    common = (
        select(Order.branch_id, OrderItem.product_id, units.label("units"))
        .join(OrderItem, OrderItem.order_id == Order.id)
        .where(
            Order.status.in_(_FULFILLED),
            Order.payment_status != "refunded",
            OrderItem.product_id.is_not(None),
        )
        .group_by(Order.branch_id, OrderItem.product_id)
    )
    baseline = (
        common.add_columns(
            func.dense_rank()
            .over(partition_by=Order.branch_id, order_by=units.desc())
            .label("rank")
        )
        .where(Order.created_at >= previous, Order.created_at < recent)
        .subquery()
    )
    latest = common.where(Order.created_at >= recent, Order.created_at < end).subquery()
    has_recent_sales = (
        select(Order.id)
        .where(
            Order.branch_id == baseline.c.branch_id,
            Order.status.in_(_FULFILLED),
            Order.payment_status != "refunded",
            Order.created_at >= recent,
            Order.created_at < end,
        )
        .exists()
    )
    current_units = func.coalesce(latest.c.units, 0)
    rows = await db.execute(
        select(Branch.id, Branch.name, Product.id, Product.name, baseline.c.units, current_units)
        .select_from(baseline)
        .join(Branch, Branch.id == baseline.c.branch_id)
        .join(Product, Product.id == baseline.c.product_id)
        .outerjoin(
            latest,
            and_(
                latest.c.branch_id == baseline.c.branch_id,
                latest.c.product_id == Product.id,
            ),
        )
        .where(
            Product.is_available.is_(True),
            baseline.c.rank <= 3,
            baseline.c.units >= 10,
            current_units * 2 <= baseline.c.units,
            has_recent_sales,
        )
    )
    return [
        Anomaly(
            "sales_drop",
            product_id,
            f"{name} · {branch}",
            branch_id,
            "/analytics",
            f"{windows}\n{base} → {current}",
            _TITLES["sales_drop"],
        )
        for branch_id, branch, product_id, name, base, current in rows
    ]


async def _supplier_increases(db: AsyncSession, *, end: datetime) -> list[Anomaly]:
    approved_prices = (
        select(
            CatalogueItem.id.label("catalogue_id"),
            PurchaseOrderItem.unit_price.label("baseline_price"),
            PurchaseOrder.po_number,
            PurchaseOrder.approved_at,
            func.row_number()
            .over(
                partition_by=CatalogueItem.id,
                order_by=(PurchaseOrder.approved_at.desc(), PurchaseOrderItem.id.desc()),
            )
            .label("rank"),
        )
        .join(PurchaseOrderItem, PurchaseOrderItem.supplier_catalogue_item_id == CatalogueItem.id)
        .join(PurchaseOrder, PurchaseOrder.id == PurchaseOrderItem.purchase_order_id)
        .where(
            PurchaseOrder.supplier_id == CatalogueItem.supplier_id,
            PurchaseOrderItem.unit == CatalogueItem.unit,
            PurchaseOrder.currency == CatalogueItem.currency,
            PurchaseOrder.status.in_(_ACCEPTED_PO),
            PurchaseOrder.approved_at >= end - timedelta(days=90),
            PurchaseOrder.approved_at < end,
        )
        .subquery()
    )
    rows = await db.execute(
        select(
            CatalogueItem.id,
            Supplier.company_name,
            CatalogueItem.item_name,
            CatalogueItem.unit,
            CatalogueItem.currency,
            approved_prices.c.baseline_price,
            CatalogueItem.unit_price,
            approved_prices.c.po_number,
        )
        .join(Supplier, Supplier.id == CatalogueItem.supplier_id)
        .join(approved_prices, approved_prices.c.catalogue_id == CatalogueItem.id)
        .where(
            CatalogueItem.is_available.is_(True),
            Supplier.is_active.is_(True),
            approved_prices.c.rank == 1,
            approved_prices.c.baseline_price > 0,
            CatalogueItem.unit_price > approved_prices.c.baseline_price * Decimal("1.20"),
        )
    )
    return [
        Anomaly(
            "supplier_price_increase",
            item_id,
            f"{supplier} · {item}",
            None,
            "/inventory",
            f"{base:.2f} → {current:.2f} {currency}/{unit}\n{po_number}",
            _TITLES["supplier_price_increase"],
        )
        for item_id, supplier, item, unit, currency, base, current, po_number in rows
    ]


async def _breakdowns(db: AsyncSession, *, recent: datetime, now: datetime) -> list[Anomaly]:
    count = func.count(MaintenanceRecord.id)
    open_count = func.count(MaintenanceRecord.id).filter(
        MaintenanceRecord.status.in_(("open", "in_progress"))
    )
    rows = await db.execute(
        select(EquipmentAsset.id, EquipmentAsset.name, EquipmentAsset.branch_id, count, open_count)
        .join(
            MaintenanceRecord,
            and_(
                MaintenanceRecord.equipment_id == EquipmentAsset.id,
                MaintenanceRecord.branch_id == EquipmentAsset.branch_id,
            ),
        )
        .where(
            EquipmentAsset.status != "retired",
            MaintenanceRecord.record_type == "incident",
            MaintenanceRecord.recorded_at >= now - timedelta(days=RECURRING_INCIDENT_WINDOW_DAYS),
            MaintenanceRecord.recorded_at <= now,
        )
        .group_by(EquipmentAsset.id, EquipmentAsset.name, EquipmentAsset.branch_id)
        .having(count >= 3, open_count > 0, func.max(MaintenanceRecord.recorded_at) >= recent)
    )
    return [
        Anomaly(
            "recurring_breakdown",
            asset_id,
            name,
            branch_id,
            "/equipment",
            f"{incidents}/{RECURRING_INCIDENT_WINDOW_DAYS} · {unresolved}",
            _TITLES["recurring_breakdown"],
        )
        for asset_id, name, branch_id, incidents, unresolved in rows
    ]


def _same_alert_id(alert: Anomaly, week: date) -> str:
    return f"{alert.kind}:{alert.branch_id or 'org'}:{alert.subject_id}:{week.isoformat()}"


async def _publish_alert(
    db: AsyncSession,
    org: Organization,
    alert: Anomaly,
    alert_id: str,
    owner_ids: list[uuid.UUID],
) -> int:
    notification_ids = []
    body = {
        locale: f"{alert.name}\n{source}\n{alert.evidence}"
        for locale, source in _SOURCES[alert.kind].items()
    }
    for owner_id in owner_ids:
        row = await create_notification_row(
            db,
            organization_id=org.id,
            recipient_user_id=owner_id,
            branch_id=alert.branch_id,
            category=alert.kind,
            severity="warning",
            channel="in_app",
            title=alert.title,
            body=body,
            is_confidential=True,
            resource_route=alert.route,
        )
        notification_ids.append(str(row.id))
    await record_audit_event(
        db,
        action=ALERT_ACTION,
        resource_type="operational_anomaly",
        resource_id=alert_id,
        organization_id=org.id,
        branch_id=alert.branch_id,
        details={
            "kind": alert.kind,
            "evidence": alert.evidence,
            "notification_ids": notification_ids,
        },
    )
    return len(notification_ids)


async def scan_organization(
    organization_id: uuid.UUID,
    *,
    publish: bool = False,
    now: datetime | None = None,
) -> ScanResult:
    """Run the current local day's check. A failed transaction can be retried safely."""
    clock = now or datetime.now(UTC)
    if clock.utcoffset() is None:
        raise ValueError("The scan clock must include a timezone")
    async with tenant_scoped_session(organization_id) as db:
        query = select(Organization).where(
            Organization.id == organization_id, Organization.status == "active"
        )
        # A tenant row lock makes the audit marker and notification writes atomic across workers.
        org = (await db.execute(query.with_for_update() if publish else query)).scalar_one_or_none()
        if org is None:
            raise ValueError("An active organization is required for an anomaly scan")
        zone = ZoneInfo(org.timezone)
        day = clock.astimezone(zone).date()
        scan_id = day.isoformat()
        if publish and await db.scalar(
            select(AuditLog.id)
            .where(
                AuditLog.organization_id == org.id,
                AuditLog.action == SCAN_ACTION,
                AuditLog.resource_id == scan_id,
            )
            .limit(1)
        ):
            return ScanResult(org.id, day, already_scanned=True)

        previous_day, recent_day = day - timedelta(days=14), day - timedelta(days=7)
        previous = datetime.combine(previous_day, time.min, zone)
        recent = datetime.combine(recent_day, time.min, zone)
        end = datetime.combine(day, time.min, zone)
        windows = f"{_window(previous_day, recent_day)} → {_window(recent_day, day)}"
        alerts = await _waste_spikes(
            db,
            previous=previous,
            recent=recent,
            end=end,
            currency=org.currency,
            windows=windows,
        )
        alerts.extend(
            await _sales_drops(db, previous=previous, recent=recent, end=end, windows=windows)
        )
        alerts.extend(await _supplier_increases(db, end=end))
        alerts.extend(await _breakdowns(db, recent=recent, now=clock))
        if not publish:
            return ScanResult(org.id, day, findings=len(alerts))

        owner_ids = list(
            (
                await db.scalars(
                    select(OrganizationMembership.user_id)
                    .join(Role, Role.id == OrganizationMembership.role_id)
                    .join(User, User.id == OrganizationMembership.user_id)
                    .where(
                        OrganizationMembership.organization_id == org.id,
                        OrganizationMembership.status == "active",
                        OrganizationMembership.all_branches.is_(True),
                        Role.slug == "owner",
                        User.is_active.is_(True),
                    )
                )
            ).all()
        )
        if not owner_ids:
            return ScanResult(org.id, day, findings=len(alerts))

        week = day - timedelta(days=day.weekday())
        alerts_by_id = {_same_alert_id(alert, week): alert for alert in alerts}
        published: set[str | None] = set()
        if alerts_by_id:
            published = set(
                (
                    await db.scalars(
                        select(AuditLog.resource_id).where(
                            AuditLog.organization_id == org.id,
                            AuditLog.action == ALERT_ACTION,
                            AuditLog.resource_id.in_(alerts_by_id),
                        )
                    )
                ).all()
            )
        notifications = 0
        for alert_id, alert in alerts_by_id.items():
            if alert_id not in published:
                notifications += await _publish_alert(db, org, alert, alert_id, owner_ids)
        await record_audit_event(
            db,
            action=SCAN_ACTION,
            resource_type="organization",
            resource_id=scan_id,
            organization_id=org.id,
            details={"findings": len(alerts), "notifications": notifications},
        )
        return ScanResult(org.id, day, findings=len(alerts), notifications=notifications)
