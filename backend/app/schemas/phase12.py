"""Pydantic schemas for Phase 12 subscriptions, entitlements, and commercial billing."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

PlanCode = Literal[
    "trial",
    "basic",
    "professional",
    "advanced_ai",
    "multi_branch",
    "enterprise",
]
SubscriptionStatus = Literal[
    "trialing",
    "active",
    "past_due",
    "grace_period",
    "suspended",
    "cancelled",
]
BillingCycle = Literal["monthly", "annual"]
PaymentProvider = Literal[
    "manual_invoice",
    "cmi_morocco",
    "payzone_morocco",
    "stripe",
]
AddonModule = Literal["smart_vision", "supplier_portal", "automations"]

PROHIBITED_CARD_FIELDS: tuple[str, ...] = (
    "card_number",
    "pan",
    "cvv",
    "cvc",
    "card_cvv",
    "security_code",
    "raw_card",
)


def _reject_raw_card_fields(data: dict[str, object]) -> dict[str, object]:
    for key in data:
        low = str(key).lower()
        for forbidden in PROHIBITED_CARD_FIELDS:
            if forbidden in low:
                raise ValueError(
                    f"Raw payment card attribute '{key}' is strictly prohibited; "
                    "use tokenized provider references only."
                )
    return data


class EntitlementLimitsSchema(BaseModel):
    max_branches: int
    max_employees: int
    monthly_ai_requests: int
    max_camera_channels: int
    storage_mb: int
    report_history_days: int
    monthly_messages_quota: int
    smart_vision_enabled: bool
    supplier_portal_enabled: bool
    automations_enabled: bool


class PlanCatalogEntry(BaseModel):
    plan_code: PlanCode
    name: str
    description: str
    pricing_status: Literal["validated", "on_request"]
    # Excluding VAT. None only when the price is on request.
    monthly_price_mad: Decimal | None = Field(default=None, ge=Decimal("0"))
    entitlements: EntitlementLimitsSchema


class PaymentProviderStatus(BaseModel):
    provider: PaymentProvider
    display_name: str
    region: str
    currencies: list[str]
    configured: bool
    tokenized_only: bool = True
    notes: str


class PlanCatalogResponse(BaseModel):
    plans: list[PlanCatalogEntry]
    providers: list[PaymentProviderStatus]
    pricing_notice: str


class SubscriptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    plan_code: str
    status: str
    billing_cycle: str
    payment_provider: str
    external_customer_ref: str | None
    external_subscription_ref: str | None
    currency: str
    current_period_start: datetime
    current_period_end: datetime
    grace_period_ends_at: datetime | None
    cancel_at_period_end: bool
    data_preservation_locked: bool
    addon_modules: list[str]
    created_at: datetime
    updated_at: datetime


class EntitlementResponse(EntitlementLimitsSchema):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    subscription_id: uuid.UUID


class UsageMetersResponse(BaseModel):
    active_branches: int
    active_employees: int
    monthly_ai_requests_used: int
    registered_cameras: int
    storage_used_mb: Decimal


class SubscriptionSummaryResponse(BaseModel):
    subscription: SubscriptionResponse
    entitlements: EntitlementResponse
    usage: UsageMetersResponse
    grace_period_policy: str
    data_preservation_notice: str


class ChangePlanRequest(BaseModel):
    plan_code: PlanCode
    billing_cycle: BillingCycle = "monthly"
    payment_provider: PaymentProvider = "manual_invoice"
    addon_modules: list[AddonModule] = Field(default_factory=list, max_length=3)
    idempotency_key: str = Field(min_length=8, max_length=128)


class CheckoutSessionRequest(BaseModel):
    plan_code: PlanCode
    billing_cycle: BillingCycle = "monthly"
    payment_provider: PaymentProvider = "cmi_morocco"
    currency: str = Field(default="MAD", min_length=3, max_length=3)
    idempotency_key: str = Field(min_length=8, max_length=128)


class CheckoutSessionResponse(BaseModel):
    billing_event_id: uuid.UUID
    provider: PaymentProvider
    status: Literal["provider_unconfigured", "ready"]
    checkout_url: str | None
    idempotent_replay: bool
    detail: str


class SubscriptionLifecycleRequest(BaseModel):
    target_status: Literal["active", "grace_period", "suspended", "cancelled"]
    grace_days: int = Field(default=14, ge=1, le=60)
    reason: str = Field(min_length=5, max_length=300)
    idempotency_key: str = Field(min_length=8, max_length=128)


class BillingWebhookRequest(BaseModel):
    organization_id: uuid.UUID
    provider: PaymentProvider
    event_type: Literal["payment_succeeded", "payment_failed", "subscription_cancelled"]
    idempotency_key: str = Field(min_length=8, max_length=128)
    amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    currency: str = Field(default="MAD", min_length=3, max_length=3)
    external_subscription_ref: str | None = Field(default=None, max_length=120)
    metadata: dict[str, object] = Field(default_factory=dict)

    @field_validator("metadata")
    @classmethod
    def reject_raw_card_data(cls, value: dict[str, object]) -> dict[str, object]:
        return _reject_raw_card_fields(value)


class BillingWebhookAckResponse(BaseModel):
    billing_event_id: uuid.UUID
    subscription_status: str
    idempotent_replay: bool


class BillingEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    subscription_id: uuid.UUID
    event_type: str
    provider: str
    idempotency_key: str
    amount: Decimal | None
    currency: str
    status: str
    actor_user_id: uuid.UUID | None
    details_json: dict[str, object]
    created_at: datetime
