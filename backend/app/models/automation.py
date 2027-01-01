"""Phase 9 models: controlled idempotent automation workflows, executions & owner notifications."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TenantOwnedMixin, TimestampMixin, UUIDPrimaryKeyMixin


class AutomationWorkflow(Base, UUIDPrimaryKeyMixin, TenantOwnedMixin, TimestampMixin):
    """Tenant-scoped rule defining trigger, conditions, allowlisted action, and approval policy."""

    __tablename__ = "automation_workflows"
    __table_args__ = (
        CheckConstraint("max_retries >= 0 AND max_retries <= 5", name="ck_wf_retries_range"),
        Index("ix_workflows_org_status", "organization_id", "status"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    branch_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("branches.id", ondelete="SET NULL"),
        nullable=True,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    trigger_type: Mapped[str] = mapped_column(String(40), nullable=False)
    conditions: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    action_type: Mapped[str] = mapped_column(String(40), nullable=False)
    action_config: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    requires_approval: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    max_retries: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    last_triggered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class AutomationExecution(Base, UUIDPrimaryKeyMixin, TenantOwnedMixin):
    """Idempotent execution ledger with approval gate, retry tracking, and dry-run support."""

    __tablename__ = "automation_executions"
    __table_args__ = (
        UniqueConstraint("organization_id", "idempotency_key", name="uq_auto_exec_org_idempotency"),
        CheckConstraint("attempt_count >= 1", name="ck_auto_exec_attempt_positive"),
        Index("ix_auto_exec_org_wf_created", "organization_id", "workflow_id", "created_at"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    branch_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("branches.id", ondelete="SET NULL"),
        nullable=True,
    )
    workflow_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("automation_workflows.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    mode: Mapped[str] = mapped_column(String(16), nullable=False, default="live")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="completed")
    trigger_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    conditions_matched: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    action_result: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    triggered_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )


class NotificationPreference(Base, UUIDPrimaryKeyMixin, TenantOwnedMixin, TimestampMixin):
    """Per-user notification channel, language, severity, quiet-hours & opt-out configuration."""

    __tablename__ = "notification_preferences"
    __table_args__ = (
        UniqueConstraint("organization_id", "user_id", name="uq_notif_pref_org_user"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    language: Mapped[str] = mapped_column(String(8), nullable=False, default="fr")
    channels: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=lambda: {
            "in_app": True,
            "email": False,
            "whatsapp_business": False,
            "sms": False,
            "push": False,
        },
    )
    frequency: Mapped[str] = mapped_column(String(24), nullable=False, default="realtime")
    min_severity: Mapped[str] = mapped_column(String(16), nullable=False, default="info")
    quiet_hours_start: Mapped[str | None] = mapped_column(String(5), nullable=True)
    quiet_hours_end: Mapped[str | None] = mapped_column(String(5), nullable=True)
    categories: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=lambda: [
            "sales",
            "inventory",
            "procurement",
            "equipment",
            "workforce",
            "security",
            "automation",
            "reports",
        ],
    )
    opted_out: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    whatsapp_opt_in_phone: Mapped[str | None] = mapped_column(String(16), nullable=True)
    telegram_chat_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    telegram_link_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    telegram_link_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def telegram_linked(self) -> bool:
        return self.telegram_chat_id is not None

    @property
    def whatsapp_opted_in(self) -> bool:
        return (
            self.whatsapp_opt_in_phone is not None
            and self.channels.get("whatsapp_business") is True
        )


class Notification(Base, UUIDPrimaryKeyMixin, TenantOwnedMixin):
    """Recipient-scoped notification record with delivery status & confidentiality guard."""

    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_org_user_read", "organization_id", "recipient_user_id", "is_read"),
        Index(
            "ix_notifications_whatsapp_outbox",
            "organization_id",
            "delivery_status",
            "created_at",
            postgresql_where=text("channel = 'whatsapp_business'"),
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    branch_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("branches.id", ondelete="SET NULL"),
        nullable=True,
    )
    recipient_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    category: Mapped[str] = mapped_column(String(32), nullable=False, default="automation")
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="info")
    channel: Mapped[str] = mapped_column(String(24), nullable=False, default="in_app")
    delivery_status: Mapped[str] = mapped_column(String(32), nullable=False, default="delivered")
    whatsapp_template: Mapped[str | None] = mapped_column(String(32), nullable=True)
    whatsapp_provider_id: Mapped[str | None] = mapped_column(String(512), nullable=True)
    whatsapp_attempted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    locale: Mapped[str] = mapped_column(String(8), nullable=False, default="fr")
    is_confidential: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    resource_route: Mapped[str | None] = mapped_column(String(160), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
