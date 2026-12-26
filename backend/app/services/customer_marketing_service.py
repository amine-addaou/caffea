"""Phase 10 domain services: customer profiles, loyalty ledger, feedback & consent marketing."""

from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select, text

from app.api.dependencies import AuthPrincipal
from app.core.errors import AppError
from app.database.session import apply_rls_context, db_session, tenant_scoped_session
from app.models.customers import (
    Customer,
    CustomerFeedback,
    LoyaltyTransaction,
    MarketingCampaign,
)
from app.models.tenant import Branch, Organization
from app.schemas.phase10 import (
    CampaignCreateRequest,
    CampaignDecisionRequest,
    CampaignDraftCopyRequest,
    CampaignDraftCopyResponse,
    CampaignResponse,
    CustomerCreateRequest,
    CustomerFeedbackResponse,
    CustomerResponse,
    CustomerUpdateRequest,
    FeedbackResolveRequest,
    FeedbackSummaryResponse,
    LoyaltyAdjustRequest,
    LoyaltyTransactionResponse,
    PublicFeedbackCreatedResponse,
    PublicFeedbackCreateRequest,
)
from app.services.audit_service import record_audit_event

TWO_DP = Decimal("0.01")


def _compute_tier(points: int) -> str:
    if points >= 700:
        return "vip"
    if points >= 300:
        return "gold"
    if points >= 100:
        return "silver"
    return "bronze"


def _classify_feedback(rating: int, comment: str | None) -> tuple[str, str]:
    """Deterministically categorize customer feedback & sentiment across FR/EN/AR/Darija."""
    sentiment = "positive" if rating >= 4 else ("negative" if rating <= 2 else "neutral")
    low = (comment or "").lower()
    if any(
        k in low for k in ("wait", "slow", "lent", "attente", "retard", "تأخير", "انتظار", "معطل")
    ):
        category = "wait_time"
    elif any(k in low for k in ("clean", "dirty", "propre", "sale", "نظافة", "نقي", "موسخ")):
        category = "cleanliness"
    elif any(k in low for k in ("price", "expensive", "cher", "prix", "غالي", "سعر", "ثمن")):
        category = "pricing"
    elif any(
        k in low
        for k in (
            "coffee",
            "cold",
            "taste",
            "burnt",
            "goût",
            "froid",
            "قهوة",
            "طعم",
            "بارد",
            "مذاق",
        )
    ):
        category = "quality"
    elif any(
        k in low for k in ("staff", "service", "rude", "accueil", "serveur", "خدمة", "استقبال")
    ):
        category = "service"
    elif rating >= 4:
        category = "praise"
    else:
        category = "other"
    return category, sentiment


# ---------------------------------------------------------------------------
# Customers & Append-Only Loyalty Ledger
# ---------------------------------------------------------------------------


async def list_customers(principal: AuthPrincipal) -> list[CustomerResponse]:
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        rows = (
            (
                await db.execute(
                    select(Customer)
                    .where(Customer.is_active.is_(True))
                    .order_by(Customer.loyalty_points.desc(), Customer.full_name.asc())
                    .limit(200)
                )
            )
            .scalars()
            .all()
        )
        return [CustomerResponse.model_validate(r) for r in rows]


async def create_customer(
    payload: CustomerCreateRequest, *, principal: AuthPrincipal
) -> CustomerResponse:
    assert principal.organization_id is not None
    now = datetime.now(UTC)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        cust = Customer(
            organization_id=principal.organization_id,
            branch_id=payload.branch_id,
            full_name=payload.full_name.strip(),
            email=str(payload.email).lower() if payload.email else None,
            phone_number=payload.phone_number,
            preferred_locale=payload.preferred_locale,
            marketing_opt_in=payload.marketing_opt_in,
            marketing_opt_in_at=now if payload.marketing_opt_in else None,
            notes=payload.notes,
        )
        db.add(cust)
        await db.flush()
        return CustomerResponse.model_validate(cust)


async def update_customer(
    customer_id: uuid.UUID,
    payload: CustomerUpdateRequest,
    *,
    principal: AuthPrincipal,
) -> CustomerResponse:
    updates = payload.model_dump(exclude_unset=True)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        cust = (
            await db.execute(select(Customer).where(Customer.id == customer_id))
        ).scalar_one_or_none()
        if cust is None:
            raise AppError(
                code="customer_not_found",
                title="Customer Not Found",
                detail="Customer does not exist in your organization.",
                status_code=404,
            )
        for k, v in updates.items():
            if k == "email" and v is not None:
                v = str(v).lower()
            setattr(cust, k, v)
        if updates.get("marketing_opt_in") is True and cust.marketing_opt_in_at is None:
            cust.marketing_opt_in_at = datetime.now(UTC)
        elif updates.get("marketing_opt_in") is False:
            cust.marketing_opt_in_at = None
        await db.flush()
        return CustomerResponse.model_validate(cust)


async def adjust_loyalty_points(
    customer_id: uuid.UUID,
    payload: LoyaltyAdjustRequest,
    *,
    principal: AuthPrincipal,
) -> LoyaltyTransactionResponse:
    """Atomically earn or redeem loyalty points and auto-upgrade loyalty tier."""
    assert principal.organization_id is not None
    delta = -payload.points if payload.transaction_type == "redeem" else payload.points

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        cust = (
            await db.execute(select(Customer).where(Customer.id == customer_id).with_for_update())
        ).scalar_one_or_none()
        if cust is None:
            raise AppError(
                code="customer_not_found",
                title="Customer Not Found",
                detail="Customer does not exist in your organization.",
                status_code=404,
            )
        before = cust.loyalty_points
        after = before + delta
        if after < 0:
            raise AppError(
                code="insufficient_loyalty_points",
                title="Insufficient Loyalty Points",
                detail=f"Cannot redeem {payload.points} points; customer holds {before} points.",
                status_code=422,
            )
        cust.loyalty_points = after
        cust.loyalty_tier = _compute_tier(after)
        if payload.transaction_type == "earn":
            cust.visits_count += 1
            if payload.spent_amount is not None:
                cust.total_spent = (cust.total_spent + payload.spent_amount).quantize(
                    TWO_DP, rounding=ROUND_HALF_UP
                )

        tx = LoyaltyTransaction(
            organization_id=principal.organization_id,
            customer_id=cust.id,
            order_id=payload.order_id,
            transaction_type=payload.transaction_type,
            points_delta=delta,
            balance_before=before,
            balance_after=after,
            reason=payload.reason.strip(),
            recorded_by_user_id=principal.user_id,
        )
        db.add(tx)
        await db.flush()
        return LoyaltyTransactionResponse.model_validate(tx)


async def list_loyalty_transactions(
    customer_id: uuid.UUID, *, principal: AuthPrincipal
) -> list[LoyaltyTransactionResponse]:
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        rows = (
            (
                await db.execute(
                    select(LoyaltyTransaction)
                    .where(LoyaltyTransaction.customer_id == customer_id)
                    .order_by(LoyaltyTransaction.created_at.desc())
                    .limit(50)
                )
            )
            .scalars()
            .all()
        )
        return [LoyaltyTransactionResponse.model_validate(r) for r in rows]


# ---------------------------------------------------------------------------
# Public Customer Feedback & Staff Review Intelligence
# ---------------------------------------------------------------------------


async def submit_public_feedback(
    org_slug: str, payload: PublicFeedbackCreateRequest
) -> PublicFeedbackCreatedResponse:
    """Allow guests from QR digital menu to leave feedback with zero private tenant exposure."""
    category, sentiment = _classify_feedback(payload.rating, payload.comment)
    async with db_session() as db:
        await db.execute(
            text("SELECT set_config('app.public_org_slug', :slug, true)"),
            {"slug": org_slug.strip().lower()},
        )
        org = (
            await db.execute(
                select(Organization).where(
                    Organization.slug == org_slug.strip().lower(),
                    Organization.status == "active",
                )
            )
        ).scalar_one_or_none()
        if org is None:
            raise AppError(
                code="cafe_not_found",
                title="Cafe Not Found",
                detail="No active cafe matches this URL.",
                status_code=404,
            )
        await apply_rls_context(db, organization_id=org.id)
        primary_branch = (
            await db.execute(
                select(Branch)
                .where(Branch.is_active.is_(True))
                .order_by(Branch.is_primary.desc())
                .limit(1)
            )
        ).scalar_one_or_none()

        fb = CustomerFeedback(
            organization_id=org.id,
            branch_id=primary_branch.id if primary_branch else None,
            order_number=payload.order_number,
            customer_name=payload.customer_name.strip() if payload.customer_name else None,
            rating=payload.rating,
            comment=payload.comment.strip() if payload.comment else None,
            category=category,
            sentiment=sentiment,
            status="open",
        )
        db.add(fb)
        await db.flush()
        return PublicFeedbackCreatedResponse(
            id=fb.id,
            rating=fb.rating,
            sentiment=fb.sentiment,
            category=fb.category,
            message="Thank you for sharing your feedback.",
        )


async def list_feedback(principal: AuthPrincipal) -> list[CustomerFeedbackResponse]:
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        rows = (
            (
                await db.execute(
                    select(CustomerFeedback).order_by(CustomerFeedback.created_at.desc()).limit(100)
                )
            )
            .scalars()
            .all()
        )
        return [CustomerFeedbackResponse.model_validate(r) for r in rows]


async def get_feedback_summary(principal: AuthPrincipal) -> FeedbackSummaryResponse:
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        rows = (await db.execute(select(CustomerFeedback))).scalars().all()
        total = len(rows)
        avg: Decimal | None = (
            (Decimal(sum(r.rating for r in rows)) / Decimal(total)).quantize(
                TWO_DP, rounding=ROUND_HALF_UP
            )
            if total > 0
            else None
        )
        by_cat: dict[str, int] = {}
        for r in rows:
            by_cat[r.category] = by_cat.get(r.category, 0) + 1
        return FeedbackSummaryResponse(
            total_reviews=total,
            average_rating=avg,
            positive_count=sum(1 for r in rows if r.sentiment == "positive"),
            neutral_count=sum(1 for r in rows if r.sentiment == "neutral"),
            negative_count=sum(1 for r in rows if r.sentiment == "negative"),
            open_complaints_count=sum(
                1 for r in rows if r.sentiment == "negative" and r.status != "resolved"
            ),
            by_category=by_cat,
        )


async def resolve_feedback(
    feedback_id: uuid.UUID,
    payload: FeedbackResolveRequest,
    *,
    principal: AuthPrincipal,
) -> CustomerFeedbackResponse:
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        fb = (
            await db.execute(select(CustomerFeedback).where(CustomerFeedback.id == feedback_id))
        ).scalar_one_or_none()
        if fb is None:
            raise AppError(
                code="feedback_not_found",
                title="Feedback Not Found",
                detail="Customer feedback entry not found.",
                status_code=404,
            )
        fb.status = payload.status
        if payload.staff_response is not None:
            fb.staff_response = payload.staff_response.strip()
        if payload.status == "resolved":
            fb.resolved_at = datetime.now(UTC)
            fb.resolved_by_user_id = principal.user_id
        await db.flush()
        return CustomerFeedbackResponse.model_validate(fb)


# ---------------------------------------------------------------------------
# Consent-Only Approval-Gated Marketing Campaigns & Multilingual Copy Drafts
# ---------------------------------------------------------------------------


async def generate_campaign_copy_draft(
    payload: CampaignDraftCopyRequest, *, principal: AuthPrincipal
) -> CampaignDraftCopyResponse:
    """Draft localized promotional copy grounded in the cafe's real name & product."""
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one()
        cafe_name = org.name

    prod = payload.product_name or "Specialty Coffee"
    disc = f"{int(payload.discount_percent)}%" if payload.discount_percent is not None else "15%"
    promo_code = f"CAFE-{secrets.token_hex(2).upper()}"

    drafts = {
        "fr": (
            f"Offre {cafe_name} : -{disc} sur {prod}",
            (
                f"Profitez de -{disc} sur {prod} chez {cafe_name} cette semaine avec le code "
                f"{promo_code}. Présentez ce code au comptoir ou sur notre menu QR."
            ),
        ),
        "en": (
            f"{cafe_name} Special: {disc} off {prod}",
            (
                f"Enjoy {disc} off {prod} at {cafe_name} this week with code {promo_code}. "
                "Show this code at the counter or via our digital QR menu."
            ),
        ),
        "ar": (
            f"عرض {cafe_name}: خصم {disc} على {prod}",
            (
                f"استمتع بخصم {disc} على {prod} في {cafe_name} هذا الأسبوع باستخدام الرمز "
                f"{promo_code} عند الطلب من المنيو الرقمي أو الكاشير."
            ),
        ),
        "ary": (
            f"همزة عند {cafe_name}: تخفيض {disc} على {prod}",
            (
                f"مرحبا بيك عند {cafe_name}! استافد من تخفيض {disc} على {prod} هاد السيمانة "
                f"بالكود {promo_code} ملي تطلب من المنيو QR ولا الكونطوار."
            ),
        ),
    }
    headline, body = drafts[payload.locale]
    return CampaignDraftCopyResponse(
        locale=payload.locale,
        headline=headline,
        message_body=body,
        suggested_promo_code=promo_code,
    )


async def list_campaigns(principal: AuthPrincipal) -> list[CampaignResponse]:
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        rows = (
            (
                await db.execute(
                    select(MarketingCampaign).order_by(MarketingCampaign.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        return [CampaignResponse.model_validate(r) for r in rows]


async def create_campaign(
    payload: CampaignCreateRequest, *, principal: AuthPrincipal
) -> CampaignResponse:
    """Create a pending-approval campaign counting strictly marketing_opt_in=True customers."""
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        cust_stmt = select(Customer).where(
            Customer.is_active.is_(True),
            Customer.marketing_opt_in.is_(True),
        )
        if payload.target_segment == "vip_gold":
            cust_stmt = cust_stmt.where(Customer.loyalty_tier.in_(("gold", "vip")))
        elif payload.target_segment == "new_customers":
            cust_stmt = cust_stmt.where(Customer.visits_count <= 2)
        audience_count = len((await db.execute(cust_stmt)).scalars().all())

        camp = MarketingCampaign(
            organization_id=principal.organization_id,
            branch_id=payload.branch_id,
            name=payload.name.strip(),
            campaign_type=payload.campaign_type,
            target_segment=payload.target_segment,
            locale=payload.locale,
            headline=payload.headline.strip(),
            message_body=payload.message_body.strip(),
            promo_code=payload.promo_code.upper() if payload.promo_code else None,
            discount_percent=payload.discount_percent,
            status="pending_approval",
            consented_audience_count=audience_count,
            created_by_user_id=principal.user_id,
        )
        db.add(camp)
        await db.flush()
        return CampaignResponse.model_validate(camp)


async def decide_campaign(
    campaign_id: uuid.UUID,
    payload: CampaignDecisionRequest,
    *,
    principal: AuthPrincipal,
) -> CampaignResponse:
    """Owner approval gate before any marketing campaign becomes active."""
    assert principal.organization_id is not None
    now = datetime.now(UTC)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        camp = (
            await db.execute(
                select(MarketingCampaign)
                .where(MarketingCampaign.id == campaign_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if camp is None:
            raise AppError(
                code="campaign_not_found",
                title="Campaign Not Found",
                detail="Marketing campaign does not exist in your organization.",
                status_code=404,
            )
        if camp.status not in ("draft", "pending_approval"):
            raise AppError(
                code="invalid_campaign_transition",
                title="Invalid Campaign State",
                detail=f"Campaign in status '{camp.status}' cannot be approved or rejected.",
                status_code=409,
            )
        camp.approved_by_user_id = principal.user_id
        camp.approved_at = now
        if payload.decision == "approve_and_activate":
            camp.status = "active"
            camp.launched_at = now
        else:
            camp.status = "rejected"
        await db.flush()
        await record_audit_event(
            db,
            action=f"marketing.campaign_{camp.status}",
            resource_type="marketing_campaign",
            resource_id=str(camp.id),
            organization_id=principal.organization_id,
            actor_user_id=principal.user_id,
            details={"audience": camp.consented_audience_count, "segment": camp.target_segment},
        )
        return CampaignResponse.model_validate(camp)
