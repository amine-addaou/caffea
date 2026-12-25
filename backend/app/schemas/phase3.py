"""Pydantic v2 schemas for Phase 3 employee profiles, invitations, and mandatory removal."""

from __future__ import annotations

import re
import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

RemovalReasonCode = Literal[
    "end_of_employment",
    "resignation",
    "contract_termination",
    "account_no_longer_needed",
    "branch_transfer",
    "security_concern",
    "other",
]

REMOVAL_REASON_CODES: tuple[RemovalReasonCode, ...] = (
    "end_of_employment",
    "resignation",
    "contract_termination",
    "account_no_longer_needed",
    "branch_transfer",
    "security_concern",
    "other",
)


def validate_substantive_justification(raw: str) -> str:
    """Reject blank, whitespace-only, short, or meaningless filler justifications."""
    cleaned = re.sub(r"\s+", " ", raw).strip()
    if len(cleaned) < 12:
        raise ValueError(
            "Mandatory justification must be at least 12 characters of meaningful explanation."
        )
    words = [w for w in cleaned.split(" ") if any(ch.isalnum() for ch in w)]
    if len(words) < 2:
        raise ValueError(
            "Mandatory justification must contain a clear written explanation (at least 2 words)."
        )
    distinct_alnum = {ch.lower() for ch in cleaned if ch.isalnum()}
    if len(distinct_alnum) < 4:
        raise ValueError("Mandatory justification cannot be repeated or meaningless characters.")
    return cleaned


class EmployeeCreateRequest(BaseModel):
    employee_code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    full_name: str = Field(min_length=2, max_length=160)
    job_title: str = Field(min_length=2, max_length=120)
    department: str | None = Field(default=None, max_length=80)
    email: EmailStr | None = None
    phone_number: str | None = Field(default=None, max_length=40)
    branch_id: uuid.UUID | None = None
    start_date: date | None = None
    schedule: dict[str, Any] = Field(default_factory=dict)
    employment_notes: str | None = Field(default=None, max_length=1000)

    @field_validator("employee_code")
    @classmethod
    def _upper_code(cls, v: str) -> str:
        return v.upper()

    @field_validator("full_name", "job_title")
    @classmethod
    def _clean_text(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 2:
            raise ValueError("Field must contain at least 2 non-space characters.")
        return cleaned


class EmployeeUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    job_title: str | None = Field(default=None, min_length=2, max_length=120)
    department: str | None = Field(default=None, max_length=80)
    email: EmailStr | None = None
    phone_number: str | None = Field(default=None, max_length=40)
    branch_id: uuid.UUID | None = None
    start_date: date | None = None
    schedule: dict[str, Any] | None = None
    employment_notes: str | None = Field(default=None, max_length=1000)
    role_slug: str | None = Field(default=None, min_length=2, max_length=64)
    all_branches: bool | None = None
    allowed_branch_ids: list[uuid.UUID] | None = None


class EmployeeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID | None
    user_id: uuid.UUID | None
    membership_id: uuid.UUID | None
    employee_code: str
    full_name: str
    job_title: str
    department: str | None
    email: str | None
    phone_number: str | None
    photo_file_id: uuid.UUID | None
    has_login_account: bool
    role_slug: str | None = None
    role_name: str | None = None
    membership_status: str | None = None
    start_date: date | None
    employment_status: str
    schedule: dict[str, Any]
    employment_notes: str | None
    terminated_at: datetime | None
    removed_at: datetime | None
    created_at: datetime


class InvitationCreateRequest(BaseModel):
    email: EmailStr
    role_slug: str = Field(min_length=2, max_length=64)
    employee_profile_id: uuid.UUID | None = None
    branch_id: uuid.UUID | None = None
    all_branches: bool = False
    allowed_branch_ids: list[uuid.UUID] = Field(default_factory=list)
    expires_in_hours: int = Field(default=72, ge=1, le=336)


class InvitationResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID | None
    employee_profile_id: uuid.UUID | None
    email: str
    role_slug: str
    role_name: str
    all_branches: bool
    allowed_branch_ids: list[str]
    status: str
    expires_at: datetime
    accepted_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime
    dev_invitation_token: str | None = None


class InvitationAcceptRequest(BaseModel):
    token: str = Field(min_length=16, max_length=256)


class InvitationAcceptResponse(BaseModel):
    organization_id: uuid.UUID
    membership_id: uuid.UUID
    role_slug: str
    employee_profile_id: uuid.UUID | None
    status: Literal["accepted"]


class EmployeeRemoveRequest(BaseModel):
    reason_code: RemovalReasonCode
    justification: str = Field(min_length=1, max_length=2000)
    confirmed: bool
    confirm_password: str | None = Field(default=None, max_length=128)
    confirm_mfa_code: str | None = Field(default=None, max_length=32)

    @field_validator("justification")
    @classmethod
    def _validate_justification(cls, value: str) -> str:
        return validate_substantive_justification(value)

    @field_validator("confirmed")
    @classmethod
    def _require_confirmation(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Explicit confirmation is required to remove an employee.")
        return value


class EmployeeRemovalRecordResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID | None
    employee_profile_id: uuid.UUID
    employee_full_name: str | None = None
    employee_code: str | None = None
    target_user_id: uuid.UUID | None
    acting_user_id: uuid.UUID
    acting_user_name: str | None = None
    action_type: str
    reason_code: str
    justification_text: str
    previous_employment_status: str
    new_employment_status: str
    previous_membership_status: str | None
    new_membership_status: str | None
    revoked_sessions_count: int
    revoked_invitations_count: int
    global_user_preserved: bool
    notification_dispatched: bool
    step_up_verified: bool
    request_id: str | None
    created_at: datetime


class EmployeeRemoveResponse(BaseModel):
    status: Literal["removed"]
    message: str
    removal_record: EmployeeRemovalRecordResponse
