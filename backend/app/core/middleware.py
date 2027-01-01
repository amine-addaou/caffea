"""Security headers, correlation request-ID, and payload size guard middlewares."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable

from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from app.core.config import Settings
from app.core.logging import request_id_ctx
from app.security.file_storage import (
    INVOICE_OCR_ROUTE,
    MAX_INVOICE_OCR_REQUEST_BYTES,
    MAX_MENU_IMPORT_REQUEST_BYTES,
    MENU_AI_IMPORT_ROUTE,
)


class RequestContextAndSecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach correlation ID, enforce body size cap, and set OWASP security headers."""

    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        super().__init__(app)
        self._settings = settings

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        incoming_id = request.headers.get("X-Request-ID", "").strip()
        req_id = incoming_id[:64] if incoming_id and incoming_id.isascii() else str(uuid.uuid4())
        token = request_id_ctx.set(req_id)
        request.state.request_id = req_id

        try:
            content_length = request.headers.get("content-length")
            if content_length is not None:
                try:
                    if (
                        request.method == "POST"
                        and request.url.path == f"/api/v1{INVOICE_OCR_ROUTE}"
                    ):
                        limit = MAX_INVOICE_OCR_REQUEST_BYTES
                    elif (
                        request.method == "POST"
                        and request.url.path == f"/api/v1{MENU_AI_IMPORT_ROUTE}"
                    ):
                        limit = MAX_MENU_IMPORT_REQUEST_BYTES
                    else:
                        limit = self._settings.max_request_body_bytes
                    if int(content_length) > limit:
                        return JSONResponse(
                            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                            content={
                                "code": "payload_too_large",
                                "title": "Payload Too Large",
                                "detail": "Request payload exceeds the maximum allowed size.",
                                "request_id": req_id,
                            },
                            media_type="application/problem+json",
                        )
                except ValueError:
                    return JSONResponse(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        content={
                            "code": "invalid_content_length",
                            "title": "Invalid Content-Length",
                            "detail": "Content-Length header must be an integer.",
                            "request_id": req_id,
                        },
                        media_type="application/problem+json",
                    )

            response = await call_next(request)
            response.headers["X-Request-ID"] = req_id
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
            response.headers["Permissions-Policy"] = (
                "camera=(), microphone=(), geolocation=(), payment=()"
            )
            response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
            response.headers["Cross-Origin-Resource-Policy"] = "same-site"

            if request.url.path.startswith("/api/"):
                response.headers.setdefault("Cache-Control", "no-store")

            if self._settings.app_env in ("staging", "production"):
                response.headers["Strict-Transport-Security"] = (
                    "max-age=63072000; includeSubDomains; preload"
                )

            return response
        finally:
            request_id_ctx.reset(token)
