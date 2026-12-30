"""Optional Sentry error reporting that never sends customer data."""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING

import sentry_sdk
from sentry_sdk.utils import BadDsn

from app.core.config import Settings
from app.core.logging import REDACTED, request_id_ctx

if TYPE_CHECKING:
    from sentry_sdk.types import Event, Hint

logger = logging.getLogger(__name__)

_FLUSH_TIMEOUT_SECONDS = 2.0


def _remove_customer_data(event: Event, _hint: Hint) -> Event:
    """Keep the error type, stack trace and route; drop everything a customer could have typed."""
    # Request URLs can hold portal tokens. The transaction name already gives the route template.
    event.pop("request", None)
    event.pop("user", None)
    event.pop("extra", None)
    event.pop("breadcrumbs", None)
    # Database errors repeat the row values in their message.
    for exception in (event.get("exception") or {}).get("values", []):
        exception["value"] = REDACTED
    log_entry = event.get("logentry")
    if log_entry:
        event["logentry"] = {"message": log_entry.get("message", "")}
    request_id = request_id_ctx.get()
    if request_id:
        event.setdefault("tags", {})["request_id"] = request_id
    return event


def configure_error_monitoring(settings: Settings) -> bool:
    """Start Sentry when SENTRY_DSN is set. A bad value must not stop the application."""
    dsn = settings.sentry_dsn.get_secret_value().strip()
    if not dsn:
        return False
    try:
        sentry_sdk.init(
            dsn=dsn,
            environment=settings.app_env,
            release=settings.app_version,
            data_collection={
                "user_info": False,
                "cookies": {"mode": "off"},
                "http_headers": {"request": {"mode": "off"}},
                "http_bodies": [],
                "url_query_params": {"mode": "off"},
                "database_query_data": False,
                "stack_frame_variables": False,
            },
            max_request_body_size="never",
            max_breadcrumbs=0,
            before_send=_remove_customer_data,
        )
    except BadDsn:
        logger.warning("SENTRY_DSN is invalid; error monitoring is disabled")
        return False
    return True


async def flush_error_reports() -> None:
    """Send queued reports now, because a serverless instance can pause after its response."""
    if sentry_sdk.is_initialized():
        await asyncio.to_thread(sentry_sdk.flush, _FLUSH_TIMEOUT_SECONDS)
