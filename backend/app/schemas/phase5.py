"""Pydantic v2 schemas for Phase 5 inventory, suppliers, portal, and procurement."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

InventoryCategory = Literal[
    "coffee_beans", "dairy", "syrups", "pastries", "packaging", "cleaning", "other"
]
InventoryItemType = Literal["ingredient", "product", "supply"]
StockUnit = Literal["kg", "g", "L", "mL", "unit", "box", "pack"]
ManualMovementType = Literal["adjustment", "waste", "sale_consumption", "initial_stock"]
PurchaseOrderStatus = Literal[
    "draft",
    "pending_approval",
    "approved",
    "sent_to_supplier",
    "supplier_confirmed",
    "in_transit",
    "partially_received",
    "received",
    "rejected",
    "cancelled",
]
DeliveryStatus = Literal["scheduled", "dispatched", "in_transit", "delivered", "issue_reported"]
InvoiceStatus = Literal["submitted", "verified", "paid", "disputed"]


# ---------------------------------------------------------------------------
# Inventory & Stock Movements
# ---------------------------------------------------------------------------


class InventoryItemCreateRequest(BaseModel):
    branch_id: uuid.UUID
    linked_product_id: uuid.UUID | None = None
    preferred_supplier_id: uuid.UUID | None = None
    sku: str = Field(min_length=2, max_length=48, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=160)
    category: InventoryCategory = "coffee_beans"
    item_type: InventoryItemType = "ingredient"
    unit: StockUnit = "kg"
    initial_quantity: Decimal = Field(default=Decimal("0.000"), ge=Decimal("0"))
    min_stock_level: Decimal = Field(default=Decimal("0.000"), ge=Decimal("0"))
    reorder_quantity: Decimal = Field(default=Decimal("0.000"), ge=Decimal("0"))
    unit_cost: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    currency: str = Field(default="MAD", min_length=3, max_length=3)
    expiration_date: date | None = None
    storage_location: str | None = Field(default=None, max_length=120)


class InventoryItemUpdateRequest(BaseModel):
    preferred_supplier_id: uuid.UUID | None = None
    linked_product_id: uuid.UUID | None = None
    name: str | None = Field(default=None, min_length=2, max_length=160)
    category: InventoryCategory | None = None
    item_type: InventoryItemType | None = None
    unit: StockUnit | None = None
    min_stock_level: Decimal | None = Field(default=None, ge=Decimal("0"))
    reorder_quantity: Decimal | None = Field(default=None, ge=Decimal("0"))
    unit_cost: Decimal | None = Field(default=None, ge=Decimal("0"))
    expiration_date: date | None = None
    storage_location: str | None = Field(default=None, max_length=120)
    is_active: bool | None = None


class InventoryItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    linked_product_id: uuid.UUID | None
    preferred_supplier_id: uuid.UUID | None
    sku: str
    name: str
    category: str
    item_type: str
    unit: str
    current_quantity: Decimal
    min_stock_level: Decimal
    reorder_quantity: Decimal
    unit_cost: Decimal
    currency: str
    expiration_date: date | None
    storage_location: str | None
    is_active: bool
    is_low_stock: bool = False
    is_expiring_soon: bool = False
    is_expired: bool = False


class StockMovementCreateRequest(BaseModel):
    inventory_item_id: uuid.UUID
    movement_type: ManualMovementType
    quantity_delta: Decimal
    reason: str = Field(min_length=3, max_length=300)


class BranchStockTransferRequest(BaseModel):
    source_inventory_item_id: uuid.UUID
    destination_branch_id: uuid.UUID
    quantity: Decimal = Field(gt=Decimal("0"))
    reason: str = Field(default="Inter-branch stock transfer", min_length=3, max_length=300)


class StockMovementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    inventory_item_id: uuid.UUID
    movement_type: str
    quantity_delta: Decimal
    quantity_before: Decimal
    quantity_after: Decimal
    unit_cost_snapshot: Decimal
    reason: str | None
    reference_type: str | None
    reference_id: uuid.UUID | None
    related_branch_id: uuid.UUID | None
    unusual_change_flag: bool
    recorded_by_user_id: uuid.UUID | None
    created_at: datetime


class InventoryAlertItem(BaseModel):
    alert_type: Literal["low_stock", "expiring_soon", "expired", "unusual_change"]
    severity: Literal["warning", "critical"]
    inventory_item_id: uuid.UUID
    branch_id: uuid.UUID
    item_name: str
    sku: str
    detail: str
    created_at: datetime


class InventoryAlertsResponse(BaseModel):
    low_stock_count: int
    expiring_soon_count: int
    unusual_change_count: int
    alerts: list[InventoryAlertItem]


# ---------------------------------------------------------------------------
# Suppliers, Portal Invitations & Catalogues
# ---------------------------------------------------------------------------


class SupplierCreateRequest(BaseModel):
    supplier_code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    company_name: str = Field(min_length=2, max_length=180)
    contact_name: str | None = Field(default=None, max_length=160)
    email: EmailStr | None = None
    phone_number: str | None = Field(default=None, max_length=40)
    address: str | None = Field(default=None, max_length=300)
    city: str | None = Field(default=None, max_length=120)
    tax_identifier: str | None = Field(default=None, max_length=64)
    payment_terms: str = Field(default="Net 30", min_length=2, max_length=64)
    currency: str = Field(default="MAD", min_length=3, max_length=3)
    notes: str | None = Field(default=None, max_length=1000)
    portal_enabled: bool = False


class SupplierUpdateRequest(BaseModel):
    company_name: str | None = Field(default=None, min_length=2, max_length=180)
    contact_name: str | None = Field(default=None, max_length=160)
    email: EmailStr | None = None
    phone_number: str | None = Field(default=None, max_length=40)
    address: str | None = Field(default=None, max_length=300)
    city: str | None = Field(default=None, max_length=120)
    tax_identifier: str | None = Field(default=None, max_length=64)
    payment_terms: str | None = Field(default=None, min_length=2, max_length=64)
    notes: str | None = Field(default=None, max_length=1000)
    portal_enabled: bool | None = None
    is_active: bool | None = None


class SupplierPortalSelfProfileUpdateRequest(BaseModel):
    """Strictly allowlisted fields a supplier may edit on their own profile."""

    contact_name: str | None = Field(default=None, max_length=160)
    phone_number: str | None = Field(default=None, max_length=40)
    address: str | None = Field(default=None, max_length=300)
    city: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=1000)


class SupplierResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    supplier_code: str
    company_name: str
    contact_name: str | None
    email: str | None
    phone_number: str | None
    address: str | None
    city: str | None
    tax_identifier: str | None
    payment_terms: str
    currency: str
    notes: str | None
    portal_enabled: bool
    is_active: bool
    created_at: datetime


class SupplierPortalInviteRequest(BaseModel):
    contact_email: EmailStr
    contact_name: str | None = Field(default=None, max_length=160)
    expires_in_hours: int = Field(default=72, ge=1, le=336)


class SupplierPortalAccessResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    supplier_id: uuid.UUID
    user_id: uuid.UUID | None
    contact_email: str
    contact_name: str | None
    cafe_display_name: str
    status: str
    expires_at: datetime
    accepted_at: datetime | None
    revoked_at: datetime | None
    dev_invitation_token: str | None = None


class SupplierPortalAcceptRequest(BaseModel):
    token: str = Field(min_length=16, max_length=256)


class SupplierPortalRelationshipResponse(BaseModel):
    access_id: uuid.UUID
    supplier_id: uuid.UUID
    cafe_display_name: str
    company_name: str
    supplier_code: str
    currency: str
    payment_terms: str


class SupplierCatalogueCreateRequest(BaseModel):
    inventory_item_id: uuid.UUID | None = None
    supplier_sku: str = Field(min_length=2, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    item_name: str = Field(min_length=2, max_length=160)
    unit: StockUnit = "kg"
    unit_price: Decimal = Field(ge=Decimal("0.00"), le=Decimal("1000000.00"))
    currency: str = Field(default="MAD", min_length=3, max_length=3)
    min_order_quantity: Decimal = Field(default=Decimal("1.000"), gt=Decimal("0"))
    lead_time_days: int = Field(default=2, ge=0, le=180)
    is_available: bool = True
    notes: str | None = Field(default=None, max_length=400)


class SupplierCatalogueUpdateRequest(BaseModel):
    item_name: str | None = Field(default=None, min_length=2, max_length=160)
    unit: StockUnit | None = None
    unit_price: Decimal | None = Field(default=None, ge=Decimal("0.00"), le=Decimal("1000000.00"))
    min_order_quantity: Decimal | None = Field(default=None, gt=Decimal("0"))
    lead_time_days: int | None = Field(default=None, ge=0, le=180)
    is_available: bool | None = None
    notes: str | None = Field(default=None, max_length=400)


class SupplierCatalogueItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    supplier_id: uuid.UUID
    inventory_item_id: uuid.UUID | None
    supplier_sku: str
    item_name: str
    unit: str
    unit_price: Decimal
    currency: str
    min_order_quantity: Decimal
    lead_time_days: int
    is_available: bool
    notes: str | None
    updated_at: datetime


# ---------------------------------------------------------------------------
# Purchase Orders, Approvals, Goods Receipt, Deliveries, Invoices & Messages
# ---------------------------------------------------------------------------


class PurchaseOrderItemInput(BaseModel):
    inventory_item_id: uuid.UUID | None = None
    supplier_catalogue_item_id: uuid.UUID | None = None
    item_name: str = Field(min_length=2, max_length=160)
    unit: StockUnit = "kg"
    quantity_ordered: Decimal = Field(gt=Decimal("0"))
    unit_price: Decimal | None = Field(default=None, ge=Decimal("0.00"))


class PurchaseOrderCreateRequest(BaseModel):
    branch_id: uuid.UUID
    supplier_id: uuid.UUID
    expected_delivery_date: date | None = None
    notes: str | None = Field(default=None, max_length=1000)
    submit_for_approval: bool = True
    items: list[PurchaseOrderItemInput] = Field(min_length=1, max_length=60)


class PurchaseOrderDecisionRequest(BaseModel):
    decision: Literal["approve", "reject"]
    approval_notes: str | None = Field(default=None, max_length=400)


class PurchaseOrderItemReceiptInput(BaseModel):
    purchase_order_item_id: uuid.UUID
    quantity_received_now: Decimal = Field(gt=Decimal("0"))
    quantity_received_before: Decimal | None = Field(default=None, ge=0, decimal_places=3)


class PurchaseOrderReceiveRequest(BaseModel):
    notes: str | None = Field(default=None, max_length=500)
    items: list[PurchaseOrderItemReceiptInput] = Field(min_length=1, max_length=60)
    invoice_reviewed: Literal[True] | None = None


class SupplierInvoiceExtractedItem(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str | None = Field(min_length=1, max_length=160)
    quantity: Decimal | None = Field(gt=0, max_digits=12, decimal_places=3)
    unit: str | None = Field(min_length=1, max_length=24)
    unit_price: Decimal | None = Field(ge=0, max_digits=12, decimal_places=2)


class SupplierInvoiceExtractedFields(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    supplier_name: str | None = Field(min_length=1, max_length=180)
    invoice_number: str | None = Field(min_length=1, max_length=64)
    date: date | None
    items: list[SupplierInvoiceExtractedItem] = Field(max_length=60)
    confidence: float = Field(ge=0, le=1)


class SupplierInvoiceExtractionResponse(SupplierInvoiceExtractedFields):
    requires_human_review: Literal[True] = True
    purchase_order_id: uuid.UUID | None
    supplier_matches_purchase_order: bool | None
    receipt_draft: list[PurchaseOrderItemReceiptInput]


class PurchaseOrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    inventory_item_id: uuid.UUID | None
    supplier_catalogue_item_id: uuid.UUID | None
    item_name: str
    unit: str
    quantity_ordered: Decimal
    quantity_received: Decimal
    unit_price: Decimal
    line_total: Decimal


class PurchaseOrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    supplier_id: uuid.UUID
    po_number: str
    status: str
    expected_delivery_date: date | None
    notes: str | None
    subtotal_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    currency: str
    requested_by_user_id: uuid.UUID
    approved_by_user_id: uuid.UUID | None
    approved_at: datetime | None
    approval_notes: str | None
    supplier_confirmed_at: datetime | None
    received_at: datetime | None
    items: list[PurchaseOrderItemResponse]
    created_at: datetime
    updated_at: datetime


class DeliveryCreateOrUpdateRequest(BaseModel):
    tracking_reference: str | None = Field(default=None, max_length=120)
    carrier_name: str | None = Field(default=None, max_length=120)
    status: DeliveryStatus = "scheduled"
    estimated_arrival: datetime | None = None
    delivery_notes: str | None = Field(default=None, max_length=500)


class DeliveryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    branch_id: uuid.UUID
    supplier_id: uuid.UUID
    purchase_order_id: uuid.UUID
    tracking_reference: str | None
    carrier_name: str | None
    status: str
    estimated_arrival: datetime | None
    delivered_at: datetime | None
    delivery_notes: str | None
    updated_by_actor_type: str
    created_at: datetime
    updated_at: datetime


class SupplierInvoiceCreateRequest(BaseModel):
    supplier_id: uuid.UUID | None = None  # required on cafe endpoint; inferred on supplier portal
    purchase_order_id: uuid.UUID | None = None
    invoice_number: str = Field(min_length=2, max_length=64)
    issue_date: date
    due_date: date | None = None
    amount: Decimal = Field(ge=Decimal("0.00"), le=Decimal("10000000.00"))
    currency: str = Field(default="MAD", min_length=3, max_length=3)
    notes: str | None = Field(default=None, max_length=500)


class SupplierInvoiceStatusUpdateRequest(BaseModel):
    status: InvoiceStatus
    notes: str | None = Field(default=None, max_length=500)


class SupplierInvoiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    supplier_id: uuid.UUID
    purchase_order_id: uuid.UUID | None
    invoice_number: str
    issue_date: date
    due_date: date | None
    amount: Decimal
    currency: str
    status: str
    file_id: uuid.UUID | None
    notes: str | None
    submitted_by_actor_type: str
    created_at: datetime


class SupplierMessageCreateRequest(BaseModel):
    purchase_order_id: uuid.UUID | None = None
    body: str = Field(min_length=1, max_length=2000)


class SupplierMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    supplier_id: uuid.UUID
    purchase_order_id: uuid.UUID | None
    sender_type: str
    sender_name: str
    body: str
    created_at: datetime
