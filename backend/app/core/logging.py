"""Structured JSON logging with automatic sensitive-field redaction."""

from __future__ import annotations

import json
import logging
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

request_id_ctx: ContextVar[str | None] = ContextVar("request_id_ctx", default=None)

REDACTED = "[REDACTED]"
SENSITIVE_KEYS: frozenset[str] = frozenset(
    {
        "password",
        "passwd",
        "secret",
        "secret_key",
        "token",
        "access_token",
        "refresh_token",
        "authorization",
        "cookie",
        "set-cookie",
        "api_key",
        "card_number",
        "cvv",
        "totp_secret",
    }
)


def sanitize_log_payload(value: Any) -> Any:
    """Recursively redact sensitive fields before serialization."""
    if isinstance(value, dict):
        sanitized: dict[str, Any] = {}
        for key, item in value.items():
            key_lower = str(key).lower()
            if key_lower in SENSITIVE_KEYS or any(
                marker in key_lower for marker in ("password", "secret", "token", "api_key")
            ):
                sanitized[str(key)] = REDACTED
            else:
                sanitized[str(key)] = sanitize_log_payload(item)
        return sanitized
    if isinstance(value, list):
        return [sanitize_log_payload(item) for item in value]
    return value


class JsonFormatter(logging.Formatter):
    """Render structured JSON log lines with UTC timestamps and request correlation."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        req_id = request_id_ctx.get()
        if req_id:
            payload["request_id"] = req_id

        extra_context = getattr(record, "context", None)
        if isinstance(extra_context, dict):
            payload["context"] = sanitize_log_payload(extra_context)

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO", log_format: str = "json") -> None:
    """Configure root logging handlers cleanly once at startup."""
    root = logging.getLogger()
    root.setLevel(level.upper())

    handler = logging.StreamHandler(sys.stdout)
    if log_format == "json":
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
        )

    root.handlers.clear()
    root.addHandler(handler)
