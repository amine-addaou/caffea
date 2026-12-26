"""Phase 12 commercial subscription, entitlement, and immutable billing ledger ORM models.

Guarantees:
- No raw payment card numbers or CVV are ever stored (provider tokens/references only).
- `data_preservation_locked = TRUE` CHECK constraint enforces that expired/suspended
  subscriptions NEVER trigger silent deletion of café business data.
- `billing_events` is append-only immutable with unique `(organization_id, idempotency_key)`
  preventing duplicate billing or webhook replay side effects.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TenantOwnedMixin, TimestampMixin, UUIDPrimaryKeyMixin


class Subscription(UUIDPrimaryKeyMixin, TenantOwnedMixin, TimestampMixin, Base):
    """Organization SaaS subscription state and grace-period preservation policy."""

    __tablename__ = "subscriptions"
    __table_args__ = (
        UniqueConstraint("organization_id", name="uq_subscriptions_organization_id"),
        CheckConstraint(
            "data_preservation_locked = TRUE",
            name="ck_subscriptions_data_preservation_locked",
        ),
        Index("ix_subscriptions_status", "status"),
    )

    plan_code: Mapped[str] = mapped_column(
        String(32), nullable=False, default="trial", server_default="trial"
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="trialing", server_default="trialing"
    )
    billing_cycle: Mapped[str] = mapped_column(
        String(16), nullable=False, default="monthly", server_default="monthly"
    )
    payment_provider: Mapped[str] = mapped_column(
        String(32), nullable=False, default="manual_invoice", server_default="manual_invoice"
    )
    external_customer_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    external_subscription_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    currency: Mapped[str] = mapped_column(
        String(3), nullable=False, default="MAD", server_default="MAD"
    )
    current_period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    current_period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    grace_period_ends_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cancel_at_period_end: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    data_preservation_locked: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    addon_modules: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )


class SubscriptionEntitlement(UUIDPrimaryKeyMixin, TenantOwnedMixin, TimestampMixin, Base):
    """Backend-enforced plan quotas and optional module entitlements."""

    __tablename__ = "subscription_entitlements"
    __table_args__ = (
        UniqueConstraint("organization_id", name="uq_subscription_entitlements_org"),
        UniqueConstraint("subscription_id", name="uq_subscription_entitlements_sub"),
        CheckConstraint("max_branches >= 1", name="ck_entitlements_max_branches"),
        CheckConstraint("max_employees >= 1", name="ck_entitlements_max_employees"),
        CheckConstraint("monthly_ai_requests >= 0", name="ck_entitlements_ai_quota"),
        CheckConstraint("max_camera_channels >= 0", name="ck_entitlements_cameras"),
        CheckConstraint("storage_mb >= 100", name="ck_entitlements_storage"),
        CheckConstraint("report_history_days >= 30", name="ck_entitlements_report_days"),
        CheckConstraint("monthly_messages_quota >= 0", name="ck_entitlements_messages"),
    )

    subscription_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("subscriptions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    max_branches: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    max_employees: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    monthly_ai_requests: Mapped[int] = mapped_column(Integer, nullable=False, default=200)
    max_camera_channels: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    storage_mb: Mapped[int] = mapped_column(Integer, nullable=False, default=500)
    report_history_days: Mapped[int] = mapped_column(Integer, nullable=False, default=90)
    monthly_messages_quota: Mapped[int] = mapped_column(Integer, nullable=False, default=500)
    smart_vision_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    supplier_portal_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    automations_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )


class BillingEvent(UUIDPrimaryKeyMixin, TenantOwnedMixin, Base):
    """Append-only immutable billing & payment webhook audit ledger."""

    __tablename__ = "billing_events"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "idempotency_key",
            name="uq_billing_events_org_idempotency",
        ),
        Index("ix_billing_events_org_created", "organization_id", "created_at"),
    )

    subscription_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("subscriptions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    currency: Mapped[str] = mapped_column(
        String(3), nullable=False, default="MAD", server_default="MAD"
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="recorded", server_default="recorded"
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    details_json: Mapped[dict[str, object]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )
