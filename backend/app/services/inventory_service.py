"""Cafe-side inventory, stock ledger, transfers, suppliers, and procurement services."""

from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.dependencies import AuthPrincipal
from app.core.config import Settings
from app.core.errors import AppError, ForbiddenError
from app.database.session import tenant_scoped_session
from app.models.employees import FileMetadata
from app.models.inventory import (
    Delivery,
    InventoryItem,
    PurchaseOrder,
    PurchaseOrderItem,
    StockMovement,
    Supplier,
    SupplierCatalogueItem,
    SupplierInvoice,
    SupplierMessage,
    SupplierPortalAccess,
)
from app.models.tenant import Branch, Organization
from app.schemas.phase5 import (
    BranchStockTransferRequest,
    DeliveryCreateOrUpdateRequest,
    DeliveryResponse,
    InventoryAlertItem,
    InventoryAlertsResponse,
    InventoryItemCreateRequest,
    InventoryItemResponse,
    InventoryItemUpdateRequest,
    PurchaseOrderCreateRequest,
    PurchaseOrderDecisionRequest,
    PurchaseOrderItemResponse,
    PurchaseOrderReceiveRequest,
    PurchaseOrderResponse,
    StockMovementCreateRequest,
    StockMovementResponse,
    SupplierCatalogueCreateRequest,
    SupplierCatalogueItemResponse,
    SupplierCatalogueUpdateRequest,
    SupplierCreateRequest,
    SupplierInvoiceCreateRequest,
    SupplierInvoiceResponse,
    SupplierInvoiceStatusUpdateRequest,
    SupplierMessageCreateRequest,
    SupplierMessageResponse,
    SupplierPortalAccessResponse,
    SupplierPortalInviteRequest,
    SupplierResponse,
    SupplierUpdateRequest,
)
from app.security.file_storage import validate_invoice_document
from app.security.tokens import generate_opaque_token, hash_token
from app.services.audit_service import record_audit_event
from app.services.storage_service import (
    PrivateFileDownload,
    resolve_private_download,
    store_private_upload,
)

TWO_DP = Decimal("0.01")
THREE_DP = Decimal("0.001")
EXPIRY_WARNING_DAYS = 7


def _q2(val: Decimal) -> Decimal:
    return val.quantize(TWO_DP, rounding=ROUND_HALF_UP)


def _q3(val: Decimal) -> Decimal:
    return val.quantize(THREE_DP, rounding=ROUND_HALF_UP)


def _ensure_branch_scope(principal: AuthPrincipal, branch_id: uuid.UUID) -> None:
    if principal.all_branches:
        return
    if branch_id not in principal.allowed_branch_ids:
        raise ForbiddenError("You do not have access to this branch.")


def _to_inventory_response(item: InventoryItem) -> InventoryItemResponse:
    today = datetime.now(UTC).date()
    is_expired = item.expiration_date is not None and item.expiration_date < today
    is_expiring_soon = item.expiration_date is not None and today <= item.expiration_date <= (
        today + timedelta(days=EXPIRY_WARNING_DAYS)
    )
    return InventoryItemResponse(
        id=item.id,
        organization_id=item.organization_id,
        branch_id=item.branch_id,
        linked_product_id=item.linked_product_id,
        preferred_supplier_id=item.preferred_supplier_id,
        sku=item.sku,
        name=item.name,
        category=item.category,
        item_type=item.item_type,
        unit=item.unit,
        current_quantity=item.current_quantity,
        min_stock_level=item.min_stock_level,
        reorder_quantity=item.reorder_quantity,
        unit_cost=item.unit_cost,
        currency=item.currency,
        expiration_date=item.expiration_date,
        storage_location=item.storage_location,
        is_active=item.is_active,
        is_low_stock=item.is_active and item.current_quantity <= item.min_stock_level,
        is_expiring_soon=item.is_active and is_expiring_soon,
        is_expired=item.is_active and is_expired,
    )


def _to_po_response(po: PurchaseOrder) -> PurchaseOrderResponse:
    return PurchaseOrderResponse(
        id=po.id,
        organization_id=po.organization_id,
        branch_id=po.branch_id,
        supplier_id=po.supplier_id,
        po_number=po.po_number,
        status=po.status,
        expected_delivery_date=po.expected_delivery_date,
        notes=po.notes,
        subtotal_amount=po.subtotal_amount,
        tax_amount=po.tax_amount,
        total_amount=po.total_amount,
        currency=po.currency,
        requested_by_user_id=po.requested_by_user_id,
        approved_by_user_id=po.approved_by_user_id,
        approved_at=po.approved_at,
        approval_notes=po.approval_notes,
        supplier_confirmed_at=po.supplier_confirmed_at,
        received_at=po.received_at,
        items=[PurchaseOrderItemResponse.model_validate(it) for it in po.items],
        created_at=po.created_at,
        updated_at=po.updated_at,
    )


def _is_unusual_stock_drop(
    *,
    movement_type: str,
    quantity_delta: Decimal,
    quantity_before: Decimal,
    min_stock_level: Decimal,
) -> bool:
    """Flag abrupt waste or negative adjustments (>=25% of prior stock or >=50% of min stock)."""
    if quantity_delta >= 0:
        return False
    if movement_type not in ("waste", "adjustment"):
        return False
    drop = abs(quantity_delta)
    if quantity_before > 0 and drop >= (quantity_before * Decimal("0.25")):
        return True
    return bool(min_stock_level > 0 and drop >= (min_stock_level * Decimal("0.50")))


# ---------------------------------------------------------------------------
# Inventory Items, Stock Movements, Branch Transfers & Alerts
# ---------------------------------------------------------------------------


async def list_inventory_items(
    principal: AuthPrincipal, *, branch_id: uuid.UUID | None = None
) -> list[InventoryItemResponse]:
    if branch_id is not None:
        _ensure_branch_scope(principal, branch_id)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        stmt = (
            select(InventoryItem)
            .where(InventoryItem.is_active.is_(True))
            .order_by(InventoryItem.category.asc(), InventoryItem.name.asc())
        )
        if branch_id is not None:
            stmt = stmt.where(InventoryItem.branch_id == branch_id)
        elif not principal.all_branches:
            if not principal.allowed_branch_ids:
                return []
            stmt = stmt.where(InventoryItem.branch_id.in_(principal.allowed_branch_ids))
        rows = (await db.execute(stmt)).scalars().all()
        return [_to_inventory_response(r) for r in rows]


async def create_inventory_item(
    payload: InventoryItemCreateRequest, *, principal: AuthPrincipal
) -> InventoryItemResponse:
    assert principal.organization_id is not None
    _ensure_branch_scope(principal, payload.branch_id)
    sku = payload.sku.upper()
    init_qty = _q3(payload.initial_quantity)

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        branch = (
            await db.execute(select(Branch).where(Branch.id == payload.branch_id))
        ).scalar_one_or_none()
        if branch is None:
            raise AppError(
                code="branch_not_found",
                title="Branch Not Found",
                detail="Branch does not exist in your organization.",
                status_code=404,
            )
        dup = (
            await db.execute(
                select(InventoryItem).where(
                    InventoryItem.branch_id == payload.branch_id,
                    InventoryItem.sku == sku,
                )
            )
        ).scalar_one_or_none()
        if dup is not None:
            raise AppError(
                code="inventory_sku_exists",
                title="Duplicate Inventory SKU",
                detail=f"Inventory item with SKU '{sku}' already exists in this branch.",
                status_code=409,
            )

        item = InventoryItem(
            organization_id=principal.organization_id,
            branch_id=payload.branch_id,
            linked_product_id=payload.linked_product_id,
            preferred_supplier_id=payload.preferred_supplier_id,
            sku=sku,
            name=payload.name.strip(),
            category=payload.category,
            item_type=payload.item_type,
            unit=payload.unit,
            current_quantity=init_qty,
            min_stock_level=_q3(payload.min_stock_level),
            reorder_quantity=_q3(payload.reorder_quantity),
            unit_cost=_q2(payload.unit_cost),
            currency=payload.currency.upper(),
            expiration_date=payload.expiration_date,
            storage_location=payload.storage_location,
        )
        db.add(item)
        await db.flush()

        if init_qty > 0:
            db.add(
                StockMovement(
                    organization_id=principal.organization_id,
                    branch_id=payload.branch_id,
                    inventory_item_id=item.id,
                    movement_type="initial_stock",
                    quantity_delta=init_qty,
                    quantity_before=Decimal("0.000"),
                    quantity_after=init_qty,
                    unit_cost_snapshot=item.unit_cost,
                    reason="Initial inventory balance",
                    reference_type="manual",
                    recorded_by_user_id=principal.user_id,
                )
            )
            await db.flush()

        return _to_inventory_response(item)


async def update_inventory_item(
    item_id: uuid.UUID,
    payload: InventoryItemUpdateRequest,
    *,
    principal: AuthPrincipal,
) -> InventoryItemResponse:
    updates = payload.model_dump(exclude_unset=True)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        item = (
            await db.execute(select(InventoryItem).where(InventoryItem.id == item_id))
        ).scalar_one_or_none()
        if item is None:
            raise AppError(
                code="inventory_item_not_found",
                title="Inventory Item Not Found",
                detail="Inventory item does not exist in your organization.",
                status_code=404,
            )
        _ensure_branch_scope(principal, item.branch_id)
        for k, v in updates.items():
            if k in ("min_stock_level", "reorder_quantity") and v is not None:
                v = _q3(Decimal(str(v)))
            elif k == "unit_cost" and v is not None:
                v = _q2(Decimal(str(v)))
            setattr(item, k, v)
        await db.flush()
        return _to_inventory_response(item)


async def delete_inventory_item(
    item_id: uuid.UUID,
    *,
    principal: AuthPrincipal,
) -> dict[str, str]:
    """Delete an inventory item, or archive it cleanly if immutable stock movements exist."""
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        item = (
            await db.execute(select(InventoryItem).where(InventoryItem.id == item_id))
        ).scalar_one_or_none()
        if item is None:
            raise AppError(
                code="inventory_item_not_found",
                title="Inventory Item Not Found",
                detail="Inventory item does not exist in your organization.",
                status_code=404,
            )
        _ensure_branch_scope(principal, item.branch_id)
        item_name = item.name
        has_movements = (
            await db.execute(
                select(StockMovement.id)
                .where(StockMovement.inventory_item_id == item_id)
                .limit(1)
            )
        ).scalar_one_or_none()
        if has_movements is not None:
            item.is_active = False
            status_val = "archived"
            msg = f"Article stock « {item_name} » archivé (historique des mouvements conservé)."
        else:
            await db.delete(item)
            status_val = "deleted"
            msg = f"Article stock « {item_name} » supprimé."
        await record_audit_event(
            db,
            action=f"inventory.item_{status_val}",
            resource_type="inventory_item",
            resource_id=str(item_id),
            organization_id=principal.organization_id,
            branch_id=item.branch_id,
            actor_user_id=principal.user_id,
            details={"name": item_name, "sku": item.sku},
        )
        await db.flush()
        return {
            "status": status_val,
            "resource_type": "inventory_item",
            "resource_id": str(item_id),
            "message": msg,
        }


async def record_stock_movement(
    payload: StockMovementCreateRequest, *, principal: AuthPrincipal
) -> StockMovementResponse:
    """Atomically apply waste, consumption, or manual stock adjustment with ledger trail."""
    assert principal.organization_id is not None
    delta = _q3(payload.quantity_delta)
    if delta == Decimal("0.000"):
        raise AppError(
            code="zero_movement",
            title="Invalid Stock Movement",
            detail="Stock movement delta must be non-zero.",
            status_code=422,
        )
    if payload.movement_type in ("waste", "sale_consumption") and delta > 0:
        delta = -delta

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        item = (
            await db.execute(
                select(InventoryItem)
                .where(InventoryItem.id == payload.inventory_item_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if item is None:
            raise AppError(
                code="inventory_item_not_found",
                title="Inventory Item Not Found",
                detail="Inventory item does not exist in your organization.",
                status_code=404,
            )
        _ensure_branch_scope(principal, item.branch_id)

        qty_before = _q3(item.current_quantity)
        qty_after = _q3(qty_before + delta)
        if qty_after < Decimal("0.000"):
            raise AppError(
                code="insufficient_stock",
                title="Insufficient Stock",
                detail=(
                    f"Cannot deduct {abs(delta)} {item.unit} from '{item.name}'; "
                    f"only {qty_before} {item.unit} currently available."
                ),
                status_code=422,
            )

        unusual = _is_unusual_stock_drop(
            movement_type=payload.movement_type,
            quantity_delta=delta,
            quantity_before=qty_before,
            min_stock_level=item.min_stock_level,
        )
        item.current_quantity = qty_after

        movement = StockMovement(
            organization_id=principal.organization_id,
            branch_id=item.branch_id,
            inventory_item_id=item.id,
            movement_type=payload.movement_type,
            quantity_delta=delta,
            quantity_before=qty_before,
            quantity_after=qty_after,
            unit_cost_snapshot=item.unit_cost,
            reason=payload.reason.strip(),
            reference_type="manual",
            unusual_change_flag=unusual,
            recorded_by_user_id=principal.user_id,
        )
        db.add(movement)
        await db.flush()

        await record_audit_event(
            db,
            action=f"inventory.{payload.movement_type}",
            resource_type="inventory_item",
            resource_id=str(item.id),
            organization_id=principal.organization_id,
            branch_id=item.branch_id,
            actor_user_id=principal.user_id,
            details={
                "sku": item.sku,
                "delta": str(delta),
                "after": str(qty_after),
                "unusual": unusual,
            },
        )

        if qty_after <= item.min_stock_level:
            from app.services.automation_service import emit_business_event

            await emit_business_event(
                db,
                organization_id=principal.organization_id,
                trigger_type="low_inventory",
                idempotency_key=f"low_stock:{item.id.hex[:12]}:{movement.id.hex[:12]}",
                trigger_payload={
                    "inventory_item_id": str(item.id),
                    "sku": item.sku,
                    "name": item.name,
                    "stock_quantity": str(qty_after),
                    "min_stock_level": str(item.min_stock_level),
                    "severity": "critical" if qty_after <= 0 else "warning",
                },
                branch_id=item.branch_id,
                actor_user_id=principal.user_id,
            )

        return StockMovementResponse.model_validate(movement)


async def transfer_stock_between_branches(
    payload: BranchStockTransferRequest, *, principal: AuthPrincipal
) -> list[StockMovementResponse]:
    """Atomically deduct source branch and credit destination branch with paired ledger rows."""
    assert principal.organization_id is not None
    qty = _q3(payload.quantity)
    transfer_ref_id = uuid.uuid4()

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        src = (
            await db.execute(
                select(InventoryItem)
                .where(InventoryItem.id == payload.source_inventory_item_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if src is None:
            raise AppError(
                code="inventory_item_not_found",
                title="Source Inventory Item Not Found",
                detail="Source inventory item does not exist in your organization.",
                status_code=404,
            )
        _ensure_branch_scope(principal, src.branch_id)
        _ensure_branch_scope(principal, payload.destination_branch_id)

        if src.branch_id == payload.destination_branch_id:
            raise AppError(
                code="same_branch_transfer",
                title="Invalid Transfer",
                detail="Source and destination branches must be different.",
                status_code=422,
            )
        dest_branch = (
            await db.execute(select(Branch).where(Branch.id == payload.destination_branch_id))
        ).scalar_one_or_none()
        if dest_branch is None:
            raise AppError(
                code="branch_not_found",
                title="Destination Branch Not Found",
                detail="Destination branch does not exist in your organization.",
                status_code=404,
            )
        if src.current_quantity < qty:
            raise AppError(
                code="insufficient_stock",
                title="Insufficient Stock",
                detail=(
                    f"Cannot transfer {qty} {src.unit}; only {src.current_quantity} "
                    f"{src.unit} available in source branch."
                ),
                status_code=422,
            )

        dst = (
            await db.execute(
                select(InventoryItem)
                .where(
                    InventoryItem.branch_id == payload.destination_branch_id,
                    InventoryItem.sku == src.sku,
                )
                .with_for_update()
            )
        ).scalar_one_or_none()
        if dst is None:
            dst = InventoryItem(
                organization_id=principal.organization_id,
                branch_id=payload.destination_branch_id,
                linked_product_id=src.linked_product_id,
                preferred_supplier_id=src.preferred_supplier_id,
                sku=src.sku,
                name=src.name,
                category=src.category,
                item_type=src.item_type,
                unit=src.unit,
                current_quantity=Decimal("0.000"),
                min_stock_level=src.min_stock_level,
                reorder_quantity=src.reorder_quantity,
                unit_cost=src.unit_cost,
                currency=src.currency,
                expiration_date=src.expiration_date,
                storage_location=src.storage_location,
            )
            db.add(dst)
            await db.flush()

        src_before = _q3(src.current_quantity)
        src_after = _q3(src_before - qty)
        src.current_quantity = src_after

        dst_before = _q3(dst.current_quantity)
        dst_after = _q3(dst_before + qty)
        dst.current_quantity = dst_after

        m_out = StockMovement(
            organization_id=principal.organization_id,
            branch_id=src.branch_id,
            inventory_item_id=src.id,
            movement_type="transfer_out",
            quantity_delta=-qty,
            quantity_before=src_before,
            quantity_after=src_after,
            unit_cost_snapshot=src.unit_cost,
            reason=payload.reason.strip(),
            reference_type="branch_transfer",
            reference_id=transfer_ref_id,
            related_branch_id=dst.branch_id,
            recorded_by_user_id=principal.user_id,
        )
        m_in = StockMovement(
            organization_id=principal.organization_id,
            branch_id=dst.branch_id,
            inventory_item_id=dst.id,
            movement_type="transfer_in",
            quantity_delta=qty,
            quantity_before=dst_before,
            quantity_after=dst_after,
            unit_cost_snapshot=src.unit_cost,
            reason=payload.reason.strip(),
            reference_type="branch_transfer",
            reference_id=transfer_ref_id,
            related_branch_id=src.branch_id,
            recorded_by_user_id=principal.user_id,
        )
        db.add(m_out)
        db.add(m_in)
        await db.flush()

        await record_audit_event(
            db,
            action="inventory.branch_transfer",
            resource_type="inventory_item",
            resource_id=str(src.id),
            organization_id=principal.organization_id,
            branch_id=src.branch_id,
            actor_user_id=principal.user_id,
            details={
                "sku": src.sku,
                "quantity": str(qty),
                "from_branch": str(src.branch_id),
                "to_branch": str(dst.branch_id),
            },
        )
        return [
            StockMovementResponse.model_validate(m_out),
            StockMovementResponse.model_validate(m_in),
        ]


async def list_stock_movements(
    principal: AuthPrincipal,
    *,
    inventory_item_id: uuid.UUID | None = None,
    limit: int = 50,
) -> list[StockMovementResponse]:
    safe_limit = min(max(limit, 1), 100)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        stmt = select(StockMovement).order_by(StockMovement.created_at.desc()).limit(safe_limit)
        if inventory_item_id is not None:
            stmt = stmt.where(StockMovement.inventory_item_id == inventory_item_id)
        if not principal.all_branches:
            if not principal.allowed_branch_ids:
                return []
            stmt = stmt.where(StockMovement.branch_id.in_(principal.allowed_branch_ids))
        rows = (await db.execute(stmt)).scalars().all()
        return [StockMovementResponse.model_validate(r) for r in rows]


async def get_inventory_alerts(principal: AuthPrincipal) -> InventoryAlertsResponse:
    """Compute low-stock, expiring/expired, and recent unusual stock change alerts."""
    now = datetime.now(UTC)
    today = now.date()
    cutoff = now - timedelta(days=7)

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        item_stmt = select(InventoryItem).where(InventoryItem.is_active.is_(True))
        mov_stmt = (
            select(StockMovement)
            .where(
                StockMovement.unusual_change_flag.is_(True),
                StockMovement.created_at >= cutoff,
            )
            .order_by(StockMovement.created_at.desc())
            .limit(30)
        )
        if not principal.all_branches:
            if not principal.allowed_branch_ids:
                return InventoryAlertsResponse(
                    low_stock_count=0,
                    expiring_soon_count=0,
                    unusual_change_count=0,
                    alerts=[],
                )
            item_stmt = item_stmt.where(InventoryItem.branch_id.in_(principal.allowed_branch_ids))
            mov_stmt = mov_stmt.where(StockMovement.branch_id.in_(principal.allowed_branch_ids))

        items = (await db.execute(item_stmt)).scalars().all()
        item_map = {it.id: it for it in items}
        unusual_moves = (await db.execute(mov_stmt)).scalars().all()

        alerts: list[InventoryAlertItem] = []
        low_count = 0
        exp_count = 0

        for it in items:
            if it.current_quantity <= it.min_stock_level:
                low_count += 1
                alerts.append(
                    InventoryAlertItem(
                        alert_type="low_stock",
                        severity="critical" if it.current_quantity == 0 else "warning",
                        inventory_item_id=it.id,
                        branch_id=it.branch_id,
                        item_name=it.name,
                        sku=it.sku,
                        detail=(
                            f"Stock {it.current_quantity} {it.unit} is at/below minimum "
                            f"{it.min_stock_level} {it.unit}."
                        ),
                        created_at=it.updated_at,
                    )
                )
            if it.expiration_date is not None:
                if it.expiration_date < today:
                    exp_count += 1
                    alerts.append(
                        InventoryAlertItem(
                            alert_type="expired",
                            severity="critical",
                            inventory_item_id=it.id,
                            branch_id=it.branch_id,
                            item_name=it.name,
                            sku=it.sku,
                            detail=f"Expired on {it.expiration_date.isoformat()}.",
                            created_at=it.updated_at,
                        )
                    )
                elif it.expiration_date <= today + timedelta(days=EXPIRY_WARNING_DAYS):
                    exp_count += 1
                    alerts.append(
                        InventoryAlertItem(
                            alert_type="expiring_soon",
                            severity="warning",
                            inventory_item_id=it.id,
                            branch_id=it.branch_id,
                            item_name=it.name,
                            sku=it.sku,
                            detail=f"Expires on {it.expiration_date.isoformat()}.",
                            created_at=it.updated_at,
                        )
                    )

        for mv in unusual_moves:
            ref_item = item_map.get(mv.inventory_item_id)
            alerts.append(
                InventoryAlertItem(
                    alert_type="unusual_change",
                    severity="warning",
                    inventory_item_id=mv.inventory_item_id,
                    branch_id=mv.branch_id,
                    item_name=ref_item.name if ref_item else "Inventory item",
                    sku=ref_item.sku if ref_item else "-",
                    detail=(
                        f"Unusual {mv.movement_type} of {mv.quantity_delta} "
                        f"({mv.reason or 'no reason'})."
                    ),
                    created_at=mv.created_at,
                )
            )

        return InventoryAlertsResponse(
            low_stock_count=low_count,
            expiring_soon_count=exp_count,
            unusual_change_count=len(unusual_moves),
            alerts=alerts,
        )


# ---------------------------------------------------------------------------
# Suppliers, Portal Invitations & Catalogues (Cafe Management Side)
# ---------------------------------------------------------------------------


async def list_suppliers(principal: AuthPrincipal) -> list[SupplierResponse]:
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        rows = (
            (await db.execute(select(Supplier).order_by(Supplier.company_name.asc())))
            .scalars()
            .all()
        )
        return [SupplierResponse.model_validate(r) for r in rows]


async def create_supplier(
    payload: SupplierCreateRequest, *, principal: AuthPrincipal
) -> SupplierResponse:
    assert principal.organization_id is not None
    code = payload.supplier_code.upper()
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        dup = (
            await db.execute(select(Supplier).where(Supplier.supplier_code == code))
        ).scalar_one_or_none()
        if dup is not None:
            raise AppError(
                code="supplier_code_exists",
                title="Duplicate Supplier Code",
                detail=f"Supplier code '{code}' already exists in your organization.",
                status_code=409,
            )
        sup = Supplier(
            organization_id=principal.organization_id,
            supplier_code=code,
            company_name=payload.company_name.strip(),
            contact_name=payload.contact_name,
            email=str(payload.email).lower() if payload.email else None,
            phone_number=payload.phone_number,
            address=payload.address,
            city=payload.city,
            tax_identifier=payload.tax_identifier,
            payment_terms=payload.payment_terms.strip(),
            currency=payload.currency.upper(),
            notes=payload.notes,
            portal_enabled=payload.portal_enabled,
        )
        db.add(sup)
        await db.flush()
        await record_audit_event(
            db,
            action="supplier.created",
            resource_type="supplier",
            resource_id=str(sup.id),
            organization_id=principal.organization_id,
            actor_user_id=principal.user_id,
            details={"supplier_code": sup.supplier_code, "portal_enabled": sup.portal_enabled},
        )
        return SupplierResponse.model_validate(sup)


async def update_supplier(
    supplier_id: uuid.UUID,
    payload: SupplierUpdateRequest,
    *,
    principal: AuthPrincipal,
) -> SupplierResponse:
    updates = payload.model_dump(exclude_unset=True)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        sup = (
            await db.execute(select(Supplier).where(Supplier.id == supplier_id))
        ).scalar_one_or_none()
        if sup is None:
            raise AppError(
                code="supplier_not_found",
                title="Supplier Not Found",
                detail="Supplier does not exist in your organization.",
                status_code=404,
            )
        for k, v in updates.items():
            if k == "email" and v is not None:
                v = str(v).lower()
            setattr(sup, k, v)
        await db.flush()
        return SupplierResponse.model_validate(sup)


async def invite_supplier_portal_contact(
    supplier_id: uuid.UUID,
    payload: SupplierPortalInviteRequest,
    *,
    principal: AuthPrincipal,
    settings: Settings,
) -> SupplierPortalAccessResponse:
    """Create a single-use, time-limited invitation strictly scoped to ONE supplier."""
    assert principal.organization_id is not None
    raw_token = generate_opaque_token(32)
    expires_at = datetime.now(UTC) + timedelta(hours=payload.expires_in_hours)

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one()
        sup = (
            await db.execute(select(Supplier).where(Supplier.id == supplier_id))
        ).scalar_one_or_none()
        if sup is None:
            raise AppError(
                code="supplier_not_found",
                title="Supplier Not Found",
                detail="Supplier does not exist in your organization.",
                status_code=404,
            )
        sup.portal_enabled = True
        access = SupplierPortalAccess(
            organization_id=principal.organization_id,
            supplier_id=sup.id,
            invited_by_user_id=principal.user_id,
            contact_email=str(payload.contact_email).lower(),
            contact_name=payload.contact_name,
            cafe_display_name=org.name,
            token_hash=hash_token(raw_token),
            status="pending",
            expires_at=expires_at,
        )
        db.add(access)
        await db.flush()
        await record_audit_event(
            db,
            action="supplier.portal_invited",
            resource_type="supplier",
            resource_id=str(sup.id),
            organization_id=principal.organization_id,
            actor_user_id=principal.user_id,
            details={"access_id": str(access.id), "contact_email": access.contact_email},
        )
        resp = SupplierPortalAccessResponse.model_validate(access)
        if settings.app_env in ("development", "test"):
            resp.dev_invitation_token = raw_token
        return resp


async def list_supplier_portal_access(
    supplier_id: uuid.UUID, *, principal: AuthPrincipal
) -> list[SupplierPortalAccessResponse]:
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        rows = (
            (
                await db.execute(
                    select(SupplierPortalAccess)
                    .where(SupplierPortalAccess.supplier_id == supplier_id)
                    .order_by(SupplierPortalAccess.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        return [SupplierPortalAccessResponse.model_validate(r) for r in rows]


async def revoke_supplier_portal_access(
    supplier_id: uuid.UUID, access_id: uuid.UUID, *, principal: AuthPrincipal
) -> SupplierPortalAccessResponse:
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        row = (
            await db.execute(
                select(SupplierPortalAccess).where(
                    SupplierPortalAccess.id == access_id,
                    SupplierPortalAccess.supplier_id == supplier_id,
                )
            )
        ).scalar_one_or_none()
        if row is None:
            raise AppError(
                code="portal_access_not_found",
                title="Portal Access Not Found",
                detail="Supplier portal access record not found.",
                status_code=404,
            )
        row.status = "revoked"
        row.revoked_at = datetime.now(UTC)
        await db.flush()
        await record_audit_event(
            db,
            action="supplier.portal_revoked",
            resource_type="supplier",
            resource_id=str(supplier_id),
            organization_id=principal.organization_id,
            actor_user_id=principal.user_id,
            details={"access_id": str(access_id)},
        )
        return SupplierPortalAccessResponse.model_validate(row)


async def list_supplier_catalogue(
    supplier_id: uuid.UUID, *, principal: AuthPrincipal
) -> list[SupplierCatalogueItemResponse]:
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        rows = (
            (
                await db.execute(
                    select(SupplierCatalogueItem)
                    .where(SupplierCatalogueItem.supplier_id == supplier_id)
                    .order_by(SupplierCatalogueItem.item_name.asc())
                )
            )
            .scalars()
            .all()
        )
        return [SupplierCatalogueItemResponse.model_validate(r) for r in rows]


async def create_supplier_catalogue_item(
    supplier_id: uuid.UUID,
    payload: SupplierCatalogueCreateRequest,
    *,
    principal: AuthPrincipal,
) -> SupplierCatalogueItemResponse:
    assert principal.organization_id is not None
    sku = payload.supplier_sku.upper()
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        sup = (
            await db.execute(select(Supplier).where(Supplier.id == supplier_id))
        ).scalar_one_or_none()
        if sup is None:
            raise AppError(
                code="supplier_not_found",
                title="Supplier Not Found",
                detail="Supplier does not exist in your organization.",
                status_code=404,
            )
        dup = (
            await db.execute(
                select(SupplierCatalogueItem).where(
                    SupplierCatalogueItem.supplier_id == supplier_id,
                    SupplierCatalogueItem.supplier_sku == sku,
                )
            )
        ).scalar_one_or_none()
        if dup is not None:
            raise AppError(
                code="supplier_sku_exists",
                title="Duplicate Supplier SKU",
                detail=f"SKU '{sku}' already exists for this supplier.",
                status_code=409,
            )
        item = SupplierCatalogueItem(
            organization_id=principal.organization_id,
            supplier_id=supplier_id,
            inventory_item_id=payload.inventory_item_id,
            supplier_sku=sku,
            item_name=payload.item_name.strip(),
            unit=payload.unit,
            unit_price=_q2(payload.unit_price),
            currency=payload.currency.upper(),
            min_order_quantity=_q3(payload.min_order_quantity),
            lead_time_days=payload.lead_time_days,
            is_available=payload.is_available,
            notes=payload.notes,
        )
        db.add(item)
        await db.flush()
        return SupplierCatalogueItemResponse.model_validate(item)


async def update_supplier_catalogue_item(
    supplier_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: SupplierCatalogueUpdateRequest,
    *,
    principal: AuthPrincipal,
) -> SupplierCatalogueItemResponse:
    updates = payload.model_dump(exclude_unset=True)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        item = (
            await db.execute(
                select(SupplierCatalogueItem).where(
                    SupplierCatalogueItem.id == item_id,
                    SupplierCatalogueItem.supplier_id == supplier_id,
                )
            )
        ).scalar_one_or_none()
        if item is None:
            raise AppError(
                code="catalogue_item_not_found",
                title="Catalogue Item Not Found",
                detail="Supplier catalogue item not found.",
                status_code=404,
            )
        for k, v in updates.items():
            if k == "unit_price" and v is not None:
                v = _q2(Decimal(str(v)))
            elif k == "min_order_quantity" and v is not None:
                v = _q3(Decimal(str(v)))
            setattr(item, k, v)
        await db.flush()
        return SupplierCatalogueItemResponse.model_validate(item)


# ---------------------------------------------------------------------------
# Procurement Lifecycle: Purchase Orders, Approval Gate, Goods Receipt
# ---------------------------------------------------------------------------


def _generate_po_number() -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%d")
    return f"PO-{stamp}-{secrets.token_hex(3).upper()}"


async def list_purchase_orders(
    principal: AuthPrincipal, *, status_filter: str | None = None
) -> list[PurchaseOrderResponse]:
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        stmt = (
            select(PurchaseOrder)
            .options(selectinload(PurchaseOrder.items))
            .order_by(PurchaseOrder.created_at.desc())
        )
        if status_filter:
            stmt = stmt.where(PurchaseOrder.status == status_filter)
        if not principal.all_branches:
            if not principal.allowed_branch_ids:
                return []
            stmt = stmt.where(PurchaseOrder.branch_id.in_(principal.allowed_branch_ids))
        rows = (await db.execute(stmt)).scalars().all()
        return [_to_po_response(r) for r in rows]


async def create_purchase_order(
    payload: PurchaseOrderCreateRequest, *, principal: AuthPrincipal
) -> PurchaseOrderResponse:
    """Create a draft or pending-approval purchase order (requires po.approve to send)."""
    assert principal.organization_id is not None
    _ensure_branch_scope(principal, payload.branch_id)

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one()
        branch = (
            await db.execute(select(Branch).where(Branch.id == payload.branch_id))
        ).scalar_one_or_none()
        if branch is None:
            raise AppError(
                code="branch_not_found",
                title="Branch Not Found",
                detail="Branch does not exist in your organization.",
                status_code=404,
            )
        sup = (
            await db.execute(select(Supplier).where(Supplier.id == payload.supplier_id))
        ).scalar_one_or_none()
        if sup is None or not sup.is_active:
            raise AppError(
                code="supplier_not_found",
                title="Supplier Not Found",
                detail="Active supplier not found in your organization.",
                status_code=404,
            )

        cat_ids = [
            i.supplier_catalogue_item_id for i in payload.items if i.supplier_catalogue_item_id
        ]
        cat_map: dict[uuid.UUID, SupplierCatalogueItem] = {}
        if cat_ids:
            cat_rows = (
                (
                    await db.execute(
                        select(SupplierCatalogueItem).where(
                            SupplierCatalogueItem.id.in_(cat_ids),
                            SupplierCatalogueItem.supplier_id == sup.id,
                        )
                    )
                )
                .scalars()
                .all()
            )
            cat_map = {c.id: c for c in cat_rows}

        po_items: list[PurchaseOrderItem] = []
        subtotal = Decimal("0.00")
        for line in payload.items:
            unit_price = line.unit_price
            item_name = line.item_name.strip()
            inv_id = line.inventory_item_id
            unit: str = line.unit
            if line.supplier_catalogue_item_id is not None:
                cat = cat_map.get(line.supplier_catalogue_item_id)
                if cat is None:
                    raise AppError(
                        code="catalogue_item_not_found",
                        title="Catalogue Item Not Found",
                        detail="Catalogue item does not belong to the chosen supplier.",
                        status_code=422,
                    )
                if unit_price is None:
                    unit_price = cat.unit_price
                if inv_id is None:
                    inv_id = cat.inventory_item_id
                unit = cat.unit
            if unit_price is None:
                raise AppError(
                    code="unit_price_required",
                    title="Unit Price Required",
                    detail="Specify unit_price or reference a supplier catalogue item.",
                    status_code=422,
                )
            q_ord = _q3(line.quantity_ordered)
            u_price = _q2(unit_price)
            line_total = _q2(q_ord * u_price)
            subtotal += line_total
            po_items.append(
                PurchaseOrderItem(
                    organization_id=principal.organization_id,
                    supplier_id=sup.id,
                    inventory_item_id=inv_id,
                    supplier_catalogue_item_id=line.supplier_catalogue_item_id,
                    item_name=item_name,
                    unit=unit,
                    quantity_ordered=q_ord,
                    quantity_received=Decimal("0.000"),
                    unit_price=u_price,
                    line_total=line_total,
                )
            )

        subtotal = _q2(subtotal)
        tax_amount = _q2(subtotal * (org.tax_rate_percent / Decimal("100")))
        total_amount = _q2(subtotal + tax_amount)

        po = PurchaseOrder(
            organization_id=principal.organization_id,
            branch_id=payload.branch_id,
            supplier_id=sup.id,
            po_number=_generate_po_number(),
            status="pending_approval" if payload.submit_for_approval else "draft",
            expected_delivery_date=payload.expected_delivery_date,
            notes=payload.notes,
            subtotal_amount=subtotal,
            tax_amount=tax_amount,
            total_amount=total_amount,
            currency=sup.currency or org.currency,
            requested_by_user_id=principal.user_id,
            items=po_items,
        )
        db.add(po)
        await db.flush()
        await record_audit_event(
            db,
            action="purchase_order.created",
            resource_type="purchase_order",
            resource_id=str(po.id),
            organization_id=principal.organization_id,
            branch_id=po.branch_id,
            actor_user_id=principal.user_id,
            details={"po_number": po.po_number, "total": str(po.total_amount), "status": po.status},
        )
        return _to_po_response(po)


async def decide_purchase_order(
    po_id: uuid.UUID,
    payload: PurchaseOrderDecisionRequest,
    *,
    principal: AuthPrincipal,
) -> PurchaseOrderResponse:
    """Owner approval gate (requires po.approve) before any purchase order reaches a supplier."""
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        po = (
            await db.execute(
                select(PurchaseOrder)
                .options(selectinload(PurchaseOrder.items))
                .where(PurchaseOrder.id == po_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if po is None:
            raise AppError(
                code="po_not_found",
                title="Purchase Order Not Found",
                detail="Purchase order does not exist in your organization.",
                status_code=404,
            )
        if po.status not in ("draft", "pending_approval"):
            raise AppError(
                code="invalid_po_transition",
                title="Invalid Purchase Order State",
                detail=f"Purchase order in status '{po.status}' cannot be approved or rejected.",
                status_code=409,
            )

        now = datetime.now(UTC)
        po.approved_by_user_id = principal.user_id
        po.approved_at = now
        po.approval_notes = payload.approval_notes
        po.status = "sent_to_supplier" if payload.decision == "approve" else "rejected"
        await db.flush()

        await record_audit_event(
            db,
            action=f"purchase_order.{payload.decision}d",
            resource_type="purchase_order",
            resource_id=str(po.id),
            organization_id=principal.organization_id,
            branch_id=po.branch_id,
            actor_user_id=principal.user_id,
            details={"po_number": po.po_number, "new_status": po.status},
        )
        return _to_po_response(po)


async def mark_po_confirmed_manually(
    po_id: uuid.UUID, *, principal: AuthPrincipal
) -> PurchaseOrderResponse:
    """Support non-portal suppliers by letting cafe staff record manual confirmation."""
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        po = (
            await db.execute(
                select(PurchaseOrder)
                .options(selectinload(PurchaseOrder.items))
                .where(PurchaseOrder.id == po_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if po is None:
            raise AppError(
                code="po_not_found",
                title="Purchase Order Not Found",
                detail="Purchase order not found.",
                status_code=404,
            )
        if po.status not in ("approved", "sent_to_supplier"):
            raise AppError(
                code="invalid_po_transition",
                title="Invalid Purchase Order State",
                detail="Purchase order must be approved and sent before confirmation.",
                status_code=409,
            )
        po.status = "supplier_confirmed"
        po.supplier_confirmed_at = datetime.now(UTC)
        await db.flush()
        return _to_po_response(po)


async def get_receivable_purchase_order(
    db: AsyncSession, po_id: uuid.UUID, *, principal: AuthPrincipal, lock: bool = False
) -> PurchaseOrder:
    query = select(PurchaseOrder).options(selectinload(PurchaseOrder.items)).where(
        PurchaseOrder.id == po_id
    )
    po = await db.scalar(query.with_for_update() if lock else query)
    if po is None:
        raise AppError(
            code="po_not_found",
            title="Purchase Order Not Found",
            detail="Purchase order not found.",
            status_code=404,
        )
    _ensure_branch_scope(principal, po.branch_id)
    if po.status not in (
        "approved", "sent_to_supplier", "supplier_confirmed", "in_transit", "partially_received"
    ):
        raise AppError(
            code="invalid_po_transition",
            title="Goods Receipt Not Allowed",
            detail=f"Cannot receive goods for a purchase order in status '{po.status}'.",
            status_code=409,
        )
    return po


async def receive_purchase_order_goods(
    po_id: uuid.UUID,
    payload: PurchaseOrderReceiveRequest,
    *,
    principal: AuthPrincipal,
) -> PurchaseOrderResponse:
    """Record goods receipt and atomically update linked branch inventory & stock ledger."""
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        po = await get_receivable_purchase_order(db, po_id, principal=principal, lock=True)
        po_item_map = {it.id: it for it in po.items}
        reviewed_lines: set[uuid.UUID] = set()
        for rec in payload.items:
            po_line = po_item_map.get(rec.purchase_order_item_id)
            if po_line is None:
                raise AppError(
                    code="po_item_not_found",
                    title="Purchase Order Line Not Found",
                    detail="Line item does not belong to this purchase order.",
                    status_code=404,
                )
            qty_now = _q3(rec.quantity_received_now)
            if payload.invoice_reviewed:
                if (
                    po_line.id in reviewed_lines
                    or qty_now != rec.quantity_received_now
                    or rec.quantity_received_before != po_line.quantity_received
                    or qty_now > po_line.quantity_ordered - po_line.quantity_received
                ):
                    raise AppError(
                        code="invoice_receipt_quantity_conflict",
                        title="Invoice Receipt Needs Review",
                        detail="Check for duplicate lines and verify the outstanding quantities.",
                        status_code=409,
                    )
                reviewed_lines.add(po_line.id)
            elif qty_now > po_line.quantity_ordered - po_line.quantity_received:
                raise AppError(
                    code="receipt_exceeds_order",
                    title="Receipt Exceeds Order",
                    detail=(
                        f"'{po_line.item_name}': only "
                        f"{po_line.quantity_ordered - po_line.quantity_received} left to receive."
                    ),
                    status_code=409,
                )
            po_line.quantity_received = _q3(po_line.quantity_received + qty_now)

            if po_line.inventory_item_id is not None:
                inv = (
                    await db.execute(
                        select(InventoryItem)
                        .where(InventoryItem.id == po_line.inventory_item_id)
                        .with_for_update()
                    )
                ).scalar_one_or_none()
                if inv is not None:
                    before = _q3(inv.current_quantity)
                    after = _q3(before + qty_now)
                    inv.current_quantity = after
                    inv.unit_cost = po_line.unit_price
                    db.add(
                        StockMovement(
                            organization_id=principal.organization_id,
                            branch_id=inv.branch_id,
                            inventory_item_id=inv.id,
                            movement_type="purchase_receipt",
                            quantity_delta=qty_now,
                            quantity_before=before,
                            quantity_after=after,
                            unit_cost_snapshot=po_line.unit_price,
                            reason=payload.notes or f"Goods receipt for {po.po_number}",
                            reference_type="purchase_order",
                            reference_id=po.id,
                            recorded_by_user_id=principal.user_id,
                        )
                    )

        all_fulfilled = all(it.quantity_received >= it.quantity_ordered for it in po.items)
        po.status = "received" if all_fulfilled else "partially_received"
        po.received_at = datetime.now(UTC)
        po.received_by_user_id = principal.user_id
        await db.flush()

        await record_audit_event(
            db,
            action="purchase_order.goods_received",
            resource_type="purchase_order",
            resource_id=str(po.id),
            organization_id=principal.organization_id,
            branch_id=po.branch_id,
            actor_user_id=principal.user_id,
            details={
                "po_number": po.po_number, "status": po.status,
                **({"invoice_reviewed": True} if payload.invoice_reviewed else {}),
            },
        )
        return _to_po_response(po)


# ---------------------------------------------------------------------------
# Deliveries, Invoices (with Private File Storage) & Messages (Cafe Side)
# ---------------------------------------------------------------------------


async def list_deliveries(
    principal: AuthPrincipal, *, purchase_order_id: uuid.UUID | None = None
) -> list[DeliveryResponse]:
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        stmt = select(Delivery).order_by(Delivery.updated_at.desc())
        if purchase_order_id is not None:
            stmt = stmt.where(Delivery.purchase_order_id == purchase_order_id)
        if not principal.all_branches:
            if not principal.allowed_branch_ids:
                return []
            stmt = stmt.where(Delivery.branch_id.in_(principal.allowed_branch_ids))
        rows = (await db.execute(stmt)).scalars().all()
        return [DeliveryResponse.model_validate(r) for r in rows]


async def upsert_po_delivery_cafe(
    po_id: uuid.UUID,
    payload: DeliveryCreateOrUpdateRequest,
    *,
    principal: AuthPrincipal,
) -> DeliveryResponse:
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        po = (
            await db.execute(select(PurchaseOrder).where(PurchaseOrder.id == po_id))
        ).scalar_one_or_none()
        if po is None:
            raise AppError(
                code="po_not_found",
                title="Purchase Order Not Found",
                detail="Purchase order not found.",
                status_code=404,
            )
        _ensure_branch_scope(principal, po.branch_id)
        deliv = (
            await db.execute(select(Delivery).where(Delivery.purchase_order_id == po.id))
        ).scalar_one_or_none()
        if deliv is None:
            deliv = Delivery(
                organization_id=principal.organization_id,
                branch_id=po.branch_id,
                supplier_id=po.supplier_id,
                purchase_order_id=po.id,
            )
            db.add(deliv)
        deliv.tracking_reference = payload.tracking_reference
        deliv.carrier_name = payload.carrier_name
        deliv.status = payload.status
        deliv.estimated_arrival = payload.estimated_arrival
        deliv.delivery_notes = payload.delivery_notes
        deliv.updated_by_actor_type = "cafe_staff"
        if payload.status == "delivered":
            deliv.delivered_at = datetime.now(UTC)
        if payload.status in ("dispatched", "in_transit") and po.status in (
            "approved",
            "sent_to_supplier",
            "supplier_confirmed",
        ):
            po.status = "in_transit"
        await db.flush()
        return DeliveryResponse.model_validate(deliv)


async def list_supplier_invoices_cafe(
    principal: AuthPrincipal, *, supplier_id: uuid.UUID | None = None
) -> list[SupplierInvoiceResponse]:
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        stmt = select(SupplierInvoice).order_by(SupplierInvoice.created_at.desc())
        if supplier_id is not None:
            stmt = stmt.where(SupplierInvoice.supplier_id == supplier_id)
        rows = (await db.execute(stmt)).scalars().all()
        return [SupplierInvoiceResponse.model_validate(r) for r in rows]


async def create_supplier_invoice_cafe(
    payload: SupplierInvoiceCreateRequest, *, principal: AuthPrincipal
) -> SupplierInvoiceResponse:
    assert principal.organization_id is not None
    if payload.supplier_id is None:
        raise AppError(
            code="supplier_required",
            title="Supplier Required",
            detail="supplier_id is required when recording an invoice from cafe management.",
            status_code=422,
        )
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        sup = (
            await db.execute(select(Supplier).where(Supplier.id == payload.supplier_id))
        ).scalar_one_or_none()
        if sup is None:
            raise AppError(
                code="supplier_not_found",
                title="Supplier Not Found",
                detail="Supplier not found.",
                status_code=404,
            )
        inv = SupplierInvoice(
            organization_id=principal.organization_id,
            supplier_id=sup.id,
            purchase_order_id=payload.purchase_order_id,
            invoice_number=payload.invoice_number.strip(),
            issue_date=payload.issue_date,
            due_date=payload.due_date,
            amount=_q2(payload.amount),
            currency=payload.currency.upper(),
            status="submitted",
            notes=payload.notes,
            submitted_by_actor_type="cafe_staff",
        )
        db.add(inv)
        await db.flush()
        return SupplierInvoiceResponse.model_validate(inv)


async def update_supplier_invoice_status(
    invoice_id: uuid.UUID,
    payload: SupplierInvoiceStatusUpdateRequest,
    *,
    principal: AuthPrincipal,
) -> SupplierInvoiceResponse:
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        inv = (
            await db.execute(select(SupplierInvoice).where(SupplierInvoice.id == invoice_id))
        ).scalar_one_or_none()
        if inv is None:
            raise AppError(
                code="invoice_not_found",
                title="Invoice Not Found",
                detail="Supplier invoice not found.",
                status_code=404,
            )
        inv.status = payload.status
        if payload.notes is not None:
            inv.notes = payload.notes
        await db.flush()
        return SupplierInvoiceResponse.model_validate(inv)


async def _ensure_invoice_attachment_scope(
    db: AsyncSession, principal: AuthPrincipal, invoice: SupplierInvoice
) -> None:
    if principal.all_branches or invoice.purchase_order_id is None:
        return
    branch_id = (
        await db.execute(
            select(PurchaseOrder.branch_id).where(PurchaseOrder.id == invoice.purchase_order_id)
        )
    ).scalar_one_or_none()
    if branch_id is None:
        raise ForbiddenError("You do not have access to the invoice's purchase order.")
    _ensure_branch_scope(principal, branch_id)


async def upload_invoice_attachment_cafe(
    invoice_id: uuid.UUID,
    *,
    data: bytes,
    filename: str | None,
    declared_content_type: str | None = None,
    principal: AuthPrincipal,
) -> SupplierInvoiceResponse:
    assert principal.organization_id is not None
    validated = validate_invoice_document(
        data,
        organization_id=principal.organization_id,
        original_filename=filename,
        declared_content_type=declared_content_type,
    )
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        inv = (
            await db.execute(select(SupplierInvoice).where(SupplierInvoice.id == invoice_id))
        ).scalar_one_or_none()
        if inv is None:
            raise AppError(
                code="invoice_not_found",
                title="Invoice Not Found",
                detail="Supplier invoice not found.",
                status_code=404,
            )
        await _ensure_invoice_attachment_scope(db, principal, inv)
        fm = await store_private_upload(
            db,
            organization_id=principal.organization_id,
            user_id=principal.user_id,
            category="supplier_invoice",
            upload=validated,
            data=data,
        )
        inv.file_id = fm.id
        await db.flush()
        return SupplierInvoiceResponse.model_validate(inv)


async def download_invoice_attachment_cafe(
    invoice_id: uuid.UUID, *, principal: AuthPrincipal
) -> PrivateFileDownload:
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        inv = (
            await db.execute(select(SupplierInvoice).where(SupplierInvoice.id == invoice_id))
        ).scalar_one_or_none()
        if inv is None or inv.file_id is None:
            raise AppError(
                code="invoice_file_not_found",
                title="Invoice Document Not Found",
                detail="No attached document found for this invoice.",
                status_code=404,
            )
        await _ensure_invoice_attachment_scope(db, principal, inv)
        fm = (
            await db.execute(select(FileMetadata).where(FileMetadata.id == inv.file_id))
        ).scalar_one_or_none()
        if fm is None:
            raise AppError(
                code="invoice_file_not_found",
                title="Invoice Document Not Found",
                detail="Invoice file metadata is missing.",
                status_code=404,
            )
        download = await resolve_private_download(
            fm, organization_id=inv.organization_id, category="supplier_invoice"
        )
        if download is None:
            raise AppError(
                code="invoice_file_missing",
                title="Invoice File Unavailable",
                detail="Stored invoice file could not be read.",
                status_code=404,
            )
        return download


async def list_supplier_messages_cafe(
    supplier_id: uuid.UUID, *, principal: AuthPrincipal
) -> list[SupplierMessageResponse]:
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        rows = (
            (
                await db.execute(
                    select(SupplierMessage)
                    .where(SupplierMessage.supplier_id == supplier_id)
                    .order_by(SupplierMessage.created_at.asc())
                )
            )
            .scalars()
            .all()
        )
        return [SupplierMessageResponse.model_validate(r) for r in rows]


async def send_supplier_message_cafe(
    supplier_id: uuid.UUID,
    payload: SupplierMessageCreateRequest,
    *,
    principal: AuthPrincipal,
) -> SupplierMessageResponse:
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        sup = (
            await db.execute(select(Supplier).where(Supplier.id == supplier_id))
        ).scalar_one_or_none()
        if sup is None:
            raise AppError(
                code="supplier_not_found",
                title="Supplier Not Found",
                detail="Supplier not found.",
                status_code=404,
            )
        msg = SupplierMessage(
            organization_id=principal.organization_id,
            supplier_id=sup.id,
            purchase_order_id=payload.purchase_order_id,
            sender_type="cafe_staff",
            sender_user_id=principal.user_id,
            sender_name=principal.full_name,
            body=payload.body.strip(),
        )
        db.add(msg)
        await db.flush()
        return SupplierMessageResponse.model_validate(msg)
