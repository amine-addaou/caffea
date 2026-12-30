"""Meta WhatsApp Cloud API transport for approved, static notification templates."""

from __future__ import annotations

import hmac
import re
import uuid
from dataclasses import dataclass
from typing import Any, Literal, TypeGuard

import httpx

from app.core.config import Settings

TemplateKind = Literal["daily_report", "critical_stock", "purchase_approval"]
_PHONE = re.compile(r"\+[1-9][0-9]{7,14}")
_MESSAGE_ID = re.compile(r"wamid\.[a-zA-Z0-9_+/=.-]{1,506}")


@dataclass(frozen=True)
class SendResult:
    status: Literal["accepted", "failed", "delivery_unknown"]
    message_id: str | None = None


@dataclass(frozen=True)
class StatusEvent:
    organization_id: uuid.UUID
    notification_id: uuid.UUID
    message_id: str
    status: str


def normalized_phone(value: str | None) -> str | None:
    phone = re.sub(r"[ ().-]", "", value or "")
    return phone if _PHONE.fullmatch(phone) else None


def is_configured(settings: Settings) -> bool:
    return bool(
        settings.whatsapp_business_account_id
        and settings.whatsapp_phone_number_id
        and all(
            value is not None and value.get_secret_value().strip()
            for value in (
                settings.whatsapp_access_token,
                settings.whatsapp_app_secret,
                settings.whatsapp_verify_token,
            )
        )
    )


def template_name(settings: Settings, kind: str) -> str | None:
    return {
        "daily_report": settings.whatsapp_daily_report_template,
        "critical_stock": settings.whatsapp_critical_stock_template,
        "purchase_approval": settings.whatsapp_purchase_approval_template,
    }.get(kind)


def _valid_message_id(value: object) -> TypeGuard[str]:
    return isinstance(value, str) and _MESSAGE_ID.fullmatch(value) is not None


async def send_template(
    client: httpx.AsyncClient,
    settings: Settings,
    *,
    phone: str,
    name: str,
    locale: str,
    organization_id: uuid.UUID,
    notification_id: uuid.UUID,
) -> SendResult:
    token = settings.whatsapp_access_token
    phone_id = settings.whatsapp_phone_number_id
    if not token or not phone_id or not _PHONE.fullmatch(phone):
        return SendResult("failed")
    try:
        response = await client.post(
            f"https://graph.facebook.com/{settings.whatsapp_graph_version}/{phone_id}/messages",
            headers={"Authorization": f"Bearer {token.get_secret_value()}"},
            json={
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": phone.removeprefix("+"),
                "type": "template",
                "template": {
                    "name": name,
                    "language": {"code": "ar" if locale in {"ar", "ary"} else "fr"},
                },
                "biz_opaque_callback_data": f"caffea:{organization_id.hex}:{notification_id.hex}",
            },
        )
    except httpx.RequestError:
        return SendResult("delivery_unknown")
    if response.is_client_error and response.status_code != 408:
        return SendResult("failed")
    if not response.is_success:
        return SendResult("delivery_unknown")
    try:
        message_id = response.json()["messages"][0]["id"]
    except (KeyError, IndexError, TypeError, ValueError):
        return SendResult("delivery_unknown")
    if not _valid_message_id(message_id):
        return SendResult("delivery_unknown")
    return SendResult("accepted", message_id)


def valid_signature(body: bytes, signature: str | None, secret: str) -> bool:
    if not signature or not re.fullmatch(r"sha256=[0-9a-f]{64}", signature):
        return False
    expected = hmac.digest(secret.encode(), body, "sha256").hex()
    return hmac.compare_digest(signature.removeprefix("sha256="), expected)


def _objects(value: Any) -> list[dict[str, Any]]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def status_events(payload: Any, settings: Settings) -> list[StatusEvent]:
    if not isinstance(payload, dict) or payload.get("object") != "whatsapp_business_account":
        return []
    results: list[StatusEvent] = []
    for entry in _objects(payload.get("entry")):
        if entry.get("id") != settings.whatsapp_business_account_id:
            continue
        for change in _objects(entry.get("changes")):
            value = change.get("value")
            if change.get("field") != "messages" or not isinstance(value, dict):
                continue
            metadata = value.get("metadata")
            if not isinstance(metadata, dict) or (
                metadata.get("phone_number_id") != settings.whatsapp_phone_number_id
            ):
                continue
            for raw in _objects(value.get("statuses")):
                status = raw.get("status")
                message_id = raw.get("id")
                callback = raw.get("biz_opaque_callback_data")
                if (
                    status not in ("sent", "delivered", "read", "failed")
                    or not _valid_message_id(message_id)
                    or not isinstance(callback, str)
                    or not re.fullmatch(r"caffea:[0-9a-f]{32}:[0-9a-f]{32}", callback)
                ):
                    continue
                _, organization, notification = callback.split(":")
                results.append(
                    StatusEvent(
                        uuid.UUID(organization), uuid.UUID(notification), message_id, status
                    )
                )
    return results
