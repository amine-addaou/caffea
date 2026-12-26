"""Phase 7 models: persisted historical business intelligence and financial report snapshots."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import Date, DateTime, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TenantOwnedMixin, UUIDPrimaryKeyMixin


class BusinessReport(Base, UUIDPrimaryKeyMixin, TenantOwnedMixin):
    """Persisted point-in-time operational or financial report snapshot with explicit provenance."""

    __tablename__ = "business_reports"
    __table_args__ = (
        Index("ix_business_reports_org_type_gen", "organization_id", "report_type", "generated_at"),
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
        index=True,
    )
    report_type: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    locale: Mapped[str] = mapped_column(String(8), nullable=False, default="fr")
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="MAD")
    data_source: Mapped[str] = mapped_column(
        String(64), nullable=False, default="postgresql_live_ledger"
    )
    measurement_basis: Mapped[str] = mapped_column(String(32), nullable=False, default="actual")
    assumptions: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    generated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
