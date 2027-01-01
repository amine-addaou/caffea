"""Pydantic v2 schemas for Phase 10 customer intelligence, loyalty & approval-gated marketing."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

LocaleCode = Literal["fr", "en", "ar", "ary"]
LoyaltyTier = Literal["bronze", "silver", "gold", "vip"]
LoyaltyTxType = Literal["earn", "redeem", "adjustment"]
FeedbackCategory = Literal[
    "service", "quality", "pricing", "cleanliness", "wait_time", "praise", "other"
]
FeedbackSentiment = Literal["positive", "neutral", "negative"]
FeedbackStatus = Literal["open", "in_review", "resolved"]
CampaignType = Literal[
    "promotion", "loyalty_reward", "social_post", "reactivation", "product_launch"
]
TargetSegment = Literal["all_opted_in", "vip_gold", "inactive_30d", "new_customers"]


class CustomerCreateRequest(BaseModel):
    branch_id: uuid.UUID | None = None
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr | None = None
    phone_number: str | None = Field(default=None, max_length=40)
    preferred_locale: LocaleCode = "fr"
    marketing_opt_in: bool = False
    notes: str | None = Field(default=None, max_length=400)


class CustomerUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    email: EmailStr | None = None
    phone_number: str | None = Field(default=None, max_length=40)
    preferred_locale: LocaleCode | None = None
    marketing_opt_in: bool | None = None
    notes: str | None = Field(default=None, max_length=400)


class CustomerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID | None
    full_name: str
    email: str | None
    phone_number: str | None
    preferred_locale: str
    marketing_opt_in: bool
    loyalty_points: int
    loyalty_tier: str
    visits_count: int
    total_spent: Decimal
    notes: str | None
    created_at: datetime


class LoyaltyAdjustRequest(BaseModel):
    transaction_type: LoyaltyTxType
    points: int = Field(gt=0, le=100000)
    reason: str = Field(min_length=3, max_length=300)
    order_id: uuid.UUID | None = None
    spent_amount: Decimal | None = Field(default=None, ge=Decimal("0.00"))


class LoyaltyTransactionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    customer_id: uuid.UUID
    transaction_type: str
    points_delta: int
    balance_before: int
    balance_after: int
    reason: str | None
    created_at: datetime


class PublicFeedbackCreateRequest(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=1500)
    customer_name: str | None = Field(default=None, max_length=120)
    order_number: str | None = Field(default=None, max_length=40)


class PublicFeedbackCreatedResponse(BaseModel):
    id: uuid.UUID
    rating: int
    sentiment: str
    category: str
    message: str


class FeedbackResolveRequest(BaseModel):
    status: FeedbackStatus
    staff_response: str | None = Field(default=None, max_length=1500)


class CustomerFeedbackResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID | None
    order_number: str | None
    customer_name: str | None
    rating: int
    comment: str | None
    category: str
    sentiment: str
    status: str
    staff_response: str | None
    resolved_at: datetime | None
    created_at: datetime


class FeedbackSummaryResponse(BaseModel):
    total_reviews: int
    average_rating: Decimal | None
    positive_count: int
    neutral_count: int
    negative_count: int
    open_complaints_count: int
    by_category: dict[str, int]


class CampaignDraftCopyRequest(BaseModel):
    campaign_type: CampaignType = "promotion"
    locale: LocaleCode = "fr"
    product_name: str | None = Field(default=None, max_length=160)
    discount_percent: Decimal | None = Field(
        default=Decimal("15.00"), ge=Decimal("0"), le=Decimal("100")
    )


class CampaignDraftCopyResponse(BaseModel):
    locale: LocaleCode
    headline: str
    message_body: str
    suggested_promo_code: str


class CampaignCreateRequest(BaseModel):
    branch_id: uuid.UUID | None = None
    name: str = Field(min_length=3, max_length=160)
    campaign_type: CampaignType = "promotion"
    target_segment: TargetSegment = "all_opted_in"
    locale: LocaleCode = "fr"
    headline: str = Field(min_length=3, max_length=180)
    message_body: str = Field(min_length=5, max_length=2000)
    promo_code: str | None = Field(default=None, max_length=40)
    discount_percent: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    starts_at: str | None = Field(default=None, max_length=32)
    ends_at: str | None = Field(default=None, max_length=32)
    conditions_note: str | None = Field(default=None, max_length=300)
    auto_activate: bool = False


class CampaignUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=160)
    campaign_type: CampaignType | None = None
    target_segment: TargetSegment | None = None
    locale: LocaleCode | None = None
    headline: str | None = Field(default=None, min_length=3, max_length=180)
    message_body: str | None = Field(default=None, min_length=5, max_length=2000)
    promo_code: str | None = Field(default=None, max_length=40)
    discount_percent: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    status: Literal["draft", "pending_approval", "active", "paused", "rejected"] | None = None
    starts_at: str | None = Field(default=None, max_length=32)
    ends_at: str | None = Field(default=None, max_length=32)
    conditions_note: str | None = Field(default=None, max_length=300)


class CampaignDecisionRequest(BaseModel):
    decision: Literal["approve_and_activate", "reject"]


class CampaignResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID | None
    name: str
    campaign_type: str
    target_segment: str
    locale: str
    headline: str
    message_body: str
    promo_code: str | None
    discount_percent: Decimal | None
    status: str
    consented_audience_count: int
    starts_at: str | None = None
    ends_at: str | None = None
    conditions_note: str | None = None
    approved_at: datetime | None
    launched_at: datetime | None
    created_at: datetime


class RfmSegmentSummary(BaseModel):
    segment_key: Literal["champions", "loyal_regulars", "new_customers", "at_risk", "hibernating"]
    label_fr: str
    description_fr: str
    customer_count: int
    opted_in_count: int
    total_revenue: Decimal
    recommended_action_fr: str


class SlowMoverPromoSuggestion(BaseModel):
    product_id: uuid.UUID
    product_name: str
    price: Decimal
    currency: str
    units_sold_30d: int
    suggested_discount_pct: int
    suggested_headline_fr: str


class RfmInsightsResponse(BaseModel):
    total_customers: int
    opted_in_total: int
    segments: list[RfmSegmentSummary]
    slow_mover_suggestions: list[SlowMoverPromoSuggestion]


class FeedbackDraftReplyRequest(BaseModel):
    locale: LocaleCode = "fr"


class FeedbackDraftReplyResponse(BaseModel):
    feedback_id: uuid.UUID
    locale: LocaleCode
    draft_reply: str
    requires_human_review: bool = True
