"""Cafe operations ORM models: products, categories, tables, QR codes, orders, reservations."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TenantOwnedMixin, TimestampMixin, UUIDPrimaryKeyMixin


class ProductCategory(Base, UUIDPrimaryKeyMixin, TenantOwnedMixin, TimestampMixin):
    """Menu category (e.g., Hot Drinks, Cold Drinks, Coffee, Desserts, Breakfast)."""

    __tablename__ = "product_categories"
    __table_args__ = (
        UniqueConstraint("organization_id", "slug", name="uq_product_categories_org_slug"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(String(400), nullable=True)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Product(Base, UUIDPrimaryKeyMixin, TenantOwnedMixin, TimestampMixin):
    """Menu product with variants, options, allergens, promotions, and branch availability."""

    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("organization_id", "sku", name="uq_products_org_sku"),
        CheckConstraint("price >= 0", name="price_non_negative"),
        Index("ix_products_org_category", "organization_id", "category_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("product_categories.id", ondelete="SET NULL"),
        nullable=True,
    )
    sku: Mapped[str] = mapped_column(String(48), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="MAD")
    image_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    ingredients: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    allergens: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    variants: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    options: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    preparation_notes: Mapped[str | None] = mapped_column(String(400), nullable=True)
    promotion_label: Mapped[str | None] = mapped_column(String(80), nullable=True)
    promotion_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    is_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    branch_availability: Mapped[dict[str, bool]] = mapped_column(
        JSONB, nullable=False, default=dict
    )
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class CafeTable(Base, UUIDPrimaryKeyMixin, TenantOwnedMixin, TimestampMixin):
    """Physical floor-plan table within a cafe branch."""

    __tablename__ = "cafe_tables"
    __table_args__ = (
        UniqueConstraint("branch_id", "table_number", name="uq_cafe_tables_branch_num"),
        CheckConstraint("capacity > 0", name="capacity_positive"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    branch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("branches.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    table_number: Mapped[str] = mapped_column(String(32), nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    zone: Mapped[str] = mapped_column(String(64), nullable=False, default="Main Hall")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="available")
    pos_x: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    pos_y: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    notes: Mapped[str | None] = mapped_column(String(400), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class QRCode(Base, UUIDPrimaryKeyMixin, TenantOwnedMixin, TimestampMixin):
    """Opaque QR ordering token bound to a branch and optional table (zero admin exposure)."""

    __tablename__ = "qr_codes"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    branch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("branches.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    table_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cafe_tables.id", ondelete="SET NULL"),
        nullable=True,
    )
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    order_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="dine_in")
    public_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    scan_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class Order(Base, UUIDPrimaryKeyMixin, TenantOwnedMixin, TimestampMixin):
    """Customer or staff order with deterministic server-computed financial totals."""

    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("organization_id", "order_number", name="uq_orders_org_number"),
        Index("ix_orders_org_status_created", "organization_id", "status", "created_at"),
        Index(
            "uq_orders_pos_sale_ref",
            "organization_id",
            "branch_id",
            "pos_register_ref",
            "pos_external_sale_id",
            unique=True,
            postgresql_where=text("pos_external_sale_id IS NOT NULL"),
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    branch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("branches.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    table_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cafe_tables.id", ondelete="SET NULL"),
        nullable=True,
    )
    qr_code_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("qr_codes.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    order_number: Mapped[str] = mapped_column(String(40), nullable=False)
    order_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="dine_in")
    source: Mapped[str] = mapped_column(String(24), nullable=False, default="qr_menu")
    pos_register_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pos_external_sale_id: Mapped[str | None] = mapped_column(String(96), nullable=True)
    pos_import_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    payment_method: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pay_at_counter"
    )
    payment_status: Mapped[str] = mapped_column(String(24), nullable=False, default="unpaid")
    customer_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    customer_notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    subtotal_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="MAD")
    tracking_token_hash: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True
    )

    items: Mapped[list[OrderItem]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
    )


class OrderItem(Base, UUIDPrimaryKeyMixin, TenantOwnedMixin):
    """Immutable snapshot line item belonging to an order."""

    __tablename__ = "order_items"
    __table_args__ = (CheckConstraint("quantity > 0", name="quantity_positive"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    product_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("products.id", ondelete="SET NULL"),
        nullable=True,
    )
    product_name_snapshot: Mapped[str] = mapped_column(String(160), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    selected_variant: Mapped[str | None] = mapped_column(String(80), nullable=True)
    selected_options: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    item_notes: Mapped[str | None] = mapped_column(String(300), nullable=True)
    line_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    order: Mapped[Order] = relationship(back_populates="items")


class Reservation(Base, UUIDPrimaryKeyMixin, TenantOwnedMixin, TimestampMixin):
    """Customer table reservation or walk-in waitlist entry."""

    __tablename__ = "reservations"
    __table_args__ = (
        CheckConstraint("party_size > 0", name="party_size_positive"),
        Index("ix_reservations_org_branch_date", "organization_id", "branch_id", "reserved_for"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    branch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("branches.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    table_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cafe_tables.id", ondelete="SET NULL"),
        nullable=True,
    )
    customer_name: Mapped[str] = mapped_column(String(160), nullable=False)
    customer_phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    customer_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    party_size: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    reserved_for: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    is_waitlist: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    special_requests: Mapped[str | None] = mapped_column(String(500), nullable=True)
    confirmation_code: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
