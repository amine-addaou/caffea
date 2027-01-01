"""Pydantic v2 schemas for Phase 9 controlled automation engine & owner notifications."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

TriggerType = Literal[
    "scheduled",
    "low_inventory",
    "new_reservation",
    "new_order",
    "pos_event",
    "maintenance_due",
    "employee_action",
    "unusual_activity",
]
ActionType = Literal[
    "notify_owner",
    "create_task",
    "generate_report",
    "draft_purchase_order",
    "request_approval",
]
WorkflowStatus = Literal["active", "paused", "disabled"]
ExecutionMode = Literal["live", "dry_run"]
NotifCategory = Literal[
    "sales",
    "inventory",
    "procurement",
    "equipment",
    "workforce",
    "security",
    "automation",
    "reports",
]
NotifSeverity = Literal["info", "warning", "critical"]
NotifChannel = Literal["in_app", "email", "whatsapp_business", "telegram", "sms", "push"]
NotifLocale = Literal["fr", "en", "ar", "ary"]


class WorkflowCreateRequest(BaseModel):
    branch_id: uuid.UUID | None = None
    name: str = Field(min_length=3, max_length=160)
    description: str | None = Field(default=None, max_length=500)
    trigger_type: TriggerType
    conditions: dict[str, Any] = Field(default_factory=dict)
    action_type: ActionType
    action_config: dict[str, Any] = Field(default_factory=dict)
    requires_approval: bool = False
    max_retries: int = Field(default=2, ge=0, le=5)


class WorkflowUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=160)
    description: str | None = Field(default=None, max_length=500)
    conditions: dict[str, Any] | None = None
    action_config: dict[str, Any] | None = None
    requires_approval: bool | None = None
    max_retries: int | None = Field(default=None, ge=0, le=5)
    status: WorkflowStatus | None = None


class WorkflowResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID | None
    name: str
    description: str | None
    trigger_type: str
    conditions: dict[str, Any]
    action_type: str
    action_config: dict[str, Any]
    requires_approval: bool
    max_retries: int
    status: str
    last_triggered_at: datetime | None
    created_at: datetime


class WorkflowTriggerRequest(BaseModel):
    idempotency_key: str = Field(min_length=4, max_length=128)
    mode: ExecutionMode = "live"
    trigger_payload: dict[str, Any] = Field(default_factory=dict)


class ExecutionApprovalDecisionRequest(BaseModel):
    decision: Literal["approve", "reject"]
    note: str | None = Field(default=None, max_length=400)


class ExecutionRetryRequest(BaseModel):
    expected_attempt_count: int = Field(ge=1)


class WorkflowExecutionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID | None
    workflow_id: uuid.UUID
    idempotency_key: str
    mode: str
    status: str
    trigger_payload: dict[str, Any]
    conditions_matched: bool
    action_result: dict[str, Any]
    attempt_count: int
    error_message: str | None
    approved_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    deduplicated: bool = False
    retry_block_reason: str | None = None


class NotificationPreferenceUpdateRequest(BaseModel):
    language: NotifLocale | None = None
    channels: dict[str, bool] | None = None
    frequency: Literal["realtime", "hourly_digest", "daily_digest"] | None = None
    min_severity: NotifSeverity | None = None
    quiet_hours_start: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    quiet_hours_end: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    categories: list[NotifCategory] | None = None
    opted_out: bool | None = None
    whatsapp_opt_in: bool | None = None


class NotificationPreferenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    user_id: uuid.UUID
    language: str
    channels: dict[str, Any]
    frequency: str
    min_severity: str
    quiet_hours_start: str | None
    quiet_hours_end: str | None
    categories: list[str]
    opted_out: bool
    whatsapp_opted_in: bool = False
    telegram_linked: bool = False


class NotificationDispatchRequest(BaseModel):
    recipient_user_id: uuid.UUID | None = None
    branch_id: uuid.UUID | None = None
    category: NotifCategory = "automation"
    severity: NotifSeverity = "info"
    channel: NotifChannel = "in_app"
    title: str = Field(min_length=3, max_length=180)
    body: str = Field(min_length=3, max_length=2000)
    is_confidential: bool = False
    resource_route: str | None = Field(default=None, max_length=160)


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID | None
    recipient_user_id: uuid.UUID
    category: str
    severity: str
    channel: str
    delivery_status: str
    title: str
    body: str
    locale: str
    is_confidential: bool
    resource_route: str | None
    is_read: bool
    read_at: datetime | None
    created_at: datetime
