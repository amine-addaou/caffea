"""Strictly isolated Restricted Supplier Portal service.

Security boundary:
- Every database session uses supplier_scoped_session(supplier_id, user_id) which sets ONLY
  app.current_supplier_id and app.current_user_id, explicitly clearing app.current_org_id.
- A supplier user NEVER receives an organization_memberships row, so every cafe-internal
  endpoint and every cafe-internal RLS table (orders, employees, inventory, financial reports,
  other suppliers) is mathematically inaccessible.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select, text
from sqlalchemy.orm import selectinload

from app.api.dependencies import AuthPrincipal
from app.core.errors import AppError, ForbiddenError
from app.database.session import (
    apply_rls_supplier_scope,
    db_session,
    supplier_scoped_session,
)
from app.models.employees import FileMetadata
from app.models.inventory import (
    Delivery,
    PurchaseOrder,
    Supplier,
    SupplierCatalogueItem,
    SupplierInvoice,
    SupplierMessage,
    SupplierPortalAccess,
)
from app.schemas.phase5 import (
    DeliveryCreateOrUpdateRequest,
    DeliveryResponse,
    PurchaseOrderItemResponse,
    PurchaseOrderResponse,
    SupplierCatalogueCreateRequest,
    SupplierCatalogueItemResponse,
    SupplierCatalogueUpdateRequest,
    SupplierInvoiceCreateRequest,
    SupplierInvoiceResponse,
    SupplierMessageCreateRequest,
    SupplierMessageResponse,
    SupplierPortalAcceptRequest,
    SupplierPortalRelationshipResponse,
    SupplierPortalSelfProfileUpdateRequest,
    SupplierResponse,
)
from app.security.file_storage import validate_invoice_document
from app.security.tokens import hash_token
from app.services.audit_service import record_audit_event
from app.services.storage_service import (
    PrivateFileDownload,
    resolve_private_download,
    store_private_upload,
)

TWO_DP = Decimal("0.01")
THREE_DP = Decimal("0.001")


def _q2(val: Decimal) -> Decimal:
    return val.quantize(TWO_DP, rounding=ROUND_HALF_UP)


def _q3(val: Decimal) -> Decimal:
    return val.quantize(THREE_DP, rounding=ROUND_HALF_UP)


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


async def _resolve_active_supplier_access(
    principal: AuthPrincipal, *, supplier_id: uuid.UUID
) -> tuple[uuid.UUID, uuid.UUID]:
    """Verify the authenticated user holds an active, unrevoked link to supplier_id."""
    async with db_session(user_id=principal.user_id) as db:
        access = (
            await db.execute(
                select(SupplierPortalAccess).where(
                    SupplierPortalAccess.user_id == principal.user_id,
                    SupplierPortalAccess.supplier_id == supplier_id,
                    SupplierPortalAccess.status == "active",
                )
            )
        ).scalar_one_or_none()
        if access is None:
            raise ForbiddenError("You do not have active supplier portal access to this account.")

        await apply_rls_supplier_scope(db, supplier_id)
        sup = (
            await db.execute(
                select(Supplier).where(
                    Supplier.id == supplier_id,
                    Supplier.is_active.is_(True),
                    Supplier.portal_enabled.is_(True),
                )
            )
        ).scalar_one_or_none()
        if sup is None:
            raise ForbiddenError("Supplier portal access is disabled for this supplier.")
        return sup.id, sup.organization_id


async def accept_supplier_portal_invitation(
    payload: SupplierPortalAcceptRequest, *, principal: AuthPrincipal
) -> SupplierPortalRelationshipResponse:
    """Activate single-use supplier portal invitation for the authenticated global user."""
    digest = hash_token(payload.token.strip())
    now = datetime.now(UTC)

    async with db_session(user_id=principal.user_id) as db:
        await db.execute(
            text("SELECT set_config('app.supplier_invite_token_hash', :h, true)"),
            {"h": digest},
        )
        access = (
            await db.execute(
                select(SupplierPortalAccess)
                .where(SupplierPortalAccess.token_hash == digest)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if access is None or access.status != "pending":
            raise AppError(
                code="invalid_supplier_invitation",
                title="Invalid Supplier Invitation",
                detail="This supplier portal invitation is invalid, already used, or revoked.",
                status_code=404,
            )
        if access.expires_at <= now:
            access.status = "expired"
            await db.flush()
            raise AppError(
                code="expired_supplier_invitation",
                title="Expired Invitation",
                detail="This supplier portal invitation has expired.",
                status_code=410,
            )
        if access.contact_email.lower() != principal.email.lower():
            raise ForbiddenError(
                "Sign in with the invited supplier email address to accept this invitation."
            )

        access.user_id = principal.user_id
        access.status = "active"
        access.accepted_at = now
        await db.flush()

        await apply_rls_supplier_scope(db, access.supplier_id)
        sup = (
            await db.execute(select(Supplier).where(Supplier.id == access.supplier_id))
        ).scalar_one()

        await record_audit_event(
            db,
            action="supplier.portal_invitation_accepted",
            resource_type="supplier",
            resource_id=str(sup.id),
            organization_id=None,
            actor_user_id=principal.user_id,
            details={"supplier_id": str(sup.id), "organization_id": str(sup.organization_id)},
        )

        return SupplierPortalRelationshipResponse(
            access_id=access.id,
            supplier_id=sup.id,
            cafe_display_name=access.cafe_display_name,
            company_name=sup.company_name,
            supplier_code=sup.supplier_code,
            currency=sup.currency,
            payment_terms=sup.payment_terms,
        )


async def list_my_supplier_relationships(
    principal: AuthPrincipal,
) -> list[SupplierPortalRelationshipResponse]:
    """List active cafe-supplier relationships granted to this user (no internal org data)."""
    async with db_session(user_id=principal.user_id) as db:
        accesses = (
            (
                await db.execute(
                    select(SupplierPortalAccess)
                    .where(
                        SupplierPortalAccess.user_id == principal.user_id,
                        SupplierPortalAccess.status == "active",
                    )
                    .order_by(SupplierPortalAccess.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        results: list[SupplierPortalRelationshipResponse] = []
        for acc in accesses:
            await apply_rls_supplier_scope(db, acc.supplier_id)
            sup = (
                await db.execute(
                    select(Supplier).where(
                        Supplier.id == acc.supplier_id,
                        Supplier.is_active.is_(True),
                        Supplier.portal_enabled.is_(True),
                    )
                )
            ).scalar_one_or_none()
            if sup is not None:
                results.append(
                    SupplierPortalRelationshipResponse(
                        access_id=acc.id,
                        supplier_id=sup.id,
                        cafe_display_name=acc.cafe_display_name,
                        company_name=sup.company_name,
                        supplier_code=sup.supplier_code,
                        currency=sup.currency,
                        payment_terms=sup.payment_terms,
                    )
                )
        return results


async def get_supplier_self_profile(
    supplier_id: uuid.UUID, *, principal: AuthPrincipal
) -> SupplierResponse:
    await _resolve_active_supplier_access(principal, supplier_id=supplier_id)
    async with supplier_scoped_session(supplier_id, user_id=principal.user_id) as db:
        sup = (await db.execute(select(Supplier).where(Supplier.id == supplier_id))).scalar_one()
        return SupplierResponse.model_validate(sup)


async def update_supplier_self_profile(
    supplier_id: uuid.UUID,
    payload: SupplierPortalSelfProfileUpdateRequest,
    *,
    principal: AuthPrincipal,
) -> SupplierResponse:
    await _resolve_active_supplier_access(principal, supplier_id=supplier_id)
    updates = payload.model_dump(exclude_unset=True)
    async with supplier_scoped_session(supplier_id, user_id=principal.user_id) as db:
        sup = (await db.execute(select(Supplier).where(Supplier.id == supplier_id))).scalar_one()
        for k, v in updates.items():
            setattr(sup, k, v)
        await db.flush()
        return SupplierResponse.model_validate(sup)


async def list_portal_catalogue(
    supplier_id: uuid.UUID, *, principal: AuthPrincipal
) -> list[SupplierCatalogueItemResponse]:
    await _resolve_active_supplier_access(principal, supplier_id=supplier_id)
    async with supplier_scoped_session(supplier_id, user_id=principal.user_id) as db:
        rows = (
            (
                await db.execute(
                    select(SupplierCatalogueItem).order_by(SupplierCatalogueItem.item_name.asc())
                )
            )
            .scalars()
            .all()
        )
        return [SupplierCatalogueItemResponse.model_validate(r) for r in rows]


async def create_portal_catalogue_item(
    supplier_id: uuid.UUID,
    payload: SupplierCatalogueCreateRequest,
    *,
    principal: AuthPrincipal,
) -> SupplierCatalogueItemResponse:
    _, org_id = await _resolve_active_supplier_access(principal, supplier_id=supplier_id)
    sku = payload.supplier_sku.upper()
    async with supplier_scoped_session(supplier_id, user_id=principal.user_id) as db:
        dup = (
            await db.execute(
                select(SupplierCatalogueItem).where(SupplierCatalogueItem.supplier_sku == sku)
            )
        ).scalar_one_or_none()
        if dup is not None:
            raise AppError(
                code="supplier_sku_exists",
                title="Duplicate Supplier SKU",
                detail=f"SKU '{sku}' already exists in your catalogue.",
                status_code=409,
            )
        item = SupplierCatalogueItem(
            organization_id=org_id,
            supplier_id=supplier_id,
            inventory_item_id=None,  # Suppliers cannot link internal cafe inventory IDs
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


async def update_portal_catalogue_item(
    supplier_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: SupplierCatalogueUpdateRequest,
    *,
    principal: AuthPrincipal,
) -> SupplierCatalogueItemResponse:
    await _resolve_active_supplier_access(principal, supplier_id=supplier_id)
    updates = payload.model_dump(exclude_unset=True)
    async with supplier_scoped_session(supplier_id, user_id=principal.user_id) as db:
        item = (
            await db.execute(
                select(SupplierCatalogueItem).where(SupplierCatalogueItem.id == item_id)
            )
        ).scalar_one_or_none()
        if item is None:
            raise AppError(
                code="catalogue_item_not_found",
                title="Catalogue Item Not Found",
                detail="Catalogue item not found in your supplier account.",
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


async def list_portal_purchase_orders(
    supplier_id: uuid.UUID, *, principal: AuthPrincipal
) -> list[PurchaseOrderResponse]:
    """Return only approved/sent purchase orders for this supplier (hide unapproved drafts)."""
    await _resolve_active_supplier_access(principal, supplier_id=supplier_id)
    visible_statuses = (
        "approved",
        "sent_to_supplier",
        "supplier_confirmed",
        "in_transit",
        "partially_received",
        "received",
        "cancelled",
    )
    async with supplier_scoped_session(supplier_id, user_id=principal.user_id) as db:
        rows = (
            (
                await db.execute(
                    select(PurchaseOrder)
                    .options(selectinload(PurchaseOrder.items))
                    .where(PurchaseOrder.status.in_(visible_statuses))
                    .order_by(PurchaseOrder.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        return [_to_po_response(r) for r in rows]


async def confirm_portal_purchase_order(
    supplier_id: uuid.UUID, po_id: uuid.UUID, *, principal: AuthPrincipal
) -> PurchaseOrderResponse:
    await _resolve_active_supplier_access(principal, supplier_id=supplier_id)
    async with supplier_scoped_session(supplier_id, user_id=principal.user_id) as db:
        po = (
            await db.execute(
                select(PurchaseOrder)
                .options(selectinload(PurchaseOrder.items))
                .where(PurchaseOrder.id == po_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if po is None or po.status not in ("approved", "sent_to_supplier"):
            raise AppError(
                code="po_cannot_confirm",
                title="Cannot Confirm Purchase Order",
                detail="Purchase order not found or not awaiting supplier confirmation.",
                status_code=404 if po is None else 409,
            )
        po.status = "supplier_confirmed"
        po.supplier_confirmed_at = datetime.now(UTC)
        await db.flush()
        return _to_po_response(po)


async def upsert_portal_delivery(
    supplier_id: uuid.UUID,
    po_id: uuid.UUID,
    payload: DeliveryCreateOrUpdateRequest,
    *,
    principal: AuthPrincipal,
) -> DeliveryResponse:
    _, org_id = await _resolve_active_supplier_access(principal, supplier_id=supplier_id)
    async with supplier_scoped_session(supplier_id, user_id=principal.user_id) as db:
        po = (
            await db.execute(select(PurchaseOrder).where(PurchaseOrder.id == po_id))
        ).scalar_one_or_none()
        if po is None or po.status in ("draft", "pending_approval", "rejected", "cancelled"):
            raise AppError(
                code="po_not_found",
                title="Purchase Order Not Found",
                detail="No active purchase order found for delivery update.",
                status_code=404,
            )
        deliv = (
            await db.execute(select(Delivery).where(Delivery.purchase_order_id == po.id))
        ).scalar_one_or_none()
        if deliv is None:
            deliv = Delivery(
                organization_id=org_id,
                branch_id=po.branch_id,
                supplier_id=supplier_id,
                purchase_order_id=po.id,
            )
            db.add(deliv)
        deliv.tracking_reference = payload.tracking_reference
        deliv.carrier_name = payload.carrier_name
        deliv.status = payload.status
        deliv.estimated_arrival = payload.estimated_arrival
        deliv.delivery_notes = payload.delivery_notes
        deliv.updated_by_actor_type = "supplier"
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


async def list_portal_deliveries(
    supplier_id: uuid.UUID, *, principal: AuthPrincipal
) -> list[DeliveryResponse]:
    await _resolve_active_supplier_access(principal, supplier_id=supplier_id)
    async with supplier_scoped_session(supplier_id, user_id=principal.user_id) as db:
        rows = (
            (await db.execute(select(Delivery).order_by(Delivery.updated_at.desc())))
            .scalars()
            .all()
        )
        return [DeliveryResponse.model_validate(r) for r in rows]


async def list_portal_invoices(
    supplier_id: uuid.UUID, *, principal: AuthPrincipal
) -> list[SupplierInvoiceResponse]:
    await _resolve_active_supplier_access(principal, supplier_id=supplier_id)
    async with supplier_scoped_session(supplier_id, user_id=principal.user_id) as db:
        rows = (
            (await db.execute(select(SupplierInvoice).order_by(SupplierInvoice.created_at.desc())))
            .scalars()
            .all()
        )
        return [SupplierInvoiceResponse.model_validate(r) for r in rows]


async def submit_portal_invoice(
    supplier_id: uuid.UUID,
    payload: SupplierInvoiceCreateRequest,
    *,
    principal: AuthPrincipal,
) -> SupplierInvoiceResponse:
    _, org_id = await _resolve_active_supplier_access(principal, supplier_id=supplier_id)
    async with supplier_scoped_session(supplier_id, user_id=principal.user_id) as db:
        if payload.purchase_order_id is not None:
            po = (
                await db.execute(
                    select(PurchaseOrder).where(PurchaseOrder.id == payload.purchase_order_id)
                )
            ).scalar_one_or_none()
            if po is None:
                raise AppError(
                    code="po_not_found",
                    title="Purchase Order Not Found",
                    detail="Referenced purchase order does not belong to your supplier account.",
                    status_code=404,
                )
        inv = SupplierInvoice(
            organization_id=org_id,
            supplier_id=supplier_id,
            purchase_order_id=payload.purchase_order_id,
            invoice_number=payload.invoice_number.strip(),
            issue_date=payload.issue_date,
            due_date=payload.due_date,
            amount=_q2(payload.amount),
            currency=payload.currency.upper(),
            status="submitted",
            notes=payload.notes,
            submitted_by_actor_type="supplier",
        )
        db.add(inv)
        await db.flush()
        return SupplierInvoiceResponse.model_validate(inv)


async def upload_portal_invoice_attachment(
    supplier_id: uuid.UUID,
    invoice_id: uuid.UUID,
    *,
    data: bytes,
    filename: str | None,
    declared_content_type: str | None = None,
    principal: AuthPrincipal,
) -> SupplierInvoiceResponse:
    _, org_id = await _resolve_active_supplier_access(principal, supplier_id=supplier_id)
    validated = validate_invoice_document(
        data,
        organization_id=org_id,
        original_filename=filename,
        declared_content_type=declared_content_type,
    )
    async with supplier_scoped_session(supplier_id, user_id=principal.user_id) as db:
        inv = (
            await db.execute(
                select(SupplierInvoice).where(
                    SupplierInvoice.id == invoice_id,
                    SupplierInvoice.organization_id == org_id,
                    SupplierInvoice.supplier_id == supplier_id,
                )
            )
        ).scalar_one_or_none()
        if inv is None:
            raise AppError(
                code="invoice_not_found",
                title="Invoice Not Found",
                detail="Invoice does not belong to your supplier account.",
                status_code=404,
            )
        fm = await store_private_upload(
            db,
            organization_id=org_id,
            user_id=principal.user_id,
            category="supplier_invoice",
            upload=validated,
            data=data,
        )
        inv.file_id = fm.id
        await db.flush()
        return SupplierInvoiceResponse.model_validate(inv)


async def download_portal_invoice_attachment(
    supplier_id: uuid.UUID,
    invoice_id: uuid.UUID,
    *,
    principal: AuthPrincipal,
) -> PrivateFileDownload:
    _, org_id = await _resolve_active_supplier_access(principal, supplier_id=supplier_id)
    async with supplier_scoped_session(supplier_id, user_id=principal.user_id) as db:
        inv = (
            await db.execute(
                select(SupplierInvoice).where(
                    SupplierInvoice.id == invoice_id,
                    SupplierInvoice.organization_id == org_id,
                    SupplierInvoice.supplier_id == supplier_id,
                )
            )
        ).scalar_one_or_none()
        if inv is None or inv.file_id is None:
            raise AppError(
                code="invoice_file_not_found",
                title="Invoice Document Not Found",
                detail="No document attached to this invoice.",
                status_code=404,
            )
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
            fm, organization_id=org_id, category="supplier_invoice"
        )
        if download is None:
            raise AppError(
                code="invoice_file_missing",
                title="Invoice File Unavailable",
                detail="Stored invoice file could not be read.",
                status_code=404,
            )
        return download


async def list_portal_messages(
    supplier_id: uuid.UUID, *, principal: AuthPrincipal
) -> list[SupplierMessageResponse]:
    await _resolve_active_supplier_access(principal, supplier_id=supplier_id)
    async with supplier_scoped_session(supplier_id, user_id=principal.user_id) as db:
        rows = (
            (await db.execute(select(SupplierMessage).order_by(SupplierMessage.created_at.asc())))
            .scalars()
            .all()
        )
        return [SupplierMessageResponse.model_validate(r) for r in rows]


async def send_portal_message(
    supplier_id: uuid.UUID,
    payload: SupplierMessageCreateRequest,
    *,
    principal: AuthPrincipal,
) -> SupplierMessageResponse:
    _, org_id = await _resolve_active_supplier_access(principal, supplier_id=supplier_id)
    async with supplier_scoped_session(supplier_id, user_id=principal.user_id) as db:
        msg = SupplierMessage(
            organization_id=org_id,
            supplier_id=supplier_id,
            purchase_order_id=payload.purchase_order_id,
            sender_type="supplier",
            sender_user_id=principal.user_id,
            sender_name=principal.full_name,
            body=payload.body.strip(),
        )
        db.add(msg)
        await db.flush()
        return SupplierMessageResponse.model_validate(msg)
