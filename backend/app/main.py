"""FastAPI application factory for AI CAFE INTELLIGENCE.

Official project author: Amine ADDAOU.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextAndSecurityHeadersMiddleware
from app.core.monitoring import configure_error_monitoring
from app.database.session import dispose_engine

logger = logging.getLogger(__name__)


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    logger.info("Starting AI CAFE INTELLIGENCE backend")
    yield
    await dispose_engine()
    logger.info("Stopped AI CAFE INTELLIGENCE backend")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build and configure the FastAPI application instance."""
    resolved_settings = settings or get_settings()
    configure_logging(level=resolved_settings.log_level, log_format=resolved_settings.log_format)
    configure_error_monitoring(resolved_settings)

    app = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.app_version,
        description=(
            "Modular multi-tenant SaaS API for AI CAFE INTELLIGENCE. "
            f"Official project author: {resolved_settings.project_author}."
        ),
        docs_url="/api/docs" if resolved_settings.expose_openapi else None,
        redoc_url="/api/redoc" if resolved_settings.expose_openapi else None,
        openapi_url="/api/openapi.json" if resolved_settings.expose_openapi else None,
        lifespan=_lifespan,
    )

    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=resolved_settings.allowed_hosts,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.backend_cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID", "X-CSRF-Token"],
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(
        RequestContextAndSecurityHeadersMiddleware,
        settings=resolved_settings,
    )

    register_exception_handlers(app)
    app.include_router(api_v1_router)
    return app


app = create_app()
