"""Phase 10 domain services: customer profiles, loyalty ledger, feedback & consent marketing."""

from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal

from sqlalchemy import func, select, text

from app.api.dependencies import AuthPrincipal
from app.core.errors import AppError
from app.database.session import apply_rls_context, db_session, tenant_scoped_session
from app.models.customers import (
    Customer,
    CustomerFeedback,
    LoyaltyTransaction,
    MarketingCampaign,
)
from app.models.operations import Order, OrderItem, Product
from app.models.tenant import Branch, Organization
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
    RfmSegmentSummary,
    SlowMoverPromoSuggestion,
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


async def delete_customer(
    customer_id: uuid.UUID,
    *,
    principal: AuthPrincipal,
) -> dict[str, str]:
    """Archive or delete a customer profile cleanly while preserving loyalty ledger integrity."""
    assert principal.organization_id is not None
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
        cust_name = cust.full_name
        has_tx = (
            await db.execute(
                select(LoyaltyTransaction.id)
                .where(LoyaltyTransaction.customer_id == customer_id)
                .limit(1)
            )
        ).scalar_one_or_none()
        if has_tx is not None:
            cust.is_active = False
            cust.marketing_opt_in = False
            status_val = "archived"
            msg = f"Client « {cust_name} » archivé (historique de fidélité préservé)."
        else:
            await db.delete(cust)
            status_val = "deleted"
            msg = f"Client « {cust_name} » supprimé."
        await record_audit_event(
            db,
            action=f"customer.{status_val}",
            resource_type="customer",
            resource_id=str(customer_id),
            organization_id=principal.organization_id,
            actor_user_id=principal.user_id,
            details={"full_name": cust_name},
        )
        await db.flush()
        return {
            "status": status_val,
            "resource_type": "customer",
            "resource_id": str(customer_id),
            "message": msg,
        }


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


def _hydrate_campaign(
    camp: MarketingCampaign, offer_meta: dict[str, Any]
) -> CampaignResponse:
    base = CampaignResponse.model_validate(camp)
    entry = offer_meta.get(str(camp.id))
    if isinstance(entry, dict):
        s_at = str(entry.get("starts_at") or "").strip() or None
        e_at = str(entry.get("ends_at") or "").strip() or None
        cond = str(entry.get("conditions_note") or "").strip() or None
        base.starts_at = s_at
        base.ends_at = e_at
        base.conditions_note = cond
    return base


async def list_campaigns(principal: AuthPrincipal) -> list[CampaignResponse]:
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one_or_none()
        raw_meta = (org.business_preferences or {}).get("offer_meta") if org else {}
        offer_meta: dict[str, Any] = raw_meta if isinstance(raw_meta, dict) else {}
        rows = (
            (
                await db.execute(
                    select(MarketingCampaign).order_by(MarketingCampaign.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        return [_hydrate_campaign(r, offer_meta) for r in rows]


async def create_campaign(
    payload: CampaignCreateRequest, *, principal: AuthPrincipal
) -> CampaignResponse:
    """Create a promotion or loyalty offer (owners can auto-activate; staff await approval)."""
    assert principal.organization_id is not None
    now = datetime.now(UTC)
    can_auto_approve = payload.auto_activate and (
        "org.settings.manage" in principal.permissions
    )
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
            promo_code=payload.promo_code.strip().upper() if payload.promo_code else None,
            discount_percent=payload.discount_percent,
            status="active" if can_auto_approve else "pending_approval",
            consented_audience_count=audience_count,
            created_by_user_id=principal.user_id,
            approved_by_user_id=principal.user_id if can_auto_approve else None,
            approved_at=now if can_auto_approve else None,
            launched_at=now if can_auto_approve else None,
        )
        db.add(camp)
        await db.flush()

        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one()
        prefs: dict[str, Any] = dict(org.business_preferences or {})
        raw_meta = prefs.get("offer_meta")
        offer_meta: dict[str, Any] = dict(raw_meta) if isinstance(raw_meta, dict) else {}
        if payload.starts_at or payload.ends_at or payload.conditions_note:
            offer_meta[str(camp.id)] = {
                "starts_at": (payload.starts_at or "").strip() or None,
                "ends_at": (payload.ends_at or "").strip() or None,
                "conditions_note": (payload.conditions_note or "").strip() or None,
            }
            prefs["offer_meta"] = offer_meta
            org.business_preferences = prefs
            await db.flush()

        return _hydrate_campaign(camp, offer_meta)


async def update_campaign(
    campaign_id: uuid.UUID,
    payload: CampaignUpdateRequest,
    *,
    principal: AuthPrincipal,
) -> CampaignResponse:
    """Update an existing offer/campaign, its duration, discount or active/paused status."""
    assert principal.organization_id is not None
    updates = payload.model_dump(exclude_unset=True)
    now = datetime.now(UTC)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        camp = (
            await db.execute(
                select(MarketingCampaign).where(MarketingCampaign.id == campaign_id)
            )
        ).scalar_one_or_none()
        if camp is None:
            raise AppError(
                code="campaign_not_found",
                title="Offer Not Found",
                detail="Cette offre n'existe pas dans votre établissement.",
                status_code=404,
            )
        meta_keys = ("starts_at", "ends_at", "conditions_note")
        meta_changed = any(k in updates for k in meta_keys)
        for field in (
            "name",
            "campaign_type",
            "target_segment",
            "locale",
            "headline",
            "message_body",
            "promo_code",
            "discount_percent",
            "status",
        ):
            if field in updates:
                val = updates[field]
                if field == "promo_code" and isinstance(val, str):
                    val = val.strip().upper() or None
                elif isinstance(val, str) and field in ("name", "headline", "message_body"):
                    val = val.strip()
                if field == "status" and val == "active":
                    if "org.settings.manage" not in principal.permissions:
                        raise AppError(
                            code="owner_approval_required",
                            title="Approval Required",
                            detail="Seul le propriétaire peut activer une offre.",
                            status_code=403,
                        )
                    camp.approved_by_user_id = principal.user_id
                    camp.approved_at = camp.approved_at or now
                    camp.launched_at = camp.launched_at or now
                setattr(camp, field, val)

        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one()
        prefs: dict[str, Any] = dict(org.business_preferences or {})
        raw_meta = prefs.get("offer_meta")
        offer_meta: dict[str, Any] = dict(raw_meta) if isinstance(raw_meta, dict) else {}
        if meta_changed:
            prev_entry = offer_meta.get(str(camp.id))
            entry: dict[str, Any] = dict(prev_entry) if isinstance(prev_entry, dict) else {}
            for mk in meta_keys:
                if mk in updates:
                    v = updates[mk]
                    entry[mk] = str(v).strip() or None if v is not None else None
            offer_meta[str(camp.id)] = entry
            prefs["offer_meta"] = offer_meta
            org.business_preferences = prefs

        await db.flush()
        return _hydrate_campaign(camp, offer_meta)


async def delete_campaign(
    campaign_id: uuid.UUID, *, principal: AuthPrincipal
) -> dict[str, str]:
    """Delete an offer/promotion cleanly and remove it from the public QR menu."""
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        camp = (
            await db.execute(
                select(MarketingCampaign).where(MarketingCampaign.id == campaign_id)
            )
        ).scalar_one_or_none()
        if camp is None:
            raise AppError(
                code="campaign_not_found",
                title="Offer Not Found",
                detail="Cette offre n'existe pas dans votre établissement.",
                status_code=404,
            )
        camp_name = camp.name
        await db.delete(camp)

        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one_or_none()
        if org is not None:
            prefs: dict[str, Any] = dict(org.business_preferences or {})
            raw_meta = prefs.get("offer_meta")
            if isinstance(raw_meta, dict) and str(campaign_id) in raw_meta:
                next_meta = dict(raw_meta)
                next_meta.pop(str(campaign_id), None)
                prefs["offer_meta"] = next_meta
                org.business_preferences = prefs

        await record_audit_event(
            db,
            action="marketing.campaign_deleted",
            resource_type="marketing_campaign",
            resource_id=str(campaign_id),
            organization_id=principal.organization_id,
            actor_user_id=principal.user_id,
            details={"name": camp_name},
        )
        await db.flush()
        return {
            "status": "deleted",
            "resource_type": "marketing_campaign",
            "resource_id": str(campaign_id),
            "message": f"Offre « {camp_name} » supprimée.",
        }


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
        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one_or_none()
        raw_meta = (org.business_preferences or {}).get("offer_meta") if org else {}
        offer_meta: dict[str, Any] = raw_meta if isinstance(raw_meta, dict) else {}
        await record_audit_event(
            db,
            action=f"marketing.campaign_{camp.status}",
            resource_type="marketing_campaign",
            resource_id=str(camp.id),
            organization_id=principal.organization_id,
            actor_user_id=principal.user_id,
            details={"audience": camp.consented_audience_count, "segment": camp.target_segment},
        )
        return _hydrate_campaign(camp, offer_meta)


async def get_rfm_insights(principal: AuthPrincipal) -> RfmInsightsResponse:
    """Compute real RFM customer segments + slow-moving menu promotion suggestions."""
    assert principal.organization_id is not None
    now = datetime.now(UTC)
    cutoff_30d = now - timedelta(days=30)
    cutoff_60d = now - timedelta(days=60)

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        customers = list(
            (
                await db.execute(
                    select(Customer).where(Customer.is_active.is_(True)).limit(500)
                )
            )
            .scalars()
            .all()
        )
        buckets: dict[str, list[Customer]] = {
            "champions": [],
            "loyal_regulars": [],
            "new_customers": [],
            "at_risk": [],
            "hibernating": [],
        }
        for c in customers:
            updated = c.updated_at if c.updated_at.tzinfo else c.updated_at.replace(tzinfo=UTC)
            visits = int(c.visits_count or 0)
            spent = Decimal(c.total_spent or 0)
            if (visits >= 8 or spent >= Decimal("600")) and updated >= cutoff_30d:
                buckets["champions"].append(c)
            elif visits >= 3 and updated >= cutoff_30d:
                buckets["loyal_regulars"].append(c)
            elif visits <= 2 and updated >= cutoff_30d:
                buckets["new_customers"].append(c)
            elif updated >= cutoff_60d:
                buckets["at_risk"].append(c)
            else:
                buckets["hibernating"].append(c)

        meta: list[
            tuple[
                Literal[
                    "champions",
                    "loyal_regulars",
                    "new_customers",
                    "at_risk",
                    "hibernating",
                ],
                str,
                str,
                str,
            ]
        ] = [
            (
                "champions",
                "Champions & VIP",
                "Clients très réguliers à panier élevé venus ces 30 derniers jours.",
                "Offrir une avant-première ou un espresso signature offert.",
            ),
            (
                "loyal_regulars",
                "Habitués Fidèles",
                "Clients fidèles (3+ visites) qui maintiennent la fréquentation.",
                "Proposer une offre duo ou bonus points fidélité x2.",
            ),
            (
                "new_customers",
                "Nouveaux Clients",
                "Premières visites récentes (1 à 2 passages) à fidéliser.",
                "Envoyer une remise de bienvenue -10 % sur la prochaine commande.",
            ),
            (
                "at_risk",
                "À Réactiver (30-60 j)",
                "Clients déjà venus mais absents depuis plus de 30 jours.",
                "Lancer une campagne de retour avec code promo -15 %.",
            ),
            (
                "hibernating",
                "Inactifs (> 60 j)",
                "Anciens clients sans visite récente.",
                "Campagne douce « On vous a manqué » réservée aux opt-in.",
            ),
        ]

        segments = [
            RfmSegmentSummary(
                segment_key=key,
                label_fr=label,
                description_fr=desc,
                customer_count=len(buckets[key]),
                opted_in_count=sum(1 for c in buckets[key] if c.marketing_opt_in),
                total_revenue=sum(
                    (Decimal(c.total_spent or 0) for c in buckets[key]), Decimal("0.00")
                ).quantize(TWO_DP, rounding=ROUND_HALF_UP),
                recommended_action_fr=action,
            )
            for key, label, desc, action in meta
        ]

        # Identify slow-moving available menu items over the last 30 days
        prods = list(
            (
                await db.execute(
                    select(Product)
                    .where(Product.is_available.is_(True))
                    .order_by(Product.display_order.asc(), Product.name.asc())
                    .limit(60)
                )
            )
            .scalars()
            .all()
        )
        sold_rows = (
            await db.execute(
                select(OrderItem.product_id, func.coalesce(func.sum(OrderItem.quantity), 0))
                .join(Order, Order.id == OrderItem.order_id)
                .where(
                    Order.created_at >= cutoff_30d,
                    Order.status != "cancelled",
                    OrderItem.product_id.is_not(None),
                )
                .group_by(OrderItem.product_id)
            )
        ).all()
        sold_by_prod: dict[uuid.UUID, int] = {
            row[0]: int(row[1]) for row in sold_rows if row[0] is not None
        }

        ranked_slow = sorted(prods, key=lambda p: sold_by_prod.get(p.id, 0))[:4]
        slow_suggestions = [
            SlowMoverPromoSuggestion(
                product_id=p.id,
                product_name=p.name,
                price=Decimal(p.price),
                currency=p.currency,
                units_sold_30d=sold_by_prod.get(p.id, 0),
                suggested_discount_pct=15 if sold_by_prod.get(p.id, 0) == 0 else 10,
                suggested_headline_fr=(
                    f"Découvrez notre {p.name} à -15 % cette semaine !"
                    if sold_by_prod.get(p.id, 0) == 0
                    else f"Offre découverte : -10 % sur {p.name}"
                ),
            )
            for p in ranked_slow
        ]

        return RfmInsightsResponse(
            total_customers=len(customers),
            opted_in_total=sum(1 for c in customers if c.marketing_opt_in),
            segments=segments,
            slow_mover_suggestions=slow_suggestions,
        )


async def draft_feedback_reply(
    feedback_id: uuid.UUID,
    payload: FeedbackDraftReplyRequest,
    *,
    principal: AuthPrincipal,
) -> FeedbackDraftReplyResponse:
    """Draft a polite multilingual reply (FR/EN/AR/Darija) for human approval before sending."""
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        fb = (
            await db.execute(select(CustomerFeedback).where(CustomerFeedback.id == feedback_id))
        ).scalar_one_or_none()
        if fb is None:
            raise AppError(
                code="feedback_not_found",
                title="Feedback Not Found",
                detail="Customer feedback does not exist in your organization.",
                status_code=404,
            )
        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one()

        guest = (fb.customer_name or "").strip()
        is_neg = fb.rating <= 2 or fb.sentiment == "negative"
        cat = fb.category or "service"

        if payload.locale == "en":
            greet = f"Hello {guest}," if guest else "Hello,"
            draft = (
                f"{greet} thank you for taking the time to share your feedback with {org.name}. "
                f"We sincerely apologize for the inconvenience regarding {cat.replace('_', ' ')}. "
                "Our team has already reviewed your note to improve immediately, and we would love "
                "to welcome you back soon."
                if is_neg
                else f"{greet} thank you so much for your {fb.rating}/5 rating at {org.name}! "
                "Your kind words motivate our entire barista team. See you very soon!"
            )
        elif payload.locale == "ar":
            greet = f"مرحباً {guest}،" if guest else "مرحباً،"
            draft = (
                f"{greet} نشكرك على مشاركتك هذه الملاحظة مع {org.name}. "
                "نعتذر بصدق عن أي إزعاج واجهته، وقد باشر فريقنا فوراً معالجة الأمر لتحسين "
                "جودة الخدمة. يسعدنا استقبالك مجدداً لتجربة أفضل."
                if is_neg
                else f"{greet} شكراً جزيلاً على تقييمك الرائع ({fb.rating}/5) لمقهى {org.name}! "
                "سعداء جداً برضاك ونتطلع لاستقبالك مجدداً قريباً."
            )
        elif payload.locale == "ary":
            greet = f"سلام {guest}،" if guest else "سلام،"
            draft = (
                f"{greet} شكراً بزاف حيت شاركتي معنا الرأي ديالك على {org.name}. "
                "سمح لينا بزاف على هاد المشكل، الفريق ديالنا خدام دابا باش يصحّح الوضعية، "
                "ومرحبا بيك عندنا فـ أقرب وقت باش نردّو ليك الاعتبار."
                if is_neg
                else f"{greet} شكراً بزاف على التقييم الزوين ديالك ({fb.rating}/5) لـ {org.name}! "
                "فرحتينا بزاف ومرحبا بيك عندنا ديما."
            )
        else:
            greet = f"Bonjour {guest}," if guest else "Bonjour,"
            cat_fr = {
                "wait_time": "le temps d'attente",
                "cleanliness": "la propreté",
                "pricing": "nos tarifs",
                "quality": "la qualité de votre boisson",
                "service": "la qualité du service",
            }.get(cat, "votre expérience")
            draft = (
                f"{greet} merci de nous avoir fait part de votre retour chez {org.name}. "
                f"Nous sommes sincèrement désolés pour la gêne rencontrée concernant {cat_fr}. "
                "Notre équipe a pris en compte votre remarque dès aujourd'hui et serait ravie "
                "de vous accueillir à nouveau pour vous offrir un moment irréprochable."
                if is_neg
                else f"{greet} un grand merci pour votre note de {fb.rating}/5 chez {org.name} ! "
                "Toute notre équipe est ravie de votre satisfaction. À très bientôt !"
            )

        return FeedbackDraftReplyResponse(
            feedback_id=fb.id,
            locale=payload.locale,
            draft_reply=draft,
            requires_human_review=True,
        )
