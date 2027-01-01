"""Phase 10 API routes: customer profiles, loyalty ledger, feedback & consent marketing."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status

from app.api.dependencies import AuthPrincipal, require_permission
from app.schemas.phase10 import (
    CampaignCreateRequest,
    CampaignDecisionRequest,
    CampaignDraftCopyRequest,
    CampaignDraftCopyResponse,
    CampaignResponse,
    CampaignUpdateRequest,
    CustomerCreateRequest,
    CustomerFeedbackResponse,
    CustomerResponse,
    CustomerUpdateRequest,
    FeedbackDraftReplyRequest,
    FeedbackDraftReplyResponse,
    FeedbackResolveRequest,
    FeedbackSummaryResponse,
    LoyaltyAdjustRequest,
    LoyaltyTransactionResponse,
    PublicFeedbackCreatedResponse,
    PublicFeedbackCreateRequest,
    RfmInsightsResponse,
)
from app.services import customer_marketing_service as svc

router = APIRouter(tags=["customers_loyalty_marketing"])


@router.get("/customers", response_model=list[CustomerResponse])
async def list_customers(
    principal: AuthPrincipal = Depends(require_permission("orders.read")),
) -> list[CustomerResponse]:
    return await svc.list_customers(principal)


@router.get("/customers/rfm-segments", response_model=RfmInsightsResponse)
async def get_customer_rfm_segments(
    principal: AuthPrincipal = Depends(require_permission("reports.operational.read")),
) -> RfmInsightsResponse:
    return await svc.get_rfm_insights(principal)


@router.post("/customers", response_model=CustomerResponse, status_code=status.HTTP_201_CREATED)
async def create_customer(
    payload: CustomerCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("orders.create")),
) -> CustomerResponse:
    return await svc.create_customer(payload, principal=principal)


@router.patch("/customers/{customer_id}", response_model=CustomerResponse)
async def update_customer(
    customer_id: uuid.UUID,
    payload: CustomerUpdateRequest,
    principal: AuthPrincipal = Depends(require_permission("orders.create")),
) -> CustomerResponse:
    return await svc.update_customer(customer_id, payload, principal=principal)


@router.delete("/customers/{customer_id}")
async def delete_customer(
    customer_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("orders.create")),
) -> dict[str, str]:
    return await svc.delete_customer(customer_id, principal=principal)


@router.post(
    "/customers/{customer_id}/loyalty",
    response_model=LoyaltyTransactionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def adjust_loyalty_points(
    customer_id: uuid.UUID,
    payload: LoyaltyAdjustRequest,
    principal: AuthPrincipal = Depends(require_permission("orders.create")),
) -> LoyaltyTransactionResponse:
    return await svc.adjust_loyalty_points(customer_id, payload, principal=principal)


@router.get(
    "/customers/{customer_id}/loyalty",
    response_model=list[LoyaltyTransactionResponse],
)
async def list_loyalty_transactions(
    customer_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("orders.read")),
) -> list[LoyaltyTransactionResponse]:
    return await svc.list_loyalty_transactions(customer_id, principal=principal)


# ---------------------------------------------------------------------------
# Public Guest Feedback & Staff Review Intelligence
# ---------------------------------------------------------------------------


@router.post(
    "/public/feedback/{org_slug}",
    response_model=PublicFeedbackCreatedResponse,
    status_code=status.HTTP_201_CREATED,
)
async def submit_public_feedback(
    org_slug: str,
    payload: PublicFeedbackCreateRequest,
) -> PublicFeedbackCreatedResponse:
    return await svc.submit_public_feedback(org_slug, payload)


@router.get("/feedback", response_model=list[CustomerFeedbackResponse])
async def list_feedback(
    principal: AuthPrincipal = Depends(require_permission("reports.operational.read")),
) -> list[CustomerFeedbackResponse]:
    return await svc.list_feedback(principal)


@router.get("/feedback/summary", response_model=FeedbackSummaryResponse)
async def get_feedback_summary(
    principal: AuthPrincipal = Depends(require_permission("reports.operational.read")),
) -> FeedbackSummaryResponse:
    return await svc.get_feedback_summary(principal)


@router.patch("/feedback/{feedback_id}", response_model=CustomerFeedbackResponse)
async def resolve_feedback(
    feedback_id: uuid.UUID,
    payload: FeedbackResolveRequest,
    principal: AuthPrincipal = Depends(require_permission("reports.operational.read")),
) -> CustomerFeedbackResponse:
    return await svc.resolve_feedback(feedback_id, payload, principal=principal)


@router.post("/feedback/{feedback_id}/draft-reply", response_model=FeedbackDraftReplyResponse)
async def draft_feedback_reply(
    feedback_id: uuid.UUID,
    payload: FeedbackDraftReplyRequest,
    principal: AuthPrincipal = Depends(require_permission("reports.operational.read")),
) -> FeedbackDraftReplyResponse:
    return await svc.draft_feedback_reply(feedback_id, payload, principal=principal)


# ---------------------------------------------------------------------------
# Consent-Only Approval-Gated Marketing Campaigns
# ---------------------------------------------------------------------------


@router.post("/marketing/campaigns/draft-copy", response_model=CampaignDraftCopyResponse)
async def generate_campaign_copy_draft(
    payload: CampaignDraftCopyRequest,
    principal: AuthPrincipal = Depends(require_permission("products.manage")),
) -> CampaignDraftCopyResponse:
    return await svc.generate_campaign_copy_draft(payload, principal=principal)


@router.get("/marketing/campaigns", response_model=list[CampaignResponse])
async def list_campaigns(
    principal: AuthPrincipal = Depends(require_permission("reports.operational.read")),
) -> list[CampaignResponse]:
    return await svc.list_campaigns(principal)


@router.post(
    "/marketing/campaigns",
    response_model=CampaignResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_campaign(
    payload: CampaignCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("products.manage")),
) -> CampaignResponse:
    return await svc.create_campaign(payload, principal=principal)


@router.post("/marketing/campaigns/{campaign_id}/decision", response_model=CampaignResponse)
async def decide_campaign(
    campaign_id: uuid.UUID,
    payload: CampaignDecisionRequest,
    principal: AuthPrincipal = Depends(require_permission("org.settings.manage")),
) -> CampaignResponse:
    return await svc.decide_campaign(campaign_id, payload, principal=principal)


@router.patch("/marketing/campaigns/{campaign_id}", response_model=CampaignResponse)
async def update_campaign(
    campaign_id: uuid.UUID,
    payload: CampaignUpdateRequest,
    principal: AuthPrincipal = Depends(require_permission("products.manage")),
) -> CampaignResponse:
    return await svc.update_campaign(campaign_id, payload, principal=principal)


@router.delete("/marketing/campaigns/{campaign_id}")
async def delete_campaign(
    campaign_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("products.manage")),
) -> dict[str, str]:
    return await svc.delete_campaign(campaign_id, principal=principal)
