"""Preview and record previously paid tickets exported by a cash register."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError
from sqlalchemy import ColumnElement, insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import AuthPrincipal
from app.core.errors import AppError, ForbiddenError
from app.database.session import tenant_scoped_session
from app.integrations.pos_base import PosSale, RegisterRef
from app.integrations.pos_csv import PosCsvIssue, PosCsvTicket, parse_pos_csv
from app.models.operations import Order, OrderItem
from app.models.tenant import Branch, Organization
from app.security.tokens import generate_opaque_token, hash_token
from app.services.audit_service import record_audit_event

_REGISTER_REF = TypeAdapter(RegisterRef)


class PosImportError(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    row: int
    sale_id: str
    detail: str


class PosImportReport(BaseModel):
    dry_run: bool
    ready: int
    imported: int
    duplicates: int
    rejected: int
    errors: list[PosImportError]


def _money(value: Decimal) -> str:
    return f"{value + Decimal(0):.2f}"


def _fingerprint(sale: PosSale) -> str:
    details = {
        **sale.model_dump(mode="json", exclude={"lines", "tax_amount", "total_amount"}),
        "tax_amount": _money(sale.tax_amount),
        "total_amount": _money(sale.total_amount),
        "lines": [
            {
                **line.model_dump(mode="json", exclude={"unit_price_excl_tax"}),
                "unit_price_excl_tax": _money(line.unit_price_excl_tax),
            }
            for line in sorted(sale.lines, key=lambda item: item.line_id)
        ],
    }
    serialized = json.dumps(details, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(serialized.encode()).hexdigest()


def _sale_scope(
    organization_id: uuid.UUID, branch_id: uuid.UUID, register_ref: str
) -> tuple[ColumnElement[bool], ...]:
    return (
        Order.organization_id == organization_id,
        Order.branch_id == branch_id,
        Order.pos_register_ref == register_ref,
    )


async def _record_ticket(
    db: AsyncSession,
    *,
    sale: PosSale,
    fingerprint: str,
    organization_id: uuid.UUID,
    branch_id: uuid.UUID,
    register_ref: str,
    user_id: uuid.UUID,
) -> bool:
    order_id = uuid.uuid4()
    result = await db.execute(
        pg_insert(Order)
        .values(
            id=order_id,
            organization_id=organization_id,
            branch_id=branch_id,
            created_by_user_id=user_id,
            order_number=f"POS-{order_id.hex}",
            order_mode=sale.order_mode,
            source="pos_import",
            pos_register_ref=register_ref,
            pos_external_sale_id=sale.sale_id,
            pos_import_fingerprint=fingerprint,
            status="completed",
            payment_method="pay_at_counter" if sale.payment_method == "cash" else "card_terminal",
            payment_status="paid",
            subtotal_amount=sale.subtotal,
            tax_amount=sale.tax_amount,
            total_amount=sale.total_amount,
            currency=sale.currency,
            tracking_token_hash=hash_token(generate_opaque_token(24)),
            created_at=sale.sold_at,
        )
        .on_conflict_do_nothing(
            index_elements=[
                Order.organization_id,
                Order.branch_id,
                Order.pos_register_ref,
                Order.pos_external_sale_id,
            ],
            index_where=Order.pos_external_sale_id.is_not(None),
        )
        .returning(Order.id)
    )
    if result.scalar_one_or_none() is None:
        return False
    await db.execute(
        insert(OrderItem),
        [
            {
                "order_id": order_id,
                "organization_id": organization_id,
                "product_name_snapshot": line.product_name,
                "unit_price": line.unit_price_excl_tax,
                "quantity": line.quantity,
                "line_total": line.subtotal,
            }
            for line in sale.lines
        ],
    )
    return True


async def import_pos_sales_csv(
    data: bytes,
    *,
    branch_id: uuid.UUID,
    register_ref: str,
    dry_run: bool,
    principal: AuthPrincipal,
) -> PosImportReport:
    tickets, issues = parse_pos_csv(data)
    return await import_pos_sales(
        tickets,
        issues=issues,
        branch_id=branch_id,
        register_ref=register_ref,
        dry_run=dry_run,
        principal=principal,
    )


async def import_pos_sales(
    tickets: list[PosCsvTicket],
    *,
    issues: list[PosCsvIssue],
    branch_id: uuid.UUID,
    register_ref: str,
    dry_run: bool,
    principal: AuthPrincipal,
) -> PosImportReport:
    """Record a normalized batch without re-pricing, charging, or moving stock."""
    assert principal.organization_id is not None
    if not {"orders.create", "orders.update"}.issubset(principal.permissions):
        raise ForbiddenError("Importing settled sales requires orders.create and orders.update.")
    if not principal.all_branches and branch_id not in principal.allowed_branch_ids:
        raise ForbiddenError("You do not have access to this branch.")
    try:
        register_ref = _REGISTER_REF.validate_python(register_ref)
    except ValidationError as exc:
        raise AppError(
            code="invalid_pos_register",
            title="Invalid Register Reference",
            detail="Use a register reference of up to 64 letters, digits, hyphens or underscores.",
            status_code=422,
        ) from exc
    org_id = principal.organization_id
    scope = _sale_scope(org_id, branch_id, register_ref)
    errors = list(issues)
    ready = imported = duplicates = 0
    now = datetime.now(UTC)
    async with tenant_scoped_session(org_id, user_id=principal.user_id) as db:
        currency = await db.scalar(
            select(Organization.currency)
            .join(Branch, Branch.organization_id == Organization.id)
            .where(Organization.id == org_id, Branch.id == branch_id, Branch.is_active.is_(True))
        )
        if currency is None:
            raise AppError(
                code="pos_branch_not_found",
                title="Active Branch Not Found",
                detail="Choose an active branch belonging to the current organization.",
                status_code=404,
            )

        existing = dict(
            (
                await db.execute(
                    select(Order.pos_external_sale_id, Order.pos_import_fingerprint).where(
                        *scope,
                        Order.pos_external_sale_id.in_([ticket.sale.sale_id for ticket in tickets]),
                    )
                )
            )
            .tuples()
            .all()
        )
        for ticket in sorted(tickets, key=lambda item: item.sale.sale_id):
            sale = ticket.sale
            if sale.currency != currency or sale.sold_at > now:
                detail = (
                    f"The sale currency must match the organization currency ({currency})."
                    if sale.currency != currency
                    else "A settled sale cannot have a future date."
                )
                errors.append(PosCsvIssue(ticket.row, sale.sale_id, detail))
                continue

            fingerprint = _fingerprint(sale)
            if sale.sale_id not in existing:
                if dry_run:
                    ready += 1
                    existing[sale.sale_id] = fingerprint
                    continue
                if await _record_ticket(
                    db,
                    sale=sale,
                    fingerprint=fingerprint,
                    organization_id=org_id,
                    branch_id=branch_id,
                    register_ref=register_ref,
                    user_id=principal.user_id,
                ):
                    imported += 1
                    existing[sale.sale_id] = fingerprint
                    continue
                # A concurrent import can win the unique index race after the first read.
                existing[sale.sale_id] = await db.scalar(
                    select(Order.pos_import_fingerprint).where(
                        *scope, Order.pos_external_sale_id == sale.sale_id
                    )
                )
            if existing[sale.sale_id] == fingerprint:
                duplicates += 1
            else:
                errors.append(
                    PosCsvIssue(
                        ticket.row,
                        sale.sale_id,
                        "This sale was already imported with different data.",
                    )
                )
        rejected = len({error.sale_id for error in errors})
        if imported:
            await record_audit_event(
                db,
                action="pos.sales_imported",
                resource_type="pos_register",
                resource_id=register_ref,
                organization_id=org_id,
                branch_id=branch_id,
                actor_user_id=principal.user_id,
                details={"imported": imported, "duplicates": duplicates, "rejected": rejected},
            )
    return PosImportReport(
        dry_run=dry_run,
        ready=ready,
        imported=imported,
        duplicates=duplicates,
        rejected=rejected,
        errors=[
            PosImportError.model_validate(error)
            for error in sorted(errors, key=lambda row: row.row)
        ],
    )
