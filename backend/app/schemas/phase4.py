"""Pydantic v2 schemas for Phase 4 cafe operations (menu, products, QR orders, tables, bookings)."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

TableStatus = Literal["available", "occupied", "reserved", "needs_cleaning", "out_of_service"]
OrderMode = Literal["dine_in", "takeaway", "delivery"]
OrderStatus = Literal[
    "pending", "confirmed", "preparing", "ready", "served", "completed", "cancelled"
]
PaymentMethod = Literal["pay_at_counter", "card_terminal", "online_pending"]
PaymentStatus = Literal["unpaid", "paid", "refunded"]
ReservationStatus = Literal[
    "pending", "confirmed", "seated", "completed", "cancelled", "no_show", "waitlist"
]


class PriceModifier(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    price_delta: Decimal = Field(default=Decimal("0.00"), ge=Decimal("-500"), le=Decimal("5000"))


class CategoryCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=400)
    display_order: int = Field(default=0, ge=0, le=9999)


class CategoryUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=400)
    display_order: int | None = Field(default=None, ge=0, le=9999)
    is_active: bool | None = None


class CategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    slug: str
    description: str | None
    display_order: int
    is_active: bool


class ProductCreateRequest(BaseModel):
    sku: str = Field(min_length=2, max_length=48, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=160)
    category_id: uuid.UUID | None = None
    description: str | None = Field(default=None, max_length=1000)
    price: Decimal = Field(ge=Decimal("0.00"), le=Decimal("100000.00"))
    currency: str = Field(default="MAD", min_length=3, max_length=3)
    image_url: str | None = Field(default=None, max_length=512)
    ingredients: list[str] = Field(default_factory=list)
    allergens: list[str] = Field(default_factory=list)
    variants: list[PriceModifier] = Field(default_factory=list)
    options: list[PriceModifier] = Field(default_factory=list)
    preparation_notes: str | None = Field(default=None, max_length=400)
    promotion_label: str | None = Field(default=None, max_length=80)
    promotion_price: Decimal | None = Field(default=None, ge=Decimal("0.00"))
    is_available: bool = True
    branch_availability: dict[str, bool] = Field(default_factory=dict)
    display_order: int = Field(default=0, ge=0, le=9999)


class ProductUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    category_id: uuid.UUID | None = None
    description: str | None = Field(default=None, max_length=1000)
    price: Decimal | None = Field(default=None, ge=Decimal("0.00"), le=Decimal("100000.00"))
    image_url: str | None = Field(default=None, max_length=512)
    ingredients: list[str] | None = None
    allergens: list[str] | None = None
    variants: list[PriceModifier] | None = None
    options: list[PriceModifier] | None = None
    preparation_notes: str | None = Field(default=None, max_length=400)
    promotion_label: str | None = Field(default=None, max_length=80)
    promotion_price: Decimal | None = Field(default=None, ge=Decimal("0.00"))
    is_available: bool | None = None
    branch_availability: dict[str, bool] | None = None
    display_order: int | None = Field(default=None, ge=0, le=9999)


class ProductResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    category_id: uuid.UUID | None
    sku: str
    name: str
    description: str | None
    price: Decimal
    currency: str
    image_url: str | None
    ingredients: list[str]
    allergens: list[str]
    variants: list[dict[str, object]]
    options: list[dict[str, object]]
    preparation_notes: str | None
    promotion_label: str | None
    promotion_price: Decimal | None
    is_available: bool
    branch_availability: dict[str, bool]
    display_order: int


class CsvImportErrorRow(BaseModel):
    row_number: int
    sku: str | None = None
    error: str


class CsvProductImportResponse(BaseModel):
    created_count: int
    updated_count: int
    error_count: int
    errors: list[CsvImportErrorRow]


class TableCreateRequest(BaseModel):
    branch_id: uuid.UUID
    table_number: str = Field(min_length=1, max_length=32)
    capacity: int = Field(default=2, ge=1, le=50)
    zone: str = Field(default="Main Hall", min_length=1, max_length=64)
    pos_x: int = Field(default=0, ge=0, le=2000)
    pos_y: int = Field(default=0, ge=0, le=2000)
    notes: str | None = Field(default=None, max_length=400)


class TableUpdateRequest(BaseModel):
    table_number: str | None = Field(default=None, min_length=1, max_length=32)
    capacity: int | None = Field(default=None, ge=1, le=50)
    zone: str | None = Field(default=None, min_length=1, max_length=64)
    status: TableStatus | None = None
    pos_x: int | None = Field(default=None, ge=0, le=2000)
    pos_y: int | None = Field(default=None, ge=0, le=2000)
    notes: str | None = Field(default=None, max_length=400)
    is_active: bool | None = None


class TableResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    table_number: str
    capacity: int
    zone: str
    status: str
    pos_x: int
    pos_y: int
    notes: str | None
    is_active: bool


class QRCodeCreateRequest(BaseModel):
    branch_id: uuid.UUID
    table_id: uuid.UUID | None = None
    label: str = Field(min_length=2, max_length=120)
    order_mode: OrderMode = "dine_in"


class QRCodeUpdateRequest(BaseModel):
    label: str | None = Field(default=None, min_length=2, max_length=120)
    is_active: bool | None = None


class QRCodeBatchCreateRequest(BaseModel):
    branch_id: uuid.UUID
    include_takeaway: bool = True
    regenerate_existing: bool = False


class QRCodeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    table_id: uuid.UUID | None
    label: str
    order_mode: str
    public_code: str
    is_active: bool
    scan_count: int
    created_at: datetime


class QRCodeBatchCreateResponse(BaseModel):
    created_count: int
    skipped_count: int
    qr_codes: list[QRCodeResponse]


class OrderItemInput(BaseModel):
    product_id: uuid.UUID
    quantity: int = Field(ge=1, le=50)
    selected_variant: str | None = Field(default=None, max_length=80)
    selected_options: list[str] = Field(default_factory=list, max_length=10)
    item_notes: str | None = Field(default=None, max_length=300)


class StaffOrderCreateRequest(BaseModel):
    branch_id: uuid.UUID
    table_id: uuid.UUID | None = None
    order_mode: OrderMode = "dine_in"
    payment_method: PaymentMethod = "pay_at_counter"
    customer_name: str | None = Field(default=None, max_length=120)
    customer_notes: str | None = Field(default=None, max_length=500)
    items: list[OrderItemInput] = Field(min_length=1, max_length=50)


class PublicOrderCreateRequest(BaseModel):
    qr_code: str | None = Field(default=None, min_length=12, max_length=128)
    org_slug: str | None = Field(default=None, min_length=2, max_length=120)
    table_number: str | None = Field(default=None, max_length=32)
    order_mode: OrderMode = "dine_in"
    payment_method: PaymentMethod = "pay_at_counter"
    customer_name: str | None = Field(default=None, max_length=120)
    customer_notes: str | None = Field(default=None, max_length=500)
    loyalty_identifier: str | None = Field(default=None, max_length=160)
    join_loyalty: bool = False
    promo_code: str | None = Field(default=None, max_length=60)
    items: list[OrderItemInput] = Field(min_length=1, max_length=30)


class OrderStatusUpdateRequest(BaseModel):
    status: OrderStatus
    payment_status: PaymentStatus | None = None


class OrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID | None
    product_name_snapshot: str
    unit_price: Decimal
    quantity: int
    selected_variant: str | None
    selected_options: list[str]
    item_notes: str | None
    line_total: Decimal


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    table_id: uuid.UUID | None
    table_number: str | None = None
    order_number: str
    order_mode: str
    source: str
    status: str
    payment_method: str
    payment_status: str
    customer_name: str | None
    customer_notes: str | None
    subtotal_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    currency: str
    items: list[OrderItemResponse]
    created_at: datetime
    updated_at: datetime


class PublicOrderCreatedResponse(BaseModel):
    order_number: str
    status: str
    order_mode: str
    table_number: str | None = None
    subtotal_amount: Decimal
    discount_amount: Decimal = Decimal("0.00")
    applied_offer_name: str | None = None
    applied_discount_percent: int = 0
    tax_amount: Decimal
    total_amount: Decimal
    currency: str
    tracking_token: str
    loyalty_applied: bool = False
    loyalty_tier: str | None = None
    points_earned: int = 0
    new_points_balance: int | None = None
    items: list[OrderItemResponse]
    created_at: datetime


class PublicOrderTrackingResponse(BaseModel):
    """Strictly minimal status view (zero PII or internal IDs exposed)."""

    order_number: str
    status: str
    order_mode: str
    table_number: str | None = None
    payment_status: str
    subtotal_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    currency: str
    items: list[OrderItemResponse]
    created_at: datetime
    updated_at: datetime


class PublicCafeInfo(BaseModel):
    name: str
    slug: str
    logo_url: str | None = None
    description: str | None
    city: str | None
    currency: str
    opening_hours: dict[str, object]
    is_open_now: bool = True
    today_hours_label: str | None = None
    status_label_fr: str | None = None
    qr_code: str | None = None
    qr_label: str | None = None
    order_mode: str | None = None
    table_number: str | None = None
    available_tables: list[str] = Field(default_factory=list)
    loyalty_enabled: bool = True


class PublicLoyaltyLookupRequest(BaseModel):
    identifier: str = Field(min_length=3, max_length=160)


class PublicLoyaltyLookupResponse(BaseModel):
    found: bool
    customer_display_name: str | None = None
    masked_name: str | None = None
    loyalty_tier: str | None = None
    loyalty_points: int = 0
    visits_count: int = 0
    discount_percent: int = 0
    offer_segments: list[str] = Field(default_factory=list)
    perk_label: str | None = None
    benefit_label_fr: str = ""


class PublicOfferSummary(BaseModel):
    id: uuid.UUID
    name: str
    headline: str
    message_body: str
    promo_code: str | None = None
    discount_percent: Decimal | None = None
    target_segment: str = "all_opted_in"
    starts_at: str | None = None
    ends_at: str | None = None
    conditions_note: str | None = None


class PublicMenuResponse(BaseModel):
    cafe: PublicCafeInfo
    categories: list[CategoryResponse]
    products: list[ProductResponse]
    active_offers: list[PublicOfferSummary] = Field(default_factory=list)


class ReservationCreateRequest(BaseModel):
    branch_id: uuid.UUID
    table_id: uuid.UUID | None = None
    customer_name: str = Field(min_length=2, max_length=160)
    customer_phone: str | None = Field(default=None, max_length=40)
    customer_email: EmailStr | None = None
    party_size: int = Field(ge=1, le=50)
    reserved_for: datetime
    is_waitlist: bool = False
    special_requests: str | None = Field(default=None, max_length=500)


class PublicReservationCreateRequest(BaseModel):
    customer_name: str = Field(min_length=2, max_length=160)
    customer_phone: str | None = Field(default=None, max_length=40)
    customer_email: EmailStr | None = None
    party_size: int = Field(ge=1, le=20)
    reserved_for: datetime
    special_requests: str | None = Field(default=None, max_length=500)


class ReservationUpdateRequest(BaseModel):
    table_id: uuid.UUID | None = None
    customer_name: str | None = Field(default=None, min_length=2, max_length=160)
    customer_phone: str | None = Field(default=None, max_length=40)
    status: ReservationStatus | None = None
    party_size: int | None = Field(default=None, ge=1, le=50)
    reserved_for: datetime | None = None
    special_requests: str | None = Field(default=None, max_length=500)


class ReservationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    table_id: uuid.UUID | None
    table_number: str | None = None
    customer_name: str
    customer_phone: str | None
    customer_email: str | None
    party_size: int
    reserved_for: datetime
    status: str
    is_waitlist: bool
    special_requests: str | None
    confirmation_code: str
    created_at: datetime


class PublicReservationConfirmedResponse(BaseModel):
    confirmation_code: str
    status: str
    party_size: int
    reserved_for: datetime


class ReservationLateAlertResponse(BaseModel):
    status: Literal["dispatched"]
    alert_message_fr: str
    telegram_url: str | None = None
    telegram_api_sent: bool = False
    whatsapp_url: str | None = None


# ---------------------------------------------------------------------------
# Universal POS Connector (Webhook + CSV/Z-Caisse Import + Auto Stock Sync)
# ---------------------------------------------------------------------------

PosProviderKey = Literal[
    "loyverse",
    "square",
    "sumup",
    "lightspeed",
    "zelty",
    "odoo_pos",
    "caisse_maroc",
    "generic_webhook",
]


class PosConnectorConfigureRequest(BaseModel):
    provider: PosProviderKey = "loyverse"
    branch_id: uuid.UUID
    auto_deduct_stock: bool = True
    rotate_secret: bool = False


class PosConnectorStatusResponse(BaseModel):
    connected: bool
    provider: PosProviderKey
    branch_id: uuid.UUID | None = None
    organization_slug: str
    webhook_url: str
    webhook_secret_prefix: str | None = None
    webhook_secret_once: str | None = None
    auto_deduct_stock: bool = True
    last_sync_at: datetime | None = None
    synced_orders_count: int = 0


class PosTicketLineItem(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    quantity: int = Field(default=1, ge=1, le=200)
    unit_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    # Set when the till only gives the amount of the whole line: kept exact, never multiplied.
    line_total: Decimal | None = Field(default=None, ge=Decimal("0"))


class PosTicketIngestRequest(BaseModel):
    external_order_id: str | None = Field(default=None, max_length=64)
    table_number: str | None = Field(default=None, max_length=32)
    customer_name: str | None = Field(default=None, max_length=120)
    status: Literal["pending", "preparing", "ready", "served", "completed"] = "preparing"
    currency: str = Field(default="MAD", min_length=3, max_length=3)
    items: list[PosTicketLineItem] = Field(min_length=1, max_length=60)


class PosTicketIngestResponse(BaseModel):
    order_id: uuid.UUID
    order_number: str
    status: str
    items_count: int
    stock_items_updated: int
    total_amount: Decimal
    currency: str
    already_imported: bool = False


class PosWebhookIgnoredResponse(BaseModel):
    """Accepted so the till stops retrying, but nothing was recorded as a sale."""

    status: Literal["ignored"] = "ignored"
    reason: Literal["not_a_sale"] = "not_a_sale"


class PosCsvImportResponse(BaseModel):
    orders_imported: int
    orders_already_imported: int = 0
    items_imported: int
    stock_items_updated: int
    skipped_rows: int


class DeleteResourceResponse(BaseModel):
    status: Literal["deleted", "archived"]
    resource_type: str
    resource_id: uuid.UUID
    message: str


# ---------------------------------------------------------------------------
# Universal AI Menu Importer (PDF, Images, Word .docx, Excel .xlsx, CSV, Text)
# ---------------------------------------------------------------------------


class AiMenuCategoryDraft(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=400)
    display_order: int = Field(default=0, ge=0, le=9999)
    ai_generated: bool = False


class AiMenuProductDraft(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    category_name: str = Field(default="Sélection Maison", min_length=1, max_length=120)
    price: Decimal = Field(ge=Decimal("0.00"), le=Decimal("100000.00"))
    currency: str = Field(default="MAD", min_length=3, max_length=3)
    sku: str | None = Field(default=None, max_length=48)
    description: str | None = Field(default=None, max_length=1000)
    ingredients: list[str] = Field(default_factory=list)
    allergens: list[str] = Field(default_factory=list)
    preparation_notes: str | None = Field(default=None, max_length=400)
    promotion_label: str | None = Field(default=None, max_length=80)
    promotion_price: Decimal | None = Field(default=None, ge=Decimal("0.00"))
    ai_enriched_fields: list[str] = Field(default_factory=list)
    needs_review_fields: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.92, ge=0.0, le=1.0)


class AiMenuImportExtractResponse(BaseModel):
    source_format: str
    source_filename: str
    provider_used: str
    model_used: str
    detected_language: str = "fr"
    summary_fr: str
    categories: list[AiMenuCategoryDraft]
    products: list[AiMenuProductDraft]
    ai_enriched_count: int = 0
    applied: bool = False
    categories_created: int = 0
    categories_updated: int = 0
    products_created: int = 0
    products_updated: int = 0
    stock_links_created: int = 0


class AiMenuImportApplyRequest(BaseModel):
    categories: list[AiMenuCategoryDraft] = Field(default_factory=list, max_length=80)
    products: list[AiMenuProductDraft] = Field(min_length=1, max_length=300)
    overwrite_existing: bool = True
    auto_link_stock: bool = True


class AiMenuImportApplyResponse(BaseModel):
    categories_created: int
    categories_updated: int
    products_created: int
    products_updated: int
    stock_links_created: int
    summary_fr: str
