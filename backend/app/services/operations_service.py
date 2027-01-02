"""Cafe operations domain service: catalogue, CSV import, tables, QR codes, orders, bookings."""

from __future__ import annotations

import contextlib
import csv
import hashlib
import io
import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, cast

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.dependencies import AuthPrincipal
from app.core.config import get_settings
from app.core.errors import AppError, ForbiddenError, UnauthorizedError
from app.database.session import apply_rls_context, db_session, tenant_scoped_session
from app.integrations.telegram_dispatch import (
    build_telegram_url,
    is_bot_push_configured,
    resolve_owner_telegram_chat_ids,
    send_telegram_text,
)
from app.models.customers import Customer, LoyaltyTransaction, MarketingCampaign
from app.models.operations import (
    CafeTable,
    Order,
    OrderItem,
    Product,
    ProductCategory,
    QRCode,
    Reservation,
)
from app.models.tenant import Branch, Organization
from app.schemas.phase4 import (
    CategoryCreateRequest,
    CategoryResponse,
    CategoryUpdateRequest,
    CsvImportErrorRow,
    CsvProductImportResponse,
    DeleteResourceResponse,
    OrderItemInput,
    OrderItemResponse,
    OrderResponse,
    OrderStatusUpdateRequest,
    PosConnectorConfigureRequest,
    PosConnectorStatusResponse,
    PosCsvImportResponse,
    PosProviderKey,
    PosTicketIngestRequest,
    PosTicketIngestResponse,
    PosTicketLineItem,
    PosWebhookIgnoredResponse,
    ProductCreateRequest,
    ProductResponse,
    ProductUpdateRequest,
    PublicCafeInfo,
    PublicLoyaltyLookupRequest,
    PublicLoyaltyLookupResponse,
    PublicMenuResponse,
    PublicOfferSummary,
    PublicOrderCreatedResponse,
    PublicOrderCreateRequest,
    PublicOrderTrackingResponse,
    PublicReservationConfirmedResponse,
    PublicReservationCreateRequest,
    QRCodeBatchCreateRequest,
    QRCodeBatchCreateResponse,
    QRCodeCreateRequest,
    QRCodeResponse,
    QRCodeUpdateRequest,
    ReservationCreateRequest,
    ReservationLateAlertResponse,
    ReservationResponse,
    ReservationUpdateRequest,
    StaffOrderCreateRequest,
    TableCreateRequest,
    TableResponse,
    TableUpdateRequest,
)
from app.security.tokens import generate_opaque_token, hash_token
from app.services.audit_service import record_audit_event
from app.services.automation_service import create_notification_row, emit_business_event
from app.services.cafe_hours import get_cafe_hours_status, normalize_opening_hours
from app.services.order_effects import (
    deduct_order_stock,
    ensure_payment_transition,
    ensure_status_transition,
    ensure_stock_available,
    points_for_total,
    reserve_loyalty,
    restore_order_stock,
    settle_loyalty,
    split_tax_inclusive,
)
from app.services.reservation_rules import (
    ACTIVE_STATUSES,
    ensure_bookable_time,
    ensure_seats_left,
    ensure_table_bookable,
)

TWO_DP = Decimal("0.01")
MAX_PUBLIC_ORDER_UNITS = 30


def _slugify(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")[:96]
    return cleaned or f"cat-{secrets.token_hex(3)}"


def _ensure_branch_scope(principal: AuthPrincipal, branch_id: uuid.UUID) -> None:
    if principal.all_branches:
        return
    if branch_id not in principal.allowed_branch_ids:
        raise ForbiddenError("You do not have access to this branch.")


def _quantize(val: Decimal) -> Decimal:
    return val.quantize(TWO_DP, rounding=ROUND_HALF_UP)


def _generate_order_number() -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%d")
    return f"ORD-{stamp}-{secrets.token_hex(3).upper()}"


def _loyalty_discount_pct(tier: str) -> int:
    return {"vip": 15, "gold": 10, "silver": 5}.get(tier.lower(), 0)


def _loyalty_benefit_label(tier: str, discount_pct: int) -> str:
    if discount_pct > 0:
        return f"Avantage {tier.upper()} : -{discount_pct} % automatique + cumul de points"
    return f"Membre {tier.upper()} : cumul automatique +1 pt / 10 MAD (Silver dès 100 pts = -5 %)"


async def _load_active_offers(
    db: AsyncSession,
    *,
    org: Organization,
    today_iso: str,
) -> list[PublicOfferSummary]:
    """Load active, non-expired owner offers scoped to the current tenant."""
    prefs: dict[str, Any] = (
        org.business_preferences if isinstance(org.business_preferences, dict) else {}
    )
    raw_offer_meta = prefs.get("offer_meta")
    offer_meta: dict[str, Any] = raw_offer_meta if isinstance(raw_offer_meta, dict) else {}
    camp_rows = list(
        (
            await db.execute(
                select(MarketingCampaign)
                .where(MarketingCampaign.status == "active")
                .order_by(MarketingCampaign.created_at.desc())
                .limit(12)
            )
        )
        .scalars()
        .all()
    )
    active_offers: list[PublicOfferSummary] = []
    for c_row in camp_rows:
        meta_entry = offer_meta.get(str(c_row.id))
        m_dict: dict[str, Any] = meta_entry if isinstance(meta_entry, dict) else {}
        s_at = str(m_dict.get("starts_at") or "").strip() or None
        e_at = str(m_dict.get("ends_at") or "").strip() or None
        cond = str(m_dict.get("conditions_note") or "").strip() or None
        if e_at and e_at[:10] < today_iso:
            continue
        if s_at and s_at[:10] > today_iso:
            continue
        active_offers.append(
            PublicOfferSummary(
                id=c_row.id,
                name=c_row.name,
                headline=c_row.headline,
                message_body=c_row.message_body,
                promo_code=c_row.promo_code,
                discount_percent=c_row.discount_percent,
                target_segment=c_row.target_segment,
                starts_at=s_at,
                ends_at=e_at,
                conditions_note=cond,
            )
        )
    return active_offers


INACTIVE_AFTER = timedelta(days=30)
_OPEN_SEGMENTS = frozenset({"all_opted_in", "all"})


def _customer_offer_segments(cust: Customer | None, last_visit_at: datetime | None) -> set[str]:
    """Targeted segments this customer really belongs to. Anonymous guests belong to none."""
    if cust is None:
        return set()
    segments: set[str] = set()
    if cust.loyalty_tier.lower() in {"gold", "vip"}:
        segments.add("vip_gold")
    if cust.visits_count == 0:
        # A contact the next lookup cannot find would make the same person new every time.
        if cust.email or len(_normalize_phone_digits(cust.phone_number or "")) >= 6:
            segments.add("new_customers")
    elif last_visit_at is not None and datetime.now(UTC) - last_visit_at >= INACTIVE_AFTER:
        segments.add("inactive_30d")
    return segments


async def _last_visit_at(db: AsyncSession, cust: Customer | None) -> datetime | None:
    """Date of the last paid visit: the last time loyalty points were really credited."""
    if cust is None:
        return None
    return (
        await db.execute(
            select(func.max(LoyaltyTransaction.created_at)).where(
                LoyaltyTransaction.customer_id == cust.id,
                LoyaltyTransaction.transaction_type == "earn",
                LoyaltyTransaction.points_delta > 0,
            )
        )
    ).scalar_one_or_none()


def _offer_open_to(offer: PublicOfferSummary, segments: set[str]) -> bool:
    seg = (offer.target_segment or "all_opted_in").strip().lower()
    return seg in _OPEN_SEGMENTS or seg in segments


def _offer_pct_int(offer: PublicOfferSummary) -> int:
    if offer.discount_percent is None:
        return 0
    raw = int(offer.discount_percent.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return max(0, min(100, raw))


def _resolve_public_order_offer(
    offers: list[PublicOfferSummary],
    *,
    promo_code: str | None,
    loyalty_cust: Customer | None,
    last_visit_at: datetime | None = None,
) -> tuple[str | None, int]:
    """Return (offer_name, discount_percent): the best single offer this customer can have.

    An offer with a written condition is never applied here: the server cannot check the
    condition, so the staff applies it at the counter.
    """
    segments = _customer_offer_segments(loyalty_cust, last_visit_at)
    candidates = [
        o
        for o in offers
        if not (o.promo_code or "").strip()
        and not (o.conditions_note or "").strip()
        and _offer_open_to(o, segments)
    ]

    code_clean = (promo_code or "").strip().upper()
    if code_clean:
        matched = [o for o in offers if (o.promo_code or "").strip().upper() == code_clean]
        if not matched:
            raise AppError(
                code="invalid_promo_code",
                title="Invalid Promo Code",
                detail="This promo code is invalid or expired.",
                status_code=422,
            )
        unconditional = [o for o in matched if not (o.conditions_note or "").strip()]
        if not unconditional:
            raise AppError(
                code="offer_needs_counter",
                title="Ask At The Counter",
                detail="This offer has a condition. Ask the staff to apply it at the counter.",
                status_code=422,
            )
        usable = [o for o in unconditional if _offer_open_to(o, segments)]
        if not usable:
            raise AppError(
                code="offer_segment_ineligible",
                title="Offer Restricted",
                detail="This offer is reserved for certain customers.",
                status_code=422,
            )
        candidates.extend(usable)

    best_name: str | None = None
    best_pct = 0
    for offer in candidates:
        pct = _offer_pct_int(offer)
        if pct > best_pct:
            best_pct = pct
            best_name = offer.name
    return best_name, best_pct


def _normalize_phone_digits(raw: str) -> str:
    digits = "".join(ch for ch in raw if ch.isdigit())
    if digits.startswith("00212"):
        return f"0{digits[5:]}"
    if digits.startswith("212") and len(digits) == 12:
        return f"0{digits[3:]}"
    return digits


def _mask_customer_name(full_name: str) -> str:
    parts = [p for p in full_name.strip().split() if p]
    if not parts:
        return "Client fidèle"
    if len(parts) == 1:
        return parts[0]
    return f"{parts[0]} {parts[1][0].upper()}."


async def _find_customer_by_identifier(
    db: AsyncSession, identifier: str
) -> Customer | None:
    cleaned = identifier.strip()
    if not cleaned:
        return None
    if "@" in cleaned:
        return (
            await db.execute(
                select(Customer)
                .where(Customer.is_active.is_(True), Customer.email == cleaned.lower())
                .limit(1)
            )
        ).scalar_one_or_none()
    target_digits = _normalize_phone_digits(cleaned)
    if len(target_digits) < 6:
        return None
    rows = list(
        (
            await db.execute(
                select(Customer)
                .where(Customer.is_active.is_(True), Customer.phone_number.is_not(None))
                .limit(500)
            )
        )
        .scalars()
        .all()
    )
    for row in rows:
        if row.phone_number and _normalize_phone_digits(row.phone_number) == target_digits:
            return row
    return None


def _to_order_response(order: Order, *, table_number: str | None = None) -> OrderResponse:
    return OrderResponse(
        id=order.id,
        organization_id=order.organization_id,
        branch_id=order.branch_id,
        table_id=order.table_id,
        table_number=table_number,
        order_number=order.order_number,
        order_mode=order.order_mode,
        source=order.source,
        status=order.status,
        payment_method=order.payment_method,
        payment_status=order.payment_status,
        customer_name=order.customer_name,
        customer_notes=order.customer_notes,
        subtotal_amount=order.subtotal_amount,
        tax_amount=order.tax_amount,
        total_amount=order.total_amount,
        currency=order.currency,
        items=[OrderItemResponse.model_validate(it) for it in order.items],
        created_at=order.created_at,
        updated_at=order.updated_at,
    )


def _to_reservation_response(
    res: Reservation, *, table_number: str | None = None
) -> ReservationResponse:
    base = ReservationResponse.model_validate(res)
    if table_number is not None:
        base.table_number = table_number
    return base


async def _build_verified_order_items(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    branch_id: uuid.UUID,
    item_inputs: list[OrderItemInput],
    tax_rate_percent: Decimal,
) -> tuple[list[OrderItem], Decimal, Decimal, Decimal]:
    """Deterministically price every order line strictly from stored PostgreSQL products."""
    product_ids = list({i.product_id for i in item_inputs})
    rows = (await db.execute(select(Product).where(Product.id.in_(product_ids)))).scalars().all()
    product_map = {p.id: p for p in rows}

    built_items: list[OrderItem] = []
    subtotal = Decimal("0.00")

    for req_item in item_inputs:
        prod = product_map.get(req_item.product_id)
        if prod is None:
            raise AppError(
                code="product_not_found",
                title="Product Not Found",
                detail=f"Product {req_item.product_id} does not exist in this menu.",
                status_code=404,
            )
        branch_flag = prod.branch_availability.get(str(branch_id), True)
        if not prod.is_available or not branch_flag:
            raise AppError(
                code="product_unavailable",
                title="Product Unavailable",
                detail=f"Product '{prod.name}' is currently unavailable.",
                status_code=422,
            )

        base_price = (
            prod.promotion_price
            if prod.promotion_price is not None and prod.promotion_price < prod.price
            else prod.price
        )
        unit_price = Decimal(base_price)

        if req_item.selected_variant:
            variant_map = {
                str(v.get("name")): Decimal(str(v.get("price_delta", "0"))) for v in prod.variants
            }
            if req_item.selected_variant not in variant_map:
                raise AppError(
                    code="invalid_variant",
                    title="Invalid Product Variant",
                    detail=(
                        f"Variant '{req_item.selected_variant}' is not valid for '{prod.name}'."
                    ),
                    status_code=422,
                )
            unit_price += variant_map[req_item.selected_variant]

        option_map = {
            str(o.get("name")): Decimal(str(o.get("price_delta", "0"))) for o in prod.options
        }
        chosen_options: list[str] = []
        for opt_name in req_item.selected_options:
            if opt_name not in option_map:
                raise AppError(
                    code="invalid_option",
                    title="Invalid Product Option",
                    detail=f"Option '{opt_name}' is not valid for '{prod.name}'.",
                    status_code=422,
                )
            unit_price += option_map[opt_name]
            chosen_options.append(opt_name)

        unit_price = max(Decimal("0.00"), _quantize(unit_price))
        line_total = _quantize(unit_price * req_item.quantity)
        subtotal += line_total

        built_items.append(
            OrderItem(
                organization_id=organization_id,
                product_id=prod.id,
                product_name_snapshot=prod.name,
                unit_price=unit_price,
                quantity=req_item.quantity,
                selected_variant=req_item.selected_variant,
                selected_options=chosen_options,
                item_notes=req_item.item_notes,
                line_total=line_total,
            )
        )

    # Menu prices already include tax: what the customer reads is what the customer pays.
    total_amount = _quantize(subtotal)
    net_amount, tax_amount = split_tax_inclusive(total_amount, tax_rate_percent)
    return built_items, net_amount, tax_amount, total_amount


# ---------------------------------------------------------------------------
# Categories & Products
# ---------------------------------------------------------------------------


async def list_categories(principal: AuthPrincipal) -> list[CategoryResponse]:
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        rows = (
            (
                await db.execute(
                    select(ProductCategory).order_by(
                        ProductCategory.display_order.asc(), ProductCategory.name.asc()
                    )
                )
            )
            .scalars()
            .all()
        )
        return [CategoryResponse.model_validate(r) for r in rows]


async def create_category(
    payload: CategoryCreateRequest, *, principal: AuthPrincipal
) -> CategoryResponse:
    assert principal.organization_id is not None
    slug = _slugify(payload.name)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        dup = (
            await db.execute(select(ProductCategory).where(ProductCategory.slug == slug))
        ).scalar_one_or_none()
        if dup is not None:
            slug = f"{slug}-{secrets.token_hex(2)}"
        cat = ProductCategory(
            organization_id=principal.organization_id,
            name=payload.name.strip(),
            slug=slug,
            description=payload.description,
            display_order=payload.display_order,
        )
        db.add(cat)
        await db.flush()
        return CategoryResponse.model_validate(cat)


async def update_category(
    category_id: uuid.UUID,
    payload: CategoryUpdateRequest,
    *,
    principal: AuthPrincipal,
) -> CategoryResponse:
    updates = payload.model_dump(exclude_unset=True)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        cat = (
            await db.execute(select(ProductCategory).where(ProductCategory.id == category_id))
        ).scalar_one_or_none()
        if cat is None:
            raise AppError(
                code="category_not_found",
                title="Category Not Found",
                detail="Product category not found in your organization.",
                status_code=404,
            )
        for k, v in updates.items():
            setattr(cat, k, v)
        await db.flush()
        return CategoryResponse.model_validate(cat)


async def delete_category(
    category_id: uuid.UUID,
    *,
    principal: AuthPrincipal,
) -> DeleteResourceResponse:
    """Delete a product category cleanly while preserving its products (category_id -> NULL)."""
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        cat = (
            await db.execute(select(ProductCategory).where(ProductCategory.id == category_id))
        ).scalar_one_or_none()
        if cat is None:
            raise AppError(
                code="category_not_found",
                title="Category Not Found",
                detail="Product category not found in your organization.",
                status_code=404,
            )
        cat_name = cat.name
        prods = list(
            (await db.execute(select(Product).where(Product.category_id == category_id)))
            .scalars()
            .all()
        )
        for p in prods:
            p.category_id = None
        await db.delete(cat)
        await record_audit_event(
            db,
            action="category.deleted",
            resource_type="product_category",
            resource_id=str(category_id),
            organization_id=principal.organization_id,
            actor_user_id=principal.user_id,
            details={"name": cat_name, "detached_products": len(prods)},
        )
        await db.flush()
        return DeleteResourceResponse(
            status="deleted",
            resource_type="product_category",
            resource_id=category_id,
            message=f"Catégorie « {cat_name} » supprimée ({len(prods)} produit(s) détaché(s)).",
        )


async def list_products(principal: AuthPrincipal) -> list[ProductResponse]:
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        rows = (
            (
                await db.execute(
                    select(Product).order_by(Product.display_order.asc(), Product.name.asc())
                )
            )
            .scalars()
            .all()
        )
        return [ProductResponse.model_validate(r) for r in rows]


async def create_product(
    payload: ProductCreateRequest, *, principal: AuthPrincipal
) -> ProductResponse:
    assert principal.organization_id is not None
    sku = payload.sku.upper()
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        dup = (await db.execute(select(Product).where(Product.sku == sku))).scalar_one_or_none()
        if dup is not None:
            raise AppError(
                code="product_sku_exists",
                title="Duplicate SKU",
                detail=f"A product with SKU '{sku}' already exists.",
                status_code=409,
            )
        prod = Product(
            organization_id=principal.organization_id,
            category_id=payload.category_id,
            sku=sku,
            name=payload.name.strip(),
            description=payload.description,
            price=_quantize(payload.price),
            currency=payload.currency.upper(),
            image_url=payload.image_url,
            ingredients=payload.ingredients,
            allergens=payload.allergens,
            variants=[
                {"name": v.name, "price_delta": str(_quantize(v.price_delta))}
                for v in payload.variants
            ],
            options=[
                {"name": o.name, "price_delta": str(_quantize(o.price_delta))}
                for o in payload.options
            ],
            preparation_notes=payload.preparation_notes,
            promotion_label=payload.promotion_label,
            promotion_price=(
                _quantize(payload.promotion_price) if payload.promotion_price is not None else None
            ),
            is_available=payload.is_available,
            branch_availability=payload.branch_availability,
            display_order=payload.display_order,
        )
        db.add(prod)
        await db.flush()
        await record_audit_event(
            db,
            action="product.created",
            resource_type="product",
            resource_id=str(prod.id),
            organization_id=principal.organization_id,
            actor_user_id=principal.user_id,
            details={"sku": prod.sku, "price": str(prod.price)},
        )
        return ProductResponse.model_validate(prod)


async def update_product(
    product_id: uuid.UUID,
    payload: ProductUpdateRequest,
    *,
    principal: AuthPrincipal,
) -> ProductResponse:
    updates = payload.model_dump(exclude_unset=True)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        prod = (
            await db.execute(select(Product).where(Product.id == product_id))
        ).scalar_one_or_none()
        if prod is None:
            raise AppError(
                code="product_not_found",
                title="Product Not Found",
                detail="Product does not exist in your organization.",
                status_code=404,
            )
        for k, v in updates.items():
            if k in ("variants", "options") and v is not None:
                v = [
                    {
                        "name": m["name"],
                        "price_delta": str(_quantize(Decimal(str(m["price_delta"])))),
                    }
                    for m in v
                ]
            elif k in ("price", "promotion_price") and v is not None:
                v = _quantize(Decimal(str(v)))
            setattr(prod, k, v)
        await db.flush()
        return ProductResponse.model_validate(prod)


async def delete_product(
    product_id: uuid.UUID,
    *,
    principal: AuthPrincipal,
) -> DeleteResourceResponse:
    """Delete a menu product safely (historical order snapshots & stock items are preserved)."""
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        prod = (
            await db.execute(select(Product).where(Product.id == product_id))
        ).scalar_one_or_none()
        if prod is None:
            raise AppError(
                code="product_not_found",
                title="Product Not Found",
                detail="Product does not exist in your organization.",
                status_code=404,
            )
        prod_name = prod.name
        prod_sku = prod.sku
        await db.delete(prod)
        await record_audit_event(
            db,
            action="product.deleted",
            resource_type="product",
            resource_id=str(product_id),
            organization_id=principal.organization_id,
            actor_user_id=principal.user_id,
            details={"name": prod_name, "sku": prod_sku},
        )
        await db.flush()
        return DeleteResourceResponse(
            status="deleted",
            resource_type="product",
            resource_id=product_id,
            message=f"Produit « {prod_name} » supprimé de la carte.",
        )


async def import_products_csv(
    csv_bytes: bytes, *, principal: AuthPrincipal
) -> CsvProductImportResponse:
    """Bulk import products from UTF-8 CSV with clear row-by-row validation errors."""
    assert principal.organization_id is not None
    try:
        text_content = csv_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise AppError(
            code="invalid_csv_encoding",
            title="Invalid CSV Encoding",
            detail="CSV file must be UTF-8 encoded.",
            status_code=422,
        ) from exc

    reader = csv.DictReader(io.StringIO(text_content))
    if not reader.fieldnames:
        raise AppError(
            code="empty_csv",
            title="Empty CSV",
            detail="CSV file must include a header row (sku,name,price,category,allergens).",
            status_code=422,
        )

    created = 0
    updated = 0
    errors: list[CsvImportErrorRow] = []

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one()
        cats = {c.slug: c for c in (await db.execute(select(ProductCategory))).scalars().all()}
        prods = {p.sku: p for p in (await db.execute(select(Product))).scalars().all()}

        for idx, raw_row in enumerate(reader, start=2):
            row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw_row.items()}
            sku = row.get("sku", "").upper()
            name = row.get("name", "")
            raw_price = row.get("price", "")

            if not sku or not re.match(r"^[A-Za-z0-9_-]{2,48}$", sku):
                errors.append(
                    CsvImportErrorRow(
                        row_number=idx, sku=sku or None, error="Invalid or missing SKU."
                    )
                )
                continue
            if len(name) < 2:
                errors.append(
                    CsvImportErrorRow(row_number=idx, sku=sku, error="Name must be >= 2 chars.")
                )
                continue
            try:
                price = _quantize(Decimal(raw_price))
                if price < 0:
                    raise InvalidOperation()
            except (InvalidOperation, ValueError):
                errors.append(
                    CsvImportErrorRow(
                        row_number=idx, sku=sku, error=f"Invalid price '{raw_price}'."
                    )
                )
                continue

            cat_id: uuid.UUID | None = None
            cat_name = row.get("category", "")
            if cat_name:
                cat_slug = _slugify(cat_name)
                if cat_slug not in cats:
                    new_cat = ProductCategory(
                        organization_id=principal.organization_id,
                        name=cat_name[:120],
                        slug=cat_slug,
                    )
                    db.add(new_cat)
                    await db.flush()
                    cats[cat_slug] = new_cat
                cat_id = cats[cat_slug].id

            allergens = [a.strip() for a in row.get("allergens", "").split(";") if a.strip()]
            ingredients = [i.strip() for i in row.get("ingredients", "").split(";") if i.strip()]
            available = row.get("available", "true").lower() not in ("false", "0", "no")

            if sku in prods:
                existing = prods[sku]
                existing.name = name
                existing.price = price
                existing.category_id = cat_id or existing.category_id
                existing.description = row.get("description") or existing.description
                if allergens:
                    existing.allergens = allergens
                if ingredients:
                    existing.ingredients = ingredients
                existing.is_available = available
                updated += 1
            else:
                new_prod = Product(
                    organization_id=principal.organization_id,
                    category_id=cat_id,
                    sku=sku,
                    name=name,
                    description=row.get("description") or None,
                    price=price,
                    currency=org.currency,
                    allergens=allergens,
                    ingredients=ingredients,
                    is_available=available,
                )
                db.add(new_prod)
                await db.flush()
                prods[sku] = new_prod
                created += 1

        await record_audit_event(
            db,
            action="product.csv_imported",
            resource_type="product",
            organization_id=principal.organization_id,
            actor_user_id=principal.user_id,
            details={"created": created, "updated": updated, "errors": len(errors)},
        )

    return CsvProductImportResponse(
        created_count=created,
        updated_count=updated,
        error_count=len(errors),
        errors=errors,
    )


# ---------------------------------------------------------------------------
# Tables & QR Codes
# ---------------------------------------------------------------------------


async def list_tables(
    principal: AuthPrincipal, *, branch_id: uuid.UUID | None = None
) -> list[TableResponse]:
    if branch_id is not None:
        _ensure_branch_scope(principal, branch_id)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        stmt = select(CafeTable).order_by(CafeTable.zone.asc(), CafeTable.table_number.asc())
        if branch_id is not None:
            stmt = stmt.where(CafeTable.branch_id == branch_id)
        elif not principal.all_branches:
            if not principal.allowed_branch_ids:
                return []
            stmt = stmt.where(CafeTable.branch_id.in_(principal.allowed_branch_ids))
        rows = (await db.execute(stmt)).scalars().all()
        return [TableResponse.model_validate(r) for r in rows]


async def create_table(payload: TableCreateRequest, *, principal: AuthPrincipal) -> TableResponse:
    assert principal.organization_id is not None
    _ensure_branch_scope(principal, payload.branch_id)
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
                select(CafeTable).where(
                    CafeTable.branch_id == payload.branch_id,
                    CafeTable.table_number == payload.table_number.strip(),
                )
            )
        ).scalar_one_or_none()
        if dup is not None:
            raise AppError(
                code="table_number_exists",
                title="Duplicate Table Number",
                detail=f"Table '{payload.table_number}' already exists in this branch.",
                status_code=409,
            )
        tbl = CafeTable(
            organization_id=principal.organization_id,
            branch_id=payload.branch_id,
            table_number=payload.table_number.strip(),
            capacity=payload.capacity,
            zone=payload.zone.strip(),
            pos_x=payload.pos_x,
            pos_y=payload.pos_y,
            notes=payload.notes,
        )
        db.add(tbl)
        await db.flush()
        # Automatically issue a signed printable QR ordering code for every new table
        auto_code = generate_opaque_token(18)
        db.add(
            QRCode(
                organization_id=principal.organization_id,
                branch_id=payload.branch_id,
                table_id=tbl.id,
                label=f"Table {tbl.table_number} ({tbl.zone})"[:120],
                order_mode="dine_in",
                public_code=auto_code,
                token_hash=hash_token(auto_code),
            )
        )
        await db.flush()
        return TableResponse.model_validate(tbl)


async def update_table(
    table_id: uuid.UUID,
    payload: TableUpdateRequest,
    *,
    principal: AuthPrincipal,
) -> TableResponse:
    updates = payload.model_dump(exclude_unset=True)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        tbl = (
            await db.execute(select(CafeTable).where(CafeTable.id == table_id))
        ).scalar_one_or_none()
        if tbl is None:
            raise AppError(
                code="table_not_found",
                title="Table Not Found",
                detail="Table does not exist in your organization.",
                status_code=404,
            )
        _ensure_branch_scope(principal, tbl.branch_id)
        if "table_number" in updates and isinstance(updates["table_number"], str):
            new_num = updates["table_number"].strip()
            if new_num != tbl.table_number:
                dup = (
                    await db.execute(
                        select(CafeTable).where(
                            CafeTable.branch_id == tbl.branch_id,
                            CafeTable.table_number == new_num,
                            CafeTable.id != tbl.id,
                        )
                    )
                ).scalar_one_or_none()
                if dup is not None:
                    raise AppError(
                        code="table_number_exists",
                        title="Duplicate Table Number",
                        detail=f"Table '{new_num}' already exists in this branch.",
                        status_code=409,
                    )
            updates["table_number"] = new_num
        if "zone" in updates and isinstance(updates["zone"], str):
            updates["zone"] = updates["zone"].strip()
        for k, v in updates.items():
            setattr(tbl, k, v)
        await db.flush()
        return TableResponse.model_validate(tbl)


async def delete_table(
    table_id: uuid.UUID,
    *,
    principal: AuthPrincipal,
) -> DeleteResourceResponse:
    """Delete a cafe table and its linked QR codes while preserving historical orders/bookings."""
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        tbl = (
            await db.execute(select(CafeTable).where(CafeTable.id == table_id))
        ).scalar_one_or_none()
        if tbl is None:
            raise AppError(
                code="table_not_found",
                title="Table Not Found",
                detail="Table does not exist in your organization.",
                status_code=404,
            )
        _ensure_branch_scope(principal, tbl.branch_id)
        tbl_num = tbl.table_number
        linked_qrs = list(
            (await db.execute(select(QRCode).where(QRCode.table_id == table_id))).scalars().all()
        )
        for qr in linked_qrs:
            await db.delete(qr)
        await db.delete(tbl)
        await record_audit_event(
            db,
            action="table.deleted",
            resource_type="cafe_table",
            resource_id=str(table_id),
            organization_id=principal.organization_id,
            branch_id=tbl.branch_id,
            actor_user_id=principal.user_id,
            details={"table_number": tbl_num, "qr_codes_deleted": len(linked_qrs)},
        )
        await db.flush()
        return DeleteResourceResponse(
            status="deleted",
            resource_type="cafe_table",
            resource_id=table_id,
            message=f"Table {tbl_num} et ses QR codes associés supprimés.",
        )


async def list_qr_codes(principal: AuthPrincipal) -> list[QRCodeResponse]:
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        stmt = select(QRCode).order_by(QRCode.created_at.desc())
        if not principal.all_branches:
            if not principal.allowed_branch_ids:
                return []
            stmt = stmt.where(QRCode.branch_id.in_(principal.allowed_branch_ids))
        rows = (await db.execute(stmt)).scalars().all()
        return [QRCodeResponse.model_validate(r) for r in rows]


async def create_qr_code(
    payload: QRCodeCreateRequest, *, principal: AuthPrincipal
) -> QRCodeResponse:
    assert principal.organization_id is not None
    _ensure_branch_scope(principal, payload.branch_id)
    public_code = generate_opaque_token(18)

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
        if payload.table_id is not None:
            tbl = (
                await db.execute(
                    select(CafeTable).where(
                        CafeTable.id == payload.table_id,
                        CafeTable.branch_id == payload.branch_id,
                    )
                )
            ).scalar_one_or_none()
            if tbl is None:
                raise AppError(
                    code="table_not_found",
                    title="Table Not Found",
                    detail="Table does not belong to the specified branch.",
                    status_code=404,
                )

        qr = QRCode(
            organization_id=principal.organization_id,
            branch_id=payload.branch_id,
            table_id=payload.table_id,
            label=payload.label.strip(),
            order_mode=payload.order_mode,
            public_code=public_code,
            token_hash=hash_token(public_code),
        )
        db.add(qr)
        await db.flush()
        return QRCodeResponse.model_validate(qr)


async def update_qr_code(
    qr_id: uuid.UUID, payload: QRCodeUpdateRequest, *, principal: AuthPrincipal
) -> QRCodeResponse:
    updates = payload.model_dump(exclude_unset=True)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        qr = (await db.execute(select(QRCode).where(QRCode.id == qr_id))).scalar_one_or_none()
        if qr is None:
            raise AppError(
                code="qr_not_found",
                title="QR Code Not Found",
                detail="QR code does not exist in your organization.",
                status_code=404,
            )
        _ensure_branch_scope(principal, qr.branch_id)
        for k, v in updates.items():
            setattr(qr, k, v)
        await db.flush()
        return QRCodeResponse.model_validate(qr)


async def delete_qr_code(
    qr_id: uuid.UUID, *, principal: AuthPrincipal
) -> DeleteResourceResponse:
    """Delete a QR code safely (orders preserve snapshots with qr_code_id -> NULL)."""
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        qr = (await db.execute(select(QRCode).where(QRCode.id == qr_id))).scalar_one_or_none()
        if qr is None:
            raise AppError(
                code="qr_not_found",
                title="QR Code Not Found",
                detail="QR code does not exist in your organization.",
                status_code=404,
            )
        _ensure_branch_scope(principal, qr.branch_id)
        qr_label = qr.label
        await db.delete(qr)
        await record_audit_event(
            db,
            action="qr_code.deleted",
            resource_type="qr_code",
            resource_id=str(qr_id),
            organization_id=principal.organization_id,
            branch_id=qr.branch_id,
            actor_user_id=principal.user_id,
            details={"label": qr_label},
        )
        await db.flush()
        return DeleteResourceResponse(
            status="deleted",
            resource_type="qr_code",
            resource_id=qr_id,
            message=f"QR Code « {qr_label} » supprimé.",
        )


async def batch_generate_qr_codes(
    payload: QRCodeBatchCreateRequest, *, principal: AuthPrincipal
) -> QRCodeBatchCreateResponse:
    """Generate signed opaque QR ordering codes in bulk for all active tables + takeaway."""
    assert principal.organization_id is not None
    _ensure_branch_scope(principal, payload.branch_id)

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
        tables = list(
            (
                await db.execute(
                    select(CafeTable)
                    .where(CafeTable.branch_id == payload.branch_id, CafeTable.is_active.is_(True))
                    .order_by(CafeTable.table_number.asc())
                )
            )
            .scalars()
            .all()
        )
        existing_qrs = list(
            (
                await db.execute(
                    select(QRCode).where(
                        QRCode.branch_id == payload.branch_id,
                        QRCode.is_active.is_(True),
                    )
                )
            )
            .scalars()
            .all()
        )
        active_by_table = {q.table_id: q for q in existing_qrs if q.table_id is not None}
        has_takeaway = any(q.table_id is None and q.order_mode == "takeaway" for q in existing_qrs)

        created_rows: list[QRCode] = []
        skipped = 0

        for tbl in tables:
            existing = active_by_table.get(tbl.id)
            if existing is not None:
                if payload.regenerate_existing:
                    existing.is_active = False
                else:
                    skipped += 1
                    continue
            code = generate_opaque_token(18)
            row = QRCode(
                organization_id=principal.organization_id,
                branch_id=payload.branch_id,
                table_id=tbl.id,
                label=f"Table {tbl.table_number} ({tbl.zone})",
                order_mode="dine_in",
                public_code=code,
                token_hash=hash_token(code),
            )
            db.add(row)
            created_rows.append(row)

        if payload.include_takeaway and (not has_takeaway or payload.regenerate_existing):
            code = generate_opaque_token(18)
            tk_row = QRCode(
                organization_id=principal.organization_id,
                branch_id=payload.branch_id,
                table_id=None,
                label=f"Comptoir & À emporter ({branch.name})",
                order_mode="takeaway",
                public_code=code,
                token_hash=hash_token(code),
            )
            db.add(tk_row)
            created_rows.append(tk_row)

        await db.flush()
        all_active = list(
            (
                await db.execute(
                    select(QRCode)
                    .where(QRCode.branch_id == payload.branch_id, QRCode.is_active.is_(True))
                    .order_by(QRCode.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        await record_audit_event(
            db,
            action="qr_codes.batch_generated",
            resource_type="branch",
            resource_id=str(payload.branch_id),
            organization_id=principal.organization_id,
            branch_id=payload.branch_id,
            actor_user_id=principal.user_id,
            details={"created_count": len(created_rows), "skipped_count": skipped},
        )
        return QRCodeBatchCreateResponse(
            created_count=len(created_rows),
            skipped_count=skipped,
            qr_codes=[QRCodeResponse.model_validate(q) for q in all_active],
        )


# ---------------------------------------------------------------------------
# Staff Orders & Reservations
# ---------------------------------------------------------------------------


async def list_orders(
    principal: AuthPrincipal,
    *,
    status_filter: str | None = None,
    limit: int = 50,
) -> list[OrderResponse]:
    safe_limit = min(max(limit, 1), 100)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        stmt = (
            select(Order)
            .options(selectinload(Order.items))
            .order_by(Order.created_at.desc())
            .limit(safe_limit)
        )
        if status_filter:
            stmt = stmt.where(Order.status == status_filter)
        if not principal.all_branches:
            if not principal.allowed_branch_ids:
                return []
            stmt = stmt.where(Order.branch_id.in_(principal.allowed_branch_ids))
        rows = list((await db.execute(stmt)).scalars().all())
        tbl_ids = {o.table_id for o in rows if o.table_id is not None}
        tbl_map: dict[uuid.UUID, str] = {}
        if tbl_ids:
            tbl_rows = (
                await db.execute(select(CafeTable).where(CafeTable.id.in_(list(tbl_ids))))
            ).scalars().all()
            tbl_map = {t.id: t.table_number for t in tbl_rows}
        return [
            _to_order_response(o, table_number=tbl_map.get(o.table_id) if o.table_id else None)
            for o in rows
        ]


async def create_staff_order(
    payload: StaffOrderCreateRequest, *, principal: AuthPrincipal
) -> OrderResponse:
    assert principal.organization_id is not None
    _ensure_branch_scope(principal, payload.branch_id)
    tracking_token = generate_opaque_token(24)

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one()
        items, subtotal, tax_amount, total_amount = await _build_verified_order_items(
            db,
            organization_id=principal.organization_id,
            branch_id=payload.branch_id,
            item_inputs=payload.items,
            tax_rate_percent=org.tax_rate_percent,
        )
        order = Order(
            organization_id=principal.organization_id,
            branch_id=payload.branch_id,
            table_id=payload.table_id,
            created_by_user_id=principal.user_id,
            order_number=_generate_order_number(),
            order_mode=payload.order_mode,
            source="staff_pos",
            status="confirmed",
            payment_method=payload.payment_method,
            payment_status="unpaid",
            customer_name=payload.customer_name,
            customer_notes=payload.customer_notes,
            subtotal_amount=subtotal,
            tax_amount=tax_amount,
            total_amount=total_amount,
            currency=org.currency,
            tracking_token_hash=hash_token(tracking_token),
            items=items,
        )
        db.add(order)
        tbl_num: str | None = None
        if payload.table_id is not None:
            tbl = (
                await db.execute(select(CafeTable).where(CafeTable.id == payload.table_id))
            ).scalar_one_or_none()
            if tbl is not None:
                tbl_num = tbl.table_number
                if payload.order_mode == "dine_in":
                    tbl.status = "occupied"
        await db.flush()
        await deduct_order_stock(
            db,
            order,
            items,
            reference_type="staff_order",
            reason=f"Commande {order.order_number}",
            actor_user_id=principal.user_id,
        )
        await emit_business_event(
            db,
            organization_id=principal.organization_id,
            branch_id=order.branch_id,
            actor_user_id=principal.user_id,
            trigger_type="new_order",
            idempotency_key=f"staff_order:{order.id}",
            trigger_payload={
                "order_id": str(order.id),
                "order_number": order.order_number,
                "amount": str(order.total_amount),
                "source": order.source,
                "severity": "info",
            },
        )
        return _to_order_response(order, table_number=tbl_num)


async def update_order_status(
    order_id: uuid.UUID,
    payload: OrderStatusUpdateRequest,
    *,
    principal: AuthPrincipal,
) -> OrderResponse:
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        order = (
            await db.execute(
                select(Order)
                .options(selectinload(Order.items))
                .where(Order.id == order_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if order is None:
            raise AppError(
                code="order_not_found",
                title="Order Not Found",
                detail="Order does not exist in your organization.",
                status_code=404,
            )
        _ensure_branch_scope(principal, order.branch_id)
        if order.source == "pos_import" and order.status == "completed":
            raise AppError(
                code="imported_pos_sale_read_only",
                title="Imported POS Sale",
                detail="This settled sale is maintained by its original cash register.",
                status_code=409,
            )
        previous_status = order.status
        previous_payment = order.payment_status
        target_payment = payload.payment_status or previous_payment
        ensure_status_transition(previous_status, payload.status)
        ensure_payment_transition(previous_payment, target_payment, order_status=payload.status)
        if (
            target_payment == "refunded"
            and previous_payment != "refunded"
            and "orders.refund" not in principal.permissions
        ):
            raise ForbiddenError("Refunding an order requires orders.refund.")
        order.status = payload.status
        order.payment_status = target_payment

        if payload.status == "cancelled":
            await restore_order_stock(db, order, actor_user_id=principal.user_id)
        elif previous_status == "pending" and payload.status != "pending":
            # A customer order only touches stock once the team has accepted it.
            await deduct_order_stock(
                db,
                order,
                order.items,
                reference_type="qr_order",
                reason=f"Commande QR {order.order_number}",
                actor_user_id=principal.user_id,
            )
        if payload.status == "cancelled" or target_payment == "refunded":
            await settle_loyalty(db, order, credit=False, actor_user_id=principal.user_id)
        elif target_payment == "paid" and previous_payment != "paid":
            await settle_loyalty(db, order, credit=True, actor_user_id=principal.user_id)
        tbl_num: str | None = None
        if order.table_id is not None:
            tbl = (
                await db.execute(select(CafeTable).where(CafeTable.id == order.table_id))
            ).scalar_one_or_none()
            if tbl is not None:
                tbl_num = tbl.table_number
                if payload.status == "completed" and previous_status != "completed":
                    tbl.status = "needs_cleaning"
        await db.flush()
        return _to_order_response(order, table_number=tbl_num)


async def list_reservations(
    principal: AuthPrincipal, *, waitlist_only: bool = False
) -> list[ReservationResponse]:
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        stmt = select(Reservation).order_by(Reservation.reserved_for.asc())
        if waitlist_only:
            stmt = stmt.where(Reservation.is_waitlist.is_(True))
        if not principal.all_branches:
            if not principal.allowed_branch_ids:
                return []
            stmt = stmt.where(Reservation.branch_id.in_(principal.allowed_branch_ids))
        rows = list((await db.execute(stmt)).scalars().all())
        tbl_ids = {r.table_id for r in rows if r.table_id is not None}
        tbl_map: dict[uuid.UUID, str] = {}
        if tbl_ids:
            tbl_rows = (
                await db.execute(select(CafeTable).where(CafeTable.id.in_(list(tbl_ids))))
            ).scalars().all()
            tbl_map = {t.id: t.table_number for t in tbl_rows}
        return [
            _to_reservation_response(
                r, table_number=tbl_map.get(r.table_id) if r.table_id else None
            )
            for r in rows
        ]


async def alert_late_reservation(
    reservation_id: uuid.UUID,
    *,
    principal: AuthPrincipal,
) -> ReservationLateAlertResponse:
    """Alert café owner in-app & generate a WhatsApp link for a delayed reservation."""
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        res = (
            await db.execute(select(Reservation).where(Reservation.id == reservation_id))
        ).scalar_one_or_none()
        if res is None:
            raise AppError(
                code="reservation_not_found",
                title="Reservation Not Found",
                detail="Reservation does not exist in your organization.",
                status_code=404,
            )
        _ensure_branch_scope(principal, res.branch_id)
        tbl_label = ""
        if res.table_id is not None:
            tbl = (
                await db.execute(select(CafeTable).where(CafeTable.id == res.table_id))
            ).scalar_one_or_none()
            if tbl is not None:
                tbl_label = f" (Table {tbl.table_number})"

        now = datetime.now(UTC)
        res_ts = (
            res.reserved_for
            if res.reserved_for.tzinfo
            else res.reserved_for.replace(tzinfo=UTC)
        )
        late_min = max(0, int((now - res_ts).total_seconds() // 60))
        alert_msg = (
            f"Alerte réservation CAFFÉA : {res.customer_name} ({res.party_size} pers.){tbl_label} "
            f"prévue à {res_ts.strftime('%H:%M')} accuse {late_min} min de retard "
            f"(code {res.confirmation_code})."
        )
        guest_msg = (
            f"Bonjour {res.customer_name}, votre table{tbl_label} vous attend toujours "
            f"(réservation {res.confirmation_code}). Pouvez-vous nous confirmer votre arrivée ?"
        )
        tg_url = build_telegram_url(message=guest_msg, phone=res.customer_phone)
        tg_api_sent = False
        settings = get_settings()
        if is_bot_push_configured(settings):
            org_row = (
                await db.execute(
                    select(Organization).where(Organization.id == principal.organization_id)
                )
            ).scalar_one_or_none()
            org_prefs = (
                org_row.business_preferences
                if org_row and isinstance(org_row.business_preferences, dict)
                else {}
            )
            for cid in await resolve_owner_telegram_chat_ids(
                db, organization_id=principal.organization_id, org_prefs=org_prefs
            ):
                if await send_telegram_text(settings, cid, alert_msg):
                    tg_api_sent = True

        await create_notification_row(
            db,
            organization_id=principal.organization_id,
            recipient_user_id=principal.user_id,
            branch_id=res.branch_id,
            category="operations",
            severity="warning",
            channel="in_app",
            title=f"Retard réservation - {res.customer_name}",
            body=alert_msg,
            is_confidential=False,
            resource_route="/operations?tab=reservations",
        )
        await record_audit_event(
            db,
            action="reservation.late_alert_dispatched",
            resource_type="reservation",
            resource_id=str(res.id),
            organization_id=principal.organization_id,
            branch_id=res.branch_id,
            actor_user_id=principal.user_id,
            details={
                "late_minutes": late_min,
                "confirmation_code": res.confirmation_code,
                "telegram_ready": bool(tg_url),
                "telegram_api_sent": tg_api_sent,
            },
        )
        return ReservationLateAlertResponse(
            status="dispatched",
            alert_message_fr=alert_msg,
            telegram_url=tg_url,
            telegram_api_sent=tg_api_sent,
            whatsapp_url=None,
        )


async def create_reservation(
    payload: ReservationCreateRequest, *, principal: AuthPrincipal
) -> ReservationResponse:
    assert principal.organization_id is not None
    _ensure_branch_scope(principal, payload.branch_id)
    code = f"RES-{secrets.token_hex(3).upper()}"
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one()
        ensure_bookable_time(org, payload.reserved_for)
        if payload.table_id is not None and not payload.is_waitlist:
            await ensure_table_bookable(
                db,
                branch_id=payload.branch_id,
                table_id=payload.table_id,
                party_size=payload.party_size,
                reserved_for=payload.reserved_for,
            )
        res = Reservation(
            organization_id=principal.organization_id,
            branch_id=payload.branch_id,
            table_id=payload.table_id,
            customer_name=payload.customer_name.strip(),
            customer_phone=payload.customer_phone,
            customer_email=str(payload.customer_email).lower() if payload.customer_email else None,
            party_size=payload.party_size,
            reserved_for=payload.reserved_for,
            status="waitlist" if payload.is_waitlist else "confirmed",
            is_waitlist=payload.is_waitlist,
            special_requests=payload.special_requests,
            confirmation_code=code,
        )
        db.add(res)
        tbl_num: str | None = None
        if res.table_id is not None:
            tbl = (
                await db.execute(select(CafeTable).where(CafeTable.id == res.table_id))
            ).scalar_one_or_none()
            if tbl is not None:
                tbl_num = tbl.table_number
                if not payload.is_waitlist and tbl.status == "available":
                    tbl.status = "reserved"
        await db.flush()
        await _emit_new_reservation(db, res, actor_user_id=principal.user_id)
        return _to_reservation_response(res, table_number=tbl_num)


async def _emit_new_reservation(
    db: AsyncSession, reservation: Reservation, *, actor_user_id: uuid.UUID | None = None
) -> None:
    await emit_business_event(
        db,
        organization_id=reservation.organization_id,
        branch_id=reservation.branch_id,
        actor_user_id=actor_user_id,
        trigger_type="new_reservation",
        idempotency_key=f"reservation:{reservation.id}",
        trigger_payload={
            "reservation_id": str(reservation.id),
            "party_size": reservation.party_size,
            "reserved_for": reservation.reserved_for.isoformat(),
            "status": reservation.status,
            "severity": "info",
        },
    )


async def update_reservation(
    reservation_id: uuid.UUID,
    payload: ReservationUpdateRequest,
    *,
    principal: AuthPrincipal,
) -> ReservationResponse:
    updates = payload.model_dump(exclude_unset=True)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        res = (
            await db.execute(select(Reservation).where(Reservation.id == reservation_id))
        ).scalar_one_or_none()
        if res is None:
            raise AppError(
                code="reservation_not_found",
                title="Reservation Not Found",
                detail="Reservation does not exist in your organization.",
                status_code=404,
            )
        _ensure_branch_scope(principal, res.branch_id)
        if "customer_name" in updates and isinstance(updates["customer_name"], str):
            updates["customer_name"] = updates["customer_name"].strip()
        was_active = res.status in ACTIVE_STATUSES
        previous_slot = (res.table_id, res.party_size, res.reserved_for)
        for k, v in updates.items():
            if v is None and k in ("customer_name", "status", "party_size", "reserved_for"):
                continue
            setattr(res, k, v)
        if res.reserved_for != previous_slot[2]:
            org = (
                await db.execute(
                    select(Organization).where(Organization.id == principal.organization_id)
                )
            ).scalar_one()
            ensure_bookable_time(org, res.reserved_for)
        # Closing an old booking must always work; only a new or moved slot is checked.
        if (
            res.table_id is not None
            and res.status in ACTIVE_STATUSES
            and (
                not was_active
                or (res.table_id, res.party_size, res.reserved_for) != previous_slot
            )
        ):
            await ensure_table_bookable(
                db,
                branch_id=res.branch_id,
                table_id=res.table_id,
                party_size=res.party_size,
                reserved_for=res.reserved_for,
                exclude_id=res.id,
            )
        tbl_num: str | None = None
        if res.table_id is not None:
            tbl = (
                await db.execute(select(CafeTable).where(CafeTable.id == res.table_id))
            ).scalar_one_or_none()
            if tbl is not None:
                tbl_num = tbl.table_number
                if res.status in ("confirmed", "seated"):
                    tbl.status = "occupied" if res.status == "seated" else "reserved"
                elif (
                    res.status in ("completed", "cancelled", "no_show")
                    and tbl.status == "reserved"
                ):
                    tbl.status = "available"
        await db.flush()
        return _to_reservation_response(res, table_number=tbl_num)


async def delete_reservation(
    reservation_id: uuid.UUID, *, principal: AuthPrincipal
) -> DeleteResourceResponse:
    """Delete a reservation cleanly and release its reserved table if applicable."""
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        res = (
            await db.execute(select(Reservation).where(Reservation.id == reservation_id))
        ).scalar_one_or_none()
        if res is None:
            raise AppError(
                code="reservation_not_found",
                title="Reservation Not Found",
                detail="Reservation does not exist in your organization.",
                status_code=404,
            )
        _ensure_branch_scope(principal, res.branch_id)
        cust_name = res.customer_name
        if res.table_id is not None:
            tbl = (
                await db.execute(select(CafeTable).where(CafeTable.id == res.table_id))
            ).scalar_one_or_none()
            if tbl is not None and tbl.status == "reserved":
                tbl.status = "available"
        await db.delete(res)
        await record_audit_event(
            db,
            action="reservation.deleted",
            resource_type="reservation",
            resource_id=str(reservation_id),
            organization_id=principal.organization_id,
            branch_id=res.branch_id,
            actor_user_id=principal.user_id,
            details={"customer_name": cust_name, "confirmation_code": res.confirmation_code},
        )
        await db.flush()
        return DeleteResourceResponse(
            status="deleted",
            resource_type="reservation",
            resource_id=reservation_id,
            message=f"Réservation de « {cust_name} » supprimée.",
        )


# ---------------------------------------------------------------------------
# Public Customer Digital Menu, QR Ordering & Reservations (Unauthenticated)
# ---------------------------------------------------------------------------


async def get_public_menu(
    org_slug: str,
    *,
    qr_code: str | None = None,
    table: str | None = None,
) -> PublicMenuResponse:
    """Resolve an active cafe's public digital menu with zero private tenant exposure."""
    async with db_session() as db:
        await db.execute(
            text("SELECT set_config('app.public_org_slug', :slug, true)"),
            {"slug": org_slug.strip().lower()},
        )
        org = (
            await db.execute(
                select(Organization).where(
                    Organization.slug == org_slug.strip().lower(),
                    Organization.status == "active",
                )
            )
        ).scalar_one_or_none()
        if org is None:
            raise AppError(
                code="menu_not_found",
                title="Menu Not Found",
                detail="No active digital menu was found for this cafe.",
                status_code=404,
            )

        await apply_rls_context(db, organization_id=org.id)

        resolved_qr_code: str | None = None
        qr_label: str | None = None
        order_mode: str | None = None
        table_number: str | None = None
        filter_branch_id: uuid.UUID | None = None

        if qr_code:
            qr_digest = hash_token(qr_code.strip())
            qr_row = (
                await db.execute(
                    select(QRCode).where(
                        QRCode.token_hash == qr_digest,
                        QRCode.is_active.is_(True),
                    )
                )
            ).scalar_one_or_none()
            if qr_row is None:
                raise AppError(
                    code="invalid_qr_code",
                    title="Invalid QR Code",
                    detail="This QR code is inactive or invalid.",
                    status_code=404,
                )
            qr_row.scan_count += 1
            resolved_qr_code = qr_row.public_code
            qr_label = qr_row.label
            order_mode = qr_row.order_mode
            filter_branch_id = qr_row.branch_id
            if qr_row.table_id is not None:
                tbl = (
                    await db.execute(select(CafeTable).where(CafeTable.id == qr_row.table_id))
                ).scalar_one_or_none()
                if tbl is not None:
                    table_number = tbl.table_number
        elif table and table.strip():
            # Support legacy/printed ?table=<public_code> OR ?table=<table_number> seamlessly!
            cand = table.strip()
            qr_by_hash = (
                await db.execute(
                    select(QRCode).where(
                        QRCode.token_hash == hash_token(cand),
                        QRCode.is_active.is_(True),
                    )
                )
            ).scalar_one_or_none()
            if qr_by_hash is not None:
                qr_by_hash.scan_count += 1
                resolved_qr_code = qr_by_hash.public_code
                qr_label = qr_by_hash.label
                order_mode = qr_by_hash.order_mode
                filter_branch_id = qr_by_hash.branch_id
                if qr_by_hash.table_id is not None:
                    tbl = (
                        await db.execute(
                            select(CafeTable).where(CafeTable.id == qr_by_hash.table_id)
                        )
                    ).scalar_one_or_none()
                    if tbl is not None:
                        table_number = tbl.table_number
            else:
                tbl_match = (
                    await db.execute(
                        select(CafeTable)
                        .where(
                            CafeTable.is_active.is_(True),
                            CafeTable.table_number.ilike(cand),
                        )
                        .limit(1)
                    )
                ).scalar_one_or_none()
                if tbl_match is not None:
                    table_number = tbl_match.table_number
                    order_mode = "dine_in"
                    filter_branch_id = tbl_match.branch_id
                    # The signed code stays on the printed QR: a guessed table number only
                    # shows the menu, it never unlocks on-site ordering.

        active_tables = list(
            (
                await db.execute(
                    select(CafeTable)
                    .where(CafeTable.is_active.is_(True))
                    .order_by(CafeTable.table_number.asc())
                    .limit(80)
                )
            )
            .scalars()
            .all()
        )
        available_tables = [t.table_number for t in active_tables]

        categories = (
            (
                await db.execute(
                    select(ProductCategory)
                    .where(ProductCategory.is_active.is_(True))
                    .order_by(ProductCategory.display_order.asc(), ProductCategory.name.asc())
                )
            )
            .scalars()
            .all()
        )
        products = (
            (
                await db.execute(
                    select(Product)
                    .where(Product.is_available.is_(True))
                    .order_by(Product.display_order.asc(), Product.name.asc())
                )
            )
            .scalars()
            .all()
        )

        if filter_branch_id is not None:
            b_key = str(filter_branch_id)
            products = [p for p in products if p.branch_availability.get(b_key, True)]

        prefs: dict[str, Any] = (
            org.business_preferences if isinstance(org.business_preferences, dict) else {}
        )
        raw_logo = prefs.get("logo_data_url")
        logo_url = raw_logo if isinstance(raw_logo, str) and raw_logo.strip() else None
        hours_st = get_cafe_hours_status(org.opening_hours, org.timezone)

        active_offers = await _load_active_offers(
            db, org=org, today_iso=hours_st.local_now.date().isoformat()
        )

        return PublicMenuResponse(
            cafe=PublicCafeInfo(
                name=org.name,
                slug=org.slug,
                logo_url=logo_url,
                description=org.description,
                city=org.city,
                currency=org.currency,
                opening_hours=cast(dict[str, object], normalize_opening_hours(org.opening_hours)),
                is_open_now=hours_st.is_open,
                today_hours_label=hours_st.today_label_fr,
                status_label_fr=hours_st.status_label_fr,
                qr_code=resolved_qr_code,
                qr_label=qr_label,
                order_mode=order_mode or "dine_in",
                table_number=table_number,
                available_tables=available_tables,
                loyalty_enabled=True,
            ),
            categories=[CategoryResponse.model_validate(c) for c in categories],
            products=[ProductResponse.model_validate(p) for p in products],
            active_offers=active_offers,
        )


async def lookup_public_loyalty(
    org_slug: str, payload: PublicLoyaltyLookupRequest
) -> PublicLoyaltyLookupResponse:
    """Verify if a QR guest belongs to this cafe's loyalty program without exposing full PII."""
    async with db_session() as db:
        await db.execute(
            text("SELECT set_config('app.public_org_slug', :slug, true)"),
            {"slug": org_slug.strip().lower()},
        )
        org = (
            await db.execute(
                select(Organization).where(
                    Organization.slug == org_slug.strip().lower(),
                    Organization.status == "active",
                )
            )
        ).scalar_one_or_none()
        if org is None:
            raise AppError(
                code="menu_not_found",
                title="Menu Not Found",
                detail="No active cafe matches this URL.",
                status_code=404,
            )
        await apply_rls_context(db, organization_id=org.id)
        cust = await _find_customer_by_identifier(db, payload.identifier)
        if cust is None:
            msg_none = (
                "Aucun compte fidélité trouvé avec cet identifiant. "
                "Cochez « Rejoindre la fidélité » pour cumuler des points dès cette commande !"
            )
            return PublicLoyaltyLookupResponse(
                found=False,
                perk_label=msg_none,
                benefit_label_fr=msg_none,
            )
        disc_pct = _loyalty_discount_pct(cust.loyalty_tier)
        masked = _mask_customer_name(cust.full_name)
        perk = _loyalty_benefit_label(cust.loyalty_tier, disc_pct)
        return PublicLoyaltyLookupResponse(
            found=True,
            customer_display_name=masked,
            masked_name=masked,
            loyalty_tier=cust.loyalty_tier,
            loyalty_points=cust.loyalty_points,
            visits_count=cust.visits_count,
            discount_percent=disc_pct,
            offer_segments=sorted(
                _customer_offer_segments(cust, await _last_visit_at(db, cust))
            ),
            perk_label=perk,
            benefit_label_fr=perk,
        )


async def place_public_qr_order(
    payload: PublicOrderCreateRequest,
    *,
    ip_address: str | None,
    user_agent: str | None,
) -> PublicOrderCreatedResponse:
    """Create a customer order from a signed QR token OR active cafe menu + optional loyalty."""
    tracking_token = generate_opaque_token(24)

    async with db_session() as db:
        org: Organization | None = None
        branch_id: uuid.UUID | None = None
        table_id: uuid.UUID | None = None
        table_number: str | None = None
        qr_id: uuid.UUID | None = None
        order_mode = payload.order_mode

        if payload.qr_code and payload.qr_code.strip():
            qr_digest = hash_token(payload.qr_code.strip())
            await db.execute(
                text("SELECT set_config('app.public_qr_token_hash', :h, true)"),
                {"h": qr_digest},
            )
            qr = (
                await db.execute(
                    select(QRCode).where(
                        QRCode.token_hash == qr_digest,
                        QRCode.is_active.is_(True),
                    )
                )
            ).scalar_one_or_none()
            if qr is None:
                raise AppError(
                    code="invalid_qr_code",
                    title="Invalid QR Code",
                    detail="This QR ordering code is invalid or deactivated.",
                    status_code=404,
                )
            await apply_rls_context(db, organization_id=qr.organization_id)
            org = (
                await db.execute(select(Organization).where(Organization.id == qr.organization_id))
            ).scalar_one()
            branch_id = qr.branch_id
            table_id = qr.table_id
            qr_id = qr.id
            order_mode = cast(Any, qr.order_mode)
            if table_id is not None:
                tbl_row = (
                    await db.execute(select(CafeTable).where(CafeTable.id == table_id))
                ).scalar_one_or_none()
                if tbl_row is not None:
                    table_number = tbl_row.table_number
            elif order_mode == "dine_in" and payload.table_number:
                chosen = (
                    await db.execute(
                        select(CafeTable)
                        .where(
                            CafeTable.branch_id == branch_id,
                            CafeTable.is_active.is_(True),
                            CafeTable.table_number == payload.table_number.strip(),
                        )
                        .limit(1)
                    )
                ).scalar_one_or_none()
                if chosen is not None:
                    table_id = chosen.id
                    table_number = chosen.table_number
        elif payload.org_slug and payload.org_slug.strip():
            slug_clean = payload.org_slug.strip().lower()
            await db.execute(
                text("SELECT set_config('app.public_org_slug', :slug, true)"),
                {"slug": slug_clean},
            )
            org = (
                await db.execute(
                    select(Organization).where(
                        Organization.slug == slug_clean,
                        Organization.status == "active",
                    )
                )
            ).scalar_one_or_none()
            if org is None:
                raise AppError(
                    code="menu_not_found",
                    title="Cafe Not Found",
                    detail="No active cafe matches this URL.",
                    status_code=404,
                )
            await apply_rls_context(db, organization_id=org.id)
            if order_mode == "dine_in":
                raise AppError(
                    code="table_qr_required",
                    title="Table QR Code Required",
                    detail="Scan the QR code on your table to order on site.",
                    status_code=422,
                )
            br = (
                await db.execute(
                    select(Branch)
                    .where(Branch.is_active.is_(True))
                    .order_by(Branch.is_primary.desc(), Branch.created_at.asc())
                    .limit(1)
                )
            ).scalar_one_or_none()
            if br is None:
                raise AppError(
                    code="no_active_branch",
                    title="Ordering Unavailable",
                    detail="No active branch is accepting orders.",
                    status_code=400,
                )
            branch_id = br.id
        else:
            raise AppError(
                code="invalid_qr_code",
                title="QR Code or Cafe Required",
                detail="Provide a valid qr_code or org_slug to submit an order.",
                status_code=422,
            )

        assert org is not None and branch_id is not None

        if sum(i.quantity for i in payload.items) > MAX_PUBLIC_ORDER_UNITS:
            raise AppError(
                code="order_too_large",
                title="Order Too Large",
                detail=(
                    f"Online orders are limited to {MAX_PUBLIC_ORDER_UNITS} items. "
                    "Please ask the staff for larger orders."
                ),
                status_code=422,
            )

        items, _, _, menu_total = await _build_verified_order_items(
            db,
            organization_id=org.id,
            branch_id=branch_id,
            item_inputs=payload.items,
            tax_rate_percent=org.tax_rate_percent,
        )
        await ensure_stock_available(db, branch_id=branch_id, items=items)

        # Server-verified Loyalty discount & points earning (zero client-side price trust!)
        loyalty_cust: Customer | None = None
        discount_amount = Decimal("0.00")
        loyalty_applied = False
        loyalty_tier: str | None = None
        points_earned = 0

        if payload.loyalty_identifier and payload.loyalty_identifier.strip():
            ident = payload.loyalty_identifier.strip()
            loyalty_cust = await _find_customer_by_identifier(db, ident)
            if loyalty_cust is None and payload.join_loyalty:
                is_email = "@" in ident
                loyalty_cust = Customer(
                    organization_id=org.id,
                    branch_id=branch_id,
                    full_name=(payload.customer_name or "Client Fidèle").strip()[:160],
                    email=ident.lower() if is_email else None,
                    phone_number=None if is_email else ident[:40],
                    preferred_locale="fr",
                    marketing_opt_in=False,
                    loyalty_points=0,
                    loyalty_tier="bronze",
                    visits_count=0,
                    total_spent=Decimal("0.00"),
                )
                db.add(loyalty_cust)
                await db.flush()

        if loyalty_cust is not None:
            loyalty_applied = True
            loyalty_tier = loyalty_cust.loyalty_tier
            loyalty_disc_pct = _loyalty_discount_pct(loyalty_cust.loyalty_tier)
        else:
            loyalty_disc_pct = 0

        # Server-verified active café offers (automatic public promos or explicit promo code).
        # Non-cumulative best-discount rule: the highest eligible single discount applies.
        hours_st = get_cafe_hours_status(org.opening_hours, org.timezone)
        active_offers = await _load_active_offers(
            db, org=org, today_iso=hours_st.local_now.date().isoformat()
        )
        offer_name, offer_disc_pct = _resolve_public_order_offer(
            active_offers,
            promo_code=payload.promo_code,
            loyalty_cust=loyalty_cust,
            last_visit_at=await _last_visit_at(db, loyalty_cust),
        )

        applied_offer_name: str | None = None
        if offer_disc_pct > loyalty_disc_pct:
            applied_discount_percent = min(100, offer_disc_pct)
            applied_offer_name = offer_name
        else:
            applied_discount_percent = min(100, loyalty_disc_pct)

        if applied_discount_percent > 0:
            discount_amount = _quantize(
                menu_total * Decimal(applied_discount_percent) / Decimal("100")
            )

        total_amount = max(Decimal("0.00"), menu_total - discount_amount)
        net_amount, tax_amount = split_tax_inclusive(total_amount, org.tax_rate_percent)

        notes_combined = (payload.customer_notes or "").strip()
        tags: list[str] = []
        if applied_offer_name and applied_discount_percent > 0:
            tags.append(
                f"[Offre {applied_offer_name} -{applied_discount_percent}% "
                f"(-{discount_amount} {org.currency})]"
            )
        if loyalty_applied and loyalty_tier:
            loyalty_tag_amt = (
                f" -{discount_amount} {org.currency}"
                if (not applied_offer_name and discount_amount > 0)
                else ""
            )
            tags.append(f"[Fidélité {loyalty_tier.upper()}{loyalty_tag_amt}]")
        if tags:
            notes_combined = f"{' '.join(tags)} {notes_combined}".strip()[:500]

        order = Order(
            organization_id=org.id,
            branch_id=branch_id,
            table_id=table_id,
            qr_code_id=qr_id,
            order_number=_generate_order_number(),
            order_mode=order_mode,
            source="qr_menu",
            status="pending",
            payment_method=payload.payment_method,
            payment_status="unpaid",
            customer_name=(
                payload.customer_name
                or (loyalty_cust.full_name if loyalty_cust else None)
            ),
            customer_notes=notes_combined or None,
            subtotal_amount=net_amount,
            tax_amount=tax_amount,
            total_amount=total_amount,
            currency=org.currency,
            tracking_token_hash=hash_token(tracking_token),
            items=items,
        )
        db.add(order)

        if table_id is not None and order_mode == "dine_in":
            tbl = (
                await db.execute(select(CafeTable).where(CafeTable.id == table_id))
            ).scalar_one_or_none()
            if tbl is not None and tbl.status == "available":
                tbl.status = "occupied"

        await db.flush()

        # Points are only credited once the order is paid, so unpaid or fake orders earn nothing.
        if loyalty_cust is not None:
            points_earned = points_for_total(total_amount)
            reserve_loyalty(db, order, loyalty_cust)
            await db.flush()
        await record_audit_event(
            db,
            action="order.qr_placed",
            resource_type="order",
            resource_id=str(order.id),
            organization_id=org.id,
            branch_id=branch_id,
            ip_address=ip_address,
            user_agent=user_agent,
            details={
                "order_number": order.order_number,
                "table_number": table_number,
                "total": str(order.total_amount),
                "loyalty_applied": loyalty_applied,
                "applied_offer_name": applied_offer_name,
                "applied_discount_percent": applied_discount_percent,
            },
        )

        await emit_business_event(
            db,
            organization_id=org.id,
            trigger_type="new_order",
            idempotency_key=f"qr_order:{order.id.hex[:16]}",
            trigger_payload={
                "order_id": str(order.id),
                "order_number": order.order_number,
                "table_number": table_number,
                "amount": str(order.total_amount),
                "source": "qr_menu",
                "severity": "info",
            },
            branch_id=branch_id,
        )

        return PublicOrderCreatedResponse(
            order_number=order.order_number,
            status=order.status,
            order_mode=order.order_mode,
            table_number=table_number,
            subtotal_amount=order.subtotal_amount,
            discount_amount=discount_amount,
            applied_offer_name=applied_offer_name,
            applied_discount_percent=applied_discount_percent,
            tax_amount=order.tax_amount,
            total_amount=order.total_amount,
            currency=order.currency,
            tracking_token=tracking_token,
            loyalty_applied=loyalty_applied,
            loyalty_tier=loyalty_tier,
            points_earned=points_earned,
            items=[OrderItemResponse.model_validate(it) for it in order.items],
            created_at=order.created_at,
        )


async def track_public_order(tracking_token: str) -> PublicOrderTrackingResponse:
    """Return status of a single order via its opaque tracking token (zero PII exposed)."""
    digest = hash_token(tracking_token.strip())
    async with db_session() as db:
        await db.execute(
            text("SELECT set_config('app.order_tracking_token_hash', :h, true)"),
            {"h": digest},
        )
        order = (
            await db.execute(select(Order).where(Order.tracking_token_hash == digest))
        ).scalar_one_or_none()
        if order is None:
            raise AppError(
                code="order_not_found",
                title="Order Not Found",
                detail="No order matches this tracking token.",
                status_code=404,
            )
        await apply_rls_context(db, organization_id=order.organization_id)
        items = (
            (await db.execute(select(OrderItem).where(OrderItem.order_id == order.id)))
            .scalars()
            .all()
        )
        tbl_num: str | None = None
        if order.table_id is not None:
            tbl = (
                await db.execute(select(CafeTable).where(CafeTable.id == order.table_id))
            ).scalar_one_or_none()
            if tbl is not None:
                tbl_num = tbl.table_number
        return PublicOrderTrackingResponse(
            order_number=order.order_number,
            status=order.status,
            order_mode=order.order_mode,
            table_number=tbl_num,
            payment_status=order.payment_status,
            subtotal_amount=order.subtotal_amount,
            tax_amount=order.tax_amount,
            total_amount=order.total_amount,
            currency=order.currency,
            items=[OrderItemResponse.model_validate(it) for it in items],
            created_at=order.created_at,
            updated_at=order.updated_at,
        )


async def create_public_reservation(
    org_slug: str,
    payload: PublicReservationCreateRequest,
) -> PublicReservationConfirmedResponse:
    """Submit a customer reservation for an active cafe's primary branch without leaking PII."""
    code = f"RES-{secrets.token_hex(3).upper()}"
    async with db_session() as db:
        await db.execute(
            text("SELECT set_config('app.public_org_slug', :slug, true)"),
            {"slug": org_slug.strip().lower()},
        )
        org = (
            await db.execute(
                select(Organization).where(
                    Organization.slug == org_slug.strip().lower(),
                    Organization.status == "active",
                )
            )
        ).scalar_one_or_none()
        if org is None:
            raise AppError(
                code="cafe_not_found",
                title="Cafe Not Found",
                detail="No active cafe matches this URL.",
                status_code=404,
            )
        await apply_rls_context(db, organization_id=org.id)
        primary_branch = (
            await db.execute(
                select(Branch)
                .where(Branch.is_active.is_(True))
                .order_by(Branch.is_primary.desc(), Branch.created_at.asc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if primary_branch is None:
            raise AppError(
                code="no_active_branch",
                title="Reservations Unavailable",
                detail="This cafe has no active branch accepting reservations.",
                status_code=400,
            )
        ensure_bookable_time(org, payload.reserved_for)
        await ensure_seats_left(
            db,
            branch_id=primary_branch.id,
            party_size=payload.party_size,
            reserved_for=payload.reserved_for,
        )
        res = Reservation(
            organization_id=org.id,
            branch_id=primary_branch.id,
            customer_name=payload.customer_name.strip(),
            customer_phone=payload.customer_phone,
            customer_email=str(payload.customer_email).lower() if payload.customer_email else None,
            party_size=payload.party_size,
            reserved_for=payload.reserved_for,
            status="pending",
            is_waitlist=False,
            special_requests=payload.special_requests,
            confirmation_code=code,
        )
        db.add(res)
        await db.flush()
        await _emit_new_reservation(db, res)
        return PublicReservationConfirmedResponse(
            confirmation_code=res.confirmation_code,
            status=res.status,
            party_size=res.party_size,
            reserved_for=res.reserved_for,
        )


# ---------------------------------------------------------------------------
# Universal POS Connector (Webhook + CSV/Z-Caisse + Auto Stock Deduction)
# ---------------------------------------------------------------------------

VALID_POS_PROVIDERS: frozenset[str] = frozenset(
    {
        "loyverse",
        "square",
        "sumup",
        "lightspeed",
        "zelty",
        "odoo_pos",
        "caisse_maroc",
        "generic_webhook",
    }
)


def _get_pos_cfg(org: Organization) -> dict[str, Any]:
    prefs = org.business_preferences if isinstance(org.business_preferences, dict) else {}
    raw_cfg = prefs.get("pos_connector")
    return dict(raw_cfg) if isinstance(raw_cfg, dict) else {}


def _build_pos_status(
    org: Organization, *, secret_once: str | None = None
) -> PosConnectorStatusResponse:
    cfg = _get_pos_cfg(org)

    prov_raw = str(cfg.get("provider", "loyverse"))
    provider: PosProviderKey = (
        cast(PosProviderKey, prov_raw) if prov_raw in VALID_POS_PROVIDERS else "loyverse"
    )
    branch_raw = cfg.get("branch_id")
    branch_uuid: uuid.UUID | None = None
    if isinstance(branch_raw, str):
        try:
            branch_uuid = uuid.UUID(branch_raw)
        except ValueError:
            branch_uuid = None

    last_sync_raw = cfg.get("last_sync_at")
    last_sync: datetime | None = None
    if isinstance(last_sync_raw, str):
        try:
            last_sync = datetime.fromisoformat(last_sync_raw)
        except ValueError:
            last_sync = None

    prefix = cfg.get("webhook_secret_prefix")
    synced_raw = cfg.get("synced_orders_count", 0)
    synced_cnt = int(synced_raw) if isinstance(synced_raw, int) else 0

    return PosConnectorStatusResponse(
        connected=bool(cfg.get("webhook_secret_hash")),
        provider=provider,
        branch_id=branch_uuid,
        organization_slug=org.slug,
        webhook_url=(
            f"https://caffea-ma.vercel.app/api/v1/operations/pos-connector/webhook/{org.slug}"
        ),
        webhook_secret_prefix=str(prefix) if isinstance(prefix, str) else None,
        webhook_secret_once=secret_once,
        auto_deduct_stock=bool(cfg.get("auto_deduct_stock", True)),
        last_sync_at=last_sync,
        synced_orders_count=synced_cnt,
    )


async def get_pos_connector_status(principal: AuthPrincipal) -> PosConnectorStatusResponse:
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one_or_none()
        if org is None:
            raise AppError(
                code="org_not_found",
                title="Organization Not Found",
                detail="Active organization could not be loaded.",
                status_code=404,
            )
        return _build_pos_status(org)


async def configure_pos_connector(
    payload: PosConnectorConfigureRequest, *, principal: AuthPrincipal
) -> PosConnectorStatusResponse:
    assert principal.organization_id is not None
    _ensure_branch_scope(principal, payload.branch_id)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one_or_none()
        if org is None:
            raise AppError(
                code="org_not_found",
                title="Organization Not Found",
                detail="Active organization could not be loaded.",
                status_code=404,
            )
        prefs: dict[str, Any] = dict(org.business_preferences)
        cfg = _get_pos_cfg(org)

        secret_once: str | None = None
        if payload.rotate_secret or not cfg.get("webhook_secret_hash"):
            raw_secret = f"pos_{generate_opaque_token(24)}"
            cfg["webhook_secret_hash"] = hash_token(raw_secret)
            cfg["webhook_secret_prefix"] = raw_secret[:12]
            secret_once = raw_secret

        cfg["provider"] = payload.provider
        cfg["branch_id"] = str(payload.branch_id)
        cfg["auto_deduct_stock"] = payload.auto_deduct_stock
        prefs["pos_connector"] = cfg
        org.business_preferences = prefs
        await db.flush()

        await record_audit_event(
            db,
            action="operations.pos_connector_configured",
            resource_type="organization",
            resource_id=str(org.id),
            organization_id=principal.organization_id,
            branch_id=payload.branch_id,
            actor_user_id=principal.user_id,
            details={
                "provider": payload.provider,
                "auto_deduct_stock": payload.auto_deduct_stock,
                "secret_rotated": bool(secret_once),
            },
        )
        return _build_pos_status(org, secret_once=secret_once)


async def _persist_pos_ticket(
    db: AsyncSession,
    *,
    org: Organization,
    branch_id: uuid.UUID,
    payload: PosTicketIngestRequest,
    auto_deduct_stock: bool,
    actor_user_id: uuid.UUID | None,
) -> PosTicketIngestResponse:
    now = datetime.now(UTC)
    table_id: uuid.UUID | None = None
    if payload.table_number:
        tbl = (
            await db.execute(
                select(CafeTable)
                .where(
                    CafeTable.branch_id == branch_id,
                    CafeTable.table_number == payload.table_number.strip(),
                    CafeTable.is_active.is_(True),
                )
                .limit(1)
            )
        ).scalar_one_or_none()
        if tbl is not None:
            table_id = tbl.id
            if payload.status in ("pending", "preparing", "ready") and tbl.status == "available":
                tbl.status = "occupied"

    products = list((await db.execute(select(Product))).scalars().all())
    prod_by_name = {p.name.strip().lower(): p for p in products}

    subtotal = Decimal("0.00")
    order_items: list[OrderItem] = []

    for line in payload.items:
        matched_prod = prod_by_name.get(line.name.strip().lower())
        unit_price = line.unit_price
        if unit_price is None and line.line_total is not None:
            unit_price = line.line_total / Decimal(line.quantity)
        if unit_price is None and matched_prod is not None:
            unit_price = matched_prod.price
        if unit_price is None:
            raise AppError(
                code="pos_price_missing",
                title="POS Price Missing",
                detail=f"'{line.name.strip()}' has no price and is not in the menu.",
                status_code=422,
            )
        line_total = _quantize(
            line.line_total
            if line.unit_price is None and line.line_total is not None
            else unit_price * Decimal(line.quantity)
        )
        subtotal += line_total
        order_items.append(
            OrderItem(
                organization_id=org.id,
                product_id=matched_prod.id if matched_prod else None,
                product_name_snapshot=line.name.strip()[:160],
                unit_price=_quantize(unit_price),
                quantity=line.quantity,
                selected_options=[],
                line_total=line_total,
            )
        )

    # Register tickets carry shelf prices, tax included, exactly like the digital menu.
    total_amount = _quantize(subtotal)
    net_amount, tax_amount = split_tax_inclusive(total_amount, org.tax_rate_percent)

    order_num = (
        payload.external_order_id.strip()[:40]
        if payload.external_order_id and payload.external_order_id.strip()
        else f"POS-{now.strftime('%H%M')}-{secrets.token_hex(2).upper()}"
    )

    # Idempotency guard: if this external POS receipt was already synced, return it cleanly
    existing_ord = (
        await db.execute(
            select(Order)
            .options(selectinload(Order.items))
            .where(Order.order_number == order_num)
        )
    ).scalar_one_or_none()
    if existing_ord is not None:
        return PosTicketIngestResponse(
            order_id=existing_ord.id,
            order_number=existing_ord.order_number,
            status=existing_ord.status,
            items_count=len(existing_ord.items),
            stock_items_updated=0,
            total_amount=existing_ord.total_amount,
            currency=existing_ord.currency,
            already_imported=True,
        )

    order = Order(
        organization_id=org.id,
        branch_id=branch_id,
        table_id=table_id,
        order_number=order_num,
        order_mode="dine_in" if table_id else "takeaway",
        source="pos",
        status=payload.status,
        payment_method="cash",
        payment_status="paid" if payload.status in ("served", "completed") else "unpaid",
        customer_name=payload.customer_name,
        subtotal_amount=net_amount,
        tax_amount=tax_amount,
        total_amount=total_amount,
        currency=payload.currency.upper(),
        tracking_token_hash=hash_token(generate_opaque_token(24)),
        items=order_items,
    )
    db.add(order)
    await db.flush()

    stock_updated = 0
    if auto_deduct_stock:
        stock_updated = await deduct_order_stock(
            db,
            order,
            order_items,
            reference_type="pos_order",
            reason=f"Synchro POS {order.order_number}",
            actor_user_id=actor_user_id,
        )

    prefs: dict[str, Any] = dict(org.business_preferences)
    cfg = _get_pos_cfg(org)
    cfg["last_sync_at"] = now.isoformat()
    prev_cnt = cfg.get("synced_orders_count", 0)
    cfg["synced_orders_count"] = (prev_cnt if isinstance(prev_cnt, int) else 0) + 1
    prefs["pos_connector"] = cfg
    org.business_preferences = prefs
    await db.flush()

    await emit_business_event(
        db,
        organization_id=org.id,
        branch_id=branch_id,
        actor_user_id=actor_user_id,
        trigger_type="new_order",
        idempotency_key=f"pos_sync:{order.id}",
        trigger_payload={
            "order_id": str(order.id),
            "order_number": order.order_number,
            "amount": str(order.total_amount),
            "source": "pos",
            "table_number": payload.table_number,
            "severity": "info",
        },
    )

    return PosTicketIngestResponse(
        order_id=order.id,
        order_number=order.order_number,
        status=order.status,
        items_count=len(order_items),
        stock_items_updated=stock_updated,
        total_amount=order.total_amount,
        currency=order.currency,
    )


async def _resolve_pos_branch_id(db: AsyncSession, org: Organization) -> uuid.UUID:
    cfg = _get_pos_cfg(org)
    raw_bid = cfg.get("branch_id")
    if isinstance(raw_bid, str):
        with contextlib.suppress(ValueError):
            return uuid.UUID(raw_bid)
    br = (
        await db.execute(
            select(Branch)
            .where(Branch.is_active.is_(True))
            .order_by(Branch.is_primary.desc(), Branch.created_at.asc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if br is None:
        raise AppError(
            code="no_active_branch",
            title="No Active Branch",
            detail="Create an active branch before syncing POS orders.",
            status_code=400,
        )
    return br.id


async def ingest_pos_ticket_authenticated(
    payload: PosTicketIngestRequest, *, principal: AuthPrincipal
) -> PosTicketIngestResponse:
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one_or_none()
        if org is None:
            raise AppError(
                code="org_not_found",
                title="Organization Not Found",
                detail="Active organization could not be loaded.",
                status_code=404,
            )
        branch_id = await _resolve_pos_branch_id(db, org)
        cfg = _get_pos_cfg(org)
        auto_deduct = bool(cfg.get("auto_deduct_stock", True))
        return await _persist_pos_ticket(
            db,
            org=org,
            branch_id=branch_id,
            payload=payload,
            auto_deduct_stock=auto_deduct,
            actor_user_id=principal.user_id,
        )


MAX_POS_IMPORT_TICKETS = 100


def _pos_quantity(raw: Any) -> int:
    try:
        return max(1, int(float(raw or 1)))
    except (ValueError, TypeError, OverflowError):
        return 1


def _pos_amount(raw: Any) -> Decimal | None:
    """Amount sent by a till, or None when missing or unreadable (never a made-up zero)."""
    if raw is None or isinstance(raw, bool):
        return None
    try:
        amount = Decimal(str(raw).strip())
    except InvalidOperation:
        return None
    return max(Decimal("0.00"), amount) if amount.is_finite() else None


def _square_amount(money: Any) -> Decimal | None:
    cents = _pos_amount(money.get("amount")) if isinstance(money, dict) else None
    return None if cents is None else cents / Decimal("100")


def _dict_rows(raw: Any) -> list[dict[str, Any]]:
    return [row for row in raw if isinstance(row, dict)] if isinstance(raw, list) else []


def _normalize_external_pos_payload(
    raw: dict[str, Any], *, default_currency: str
) -> list[PosTicketIngestRequest]:
    """Normalize real-world POS webhooks (Loyverse, Square, Odoo, Zelty, Lightspeed, SumUp).

    Returns one ticket per sale. An empty list means the call held only refunds or cancelled
    receipts, which are not sales.
    """
    # 1. Loyverse receipt webhook: {"receipts": [{receipt_number, line_items, ...}]}
    receipts = _dict_rows(raw.get("receipts"))
    if receipts:
        sales = [
            rec
            for rec in receipts
            if str(rec.get("receipt_type") or "SALE").strip().upper() != "REFUND"
            and not rec.get("cancelled_at")
        ]
        if not sales:
            return []
        tickets: list[PosTicketIngestRequest] = []
        for rec in sales:
            items: list[PosTicketLineItem] = []
            for ln in _dict_rows(rec.get("line_items")):
                name = str(ln.get("item_name") or ln.get("name") or "").strip()
                if not name:
                    continue
                items.append(
                    PosTicketLineItem(
                        name=name[:160],
                        quantity=_pos_quantity(ln.get("quantity")),
                        unit_price=_pos_amount(ln.get("price")),
                        line_total=(
                            _pos_amount(ln.get("total_money")) if ln.get("price") is None else None
                        ),
                    )
                )
            if items:
                tickets.append(
                    PosTicketIngestRequest(
                        external_order_id=(
                            str(rec.get("receipt_number") or rec.get("id") or "").strip() or None
                        ),
                        table_number=str(rec.get("dining_option") or "").strip() or None,
                        status="completed",
                        currency=default_currency,
                        items=items,
                    )
                )
        if tickets:
            return tickets

    # 2. Square webhook: {"data": {"object": {"order_created"|"order": {...}}}}
    data_obj = raw.get("data")
    if isinstance(data_obj, dict) and isinstance(data_obj.get("object"), dict):
        obj = data_obj["object"]
        sq_order = obj.get("order") or obj.get("order_created") or obj
        if isinstance(sq_order, dict):
            ext_id = str(sq_order.get("order_id") or sq_order.get("id") or "").strip() or None
            items = []
            for ln in _dict_rows(sq_order.get("line_items")):
                unit_price = _square_amount(ln.get("base_price_money"))
                items.append(
                    PosTicketLineItem(
                        name=str(ln.get("name") or "Article POS").strip()[:160],
                        quantity=_pos_quantity(ln.get("quantity")),
                        unit_price=unit_price,
                        line_total=(
                            _square_amount(ln.get("total_money")) if unit_price is None else None
                        ),
                    )
                )
            if items:
                return [
                    PosTicketIngestRequest(
                        external_order_id=ext_id,
                        status="completed",
                        currency=default_currency,
                        items=items,
                    )
                ]

    # 3. Generic / Odoo POS / Zelty / Lightspeed / SumUp / CAFFÉA native JSON
    raw_items = (
        raw.get("items")
        or raw.get("line_items")
        or raw.get("lines")
        or raw.get("order_lines")
        or []
    )
    norm_items: list[PosTicketLineItem] = []
    if isinstance(raw_items, list):
        for ln in raw_items:
            if not isinstance(ln, dict):
                continue
            name = str(
                ln.get("name")
                or ln.get("item_name")
                or ln.get("product_name")
                or ln.get("designation")
                or ln.get("label")
                or ""
            ).strip()
            if not name:
                continue
            qty = _pos_quantity(ln.get("quantity") or ln.get("qty") or ln.get("qte"))
            raw_p = (
                ln.get("unit_price")
                if ln.get("unit_price") is not None
                else (
                    ln.get("price_unit")
                    if ln.get("price_unit") is not None
                    else (ln.get("price") if ln.get("price") is not None else ln.get("amount"))
                )
            )
            norm_items.append(
                PosTicketLineItem(name=name[:160], quantity=qty, unit_price=_pos_amount(raw_p))
            )

    if not norm_items:
        raise AppError(
            code="pos_items_missing",
            title="POS Items Missing",
            detail=(
                "Le webhook POS doit contenir au moins un article dans "
                "items / line_items / lines."
            ),
            status_code=422,
        )

    ext_order = str(
        raw.get("external_order_id")
        or raw.get("order_number")
        or raw.get("receipt_number")
        or raw.get("ticket")
        or raw.get("id")
        or ""
    ).strip() or None
    tbl = str(raw.get("table_number") or raw.get("table") or "").strip() or None
    cust = str(raw.get("customer_name") or raw.get("customer") or "").strip() or None
    raw_status = str(raw.get("status") or "completed").strip().lower()
    valid_st: dict[str, Any] = {
        "pending": "pending",
        "preparing": "preparing",
        "ready": "ready",
        "served": "served",
        "completed": "completed",
        "paid": "completed",
        "closed": "completed",
    }
    return [
        PosTicketIngestRequest(
            external_order_id=ext_order,
            table_number=tbl,
            customer_name=cust,
            status=valid_st.get(raw_status, "completed"),
            currency=str(raw.get("currency") or default_currency).upper()[:3],
            items=norm_items,
        )
    ]


async def ingest_pos_webhook_raw(
    org_slug: str,
    raw_payload: dict[str, Any],
    *,
    raw_webhook_secret: str | None,
) -> PosTicketIngestResponse | PosWebhookIgnoredResponse:
    if not raw_webhook_secret or not raw_webhook_secret.strip():
        raise UnauthorizedError(
            "Clé secrète POS manquante (header X-POS-Webhook-Secret ou ?secret=)."
        )

    async with db_session() as db:
        await db.execute(
            text("SELECT set_config('app.public_org_slug', :slug, true)"),
            {"slug": org_slug.strip().lower()},
        )
        org = (
            await db.execute(
                select(Organization).where(
                    Organization.slug == org_slug.strip().lower(),
                    Organization.status == "active",
                )
            )
        ).scalar_one_or_none()
        if org is None:
            raise UnauthorizedError("Invalid organization or POS webhook secret.")

        cfg = _get_pos_cfg(org)
        stored_hash = cfg.get("webhook_secret_hash")
        provided_hash = hash_token(raw_webhook_secret.strip())
        if not isinstance(stored_hash, str) or not secrets.compare_digest(
            stored_hash, provided_hash
        ):
            raise UnauthorizedError("Invalid POS webhook secret.")

        await apply_rls_context(db, organization_id=org.id)
        branch_id = await _resolve_pos_branch_id(db, org)
        auto_deduct = bool(cfg.get("auto_deduct_stock", True))
        tickets = _normalize_external_pos_payload(raw_payload, default_currency=org.currency)
        # One transaction for the whole call: a refused ticket leaves nothing half-recorded.
        results = [
            await _persist_pos_ticket(
                db,
                org=org,
                branch_id=branch_id,
                payload=ticket,
                auto_deduct_stock=auto_deduct,
                actor_user_id=None,
            )
            for ticket in tickets
        ]
        return results[0] if results else PosWebhookIgnoredResponse()


async def import_pos_orders_csv(
    csv_bytes: bytes, *, principal: AuthPrincipal, filename: str | None = None
) -> PosCsvImportResponse:
    """Import POS/Z-Caisse CSV (,/;/tab) or Excel (.xlsx) with smart column mapping."""
    assert principal.organization_id is not None
    ext = (filename or "").rsplit(".", 1)[-1].lower() if filename and "." in filename else ""
    decoded = ""
    if len(csv_bytes) >= 4 and csv_bytes[:4] == b"PK\x03\x04" and ext in {"xlsx", "ods"}:
        from app.services.menu_ai_import_service import _extract_xlsx_text

        pipe_lines = _extract_xlsx_text(csv_bytes)
        decoded = "\n".join(ln.replace(" | ", ";") for ln in pipe_lines.splitlines())
    else:
        for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                decoded = csv_bytes.decode(enc)
                break
            except UnicodeDecodeError:
                continue
    if not decoded.strip():
        raise AppError(
            code="invalid_csv_encoding",
            title="Fichier caisse vide",
            detail="Importez un export CSV (séparateur virgule ou point-virgule) ou Excel (.xlsx).",
            status_code=400,
        )

    first_line = decoded.splitlines()[0] if decoded.splitlines() else ""
    delim = ";" if first_line.count(";") > first_line.count(",") else (
        "\t" if first_line.count("\t") > first_line.count(",") else ","
    )
    reader = csv.DictReader(io.StringIO(decoded), delimiter=delim)
    grouped: dict[str, tuple[str | None, list[PosTicketLineItem]]] = {}
    skipped = 0
    # Rows without a ticket number are named after the file content, so another day's file is
    # never mistaken for this one while sending the same file twice still counts once.
    file_ref = hashlib.sha256(decoded.encode("utf-8")).hexdigest()[:12].upper()
    for idx, raw_row in enumerate(reader, start=1):
        row: dict[str, str] = {
            (k or "").strip().lower(): str(v or "").strip() for k, v in raw_row.items()
        }
        item_name = (
            row.get("item_name")
            or row.get("produit")
            or row.get("article")
            or row.get("designation")
            or row.get("désignation")
            or row.get("libelle")
            or row.get("libellé")
            or row.get("name")
            or ""
        )
        if not item_name:
            skipped += 1
            continue
        order_ref = (
            row.get("order_number")
            or row.get("ticket")
            or row.get("n°")
            or row.get("num_ticket")
            or row.get("receipt")
            or f"Z-{file_ref}-{idx:04d}"
        )
        tbl_num = row.get("table_number") or row.get("table") or row.get("zone") or None
        try:
            qty_raw = (
                row.get("quantity")
                or row.get("qty")
                or row.get("qte")
                or row.get("qté")
                or row.get("quantite")
                or row.get("quantité")
                or "1"
            )
            qty = max(1, int(float(qty_raw.replace(",", "."))))
            # A row without a readable price is skipped: a sale amount is never guessed.
            price_raw = (
                row.get("unit_price")
                or row.get("prix_unitaire")
                or row.get("prix")
                or row.get("price")
                or ""
            )
            # "montant" and "total" are the amount of the whole line, not of one item.
            is_line_total = not price_raw
            if is_line_total:
                price_raw = row.get("montant") or row.get("total") or ""
            price_raw = re.sub(r"\s*(?:mad|dh|dhs|eur|€|\$)$", "", price_raw, flags=re.IGNORECASE)
            price_str = price_raw.replace(",", ".").strip()
            amount = Decimal(price_str)
            if not amount.is_finite() or amount < 0:
                raise ValueError("unusable price")
        except (ValueError, InvalidOperation):
            skipped += 1
            continue
        if order_ref not in grouped:
            grouped[order_ref] = (tbl_num, [])
        grouped[order_ref][1].append(
            PosTicketLineItem(
                name=item_name[:160],
                quantity=qty,
                unit_price=None if is_line_total else amount,
                line_total=amount if is_line_total else None,
            )
        )

    # Refused as a whole: importing only the first tickets would silently lose the other sales.
    if len(grouped) > MAX_POS_IMPORT_TICKETS:
        raise AppError(
            code="pos_import_too_many_tickets",
            title="Too Many POS Tickets",
            detail=(
                f"Ce fichier contient {len(grouped)} tickets, le maximum est "
                f"{MAX_POS_IMPORT_TICKETS}. Découpez-le en plusieurs fichiers."
            ),
            status_code=422,
        )

    orders_imported = 0
    already_imported = 0
    items_imported = 0
    stock_updated_total = 0

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one_or_none()
        if org is None:
            raise AppError(
                code="org_not_found",
                title="Organization Not Found",
                detail="Active organization could not be loaded.",
                status_code=404,
            )
        branch_id = await _resolve_pos_branch_id(db, org)
        cfg = _get_pos_cfg(org)
        auto_deduct = bool(cfg.get("auto_deduct_stock", True))

        for order_ref, (tbl_num, line_items) in grouped.items():
            res = await _persist_pos_ticket(
                db,
                org=org,
                branch_id=branch_id,
                payload=PosTicketIngestRequest(
                    external_order_id=order_ref,
                    table_number=tbl_num,
                    status="completed",
                    currency=org.currency,
                    items=line_items,
                ),
                auto_deduct_stock=auto_deduct,
                actor_user_id=principal.user_id,
            )
            if res.already_imported:
                already_imported += 1
                continue
            orders_imported += 1
            items_imported += res.items_count
            stock_updated_total += res.stock_items_updated

    return PosCsvImportResponse(
        orders_imported=orders_imported,
        orders_already_imported=already_imported,
        items_imported=items_imported,
        stock_items_updated=stock_updated_total,
        skipped_rows=skipped,
    )
