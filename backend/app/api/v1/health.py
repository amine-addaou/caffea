"""Liveness, readiness, and public platform metadata endpoints."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Response, status
from pydantic import BaseModel

from app.core.config import RTL_LOCALES, SUPPORTED_LOCALES, get_settings
from app.database.session import check_database_health

router = APIRouter(tags=["system"])


class LivenessResponse(BaseModel):
    status: Literal["ok"]
    service: str
    version: str
    timestamp: datetime


class ReadinessCheck(BaseModel):
    status: Literal["ok", "degraded"]
    detail: str


class ReadinessResponse(BaseModel):
    status: Literal["ready", "not_ready"]
    checks: dict[str, ReadinessCheck]
    timestamp: datetime


class LocaleInfo(BaseModel):
    code: str
    direction: Literal["ltr", "rtl"]


class PlatformMetaResponse(BaseModel):
    name: str
    version: str
    author: str
    phase: str
    default_locale: str
    default_currency: str
    default_timezone: str
    locales: list[LocaleInfo]
    camera_required: bool
    implemented_capabilities: list[str]
    planned_milestones: list[str]


@router.get("/health/live", response_model=LivenessResponse)
async def liveness_probe() -> LivenessResponse:
    """Fast process liveness probe with zero external I/O."""
    settings = get_settings()
    return LivenessResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        timestamp=datetime.now(UTC),
    )


@router.get("/health/ready", response_model=ReadinessResponse)
async def readiness_probe(response: Response) -> ReadinessResponse:
    """Verify PostgreSQL connectivity and non-superuser RLS enforcement."""
    db_ok, db_detail = await check_database_health()
    overall: Literal["ready", "not_ready"] = "ready" if db_ok else "not_ready"
    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessResponse(
        status=overall,
        checks={
            "database": ReadinessCheck(
                status="ok" if db_ok else "degraded",
                detail=db_detail,
            )
        },
        timestamp=datetime.now(UTC),
    )


@router.get("/meta", response_model=PlatformMetaResponse)
async def platform_metadata() -> PlatformMetaResponse:
    """Return safe, non-sensitive platform capabilities and localization configuration."""
    settings = get_settings()
    return PlatformMetaResponse(
        name=settings.app_name,
        version=settings.app_version,
        author=settings.project_author,
        phase="Phase 1 - Foundation",
        default_locale=settings.default_locale,
        default_currency=settings.default_currency,
        default_timezone=settings.default_timezone,
        locales=[
            LocaleInfo(
                code=code,
                direction="rtl" if code in RTL_LOCALES else "ltr",
            )
            for code in SUPPORTED_LOCALES
        ],
        camera_required=False,
        implemented_capabilities=[
            "foundation_api",
            "security_headers",
            "structured_logging",
            "argon2id_crypto_primitives",
            "totp_mfa_primitives",
            "postgres_rls_session_manager",
            "multilingual_design_system",
        ],
        planned_milestones=[
            "phase_2_identity_auth_rls",
            "phase_3_employee_management_and_removal",
            "phase_4_cafe_operations_qr_tables",
            "phase_5_inventory_suppliers_procurement",
            "phase_6_workforce_equipment_maintenance",
            "phase_7_business_intelligence",
            "phase_8_ai_gateway_and_agent_team",
            "phase_9_automation_engine",
            "phase_10_customer_intelligence_marketing",
            "phase_11_optional_smart_vision",
            "phase_12_subscriptions_production_launch",
        ],
    )
