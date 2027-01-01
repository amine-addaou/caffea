"""Send fixed, non-confidential CAFFÉA notifications through Telegram Bot API."""

from __future__ import annotations

import asyncio
import http.client
import json
import re

from app.core.config import Settings
from app.integrations.whatsapp_cloud import SendResult

_MESSAGES = {
    "daily_report": "Votre rapport quotidien est disponible.",
    "critical_stock": "Un article a atteint un niveau de stock critique.",
    "purchase_approval": "Une demande d'achat attend votre approbation.",
}


def is_configured(settings: Settings) -> bool:
    token = settings.telegram_bot_token
    secret = settings.telegram_webhook_secret
    return bool(
        settings.telegram_bot_username
        and token
        and re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token.get_secret_value())
        and secret
        and re.fullmatch(r"[A-Za-z0-9_-]{32,256}", secret.get_secret_value())
    )


def _send(token: str, chat_id: int, text: str) -> SendResult:
    connection = http.client.HTTPSConnection("api.telegram.org", timeout=6)
    try:
        connection.request(
            "POST",
            f"/bot{token}/sendMessage",
            json.dumps({"chat_id": chat_id, "text": text}).encode(),
            {"Content-Type": "application/json"},
        )
        response = connection.getresponse()
        if 400 <= response.status < 500 and response.status != 408:
            return SendResult("failed")
        if response.status != 200:
            return SendResult("delivery_unknown")
        payload = json.loads(response.read(65536))
        if payload["ok"] is not True:
            return SendResult("failed")
        message_id = payload["result"]["message_id"]
        if type(message_id) is int and message_id > 0:
            return SendResult("accepted", str(message_id))
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError):
        pass
    finally:
        connection.close()
    return SendResult("delivery_unknown")


async def send_notification(settings: Settings, chat_id: int, kind: str) -> SendResult:
    token = settings.telegram_bot_token
    message = _MESSAGES.get(kind)
    if not token or not message or not is_configured(settings):
        return SendResult("failed")
    return await asyncio.to_thread(
        _send, token.get_secret_value(), chat_id, f"CAFFÉA · {message} Consultez CAFFÉA."
    )
