"""Pydantic v2 schemas for Phase 6 workforce scheduling and equipment maintenance."""

from __future__ import annotations

import uuid
from datetime import date, datetime, time
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ShiftStatus = Literal["scheduled", "in_progress", "completed", "cancelled"]
AttendanceStatus = Literal["clocked_in", "clocked_out", "approved"]
TaskCategory = Literal["opening", "service", "cleaning", "closing", "maintenance", "general"]
TaskPriority = Literal["low", "normal", "high"]
TaskStatus = Literal["pending", "in_progress", "completed", "cancelled"]
ShiftLabel = Literal["morning", "afternoon", "evening", "closing"]

EquipmentType = Literal[
    "espresso_machine",
    "grinder",
    "refrigerator",
    "freezer",
    "pos_terminal",
    "receipt_printer",
    "camera",
    "network",
    "other",
]
EquipmentStatus = Literal[
    "operational", "maintenance_due", "under_repair", "out_of_service", "retired"
]
MaintenanceRecordType = Literal["preventive", "incident", "repair", "inspection", "calibration"]
MaintenanceSeverity = Literal["low", "medium", "high", "critical"]
MaintenanceStatus = Literal["open", "scheduled", "in_progress", "resolved", "closed"]


# ---------------------------------------------------------------------------
# Workforce Scheduling, Lawful Attendance, Tasks & Shift Handover
# ---------------------------------------------------------------------------


class ShiftCreateRequest(BaseModel):
    branch_id: uuid.UUID
    employee_profile_id: uuid.UUID
    shift_date: date
    start_time: time
    end_time: time
    role_label: str = Field(default="Barista", min_length=2, max_length=80)
    notes: str | None = Field(default=None, max_length=400)


class ShiftUpdateRequest(BaseModel):
    shift_date: date | None = None
    start_time: time | None = None
    end_time: time | None = None
    role_label: str | None = Field(default=None, min_length=2, max_length=80)
    status: ShiftStatus | None = None
    notes: str | None = Field(default=None, max_length=400)


class ShiftResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    employee_profile_id: uuid.UUID
    shift_date: date
    start_time: time
    end_time: time
    role_label: str
    status: str
    notes: str | None
    created_at: datetime


class AttendanceClockInRequest(BaseModel):
    branch_id: uuid.UUID
    employee_profile_id: uuid.UUID
    shift_id: uuid.UUID | None = None
    clock_in_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=400)


class AttendanceClockOutRequest(BaseModel):
    clock_out_at: datetime | None = None
    break_minutes: int = Field(default=0, ge=0, le=480)
    notes: str | None = Field(default=None, max_length=400)


class AttendanceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    employee_profile_id: uuid.UUID
    shift_id: uuid.UUID | None
    clock_in_at: datetime
    clock_out_at: datetime | None
    break_minutes: int
    status: str
    notes: str | None
    worked_minutes: int | None = None


class TaskCreateRequest(BaseModel):
    branch_id: uuid.UUID
    assigned_employee_id: uuid.UUID | None = None
    title: str = Field(min_length=2, max_length=180)
    description: str | None = Field(default=None, max_length=1500)
    category: TaskCategory = "opening"
    priority: TaskPriority = "normal"
    due_at: datetime | None = None


class TaskUpdateRequest(BaseModel):
    assigned_employee_id: uuid.UUID | None = None
    title: str | None = Field(default=None, min_length=2, max_length=180)
    description: str | None = Field(default=None, max_length=1500)
    category: TaskCategory | None = None
    priority: TaskPriority | None = None
    due_at: datetime | None = None
    status: TaskStatus | None = None


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    assigned_employee_id: uuid.UUID | None
    title: str
    description: str | None
    category: str
    priority: str
    due_at: datetime | None
    status: str
    completed_at: datetime | None
    created_at: datetime


class ShiftHandoverCreateRequest(BaseModel):
    branch_id: uuid.UUID
    outgoing_employee_id: uuid.UUID | None = None
    incoming_employee_id: uuid.UUID | None = None
    handover_date: date
    shift_label: ShiftLabel = "morning"
    summary: str = Field(min_length=5, max_length=2000)
    cash_drawer_note: str | None = Field(default=None, max_length=400)
    stock_note: str | None = Field(default=None, max_length=400)
    equipment_note: str | None = Field(default=None, max_length=400)


class ShiftHandoverResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    outgoing_employee_id: uuid.UUID | None
    incoming_employee_id: uuid.UUID | None
    handover_date: date
    shift_label: str
    summary: str
    cash_drawer_note: str | None
    stock_note: str | None
    equipment_note: str | None
    acknowledged_at: datetime | None
    created_at: datetime


# ---------------------------------------------------------------------------
# Equipment Registry, Preventive Maintenance & Incident Tracking
# ---------------------------------------------------------------------------


class EquipmentCreateRequest(BaseModel):
    branch_id: uuid.UUID
    asset_code: str = Field(min_length=2, max_length=48, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=160)
    equipment_type: EquipmentType = "espresso_machine"
    brand: str | None = Field(default=None, max_length=100)
    model: str | None = Field(default=None, max_length=120)
    serial_number: str | None = Field(default=None, max_length=120)
    purchase_date: date | None = None
    warranty_expires_on: date | None = None
    location_in_branch: str | None = Field(default=None, max_length=120)
    maintenance_interval_days: int | None = Field(default=None, ge=1, le=3650)
    last_maintenance_date: date | None = None
    next_maintenance_due: date | None = None
    service_provider_name: str | None = Field(default=None, max_length=160)
    service_provider_phone: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=1500)


class EquipmentUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    equipment_type: EquipmentType | None = None
    brand: str | None = Field(default=None, max_length=100)
    model: str | None = Field(default=None, max_length=120)
    serial_number: str | None = Field(default=None, max_length=120)
    warranty_expires_on: date | None = None
    location_in_branch: str | None = Field(default=None, max_length=120)
    maintenance_interval_days: int | None = Field(default=None, ge=1, le=3650)
    next_maintenance_due: date | None = None
    service_provider_name: str | None = Field(default=None, max_length=160)
    service_provider_phone: str | None = Field(default=None, max_length=40)
    status: EquipmentStatus | None = None
    notes: str | None = Field(default=None, max_length=1500)


class EquipmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    asset_code: str
    name: str
    equipment_type: str
    brand: str | None
    model: str | None
    serial_number: str | None
    photo_file_id: uuid.UUID | None
    purchase_date: date | None
    warranty_expires_on: date | None
    location_in_branch: str | None
    maintenance_interval_days: int | None
    last_maintenance_date: date | None
    next_maintenance_due: date | None
    service_provider_name: str | None
    service_provider_phone: str | None
    status: str
    notes: str | None
    is_maintenance_due: bool = False
    is_warranty_expiring: bool = False
    created_at: datetime


class MaintenanceRecordCreateRequest(BaseModel):
    record_type: MaintenanceRecordType = "preventive"
    severity: MaintenanceSeverity = "low"
    status: MaintenanceStatus = "open"
    title: str = Field(min_length=3, max_length=180)
    description: str | None = Field(default=None, max_length=2000)
    performed_by: str | None = Field(default=None, max_length=160)
    cost_amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    currency: str = Field(default="MAD", min_length=3, max_length=3)
    scheduled_for: date | None = None


class MaintenanceRecordUpdateRequest(BaseModel):
    status: MaintenanceStatus | None = None
    severity: MaintenanceSeverity | None = None
    description: str | None = Field(default=None, max_length=2000)
    performed_by: str | None = Field(default=None, max_length=160)
    cost_amount: Decimal | None = Field(default=None, ge=Decimal("0.00"))
    scheduled_for: date | None = None


class MaintenanceRecordResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    equipment_id: uuid.UUID
    record_type: str
    severity: str
    status: str
    title: str
    description: str | None
    performed_by: str | None
    cost_amount: Decimal
    currency: str
    scheduled_for: date | None
    completed_at: datetime | None
    attachment_file_id: uuid.UUID | None
    created_at: datetime


class EquipmentReminderItem(BaseModel):
    reminder_type: Literal[
        "maintenance_overdue",
        "maintenance_due_soon",
        "warranty_expiring",
        "recurring_incidents",
        "open_incident",
    ]
    severity: Literal["info", "warning", "critical"]
    equipment_id: uuid.UUID
    branch_id: uuid.UUID
    asset_code: str
    equipment_name: str
    detail: str
    due_date: date | None = None


class EquipmentRemindersResponse(BaseModel):
    overdue_count: int
    due_soon_count: int
    open_incidents_count: int
    recurring_pattern_count: int
    reminders: list[EquipmentReminderItem]


class EquipmentAlertResponse(BaseModel):
    status: str
    equipment_id: uuid.UUID
    equipment_name: str
    alert_message_fr: str
    recommended_steps_fr: list[str]
    telegram_url: str | None = None
    telegram_api_sent: bool = False
    whatsapp_url: str | None = None
    provider_name: str | None = None
    provider_phone: str | None = None
