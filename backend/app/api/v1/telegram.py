"""Link a private Telegram chat to an authenticated CAFFÉA account."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy import select

from app.api.dependencies import AuthPrincipal, require_permission
from app.core.config import Settings, get_settings
from app.core.errors import ForbiddenError
from app.database.session import tenant_scoped_session
from app.integrations import telegram_bot
from app.models.automation import NotificationPreference
from app.models.identity import User
from app.models.tenant import OrganizationMembership, Role
from app.services.automation_service import _get_or_create_pref

router = APIRouter(tags=["telegram"])


@router.post("/notifications/telegram/link")
async def start_link(
    principal: AuthPrincipal = Depends(require_permission("org.read")),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    if (
        not telegram_bot.is_configured(settings)
        or principal.organization_id is None
        or principal.role_slug not in {"owner", "general_manager"}
    ):
        raise ForbiddenError("Telegram is not available.")
    code = base64.urlsafe_b64encode(
        principal.organization_id.bytes + principal.user_id.bytes + secrets.token_bytes(16)
    ).decode()
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        pref = await _get_or_create_pref(
            db, organization_id=principal.organization_id, user_id=principal.user_id
        )
        pref.telegram_link_hash = hashlib.sha256(code.encode()).hexdigest()
        pref.telegram_link_expires_at = datetime.now(UTC) + timedelta(minutes=10)
    return {"url": f"https://t.me/{settings.telegram_bot_username}?start={code}"}


@router.delete("/notifications/telegram/link")
async def unlink(
    principal: AuthPrincipal = Depends(require_permission("org.read")),
) -> dict[str, bool]:
    if principal.organization_id is None:
        raise ForbiddenError("An active organization is required.")
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        pref = await db.scalar(
            select(NotificationPreference)
            .where(
                NotificationPreference.organization_id == principal.organization_id,
                NotificationPreference.user_id == principal.user_id,
            )
            .with_for_update()
        )
        if pref is not None:
            pref.telegram_chat_id = None
            pref.telegram_link_hash = None
            pref.telegram_link_expires_at = None
    return {"ok": True}


@router.post("/webhooks/telegram")
async def telegram_webhook(
    request: Request,
    token: str = Header(default="", alias="X-Telegram-Bot-Api-Secret-Token"),
    settings: Settings = Depends(get_settings),
) -> dict[str, bool]:
    expected = settings.telegram_webhook_secret
    if (
        not telegram_bot.is_configured(settings)
        or expected is None
        or not hmac.compare_digest(expected.get_secret_value().encode(), token.encode())
    ):
        raise ForbiddenError("Invalid Telegram webhook token.")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 65536:
            return {"ok": True}
    try:
        payload = json.loads(body)
    except (ValueError, RecursionError):
        return {"ok": True}
    message = payload.get("message") if isinstance(payload, dict) else None
    if not isinstance(message, dict) or not isinstance(message.get("chat"), dict):
        return {"ok": True}
    chat = message["chat"]
    chat_id = chat.get("id")
    command = message.get("text")
    if (
        chat.get("type") != "private"
        or type(chat_id) is not int
        or not 0 < chat_id < 2**63
        or not isinstance(command, str)
        or not (match := re.fullmatch(r"/start ([A-Za-z0-9_-]{64})", command))
    ):
        return {"ok": True}
    code = match[1]
    raw = base64.urlsafe_b64decode(code)
    org_id, user_id = uuid.UUID(bytes=raw[:16]), uuid.UUID(bytes=raw[16:32])
    async with tenant_scoped_session(org_id, user_id=user_id) as db:
        pref = await db.scalar(
            select(NotificationPreference)
            .join(User, User.id == NotificationPreference.user_id)
            .join(OrganizationMembership, OrganizationMembership.user_id == User.id)
            .join(Role, Role.id == OrganizationMembership.role_id)
            .where(
                NotificationPreference.organization_id == org_id,
                NotificationPreference.user_id == user_id,
                User.is_active.is_(True),
                OrganizationMembership.organization_id == org_id,
                OrganizationMembership.status == "active",
                Role.slug.in_(("owner", "general_manager")),
            )
            .with_for_update(of=NotificationPreference)
        )
        if (
            pref is not None
            and pref.telegram_link_expires_at is not None
            and pref.telegram_link_expires_at > datetime.now(UTC)
            and hmac.compare_digest(
                pref.telegram_link_hash or "", hashlib.sha256(code.encode()).hexdigest()
            )
        ):
            pref.telegram_chat_id = chat_id
            pref.telegram_link_hash = None
            pref.telegram_link_expires_at = None
    return {"ok": True}
