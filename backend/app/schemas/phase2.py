"""Pydantic v2 request and response schemas for Phase 2 auth, orgs, branches, and audit."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.core.config import SupportedLocale

# ---------------------------------------------------------------------------
# Auth & Identity Schemas
# ---------------------------------------------------------------------------


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    phone_number: str | None = Field(default=None, max_length=40)
    password: str = Field(min_length=10, max_length=128)
    password_confirm: str | None = Field(default=None, max_length=128)
    preferred_ui_locale: SupportedLocale = "fr"
    preferred_ai_locale: SupportedLocale = "fr"
    country: str = Field(default="MA", min_length=2, max_length=2)
    timezone: str = Field(default="Africa/Casablanca", min_length=2, max_length=64)
    website: str | None = Field(default=None, max_length=128)

    @field_validator("full_name")
    @classmethod
    def _clean_name(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 2:
            raise ValueError("Full name must contain at least 2 non-space characters.")
        return cleaned

    @field_validator("country")
    @classmethod
    def _upper_country(cls, v: str) -> str:
        return v.upper()

    @model_validator(mode="after")
    def _validate_security_checks(self) -> RegisterRequest:
        if self.website and self.website.strip():
            raise ValueError("Automated registration rejected.")
        if self.password_confirm is not None and self.password != self.password_confirm:
            raise ValueError("Passwords do not match.")
        return self


class ResendVerificationRequest(BaseModel):
    email: EmailStr


class ResendVerificationResponse(BaseModel):
    message: str
    email_delivery_status: Literal["sent", "dev_bypass", "not_configured", "failed"] = "dev_bypass"
    dev_verification_token: str | None = None


class RegisterResponse(BaseModel):
    user_id: uuid.UUID
    email: str
    full_name: str
    email_verified: bool
    message: str
    email_delivery_status: Literal["sent", "dev_bypass", "not_configured", "failed"] = "dev_bypass"
    dev_verification_token: str | None = None


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=16, max_length=256)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    mfa_code: str | None = Field(default=None, max_length=32)


class LoginResponse(BaseModel):
    status: Literal["authenticated", "mfa_required"]
    csrf_token: str | None = None
    user_id: uuid.UUID | None = None
    active_organization_id: uuid.UUID | None = None


class PasswordResetRequestPayload(BaseModel):
    email: EmailStr


class PasswordResetRequestResponse(BaseModel):
    message: str
    email_delivery_status: Literal["sent", "dev_bypass", "not_configured", "failed"] = "dev_bypass"
    dev_reset_token: str | None = None


class PasswordResetConfirmRequest(BaseModel):
    token: str = Field(min_length=16, max_length=256)
    new_password: str = Field(min_length=10, max_length=128)


class StepUpRequest(BaseModel):
    password: str | None = Field(default=None, max_length=128)
    mfa_code: str | None = Field(default=None, max_length=32)


class StepUpResponse(BaseModel):
    verified: bool
    valid_for_minutes: int


class MfaSetupResponse(BaseModel):
    secret: str
    provisioning_uri: str
    recovery_codes: list[str]


class MfaConfirmRequest(BaseModel):
    code: str = Field(min_length=6, max_length=10)


class SwitchOrganizationRequest(BaseModel):
    organization_id: uuid.UUID


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    phone_number: str | None = Field(default=None, max_length=40)
    preferred_ui_locale: SupportedLocale | None = None
    preferred_ai_locale: SupportedLocale | None = None
    timezone: str | None = Field(default=None, min_length=2, max_length=64)

    @field_validator("full_name")
    @classmethod
    def _clean_profile_name(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        if len(cleaned) < 2:
            raise ValueError("Full name must contain at least 2 characters.")
        return cleaned


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)
    confirm_new_password: str = Field(min_length=10, max_length=128)
    revoke_other_sessions: bool = True

    @model_validator(mode="after")
    def _check_passwords(self) -> PasswordChangeRequest:
        if self.new_password != self.confirm_new_password:
            raise ValueError("New passwords do not match.")
        if self.new_password == self.current_password:
            raise ValueError("New password must differ from current password.")
        return self


class ActiveSessionResponse(BaseModel):
    id: uuid.UUID
    ip_address: str | None
    user_agent: str | None
    created_at: datetime
    last_seen_at: datetime | None
    is_current: bool


class DeleteAccountRequest(BaseModel):
    confirm_password: str = Field(min_length=1, max_length=128)
    confirmation_phrase: str = Field(min_length=3, max_length=32)
    mfa_code: str | None = Field(default=None, max_length=32)

    @field_validator("confirmation_phrase")
    @classmethod
    def _check_phrase(cls, v: str) -> str:
        cleaned = v.strip().upper()
        if cleaned not in {"SUPPRIMER", "DELETE"}:
            raise ValueError("Please type SUPPRIMER (or DELETE) to confirm account deletion.")
        return cleaned


class DeleteAccountResponse(BaseModel):
    status: Literal["deleted"]
    message: str
    sessions_revoked: int


class MembershipSummary(BaseModel):
    membership_id: uuid.UUID
    organization_id: uuid.UUID
    organization_name: str
    organization_slug: str
    role_slug: str
    role_name: str
    all_branches: bool
    status: str


class UserProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str
    phone_number: str | None
    email_verified: bool
    preferred_ui_locale: str
    preferred_ai_locale: str
    country: str
    timezone: str
    mfa_enabled: bool


class AuthMeResponse(BaseModel):
    user: UserProfileResponse
    active_organization_id: uuid.UUID | None
    active_role_slug: str | None
    permissions: list[str]
    step_up_active: bool
    memberships: list[MembershipSummary]


# ---------------------------------------------------------------------------
# Organizations, Onboarding & Branches Schemas
# ---------------------------------------------------------------------------

EquipmentChoice = Literal["none", "basic", "connected"]


class EquipmentQuestionnaire(BaseModel):
    """Every equipment question explicitly allows 'none' (I don't have this equipment)."""

    pos_system: EquipmentChoice = "none"
    cameras: EquipmentChoice = "none"
    barcode_scanner: EquipmentChoice = "none"
    receipt_printer: EquipmentChoice = "none"
    kitchen_display: EquipmentChoice = "none"
    payment_terminal: EquipmentChoice = "none"
    refrigerator_sensors: EquipmentChoice = "none"
    coffee_machines: EquipmentChoice = "none"
    network_equipment: EquipmentChoice = "none"


def _validate_safe_logo_data_url(v: str | None) -> str | None:
    if v is None:
        return None
    cleaned = v.strip()
    if not cleaned:
        return ""
    allowed_prefixes = (
        "data:image/png;base64,",
        "data:image/jpeg;base64,",
        "data:image/jpg;base64,",
        "data:image/webp;base64,",
    )
    if not cleaned.startswith(allowed_prefixes):
        raise ValueError("Logo must be a valid PNG, JPEG, or WebP image (SVG is not allowed).")
    if len(cleaned) > 260_000:
        raise ValueError("Logo image is too large (max ~180 KB after compression).")
    return cleaned


class CreateOrganizationRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    business_category: str = Field(default="specialty_cafe", max_length=64)
    description: str | None = Field(default=None, max_length=1000)
    country: str = Field(default="MA", min_length=2, max_length=2)
    city: str | None = Field(default=None, max_length=120)
    address: str | None = Field(default=None, max_length=300)
    contact_email: EmailStr | None = None
    contact_phone: str | None = Field(default=None, max_length=40)
    currency: str = Field(default="MAD", min_length=3, max_length=3)
    timezone: str = Field(default="Africa/Casablanca", max_length=64)
    reporting_language: SupportedLocale = "fr"
    tax_rate_percent: Decimal = Field(default=Decimal("20.00"), ge=Decimal("0"), le=Decimal("100"))
    table_capacity: int = Field(default=12, ge=0, le=5000)
    first_branch_name: str = Field(default="Branche Principale", min_length=2, max_length=160)
    opening_hours: dict[str, Any] | None = None
    logo_data_url: str | None = None

    @field_validator("country", "currency")
    @classmethod
    def _upper(cls, v: str) -> str:
        return v.upper()

    @field_validator("logo_data_url")
    @classmethod
    def _safe_logo(cls, v: str | None) -> str | None:
        return _validate_safe_logo_data_url(v)


class UpdateOrganizationRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    business_category: str | None = Field(default=None, max_length=64)
    address: str | None = Field(default=None, max_length=300)
    country: str | None = Field(default=None, min_length=2, max_length=2)
    city: str | None = Field(default=None, max_length=120)
    contact_email: EmailStr | None = None
    contact_phone: str | None = Field(default=None, max_length=40)
    website: str | None = Field(default=None, max_length=255)
    social_links: dict[str, str] | None = None
    opening_hours: dict[str, Any] | None = None
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    timezone: str | None = Field(default=None, max_length=64)
    reporting_language: SupportedLocale | None = None
    tax_rate_percent: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    tax_identifier: str | None = Field(default=None, max_length=64)
    table_capacity: int | None = Field(default=None, ge=0, le=5000)
    logo_data_url: str | None = None
    daily_report_enabled: bool | None = None
    daily_report_email: EmailStr | None = None
    daily_report_telegram_enabled: bool | None = None
    daily_report_telegram_chat_id: str | None = Field(default=None, max_length=32)
    owner_telegram_username: str | None = Field(default=None, max_length=64)

    @field_validator("logo_data_url")
    @classmethod
    def _safe_logo_update(cls, v: str | None) -> str | None:
        return _validate_safe_logo_data_url(v)


class OnboardingRequest(BaseModel):
    equipment: EquipmentQuestionnaire
    desired_modules: dict[str, bool] = Field(default_factory=dict)
    opening_hours: dict[str, Any] = Field(default_factory=dict)


class OrganizationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    logo_data_url: str | None = None
    daily_report_enabled: bool = True
    daily_report_email: str | None = None
    daily_report_telegram_enabled: bool = True
    daily_report_telegram_chat_id: str | None = None
    owner_telegram_username: str | None = None
    description: str | None
    business_category: str
    address: str | None
    country: str
    city: str | None
    contact_email: str | None
    contact_phone: str | None
    website: str | None
    social_links: dict[str, str]
    opening_hours: dict[str, Any]
    currency: str
    timezone: str
    reporting_language: str
    tax_rate_percent: Decimal
    tax_identifier: str | None
    table_capacity: int
    equipment_profile: dict[str, str]
    enabled_modules: dict[str, bool]
    onboarding_completed_at: datetime | None
    status: str
    created_at: datetime


class BranchCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    code: str = Field(min_length=2, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    address: str | None = Field(default=None, max_length=300)
    city: str | None = Field(default=None, max_length=120)
    country: str = Field(default="MA", min_length=2, max_length=2)
    phone: str | None = Field(default=None, max_length=40)
    timezone: str = Field(default="Africa/Casablanca", max_length=64)
    table_capacity: int = Field(default=10, ge=0, le=5000)

    @field_validator("code", "country")
    @classmethod
    def _upper(cls, v: str) -> str:
        return v.upper()


class BranchUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    address: str | None = Field(default=None, max_length=300)
    city: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    timezone: str | None = Field(default=None, max_length=64)
    table_capacity: int | None = Field(default=None, ge=0, le=5000)
    is_active: bool | None = None


class BranchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    code: str
    address: str | None
    city: str | None
    country: str
    phone: str | None
    timezone: str
    table_capacity: int
    is_primary: bool
    is_active: bool
    created_at: datetime


class RoleResponse(BaseModel):
    id: uuid.UUID
    slug: str
    name: str
    description: str | None
    is_system: bool
    permissions: list[str]


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID | None
    branch_id: uuid.UUID | None
    actor_user_id: uuid.UUID | None
    action: str
    resource_type: str
    resource_id: str | None
    status: str
    ip_address: str | None
    request_id: str | None
    details: dict[str, Any]
    created_at: datetime
