"""Phase 12 commercial subscription, backend entitlement enforcement, and billing service.

Core policies:
- Every new café automatically starts on a non-expiring-data 14-day `trial` tier.
- Plan prices are the monthly MAD amounts, excluding VAT, approved on 2026-12-30.
- Backend strictly enforces quotas (branches, employees, cameras, smart vision) on writes.
- Expired/suspended subscriptions NEVER delete café business data (read/export preserved).
- External payment providers (CMI, Payzone, Stripe) require verified merchant credentials and
  HMAC-SHA256 webhook signature verification; raw card data is strictly prohibited.
"""

from __future__ import annotations

import hashlib
import hmac
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi import status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.provider_usage import ProviderCall
from app.api.dependencies import AuthPrincipal
from app.core.config import Settings, get_settings
from app.core.errors import AppError, UnauthorizedError
from app.database.session import db_session, tenant_scoped_session
from app.models.ai import AIRequestReservation, AIUsageLedger
from app.models.billing import BillingEvent, Subscription, SubscriptionEntitlement
from app.models.employees import EmployeeProfile, FileMetadata
from app.models.tenant import Branch, Organization
from app.models.vision import CameraDevice
from app.schemas.phase12 import (
    BillingEventResponse,
    BillingWebhookAckResponse,
    BillingWebhookRequest,
    ChangePlanRequest,
    CheckoutSessionRequest,
    CheckoutSessionResponse,
    EntitlementLimitsSchema,
    EntitlementResponse,
    PaymentProviderStatus,
    PlanCatalogEntry,
    PlanCatalogResponse,
    PlanCode,
    SubscriptionLifecycleRequest,
    SubscriptionResponse,
    SubscriptionSummaryResponse,
    UsageMetersResponse,
)
from app.services.audit_service import record_audit_event

PLAN_TEMPLATES: dict[PlanCode, PlanCatalogEntry] = {
    "trial": PlanCatalogEntry(
        plan_code="trial",
        pricing_status="validated",
        monthly_price_mad=Decimal("0"),
        name="Trial / Evaluation",
        description="14-day evaluation with zero hardware required to test core café operations.",
        entitlements=EntitlementLimitsSchema(
            max_branches=3,
            max_employees=15,
            monthly_ai_requests=200,
            max_camera_channels=2,
            storage_mb=500,
            report_history_days=90,
            monthly_messages_quota=500,
            smart_vision_enabled=True,
            supplier_portal_enabled=True,
            automations_enabled=True,
        ),
    ),
    "basic": PlanCatalogEntry(
        plan_code="basic",
        pricing_status="validated",
        monthly_price_mad=Decimal("199"),
        name="Basic Café",
        description=(
            "Single-branch digital menu, QR ordering, tables, inventory, and employee controls."
        ),
        entitlements=EntitlementLimitsSchema(
            max_branches=1,
            max_employees=8,
            monthly_ai_requests=100,
            max_camera_channels=0,
            storage_mb=500,
            report_history_days=90,
            monthly_messages_quota=250,
            smart_vision_enabled=False,
            supplier_portal_enabled=False,
            automations_enabled=False,
        ),
    ),
    "professional": PlanCatalogEntry(
        plan_code="professional",
        pricing_status="validated",
        monthly_price_mad=Decimal("399"),
        name="Professional",
        description=(
            "Multi-shift café with supplier portal, preventive maintenance, BI, and automations."
        ),
        entitlements=EntitlementLimitsSchema(
            max_branches=3,
            max_employees=30,
            monthly_ai_requests=500,
            max_camera_channels=2,
            storage_mb=2048,
            report_history_days=365,
            monthly_messages_quota=2000,
            smart_vision_enabled=False,
            supplier_portal_enabled=True,
            automations_enabled=True,
        ),
    ),
    "advanced_ai": PlanCatalogEntry(
        plan_code="advanced_ai",
        pricing_status="validated",
        monthly_price_mad=Decimal("799"),
        name="Advanced AI & Vision",
        description=(
            "Expanded AI Agent Team quotas, forecasting, and optional edge Smart Vision channels."
        ),
        entitlements=EntitlementLimitsSchema(
            max_branches=5,
            max_employees=60,
            monthly_ai_requests=2500,
            max_camera_channels=8,
            storage_mb=10240,
            report_history_days=730,
            monthly_messages_quota=10000,
            smart_vision_enabled=True,
            supplier_portal_enabled=True,
            automations_enabled=True,
        ),
    ),
    "multi_branch": PlanCatalogEntry(
        plan_code="multi_branch",
        pricing_status="validated",
        monthly_price_mad=Decimal("1499"),
        name="Multi-Branch Group",
        description="Cross-branch comparisons, inter-branch stock transfers, and group governance.",
        entitlements=EntitlementLimitsSchema(
            max_branches=25,
            max_employees=250,
            monthly_ai_requests=10000,
            max_camera_channels=32,
            storage_mb=51200,
            report_history_days=1825,
            monthly_messages_quota=50000,
            smart_vision_enabled=True,
            supplier_portal_enabled=True,
            automations_enabled=True,
        ),
    ),
    "enterprise": PlanCatalogEntry(
        plan_code="enterprise",
        pricing_status="on_request",
        name="Enterprise Hospitality",
        description="Custom multi-region limits, dedicated onboarding, and SLA support.",
        entitlements=EntitlementLimitsSchema(
            max_branches=200,
            max_employees=2000,
            monthly_ai_requests=100000,
            max_camera_channels=256,
            storage_mb=204800,
            report_history_days=3650,
            monthly_messages_quota=500000,
            smart_vision_enabled=True,
            supplier_portal_enabled=True,
            automations_enabled=True,
        ),
    ),
}

GRACE_PERIOD_POLICY = (
    "When a billing period expires without settlement, organizations enter a 14-day grace period "
    "with read access preserved. After grace-period expiry, new resource expansion pauses while "
    "historical orders, audit logs, and reports remain strictly accessible for export."
)

DATA_PRESERVATION_NOTICE = (
    "AI CAFÉ INTELLIGENCE never silently deletes customer business data due to subscription expiry "
    "(enforced by database invariant data_preservation_locked = TRUE)."
)

PRICING_NOTICE = (
    "Monthly prices in MAD, excluding VAT. Annual billing, the Smart Vision add-on and the "
    "Enterprise plan are priced on request."
)


def _apply_plan_and_addons(
    plan_code: PlanCode, addons: list[str]
) -> EntitlementLimitsSchema:
    base = PLAN_TEMPLATES[plan_code].entitlements.model_copy()
    if "smart_vision" in addons:
        base.smart_vision_enabled = True
        base.max_camera_channels = max(base.max_camera_channels, 4)
    if "supplier_portal" in addons:
        base.supplier_portal_enabled = True
    if "automations" in addons:
        base.automations_enabled = True
    return base


async def provision_trial_subscription(
    db: AsyncSession, *, organization_id: uuid.UUID, currency: str = "MAD"
) -> tuple[Subscription, SubscriptionEntitlement]:
    """Create initial trial subscription & entitlements for a newly provisioned café."""
    now = datetime.now(UTC)
    template = PLAN_TEMPLATES["trial"].entitlements
    sub = Subscription(
        organization_id=organization_id,
        plan_code="trial",
        status="trialing",
        billing_cycle="monthly",
        payment_provider="manual_invoice",
        currency=currency.upper(),
        current_period_start=now,
        current_period_end=now + timedelta(days=14),
        data_preservation_locked=True,
        addon_modules=[],
    )
    db.add(sub)
    await db.flush()

    ent = SubscriptionEntitlement(
        organization_id=organization_id,
        subscription_id=sub.id,
        max_branches=template.max_branches,
        max_employees=template.max_employees,
        monthly_ai_requests=template.monthly_ai_requests,
        max_camera_channels=template.max_camera_channels,
        storage_mb=template.storage_mb,
        report_history_days=template.report_history_days,
        monthly_messages_quota=template.monthly_messages_quota,
        smart_vision_enabled=template.smart_vision_enabled,
        supplier_portal_enabled=template.supplier_portal_enabled,
        automations_enabled=template.automations_enabled,
    )
    db.add(ent)
    db.add(
        BillingEvent(
            organization_id=organization_id,
            subscription_id=sub.id,
            event_type="subscription_provisioned",
            provider="manual_invoice",
            idempotency_key=f"provision-{organization_id}",
            currency=currency.upper(),
            status="recorded",
            details_json={"plan_code": "trial", "trial_days": 14},
        )
    )
    await db.flush()
    return sub, ent


async def ensure_subscription_for_org(
    db: AsyncSession, organization_id: uuid.UUID, *, lock: bool = False,
) -> tuple[Subscription, SubscriptionEntitlement]:
    """Fetch org subscription & entitlements, lazily provisioning trial if pre-Phase 12."""
    stmt = select(Subscription).where(Subscription.organization_id == organization_id)
    if lock:
        stmt = stmt.with_for_update()
    sub = await db.scalar(stmt)
    if sub is None:
        org = (
            await db.execute(
                select(Organization).where(Organization.id == organization_id).with_for_update()
            )
        ).scalar_one()
        sub = await db.scalar(stmt)
        if sub is None:
            return await provision_trial_subscription(
                db, organization_id=organization_id, currency=org.currency
            )
    ent = (
        await db.execute(
            select(SubscriptionEntitlement).where(
                SubscriptionEntitlement.subscription_id == sub.id
            )
        )
    ).scalar_one()
    return sub, ent


def _assert_not_suspended(sub: Subscription) -> None:
    if sub.status in {"suspended", "cancelled"}:
        raise AppError(
            code="subscription_suspended_read_only",
            title="Subscription Suspended (Data Preserved)",
            detail=(
                "Your subscription is currently suspended. All historical business data remains "
                "safely preserved and readable, but creating new resources requires reactivation."
            ),
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
        )


def ai_usage_period_start(now: datetime) -> datetime:
    return now.astimezone(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


async def reserve_ai_request(db: AsyncSession, organization_id: uuid.UUID) -> uuid.UUID:
    """Reserve one monthly slot, serializing admissions for the organization."""
    await db.execute(
        select(Organization.id).where(Organization.id == organization_id).with_for_update()
    )
    sub, ent = await ensure_subscription_for_org(db, organization_id, lock=True)
    _assert_not_suspended(sub)
    now = datetime.now(UTC)
    month_start = ai_usage_period_start(now)
    await db.execute(
        delete(AIRequestReservation).where(
            AIRequestReservation.organization_id == organization_id,
            AIRequestReservation.expires_at <= now,
        )
    )
    completed = select(func.count(AIUsageLedger.id)).where(
        AIUsageLedger.organization_id == organization_id, AIUsageLedger.created_at >= month_start
    ).scalar_subquery()
    in_flight = select(func.count(AIRequestReservation.id)).where(
        AIRequestReservation.organization_id == organization_id,
        AIRequestReservation.created_at >= month_start,
        AIRequestReservation.expires_at > now,
    ).scalar_subquery()
    # One statement ensures an in-flight turn being finalized is counted exactly once.
    used = (await db.execute(select(completed + in_flight))).scalar_one()
    if used >= ent.monthly_ai_requests:
        raise AppError(
            code="ai_quota_exceeded",
            title="AI Monthly Quota Reached",
            detail=(
                f"The '{sub.plan_code}' plan allows {ent.monthly_ai_requests} AI requests monthly. "
                "Requests in progress count toward this limit."
            ),
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )
    reservation = AIRequestReservation(
        organization_id=organization_id, created_at=now, expires_at=now + timedelta(minutes=10)
    )
    db.add(reservation)
    await db.flush()
    return reservation.id


async def remove_ai_reservation(
    db: AsyncSession, *, organization_id: uuid.UUID, reservation_id: uuid.UUID,
    active_at: datetime | None = None,
) -> datetime | None:
    """Release a slot, or consume an unexpired slot in the same transaction as metering."""
    stmt = delete(AIRequestReservation).where(
        AIRequestReservation.organization_id == organization_id,
        AIRequestReservation.id == reservation_id,
    )
    if active_at is not None:
        stmt = stmt.where(AIRequestReservation.expires_at > active_at)
    return (await db.execute(stmt.returning(AIRequestReservation.created_at))).scalar_one_or_none()


async def record_ai_usage(
    db: AsyncSession,
    *,
    usage: AIUsageLedger,
    calls: list[ProviderCall],
    settings: Settings,
    interrupted: bool = False,
) -> None:
    if calls:
        usage.provider_name = calls[0].provider
        usage.model_name = calls[0].model
        usage.input_tokens = sum(call.counts()[0] for call in calls)
        usage.output_tokens = sum(call.counts()[1] for call in calls)
        usage.estimated_cost_usd = sum(
            (call.estimated_cost(settings) for call in calls), Decimal(0)
        )
        unfinished_calls = sum(not call.finished for call in calls)
        calls_missing_usage = sum(
            call.input_tokens is None or call.output_tokens is None for call in calls
        )
        if interrupted or unfinished_calls or calls_missing_usage:
            await record_audit_event(
                db,
                action="ai.provider_usage_incomplete",
                resource_type="ai_usage_ledger",
                resource_id=str(usage.id),
                organization_id=usage.organization_id,
                actor_user_id=usage.user_id,
                details={
                    "interrupted": interrupted,
                    "provider_calls": len(calls),
                    "unfinished_calls": unfinished_calls,
                    "calls_missing_usage": calls_missing_usage,
                },
            )
    db.add(usage)


async def finalize_interrupted_ai_request(
    db: AsyncSession,
    *,
    principal: AuthPrincipal,
    reservation_id: uuid.UUID,
    calls: list[ProviderCall],
    settings: Settings,
    latency_ms: int,
) -> None:
    assert principal.organization_id is not None
    admitted_at = await remove_ai_reservation(
        db, organization_id=principal.organization_id, reservation_id=reservation_id
    )
    if admitted_at is None or not calls:
        return
    usage = AIUsageLedger(
        id=reservation_id,
        organization_id=principal.organization_id,
        user_id=principal.user_id,
        latency_ms=latency_ms,
        created_at=admitted_at,
    )
    await record_ai_usage(db, usage=usage, calls=calls, settings=settings, interrupted=True)


async def enforce_branch_entitlement(db: AsyncSession, organization_id: uuid.UUID) -> None:
    sub, ent = await ensure_subscription_for_org(db, organization_id)
    _assert_not_suspended(sub)
    current = int(
        (
            await db.execute(select(func.count(Branch.id)).where(Branch.is_active.is_(True)))
        ).scalar_one()
        or 0
    )
    if current >= ent.max_branches:
        raise AppError(
            code="entitlement_limit_reached",
            title="Branch Limit Reached",
            detail=(
                f"Your '{sub.plan_code}' plan allows up to {ent.max_branches} active branch(es). "
                "Upgrade your subscription plan to add more branches."
            ),
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
        )


async def enforce_employee_entitlement(db: AsyncSession, organization_id: uuid.UUID) -> None:
    sub, ent = await ensure_subscription_for_org(db, organization_id)
    _assert_not_suspended(sub)
    current = int(
        (
            await db.execute(
                select(func.count(EmployeeProfile.id)).where(
                    EmployeeProfile.employment_status != "removed"
                )
            )
        ).scalar_one()
        or 0
    )
    if current >= ent.max_employees:
        raise AppError(
            code="entitlement_limit_reached",
            title="Employee Limit Reached",
            detail=(
                f"Your '{sub.plan_code}' plan allows up to {ent.max_employees} active employees. "
                "Upgrade your plan to register additional staff profiles."
            ),
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
        )


async def enforce_camera_entitlement(db: AsyncSession, organization_id: uuid.UUID) -> None:
    sub, ent = await ensure_subscription_for_org(db, organization_id)
    _assert_not_suspended(sub)
    if not ent.smart_vision_enabled or ent.max_camera_channels == 0:
        raise AppError(
            code="entitlement_module_disabled",
            title="Smart Vision Module Not Included",
            detail=(
                f"Optional Smart Vision is not enabled on your '{sub.plan_code}' plan. "
                "Enable the Smart Vision add-on or upgrade to Advanced AI."
            ),
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
        )
    current = int(
        (
            await db.execute(
                select(func.count(CameraDevice.id)).where(CameraDevice.status != "disabled")
            )
        ).scalar_one()
        or 0
    )
    if current >= ent.max_camera_channels:
        raise AppError(
            code="entitlement_limit_reached",
            title="Camera Channel Limit Reached",
            detail=(
                f"Your '{sub.plan_code}' plan supports up to {ent.max_camera_channels} camera "
                "channel(s). Upgrade your plan to add more cameras."
            ),
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
        )


def list_plan_catalog() -> PlanCatalogResponse:
    settings = get_settings()
    providers = [
        PaymentProviderStatus(
            provider="manual_invoice",
            display_name="Manual B2B Invoice / Bank Transfer (RIB)",
            region="Morocco & International",
            currencies=["MAD", "EUR", "USD"],
            configured=True,
            notes="Always available fallback for pilot cafés and annual B2B hospitality contracts.",
        ),
        PaymentProviderStatus(
            provider="cmi_morocco",
            display_name="CMI — Centre Monétique Interbancaire",
            region="Morocco (Local Cards)",
            currencies=["MAD"],
            configured=bool(settings.cmi_merchant_id),
            notes=(
                "Requires Moroccan merchant onboarding & approved CMI payment gateway credentials."
            ),
        ),
        PaymentProviderStatus(
            provider="payzone_morocco",
            display_name="Payzone Morocco",
            region="Morocco (Local & International Cards)",
            currencies=["MAD"],
            configured=bool(settings.payzone_merchant_id),
            notes="Requires merchant agreement and configured Payzone merchant credentials.",
        ),
        PaymentProviderStatus(
            provider="stripe",
            display_name="Stripe Billing",
            region="International",
            currencies=["EUR", "USD", "MAD"],
            configured=bool(settings.stripe_secret_key),
            notes="Requires Stripe account approval and configured API/webhook secrets.",
        ),
    ]
    return PlanCatalogResponse(
        plans=list(PLAN_TEMPLATES.values()),
        providers=providers,
        pricing_notice=PRICING_NOTICE,
    )


async def get_subscription_summary(principal: AuthPrincipal) -> SubscriptionSummaryResponse:
    assert principal.organization_id is not None
    month_start = ai_usage_period_start(datetime.now(UTC))

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        sub, ent = await ensure_subscription_for_org(db, principal.organization_id)
        active_branches = int(
            (
                await db.execute(select(func.count(Branch.id)).where(Branch.is_active.is_(True)))
            ).scalar_one()
            or 0
        )
        active_employees = int(
            (
                await db.execute(
                    select(func.count(EmployeeProfile.id)).where(
                        EmployeeProfile.employment_status != "removed"
                    )
                )
            ).scalar_one()
            or 0
        )
        ai_requests = int(
            (
                await db.execute(
                    select(func.count(AIUsageLedger.id)).where(
                        AIUsageLedger.created_at >= month_start
                    )
                )
            ).scalar_one()
            or 0
        )
        cameras_count = int(
            (
                await db.execute(
                    select(func.count(CameraDevice.id)).where(CameraDevice.status != "disabled")
                )
            ).scalar_one()
            or 0
        )
        storage_bytes = int(
            (
                await db.execute(select(func.coalesce(func.sum(FileMetadata.size_bytes), 0)))
            ).scalar_one()
            or 0
        )
        storage_mb = (Decimal(storage_bytes) / Decimal(1024 * 1024)).quantize(Decimal("0.01"))

        return SubscriptionSummaryResponse(
            subscription=SubscriptionResponse.model_validate(sub),
            entitlements=EntitlementResponse.model_validate(ent),
            usage=UsageMetersResponse(
                active_branches=active_branches,
                active_employees=active_employees,
                monthly_ai_requests_used=ai_requests,
                registered_cameras=cameras_count,
                storage_used_mb=storage_mb,
            ),
            grace_period_policy=GRACE_PERIOD_POLICY,
            data_preservation_notice=DATA_PRESERVATION_NOTICE,
        )


async def change_subscription_plan(
    payload: ChangePlanRequest, *, principal: AuthPrincipal
) -> SubscriptionSummaryResponse:
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        sub, ent = await ensure_subscription_for_org(db, principal.organization_id)
        existing_evt = (
            await db.execute(
                select(BillingEvent).where(BillingEvent.idempotency_key == payload.idempotency_key)
            )
        ).scalar_one_or_none()
        if existing_evt is None:
            deduped_addons: list[str] = [str(m) for m in dict.fromkeys(payload.addon_modules)]
            limits = _apply_plan_and_addons(payload.plan_code, deduped_addons)
            prev_plan = sub.plan_code
            sub.plan_code = payload.plan_code
            sub.billing_cycle = payload.billing_cycle
            sub.payment_provider = payload.payment_provider
            sub.addon_modules = deduped_addons
            if sub.status in {"trialing", "grace_period", "suspended"}:
                sub.status = "active"
                sub.grace_period_ends_at = None

            ent.max_branches = limits.max_branches
            ent.max_employees = limits.max_employees
            ent.monthly_ai_requests = limits.monthly_ai_requests
            ent.max_camera_channels = limits.max_camera_channels
            ent.storage_mb = limits.storage_mb
            ent.report_history_days = limits.report_history_days
            ent.monthly_messages_quota = limits.monthly_messages_quota
            ent.smart_vision_enabled = limits.smart_vision_enabled
            ent.supplier_portal_enabled = limits.supplier_portal_enabled
            ent.automations_enabled = limits.automations_enabled

            db.add(
                BillingEvent(
                    organization_id=principal.organization_id,
                    subscription_id=sub.id,
                    event_type="plan_changed",
                    provider=payload.payment_provider,
                    idempotency_key=payload.idempotency_key,
                    currency=sub.currency,
                    status="processed",
                    actor_user_id=principal.user_id,
                    details_json={
                        "previous_plan": prev_plan,
                        "new_plan": payload.plan_code,
                        "billing_cycle": payload.billing_cycle,
                        "addon_modules": deduped_addons,
                    },
                )
            )
            await record_audit_event(
                db,
                action="billing.plan_changed",
                resource_type="subscription",
                resource_id=str(sub.id),
                organization_id=principal.organization_id,
                actor_user_id=principal.user_id,
                ip_address=principal.ip_address,
                user_agent=principal.user_agent,
                details={
                    "previous_plan": prev_plan,
                    "new_plan": payload.plan_code,
                    "addon_modules": deduped_addons,
                },
            )
            await db.flush()

    return await get_subscription_summary(principal)


async def initiate_checkout(
    payload: CheckoutSessionRequest, *, principal: AuthPrincipal
) -> CheckoutSessionResponse:
    assert principal.organization_id is not None
    catalog = {p.provider: p for p in list_plan_catalog().providers}
    provider_meta = catalog[payload.payment_provider]

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        sub, _ = await ensure_subscription_for_org(db, principal.organization_id)
        existing = (
            await db.execute(
                select(BillingEvent).where(BillingEvent.idempotency_key == payload.idempotency_key)
            )
        ).scalar_one_or_none()
        if existing is not None:
            return CheckoutSessionResponse(
                billing_event_id=existing.id,
                provider=payload.payment_provider,
                status="ready" if existing.status == "processed" else "provider_unconfigured",
                checkout_url=None,
                idempotent_replay=True,
                detail="Idempotent replay of prior checkout initiation.",
            )

        ev_status = "processed" if provider_meta.configured else "provider_unconfigured"
        ev = BillingEvent(
            organization_id=principal.organization_id,
            subscription_id=sub.id,
            event_type="checkout_initiated",
            provider=payload.payment_provider,
            idempotency_key=payload.idempotency_key,
            currency=payload.currency.upper(),
            status=ev_status,
            actor_user_id=principal.user_id,
            details_json={
                "plan_code": payload.plan_code,
                "billing_cycle": payload.billing_cycle,
                "provider_configured": provider_meta.configured,
            },
        )
        db.add(ev)
        await db.flush()

        detail = (
            f"Checkout request logged for {provider_meta.display_name}. Live hosted card "
            "settlement awaits configured merchant credentials (raw card data is never stored)."
            if not provider_meta.configured
            else f"Manual/configured billing checkout recorded via {provider_meta.display_name}."
        )
        return CheckoutSessionResponse(
            billing_event_id=ev.id,
            provider=payload.payment_provider,
            status="ready" if provider_meta.configured else "provider_unconfigured",
            checkout_url=None,
            idempotent_replay=False,
            detail=detail,
        )


async def update_subscription_lifecycle(
    payload: SubscriptionLifecycleRequest, *, principal: AuthPrincipal
) -> SubscriptionSummaryResponse:
    assert principal.organization_id is not None
    now = datetime.now(UTC)

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        sub, _ = await ensure_subscription_for_org(db, principal.organization_id)
        existing = (
            await db.execute(
                select(BillingEvent).where(BillingEvent.idempotency_key == payload.idempotency_key)
            )
        ).scalar_one_or_none()
        if existing is None:
            prev_status = sub.status
            sub.status = payload.target_status
            if payload.target_status == "grace_period":
                sub.grace_period_ends_at = now + timedelta(days=payload.grace_days)
                event_type = "entered_grace_period"
            elif payload.target_status == "suspended":
                event_type = "suspended_data_preserved"
            elif payload.target_status == "active":
                sub.grace_period_ends_at = None
                event_type = "reactivated"
            else:
                sub.cancel_at_period_end = True
                event_type = "subscription_cancelled"

            db.add(
                BillingEvent(
                    organization_id=principal.organization_id,
                    subscription_id=sub.id,
                    event_type=event_type,
                    provider=sub.payment_provider,
                    idempotency_key=payload.idempotency_key,
                    currency=sub.currency,
                    status="processed",
                    actor_user_id=principal.user_id,
                    details_json={
                        "previous_status": prev_status,
                        "new_status": sub.status,
                        "reason": payload.reason,
                        "data_preserved": True,
                    },
                )
            )
            await record_audit_event(
                db,
                action="billing.lifecycle_updated",
                resource_type="subscription",
                resource_id=str(sub.id),
                organization_id=principal.organization_id,
                actor_user_id=principal.user_id,
                ip_address=principal.ip_address,
                user_agent=principal.user_agent,
                details={
                    "previous_status": prev_status,
                    "new_status": sub.status,
                    "data_preserved": True,
                },
            )
            await db.flush()

    return await get_subscription_summary(principal)


def compute_webhook_signature(raw_body: bytes, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


async def process_billing_webhook(
    payload: BillingWebhookRequest,
    *,
    raw_body: bytes,
    signature_header: str | None,
) -> BillingWebhookAckResponse:
    """Verify HMAC-SHA256 webhook signature and apply idempotent subscription state update."""
    settings = get_settings()
    secret = (
        settings.billing_webhook_secret.get_secret_value()
        if settings.billing_webhook_secret is not None
        else settings.secret_key.get_secret_value()
    )
    if not signature_header or not signature_header.strip():
        raise UnauthorizedError("Missing X-Billing-Signature header.")
    expected = compute_webhook_signature(raw_body, secret)
    provided = signature_header.strip().removeprefix("sha256=")
    if not hmac.compare_digest(expected, provided):
        raise UnauthorizedError("Invalid webhook HMAC signature.")

    now = datetime.now(UTC)
    async with db_session(organization_id=payload.organization_id) as db:
        sub, _ = await ensure_subscription_for_org(db, payload.organization_id)
        existing = (
            await db.execute(
                select(BillingEvent).where(BillingEvent.idempotency_key == payload.idempotency_key)
            )
        ).scalar_one_or_none()
        if existing is not None:
            return BillingWebhookAckResponse(
                billing_event_id=existing.id,
                subscription_status=sub.status,
                idempotent_replay=True,
            )

        if payload.external_subscription_ref:
            sub.external_subscription_ref = payload.external_subscription_ref

        if payload.event_type == "payment_succeeded":
            sub.status = "active"
            sub.grace_period_ends_at = None
            sub.current_period_start = now
            sub.current_period_end = now + timedelta(
                days=365 if sub.billing_cycle == "annual" else 30
            )
            ledger_event_type = "webhook_payment_succeeded"
        elif payload.event_type == "payment_failed":
            sub.status = "grace_period"
            sub.grace_period_ends_at = now + timedelta(days=14)
            ledger_event_type = "webhook_payment_failed"
        else:
            sub.status = "cancelled"
            sub.cancel_at_period_end = True
            ledger_event_type = "subscription_cancelled"

        ev = BillingEvent(
            organization_id=payload.organization_id,
            subscription_id=sub.id,
            event_type=ledger_event_type,
            provider=payload.provider,
            idempotency_key=payload.idempotency_key,
            amount=payload.amount,
            currency=payload.currency.upper(),
            status="processed",
            details_json=dict(payload.metadata),
        )
        db.add(ev)
        await db.flush()
        return BillingWebhookAckResponse(
            billing_event_id=ev.id,
            subscription_status=sub.status,
            idempotent_replay=False,
        )


async def list_billing_events(principal: AuthPrincipal) -> list[BillingEventResponse]:
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        rows = list(
            (
                await db.execute(
                    select(BillingEvent)
                    .order_by(BillingEvent.created_at.desc())
                    .limit(100)
                )
            )
            .scalars()
            .all()
        )
        return [BillingEventResponse.model_validate(row) for row in rows]
