"""Operational Telegram Bot dispatch and deep-link helpers for CAFFÉA.

Supports real-time Bot API push notifications (daily closing synthesis, order/table
delay alerts to on-duty servers, late reservations, and equipment maintenance alerts)
plus clean 1-click ``https://t.me/`` deep links when a recipient has not paired yet.
"""

from __future__ import annotations

import logging
import re
import uuid
from typing import Any
from urllib.parse import quote

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.automation import NotificationPreference
from app.models.identity import User
from app.models.tenant import OrganizationMembership, Role

logger = logging.getLogger(__name__)

_BOT_TOKEN_RE = re.compile(r"^[0-9]+:[A-Za-z0-9_-]+$")
_USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{5,32}$")
_CHAT_ID_RE = re.compile(r"^-?[0-9]{5,20}$")


def is_bot_push_configured(settings: Settings) -> bool:
    """Return True when a valid Telegram Bot API token is configured."""
    token = settings.telegram_bot_token
    if token is None:
        return False
    return bool(_BOT_TOKEN_RE.fullmatch(token.get_secret_value().strip()))


def normalize_telegram_username(raw: str | None) -> str | None:
    """Extract a valid Telegram username (without @) from @handle or t.me URL."""
    if not raw:
        return None
    val = raw.strip()
    for prefix in ("https://t.me/", "http://t.me/", "t.me/", "@"):
        if val.lower().startswith(prefix):
            val = val[len(prefix) :]
    val = val.split("?", 1)[0].split("/", 1)[0].strip()
    return val if _USERNAME_RE.fullmatch(val) else None


def format_international_digits(phone: str | None) -> str | None:
    """Normalize a local/international phone string to E.164 digits without leading '+'."""
    if not phone:
        return None
    digits = "".join(ch for ch in phone if ch.isdigit())
    if not digits:
        return None
    if digits.startswith("00") and len(digits) > 8:
        digits = digits[2:]
    if digits.startswith("0") and len(digits) == 10:
        return f"212{digits[1:]}"
    return digits if len(digits) >= 8 else None


def parse_chat_id(raw: Any) -> int | None:
    """Parse a Telegram private or group chat_id (signed 64-bit integer)."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw if -2**63 < raw < 2**63 and raw != 0 else None
    text = str(raw).strip()
    if not _CHAT_ID_RE.fullmatch(text):
        return None
    val = int(text)
    return val if -2**63 < val < 2**63 and val != 0 else None


def build_telegram_url(
    *,
    message: str,
    username: str | None = None,
    phone: str | None = None,
) -> str | None:
    """Build a direct Telegram chat deep-link with pre-filled text (username or +phone)."""
    clean_user = normalize_telegram_username(username)
    if clean_user is None and phone and ("@" in phone or "t.me/" in phone.lower()):
        clean_user = normalize_telegram_username(phone)
    encoded = quote(message)
    if clean_user:
        return f"https://t.me/{clean_user}?text={encoded}"
    digits = format_international_digits(phone)
    if digits:
        return f"https://t.me/+{digits}?text={encoded}"
    return None


async def send_telegram_text(settings: Settings, chat_id: int, text: str) -> bool:
    """Push a plain-text operational message through Telegram Bot API."""
    if not is_bot_push_configured(settings) or settings.telegram_bot_token is None:
        return False
    token = settings.telegram_bot_token.get_secret_value().strip()
    clean_text = text.strip()[:4096]
    if not clean_text:
        return False
    try:
        async with httpx.AsyncClient(timeout=6.0, follow_redirects=False) as client:
            resp = await client.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={
                    "chat_id": chat_id,
                    "text": clean_text,
                    "disable_web_page_preview": True,
                },
            )
        if resp.status_code != 200:
            return False
        data = resp.json()
        return isinstance(data, dict) and data.get("ok") is True
    except (httpx.HTTPError, ValueError):
        logger.warning("telegram_operational_send_failed", extra={"chat_id_set": True})
        return False


async def resolve_owner_telegram_chat_ids(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    org_prefs: dict[str, Any] | None = None,
) -> list[int]:
    """Collect deduplicated Telegram chat IDs for café owners / general managers."""
    found: list[int] = []

    def _add(raw_id: Any) -> None:
        cid = parse_chat_id(raw_id)
        if cid is not None and cid not in found:
            found.append(cid)

    if isinstance(org_prefs, dict):
        _add(org_prefs.get("daily_report_telegram_chat_id"))
        _add(org_prefs.get("owner_telegram_chat_id"))

    # Automatically bridge with NotificationPreference.telegram_chat_id when present
    if hasattr(NotificationPreference, "telegram_chat_id"):
        rows = (
            await db.execute(
                select(NotificationPreference)
                .join(User, User.id == NotificationPreference.user_id)
                .join(OrganizationMembership, OrganizationMembership.user_id == User.id)
                .join(Role, Role.id == OrganizationMembership.role_id)
                .where(
                    NotificationPreference.organization_id == organization_id,
                    NotificationPreference.opted_out.is_(False),
                    User.is_active.is_(True),
                    OrganizationMembership.organization_id == organization_id,
                    OrganizationMembership.status == "active",
                    Role.slug.in_(("owner", "general_manager")),
                )
            )
        ).scalars().all()
        for pref in rows:
            _add(getattr(pref, "telegram_chat_id", None))

    return found


def format_daily_report_telegram_text(report: Any, *, dashboard_url: str) -> str:
    """Format a concise, executive end-of-day Telegram synthesis for café managers."""
    top_items = getattr(report, "top_products", []) or []
    top_lines = "\n".join(
        f"  - {p.name} ({p.quantity}x - {p.revenue} {report.currency})"
        for p in top_items[:3]
    ) or "  - Aucune vente enregistrée"
    recs = getattr(report, "recommendations_fr", []) or []
    rec_lines = "\n".join(f"  - {r}" for r in recs[:2]) or "  - Exploitation nominale."
    rating_txt = f"{report.average_rating_today}/5" if report.average_rating_today else "—"
    return (
        f"CAFFÉA · Synthèse journalière — {report.cafe_name}\n"
        f"Date : {report.report_date} ({report.opening_hours_label})\n\n"
        f"Chiffre d'affaires TTC : {report.total_revenue} {report.currency}\n"
        f"Commandes : {report.orders_count} "
        f"(QR : {report.qr_orders_count} · POS : {report.pos_orders_count} · "
        f"Annulées : {report.cancelled_orders_count})\n"
        f"Panier moyen : {report.average_ticket} {report.currency}\n"
        f"Affluence : {report.people_entries_today} entrées (pic : {report.peak_occupancy})\n"
        f"Réservations : {report.reservations_total} ({report.reservations_seated} installées)\n"
        f"Stocks bas : {report.low_stock_count} (critiques : {report.critical_stock_count})\n"
        f"Équipe : {report.staff_on_time}/{report.shifts_scheduled} à l'heure\n"
        f"Fidélité : +{report.loyalty_points_awarded} pts · Note : {rating_txt}\n\n"
        f"Top produits :\n{top_lines}\n\n"
        f"Points d'attention :\n{rec_lines}\n\n"
        f"Tableau de bord : {dashboard_url}"
    )
