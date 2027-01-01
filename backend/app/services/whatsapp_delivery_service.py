"""Dispatch and reconcile tenant-scoped WhatsApp notifications."""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import select, update
from sqlalchemy.orm import selectinload

from app.core.config import Settings
from app.database.session import tenant_scoped_session
from app.integrations import telegram_bot, whatsapp_cloud
from app.models.automation import Notification, NotificationPreference
from app.models.identity import User
from app.models.tenant import OrganizationMembership, Role
from app.services.automation_service import (
    DIGEST_PENDING,
    _can_receive_whatsapp_branch,
    _in_quiet_hours,
    _noncritical_suppression,
    _recipient_authorized_for_confidential,
)

PENDING = "whatsapp_pending"
DISPATCHING = "whatsapp_dispatching"


@dataclass(frozen=True)
class _Delivery:
    notification_id: uuid.UUID
    phone: str
    template: str
    locale: str
    telegram_chat_id: int | None = None


async def _claim_deliveries(
    settings: Settings,
    *,
    organization_id: uuid.UUID,
    owner_id: uuid.UUID,
    local_now: datetime,
    channel: str = "whatsapp_business",
) -> list[_Delivery]:
    now = local_now.astimezone(UTC)
    claimed: list[_Delivery] = []
    telegram = channel == "telegram"
    pending = "telegram_pending" if telegram else PENDING
    dispatching = "telegram_dispatching" if telegram else DISPATCHING
    consent_status = "suppressed_telegram_consent" if telegram else "suppressed_whatsapp_consent"
    async with tenant_scoped_session(organization_id, user_id=owner_id) as db:
        # A terminated worker might already have sent its message. Never requeue these rows.
        await db.execute(
            update(Notification)
            .where(
                Notification.organization_id == organization_id,
                Notification.channel == channel,
                Notification.delivery_status == dispatching,
                Notification.whatsapp_attempted_at <= now - timedelta(minutes=10),
            )
            .values(delivery_status="delivery_unknown")
        )
        queue = (
            await db.scalars(
                select(Notification)
                .where(
                    Notification.organization_id == organization_id,
                    Notification.channel == channel,
                    Notification.delivery_status == pending,
                )
                .order_by(Notification.created_at, Notification.id)
                .limit(8)
                .with_for_update(skip_locked=True)
            )
        ).all()
        for notification in queue:
            if notification.created_at < now - timedelta(days=1):
                notification.delivery_status = (
                    "telegram_expired" if telegram else "whatsapp_expired"
                )
                continue
            target = (
                await db.execute(
                    select(
                        User.phone_number, NotificationPreference, OrganizationMembership, Role.slug
                    )
                    .select_from(User)
                    .join(NotificationPreference, NotificationPreference.user_id == User.id)
                    .join(OrganizationMembership, OrganizationMembership.user_id == User.id)
                    .join(Role, Role.id == OrganizationMembership.role_id)
                    .options(selectinload(OrganizationMembership.branch_scopes))
                    .where(
                        User.id == notification.recipient_user_id,
                        User.is_active.is_(True),
                        NotificationPreference.organization_id == organization_id,
                        OrganizationMembership.organization_id == organization_id,
                        OrganizationMembership.status == "active",
                    )
                )
            ).one_or_none()
            if target is None:
                notification.delivery_status = consent_status
                continue
            saved_phone, pref, membership, role_slug = target
            phone = whatsapp_cloud.normalized_phone(saved_phone)
            consent = (
                pref.telegram_linked
                if telegram
                else (
                    phone is not None
                    and phone == pref.whatsapp_opt_in_phone
                    and pref.whatsapp_opted_in
                )
            )
            if not consent or pref.opted_out:
                notification.delivery_status = consent_status
                continue
            if (
                role_slug not in {"owner", "general_manager"}
                or (notification.whatsapp_template == "purchase_approval" and role_slug != "owner")
                or not _can_receive_whatsapp_branch(membership, notification.branch_id)
                or (
                    notification.is_confidential
                    and not await _recipient_authorized_for_confidential(
                        db, recipient_user_id=notification.recipient_user_id
                    )
                )
            ):
                notification.delivery_status = "suppressed_whatsapp_recipient"
                continue
            suppressed = _noncritical_suppression(
                pref, category=notification.category, severity=notification.severity
            )
            if suppressed is not None:
                notification.delivery_status = suppressed
                continue
            if notification.severity != "critical":
                if pref.frequency in {"hourly_digest", "daily_digest"}:
                    notification.delivery_status = DIGEST_PENDING
                    continue
                if _in_quiet_hours(local_now, pref.quiet_hours_start, pref.quiet_hours_end):
                    notification.delivery_status = "suppressed_quiet_hours"
                    continue
            kind = notification.whatsapp_template or ""
            name = kind if telegram else whatsapp_cloud.template_name(settings, kind)
            if name is None:
                notification.delivery_status = "suppressed_whatsapp_template"
                continue
            notification.delivery_status = dispatching
            notification.whatsapp_attempted_at = now
            claimed.append(
                _Delivery(
                    notification.id,
                    phone or "",
                    name,
                    pref.language,
                    pref.telegram_chat_id if telegram else None,
                )
            )
    return claimed


async def dispatch_queued_whatsapp(
    settings: Settings,
    *,
    organization_id: uuid.UUID,
    owner_id: uuid.UUID,
    local_now: datetime,
    channel: str = "whatsapp_business",
) -> int:
    options = {"channel": channel} if channel == "telegram" else {}
    deliveries = await _claim_deliveries(
        settings,
        organization_id=organization_id,
        owner_id=owner_id,
        local_now=local_now,
        **options,
    )
    if not deliveries:
        return 0
    # Claims are committed before making any non-idempotent external request.
    async with httpx.AsyncClient(timeout=6, follow_redirects=False) as client:
        results = await asyncio.gather(
            *(
                telegram_bot.send_notification(
                    settings, delivery.telegram_chat_id, delivery.template
                )
                if delivery.telegram_chat_id is not None
                else whatsapp_cloud.send_template(
                    client,
                    settings,
                    phone=delivery.phone,
                    name=delivery.template,
                    locale=delivery.locale,
                    organization_id=organization_id,
                    notification_id=delivery.notification_id,
                )
                for delivery in deliveries
            )
        )
    async with tenant_scoped_session(organization_id, user_id=owner_id) as db:
        for delivery, result in zip(deliveries, results, strict=True):
            await db.execute(
                update(Notification)
                .where(
                    Notification.id == delivery.notification_id,
                    Notification.organization_id == organization_id,
                    Notification.channel == channel,
                    Notification.delivery_status
                    == ("telegram_dispatching" if channel == "telegram" else DISPATCHING),
                )
                .values(delivery_status=result.status, whatsapp_provider_id=result.message_id)
            )
    return len(deliveries)


_WEBHOOK_TRANSITIONS = {
    DISPATCHING: {"sent", "delivered", "read", "failed"},
    "delivery_unknown": {"sent", "delivered", "read", "failed"},
    "accepted": {"sent", "delivered", "read", "failed"},
    "sent": {"delivered", "read", "failed"},
    "failed": {"delivered", "read"},
    "delivered": {"read"},
}


async def apply_status_events(events: list[whatsapp_cloud.StatusEvent]) -> None:
    for event in events:
        async with tenant_scoped_session(event.organization_id) as db:
            notification = await db.scalar(
                select(Notification)
                .where(
                    Notification.id == event.notification_id,
                    Notification.organization_id == event.organization_id,
                    Notification.channel == "whatsapp_business",
                    Notification.whatsapp_attempted_at.is_not(None),
                )
                .with_for_update()
            )
            if notification is None or notification.whatsapp_provider_id not in (
                None,
                event.message_id,
            ):
                continue
            if event.status in _WEBHOOK_TRANSITIONS.get(notification.delivery_status, set()):
                notification.whatsapp_provider_id = event.message_id
                notification.delivery_status = event.status
