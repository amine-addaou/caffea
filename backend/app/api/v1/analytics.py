"""Phase 7 API routes: deterministic Business Intelligence, financial summaries & reports."""

from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.dependencies import AuthPrincipal, require_permission
from app.schemas.phase7 import (
    AnalyticsOverviewResponse,
    BranchComparisonResponse,
    BusinessReportCreateRequest,
    BusinessReportResponse,
    DailyCafeReportResponse,
    FinancialSummaryResponse,
    PeriodPreset,
)
from app.services import analytics_service as svc
from app.services import daily_report_service

router = APIRouter(tags=["business_intelligence"])


@router.get("/analytics/overview", response_model=AnalyticsOverviewResponse)
async def get_analytics_overview(
    period: PeriodPreset = Query(default="7d"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    branch_id: uuid.UUID | None = Query(default=None),
    principal: AuthPrincipal = Depends(require_permission("reports.operational.read")),
) -> AnalyticsOverviewResponse:
    return await svc.get_analytics_overview(
        principal,
        period_preset=period,
        start_date=start_date,
        end_date=end_date,
        branch_id=branch_id,
    )


@router.get("/analytics/financial", response_model=FinancialSummaryResponse)
async def get_financial_summary(
    period: PeriodPreset = Query(default="30d"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    branch_id: uuid.UUID | None = Query(default=None),
    principal: AuthPrincipal = Depends(require_permission("reports.financial.read")),
) -> FinancialSummaryResponse:
    return await svc.get_financial_summary(
        principal,
        period_preset=period,
        start_date=start_date,
        end_date=end_date,
        branch_id=branch_id,
    )


@router.get("/analytics/branches", response_model=BranchComparisonResponse)
async def get_branch_comparison(
    period: PeriodPreset = Query(default="30d"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    principal: AuthPrincipal = Depends(require_permission("reports.operational.read")),
) -> BranchComparisonResponse:
    return await svc.get_branch_comparison(
        principal,
        period_preset=period,
        start_date=start_date,
        end_date=end_date,
    )


@router.get("/analytics/daily-report/preview", response_model=DailyCafeReportResponse)
async def preview_daily_report(
    report_date: date | None = Query(default=None),
    principal: AuthPrincipal = Depends(require_permission("reports.operational.read")),
) -> DailyCafeReportResponse:
    return await daily_report_service.preview_daily_report(principal, report_date=report_date)


@router.post("/analytics/daily-report/send", response_model=DailyCafeReportResponse)
async def send_daily_report_email(
    report_date: date | None = Query(default=None),
    principal: AuthPrincipal = Depends(require_permission("reports.operational.read")),
) -> DailyCafeReportResponse:
    return await daily_report_service.send_daily_report_now(principal, report_date=report_date)


@router.get("/reports", response_model=list[BusinessReportResponse])
async def list_reports(
    limit: int = Query(default=30, ge=1, le=100),
    principal: AuthPrincipal = Depends(require_permission("reports.operational.read")),
) -> list[BusinessReportResponse]:
    return await svc.list_reports(principal, limit=limit)


@router.post(
    "/reports",
    response_model=BusinessReportResponse,
    status_code=status.HTTP_201_CREATED,
)
async def generate_report(
    payload: BusinessReportCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("reports.operational.read")),
) -> BusinessReportResponse:
    return await svc.generate_and_persist_report(payload, principal=principal)


@router.get("/reports/{report_id}", response_model=BusinessReportResponse)
async def get_report(
    report_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("reports.operational.read")),
) -> BusinessReportResponse:
    return await svc.get_report(report_id, principal=principal)


@router.get("/reports/{report_id}/export.csv")
async def export_report_csv(
    report_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("reports.operational.read")),
) -> Response:
    content, filename = await svc.export_report_csv(report_id, principal=principal)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-store",
        },
    )
