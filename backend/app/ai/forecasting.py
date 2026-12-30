"""Deterministic seven-day forecasts from comparable café-local sales days."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, Field

from app.schemas.phase8 import AILocale

if TYPE_CHECKING:
    from app.services.analytics_service import ForecastSalesHistory

MIN_FORECAST_ACTIVE_DAYS = 14
FORECAST_HORIZON_DAYS = 7
MIN_COMPARABLE_DAYS = 2
WEEKEND_START = 5  # date.weekday() numbers Monday as zero.

SampleBasis = Literal["same_weekday", "weekday", "weekend"]


class ForecastAmounts(BaseModel):
    revenue: Decimal
    revenue_low: Decimal
    revenue_high: Decimal
    orders: Decimal
    orders_low: int
    orders_high: int


class ForecastDay(BaseModel):
    day: date
    estimate: ForecastAmounts | None = None
    sample_basis: SampleBasis | None = None
    sample_days: int = 0


class SeasonalForecast(BaseModel):
    active_order_days: int
    timezone: str
    currency: str
    days: list[ForecastDay] = Field(default_factory=list)
    total: ForecastAmounts | None = None

    @property
    def sufficient_history(self) -> bool:
        return self.active_order_days >= MIN_FORECAST_ACTIVE_DAYS


def build_seasonal_forecast(history: ForecastSalesHistory) -> SeasonalForecast:
    active = history.active_days
    forecast = SeasonalForecast(
        active_order_days=len(active), timezone=history.timezone, currency=history.currency
    )
    if not forecast.sufficient_history:
        return forecast

    for offset in range(1, FORECAST_HORIZON_DAYS + 1):
        day = history.business_date + timedelta(days=offset)
        weekday = day.weekday()
        same_day = [point for point in active if point.day.weekday() == weekday]
        if len(same_day) >= MIN_COMPARABLE_DAYS:
            comparable = same_day
            basis: SampleBasis = "same_weekday"
        else:
            weekend = weekday >= WEEKEND_START
            comparable = [
                point for point in active if (point.day.weekday() >= WEEKEND_START) == weekend
            ]
            basis = "weekend" if weekend else "weekday"

        if len(comparable) < MIN_COMPARABLE_DAYS:
            forecast.days.append(ForecastDay(day=day))
            continue

        revenues = [point.revenue for point in comparable]
        orders = [point.orders_count for point in comparable]
        forecast.days.append(ForecastDay(
            day=day,
            sample_basis=basis,
            sample_days=len(comparable),
            estimate=ForecastAmounts(
                revenue=sum(revenues) / len(comparable),
                revenue_low=min(revenues),
                revenue_high=max(revenues),
                orders=Decimal(sum(orders)) / len(comparable),
                orders_low=min(orders),
                orders_high=max(orders),
            ),
        ))

    covered = [day.estimate for day in forecast.days if day.estimate is not None]
    if len(covered) == FORECAST_HORIZON_DAYS:
        forecast.total = ForecastAmounts(
            revenue=sum((item.revenue for item in covered), Decimal(0)),
            revenue_low=sum((item.revenue_low for item in covered), Decimal(0)),
            revenue_high=sum((item.revenue_high for item in covered), Decimal(0)),
            orders=sum((item.orders for item in covered), Decimal(0)),
            orders_low=sum(item.orders_low for item in covered),
            orders_high=sum(item.orders_high for item in covered),
        )
    return forecast


_FORECAST_COPY = {
    "fr": {
        "insufficient": (
            "Prévision non générée (données insuffisantes) : {active} jours de vente sur "
            "un minimum requis de {minimum}."
        ),
        "heading": "Prévision par jour · {active} jours de vente observés ({timezone}).",
        "total": "Total prévu",
        "unavailable": "Historique comparable insuffisant",
        "partial": "Le total reste indisponible tant que certains jours manquent de données.",
        "revenue": "chiffre d'affaires",
        "orders": "commandes",
        "method": "Les fourchettes de planification utilisent les minima et maxima observés sur "
        "des jours comparables. Les estimations supposent que le café est ouvert.",
    },
    "en": {
        "insufficient": "Forecast withheld (insufficient historical data): {active} active sales "
        "days recorded, with {minimum} required.",
        "heading": "Forecast by day · {active} observed sales days ({timezone}).",
        "total": "Forecast total",
        "unavailable": "Insufficient comparable history",
        "partial": "The total is unavailable while some days have insufficient history.",
        "revenue": "revenue",
        "orders": "orders",
        "method": "Planning ranges use observed lows and highs on comparable days. Estimates "
        "assume the café is open.",
    },
    "ar": {
        "insufficient": "تعذر إصدار توقع (بيانات تاريخية غير كافية): {active} يوم بيع مسجّل، "
        "والحد الأدنى المطلوب {minimum} يومًا.",
        "heading": "التوقع حسب اليوم · {active} يوم بيع مرصود ({timezone}).",
        "total": "إجمالي التوقع",
        "unavailable": "السجل المقارن غير كافٍ",
        "partial": "الإجمالي غير متاح بسبب عدم كفاية البيانات لبعض الأيام.",
        "revenue": "الإيرادات",
        "orders": "الطلبات",
        "method": "تعتمد نطاقات التخطيط على أدنى وأعلى القيم المرصودة في أيام مماثلة. "
        "تفترض التقديرات أن المقهى مفتوح.",
    },
    "ary": {
        "insufficient": "ما نقدرش نعطيك توقعات دابا حيت المعطيات التاريخية قليلة: كاين "
        "غير {active} يوم ديال البيع، والحد الأدنى هو {minimum} يوم.",
        "heading": "التوقع نهار بنهار · على حساب {active} يوم ديال البيع ({timezone}).",
        "total": "المجموع المتوقع",
        "unavailable": "المعطيات على نهارات بحال هادا ما كافياش",
        "partial": "المجموع ما متاحش حيت كاينين نهارات المعطيات ديالهم ما كافياش.",
        "revenue": "المدخول",
        "orders": "الطلبيات",
        "method": "الفورشيطات جاية من أقل وأكبر قيم تسجلو فنهارات بحال هادو. "
        "الحساب مفترض القهوة محلولة.",
    },
}


def format_seasonal_forecast(forecast: SeasonalForecast, locale: AILocale) -> str:
    copy = _FORECAST_COPY[locale]
    if not forecast.sufficient_history:
        return copy["insufficient"].format(
            active=forecast.active_order_days, minimum=MIN_FORECAST_ACTIVE_DAYS
        )

    def amounts(estimate: ForecastAmounts) -> str:
        return (
            f"{copy['revenue']} {estimate.revenue:.2f} {forecast.currency} "
            f"[{estimate.revenue_low:.2f} - {estimate.revenue_high:.2f}] · "
            f"{copy['orders']} {estimate.orders:.2f} "
            f"[{estimate.orders_low} - {estimate.orders_high}]"
        )

    lines = [copy["heading"].format(active=forecast.active_order_days, timezone=forecast.timezone)]
    lines.extend(
        f"{entry.day.isoformat()} · "
        f"{amounts(entry.estimate) if entry.estimate is not None else copy['unavailable']}"
        for entry in forecast.days
    )
    if forecast.total is not None:
        lines.append(f"{copy['total']} · {amounts(forecast.total)}")
    else:
        lines.append(copy["partial"])
    lines.append(copy["method"])
    return "\n".join(lines)
