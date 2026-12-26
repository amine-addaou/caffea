"""Phase 6 models: workforce scheduling, attendance, tasks, handovers, and equipment maintenance."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, time
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TenantOwnedMixin, TimestampMixin, UUIDPrimaryKeyMixin


class WorkforceShift(Base, UUIDPrimaryKeyMixin, TenantOwnedMixin, TimestampMixin):
    """Scheduled shift for an employee profile at a specific branch."""

    __tablename__ = "workforce_shifts"
    __table_args__ = (
        Index("ix_shifts_org_branch_date", "organization_id", "branch_id", "shift_date"),
        Index(
            "ix_shifts_org_employee_date", "organization_id", "employee_profile_id", "shift_date"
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
    employee_profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("employee_profiles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    shift_date: Mapped[date] = mapped_column(Date, nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    role_label: Mapped[str] = mapped_column(String(80), nullable=False, default="Barista")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="scheduled")
    notes: Mapped[str | None] = mapped_column(String(400), nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class AttendanceRecord(Base, UUIDPrimaryKeyMixin, TenantOwnedMixin, TimestampMixin):
    """Lawful shift attendance record (strictly factual; zero automated scoring/discipline)."""

    __tablename__ = "attendance_records"
    __table_args__ = (
        CheckConstraint("break_minutes >= 0", name="ck_attendance_break_non_negative"),
        Index("ix_attendance_org_branch_in", "organization_id", "branch_id", "clock_in_at"),
        Index("ix_attendance_org_employee", "organization_id", "employee_profile_id"),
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
    employee_profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("employee_profiles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    shift_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workforce_shifts.id", ondelete="SET NULL"),
        nullable=True,
    )
    clock_in_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    clock_out_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    break_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="clocked_in")
    notes: Mapped[str | None] = mapped_column(String(400), nullable=True)
    recorded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class WorkforceTask(Base, UUIDPrimaryKeyMixin, TenantOwnedMixin, TimestampMixin):
    """Operational task or shift checklist item scoped to a branch."""

    __tablename__ = "workforce_tasks"
    __table_args__ = (
        Index("ix_tasks_org_branch_status", "organization_id", "branch_id", "status"),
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
    assigned_employee_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("employee_profiles.id", ondelete="SET NULL"),
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(32), nullable=False, default="opening")
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="normal")
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class ShiftHandover(Base, UUIDPrimaryKeyMixin, TenantOwnedMixin, TimestampMixin):
    """Structured operational shift handover log between outgoing and incoming teams."""

    __tablename__ = "shift_handovers"
    __table_args__ = (
        Index("ix_handovers_org_branch_date", "organization_id", "branch_id", "handover_date"),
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
    outgoing_employee_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("employee_profiles.id", ondelete="SET NULL"),
        nullable=True,
    )
    incoming_employee_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("employee_profiles.id", ondelete="SET NULL"),
        nullable=True,
    )
    handover_date: Mapped[date] = mapped_column(Date, nullable=False)
    shift_label: Mapped[str] = mapped_column(String(24), nullable=False, default="morning")
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    cash_drawer_note: Mapped[str | None] = mapped_column(String(400), nullable=True)
    stock_note: Mapped[str | None] = mapped_column(String(400), nullable=True)
    equipment_note: Mapped[str | None] = mapped_column(String(400), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acknowledged_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class EquipmentAsset(Base, UUIDPrimaryKeyMixin, TenantOwnedMixin, TimestampMixin):
    """Registered cafe equipment asset (espresso machine, chiller, POS, printer, etc.)."""

    __tablename__ = "equipment_assets"
    __table_args__ = (
        UniqueConstraint("organization_id", "asset_code", name="uq_equipment_org_code"),
        CheckConstraint(
            "maintenance_interval_days IS NULL OR maintenance_interval_days >= 1",
            name="ck_equipment_interval_positive",
        ),
        Index("ix_equipment_org_branch_status", "organization_id", "branch_id", "status"),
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
    asset_code: Mapped[str] = mapped_column(String(48), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    equipment_type: Mapped[str] = mapped_column(
        String(40), nullable=False, default="espresso_machine"
    )
    brand: Mapped[str | None] = mapped_column(String(100), nullable=True)
    model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    serial_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
    photo_file_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("file_metadata.id", ondelete="SET NULL"),
        nullable=True,
    )
    purchase_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    warranty_expires_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    location_in_branch: Mapped[str | None] = mapped_column(String(120), nullable=True)
    maintenance_interval_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_maintenance_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    next_maintenance_due: Mapped[date | None] = mapped_column(Date, nullable=True)
    service_provider_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    service_provider_phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="operational")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class MaintenanceRecord(Base, UUIDPrimaryKeyMixin, TenantOwnedMixin, TimestampMixin):
    """Preventive maintenance, inspection, repair, or incident history entry for an asset."""

    __tablename__ = "maintenance_records"
    __table_args__ = (
        CheckConstraint("cost_amount >= 0", name="ck_maintenance_cost_non_negative"),
        Index("ix_maintenance_org_equip_date", "organization_id", "equipment_id", "created_at"),
        Index("ix_maintenance_org_status", "organization_id", "status"),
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
    equipment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("equipment_assets.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    record_type: Mapped[str] = mapped_column(String(24), nullable=False, default="preventive")
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="low")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="open")
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    performed_by: Mapped[str | None] = mapped_column(String(160), nullable=True)
    cost_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="MAD")
    scheduled_for: Mapped[date | None] = mapped_column(Date, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attachment_file_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("file_metadata.id", ondelete="SET NULL"),
        nullable=True,
    )
    recorded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
