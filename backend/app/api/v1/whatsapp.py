"""Meta WhatsApp webhook handshake and authenticated delivery-state callbacks."""

from __future__ import annotations

import hmac
import json

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import PlainTextResponse

from app.core.config import Settings, get_settings
from app.core.errors import AppError, ForbiddenError
from app.integrations import whatsapp_cloud
from app.services.whatsapp_delivery_service import apply_status_events

router = APIRouter(tags=["whatsapp_webhook"])
_MAX_CALLBACK_BYTES = 1024 * 1024


@router.get("/webhooks/whatsapp", response_class=PlainTextResponse)
async def verify_whatsapp_webhook(
    mode: str = Query("", alias="hub.mode"),
    token: str = Query("", alias="hub.verify_token"),
    challenge: str = Query("", alias="hub.challenge"),
    settings: Settings = Depends(get_settings),
) -> PlainTextResponse:
    expected = settings.whatsapp_verify_token
    if (
        expected is None
        or not expected.get_secret_value()
        or mode != "subscribe"
        or not hmac.compare_digest(expected.get_secret_value().encode(), token.encode())
    ):
        raise ForbiddenError("WhatsApp webhook verification failed.")
    return PlainTextResponse(challenge)


@router.post("/webhooks/whatsapp")
async def whatsapp_delivery_webhook(
    request: Request,
    signature: str | None = Header(default=None, alias="X-Hub-Signature-256"),
    settings: Settings = Depends(get_settings),
) -> dict[str, bool]:
    secret = settings.whatsapp_app_secret
    if secret is None or not whatsapp_cloud.is_configured(settings):
        raise ForbiddenError("WhatsApp webhook is not configured.")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > _MAX_CALLBACK_BYTES:
            raise AppError(
                code="whatsapp_payload_too_large",
                title="Webhook Payload Too Large",
                detail="WhatsApp webhook request exceeds the size limit.",
                status_code=413,
            )
        body.extend(chunk)
    if not whatsapp_cloud.valid_signature(bytes(body), signature, secret.get_secret_value()):
        raise ForbiddenError("Invalid WhatsApp webhook signature.")
    try:
        payload = json.loads(body)
    except (ValueError, RecursionError) as exc:
        raise AppError(
            code="whatsapp_invalid_payload",
            title="Invalid WhatsApp Payload",
            detail="The authenticated webhook body is not valid JSON.",
            status_code=400,
        ) from exc
    await apply_status_events(whatsapp_cloud.status_events(payload, settings))
    return {"ok": True}
