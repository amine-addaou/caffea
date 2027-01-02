"""Pydantic v2 schemas for Phase 7 deterministic BI, financial summaries & historical reports."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

PeriodPreset = Literal["today", "7d", "30d", "custom"]
ReportType = Literal[
    "daily",
    "weekly",
    "monthly",
    "custom",
    "branch_comparison",
    "inventory_summary",
    "financial_summary",
    "operational_summary",
]


class ReportProvenance(BaseModel):
    """Mandatory transparency metadata ensuring zero fabricated or unlabeled analytics."""

    period_start: date
    period_end: date
    period_preset: PeriodPreset
    currency: str
    data_source: str = "postgresql_live_ledger"
    generated_at: datetime
    measurement_basis: Literal["actual", "actual_with_documented_estimates"] = "actual"
    assumptions: list[str] = Field(default_factory=list)


class DailySalesPoint(BaseModel):
    day: date
    orders_count: int
    revenue: Decimal
    average_basket: Decimal


class ProductPerformanceRow(BaseModel):
    product_id: uuid.UUID | None
    product_name: str
    units_sold: int
    revenue: Decimal
    order_share_percent: Decimal


class AnalyticsOverviewResponse(BaseModel):
    provenance: ReportProvenance
    total_revenue: Decimal
    unpaid_revenue: Decimal = Decimal("0.00")
    orders_count: int
    completed_orders_count: int
    cancelled_orders_count: int
    average_basket: Decimal
    qr_orders_count: int
    pos_orders_count: int
    orders_by_mode: dict[str, int]
    daily_series: list[DailySalesPoint]
    top_products: list[ProductPerformanceRow]
    underperforming_products: list[ProductPerformanceRow]
    # Inventory & operational pulse
    inventory_sku_count: int
    inventory_estimated_value: Decimal
    low_stock_count: int
    expiring_soon_count: int
    waste_events_count: int
    waste_estimated_cost: Decimal
    pending_po_approvals_count: int
    reservations_count: int
    open_maintenance_incidents_count: int
    overdue_equipment_count: int
    pending_tasks_count: int


class FinancialSummaryResponse(BaseModel):
    provenance: ReportProvenance
    gross_sales_revenue: Decimal
    net_sales_ex_tax: Decimal
    tax_collected: Decimal
    paid_orders_revenue: Decimal
    unpaid_orders_revenue: Decimal
    approved_procurement_spend: Decimal
    supplier_invoices_total: Decimal
    supplier_invoices_paid: Decimal
    recorded_waste_cost: Decimal
    equipment_maintenance_cost: Decimal
    total_tracked_direct_costs: Decimal
    estimated_operating_margin_amount: Decimal
    estimated_operating_margin_percent: Decimal | None


class BranchComparisonRow(BaseModel):
    branch_id: uuid.UUID
    branch_name: str
    branch_code: str
    orders_count: int
    revenue: Decimal
    average_basket: Decimal
    low_stock_count: int
    open_maintenance_incidents_count: int
    active_employees_count: int
    scheduled_shifts_count: int


class BranchComparisonResponse(BaseModel):
    provenance: ReportProvenance
    branches: list[BranchComparisonRow]


class BusinessReportCreateRequest(BaseModel):
    report_type: ReportType = "operational_summary"
    title: str | None = Field(default=None, max_length=180)
    period_preset: PeriodPreset = "7d"
    start_date: date | None = None
    end_date: date | None = None
    branch_id: uuid.UUID | None = None
    locale: Literal["fr", "en", "ar", "ary"] = "fr"


class BusinessReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID | None
    report_type: str
    title: str
    period_start: date
    period_end: date
    locale: str
    currency: str
    data_source: str
    measurement_basis: str
    assumptions: list[str]
    payload: dict[str, Any]
    generated_by_user_id: uuid.UUID | None
    generated_at: datetime


class DailyReportTopProduct(BaseModel):
    name: str
    quantity: int
    revenue: str


class DailyReportLowStockItem(BaseModel):
    name: str
    current_quantity: str
    min_stock_level: str
    unit: str


class DailyCafeReportResponse(BaseModel):
    cafe_name: str
    cafe_city: str | None = None
    cafe_logo_url: str | None = None
    report_date: str
    opening_hours_label: str
    currency: str
    total_revenue: str
    orders_count: int
    average_ticket: str
    qr_orders_count: int
    pos_orders_count: int
    cancelled_orders_count: int
    top_products: list[DailyReportTopProduct]
    reservations_total: int
    reservations_seated: int
    reservations_no_show: int
    reservations_waitlist: int
    people_entries_today: int
    peak_occupancy: int
    avg_counter_wait_seconds: int
    pending_till_reviews: int
    low_stock_count: int
    critical_stock_count: int
    low_stock_items: list[DailyReportLowStockItem]
    shifts_scheduled: int
    staff_on_time: int
    staff_late_or_missing: int
    new_customers_today: int
    loyalty_points_awarded: int
    reviews_today: int
    average_rating_today: str | None = None
    open_complaints_count: int
    recommendations_fr: list[str]
    recipient_email: str | None = None
    email_delivery_status: str | None = None
    telegram_delivery_status: str | None = None
    html_preview: str | None = None
