"""Centralized application error definitions and RFC 7807 Problem Details handlers."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.logging import request_id_ctx
from app.core.monitoring import flush_error_reports

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Base domain/application error with safe client-facing serialization."""

    def __init__(
        self,
        *,
        code: str,
        title: str,
        detail: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        extra: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(detail)
        self.code = code
        self.title = title
        self.detail = detail
        self.status_code = status_code
        self.extra = extra or {}


class UnauthorizedError(AppError):
    def __init__(self, detail: str = "Authentication is required.") -> None:
        super().__init__(
            code="authentication_required",
            title="Unauthorized",
            detail=detail,
            status_code=status.HTTP_401_UNAUTHORIZED,
        )


class ForbiddenError(AppError):
    def __init__(self, detail: str = "You do not have permission to perform this action.") -> None:
        super().__init__(
            code="permission_denied",
            title="Forbidden",
            detail=detail,
            status_code=status.HTTP_403_FORBIDDEN,
        )


class TenantContextMissingError(AppError):
    def __init__(self) -> None:
        super().__init__(
            code="tenant_context_missing",
            title="Tenant Scope Required",
            detail="An authenticated organization scope is required for this operation.",
            status_code=status.HTTP_403_FORBIDDEN,
        )


def _problem_response(
    *,
    status_code: int,
    code: str,
    title: str,
    detail: str,
    instance: str,
    errors: list[dict[str, Any]] | None = None,
) -> JSONResponse:
    body: dict[str, Any] = {
        "type": f"https://docs.aicafeintelligence.local/errors/{code}",
        "code": code,
        "title": title,
        "status": status_code,
        "detail": detail,
        "instance": instance,
        "request_id": request_id_ctx.get(),
    }
    if errors is not None:
        body["errors"] = errors
    return JSONResponse(
        status_code=status_code,
        content=body,
        media_type="application/problem+json",
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Attach safe, consistent error handlers that never leak internal tracebacks."""

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        return _problem_response(
            status_code=exc.status_code,
            code=exc.code,
            title=exc.title,
            detail=exc.detail,
            instance=str(request.url.path),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        safe_errors = [
            {
                "field": ".".join(str(part) for part in err.get("loc", ())),
                "message": err.get("msg", "Invalid input"),
                "type": err.get("type", "value_error"),
            }
            for err in exc.errors()
        ]
        return _problem_response(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            code="validation_error",
            title="Validation Error",
            detail="One or more request parameters failed validation.",
            instance=str(request.url.path),
            errors=safe_errors,
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        # This handler runs outside the request middleware, which has already cleared the ID.
        request_id_ctx.set(getattr(request.state, "request_id", None))
        logger.exception(
            "Unhandled server exception",
            extra={"context": {"path": str(request.url.path), "method": request.method}},
        )
        await flush_error_reports()
        return _problem_response(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="internal_server_error",
            title="Internal Server Error",
            detail=(
                "An unexpected error occurred. Reference the request_id when contacting support."
            ),
            instance=str(request.url.path),
        )
