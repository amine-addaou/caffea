"""Phase 12 commercial subscription, entitlement, and verified webhook API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header, Request, status
from pydantic import ValidationError

from app.api.dependencies import AuthPrincipal, require_permission
from app.core.errors import AppError
from app.schemas.phase12 import (
    BillingEventResponse,
    BillingWebhookAckResponse,
    BillingWebhookRequest,
    ChangePlanRequest,
    CheckoutSessionRequest,
    CheckoutSessionResponse,
    PlanCatalogResponse,
    SubscriptionLifecycleRequest,
    SubscriptionSummaryResponse,
)
from app.services import billing_service as svc

router = APIRouter(prefix="/billing", tags=["subscriptions_and_billing"])


@router.get("/plans", response_model=PlanCatalogResponse)
async def get_plan_catalog() -> PlanCatalogResponse:
    return svc.list_plan_catalog()


@router.get("/subscription", response_model=SubscriptionSummaryResponse)
async def get_current_subscription(
    principal: AuthPrincipal = Depends(require_permission("org.read")),
) -> SubscriptionSummaryResponse:
    return await svc.get_subscription_summary(principal)


@router.post("/subscription/plan", response_model=SubscriptionSummaryResponse)
async def change_subscription_plan(
    payload: ChangePlanRequest,
    principal: AuthPrincipal = Depends(require_permission("billing.manage")),
) -> SubscriptionSummaryResponse:
    return await svc.change_subscription_plan(payload, principal=principal)


@router.post(
    "/checkout",
    response_model=CheckoutSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def initiate_billing_checkout(
    payload: CheckoutSessionRequest,
    principal: AuthPrincipal = Depends(require_permission("billing.manage")),
) -> CheckoutSessionResponse:
    return await svc.initiate_checkout(payload, principal=principal)


@router.post("/subscription/lifecycle", response_model=SubscriptionSummaryResponse)
async def update_subscription_lifecycle(
    payload: SubscriptionLifecycleRequest,
    principal: AuthPrincipal = Depends(require_permission("billing.manage")),
) -> SubscriptionSummaryResponse:
    return await svc.update_subscription_lifecycle(payload, principal=principal)


@router.get("/events", response_model=list[BillingEventResponse])
async def list_billing_events(
    principal: AuthPrincipal = Depends(require_permission("billing.manage")),
) -> list[BillingEventResponse]:
    return await svc.list_billing_events(principal)


@router.post("/webhooks", response_model=BillingWebhookAckResponse)
async def receive_billing_webhook(
    request: Request,
    x_billing_signature: str | None = Header(default=None, alias="X-Billing-Signature"),
) -> BillingWebhookAckResponse:
    raw_body = await request.body()
    try:
        payload = BillingWebhookRequest.model_validate_json(raw_body)
    except ValidationError as exc:
        raise AppError(
            code="validation_error",
            title="Invalid Billing Webhook Payload",
            detail=exc.errors()[0].get("msg", "Invalid webhook payload."),
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        ) from exc
    return await svc.process_billing_webhook(
        payload,
        raw_body=raw_body,
        signature_header=x_billing_signature,
    )
