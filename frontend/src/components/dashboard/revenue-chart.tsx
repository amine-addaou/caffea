"use client";

import * as React from "react";
import { useLocale, useTranslations } from "next-intl";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { BarChart3 } from "lucide-react";
import { Link } from "@/i18n/navigation";
import { buttonVariants } from "@/components/ui/button";
import { isRTL } from "@/i18n/routing";

export interface DailySeriesPoint {
  day: string;
  revenue: string;
  orders_count: number;
}

interface RevenueChartProps {
  dailySeries: DailySeriesPoint[];
  currency: string;
}

export function RevenueChart({ dailySeries, currency }: RevenueChartProps) {
  const locale = useLocale();
  const t = useTranslations("dashboard.chart");
  const tQuick = useTranslations("dashboard.quickActions");
  const rtl = isRTL(locale);

  const chartData = React.useMemo(
    () =>
      dailySeries.map((pt) => ({
        day: pt.day.slice(5),
        revenue: Number(pt.revenue) || 0,
        orders: pt.orders_count,
      })),
    [dailySeries]
  );

  const hasActivity = chartData.some((d) => d.revenue > 0 || d.orders > 0);

  if (!hasActivity) {
    return (
      <div className="flex h-[290px] flex-col items-center justify-center gap-3 rounded-2xl border border-dashed border-border bg-muted/25 p-6 text-center">
        <span className="inline-flex h-12 w-12 items-center justify-center rounded-2xl bg-brass/15 text-primary">
          <BarChart3 className="h-6 w-6" aria-hidden="true" />
        </span>
        <div className="space-y-1 max-w-sm">
          <p className="text-sm font-semibold text-foreground">{t("emptyTitle")}</p>
          <p className="text-xs leading-relaxed text-muted-foreground">{t("emptyBody")}</p>
        </div>
        <Link
          href="/operations"
          className={buttonVariants({ variant: "primary", size: "sm" })}
        >
          {tQuick("openMenu")}
        </Link>
      </div>
    );
  }

  return (
    <div className="h-[290px] w-full" style={{ direction: "ltr" }}>
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart
          data={chartData}
          margin={{ top: 10, right: 12, left: 0, bottom: 0 }}
        >
          <defs>
            <linearGradient id="aciRevenueGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="#C8924C" stopOpacity={0.38} />
              <stop offset="95%" stopColor="#C8924C" stopOpacity={0.02} />
            </linearGradient>
            <linearGradient id="aciOrdersGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="#2D6F4E" stopOpacity={0.28} />
              <stop offset="95%" stopColor="#2D6F4E" stopOpacity={0.02} />
            </linearGradient>
          </defs>
          <CartesianGrid
            strokeDasharray="3 3"
            vertical={false}
            stroke="currentColor"
            className="text-border"
          />
          <XAxis
            dataKey="day"
            reversed={rtl}
            tickLine={false}
            axisLine={false}
            tick={{ fontSize: 12, fill: "var(--surface-muted-fg)" }}
          />
          <YAxis
            orientation={rtl ? "right" : "left"}
            tickLine={false}
            axisLine={false}
            tick={{ fontSize: 11, fill: "var(--surface-muted-fg)" }}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: "var(--surface-card)",
              borderColor: "var(--surface-border)",
              borderRadius: "12px",
              textAlign: rtl ? "right" : "left",
              fontSize: "12px",
            }}
          />
          <Area
            type="monotone"
            dataKey="revenue"
            name={`${t("revenueSeries")} (${currency})`}
            stroke="#C8924C"
            strokeWidth={2.4}
            fill="url(#aciRevenueGrad)"
          />
          <Area
            type="monotone"
            dataKey="orders"
            name={t("ordersSeries")}
            stroke="#2D6F4E"
            strokeWidth={2}
            fill="url(#aciOrdersGrad)"
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
