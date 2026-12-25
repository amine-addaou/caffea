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
import { isRTL } from "@/i18n/routing";

const CHART_DATA_BY_LOCALE = {
  fr: [
    { day: "Lun", revenue: 11400, margin: 7650 },
    { day: "Mar", revenue: 12150, margin: 8200 },
    { day: "Mer", revenue: 12900, margin: 8740 },
    { day: "Jeu", revenue: 13450, margin: 9120 },
    { day: "Ven", revenue: 15800, margin: 10850 },
    { day: "Sam", revenue: 17200, margin: 11890 },
    { day: "Dim", revenue: 14820, margin: 10130 },
  ],
  en: [
    { day: "Mon", revenue: 11400, margin: 7650 },
    { day: "Tue", revenue: 12150, margin: 8200 },
    { day: "Wed", revenue: 12900, margin: 8740 },
    { day: "Thu", revenue: 13450, margin: 9120 },
    { day: "Fri", revenue: 15800, margin: 10850 },
    { day: "Sat", revenue: 17200, margin: 11890 },
    { day: "Sun", revenue: 14820, margin: 10130 },
  ],
  ar: [
    { day: "الاثنين", revenue: 11400, margin: 7650 },
    { day: "الثلاثاء", revenue: 12150, margin: 8200 },
    { day: "الأربعاء", revenue: 12900, margin: 8740 },
    { day: "الخميس", revenue: 13450, margin: 9120 },
    { day: "الجمعة", revenue: 15800, margin: 10850 },
    { day: "السبت", revenue: 17200, margin: 11890 },
    { day: "الأحد", revenue: 14820, margin: 10130 },
  ],
  ary: [
    { day: "تنين", revenue: 11400, margin: 7650 },
    { day: "تلات", revenue: 12150, margin: 8200 },
    { day: "لاربع", revenue: 12900, margin: 8740 },
    { day: "لخميس", revenue: 13450, margin: 9120 },
    { day: "لجمعة", revenue: 15800, margin: 10850 },
    { day: "سبت", revenue: 17200, margin: 11890 },
    { day: "لحد", revenue: 14820, margin: 10130 },
  ],
} as const;

export function RevenueChart() {
  const locale = useLocale();
  const t = useTranslations("dashboard.chart");
  const rtl = isRTL(locale);
  const data =
    CHART_DATA_BY_LOCALE[locale as keyof typeof CHART_DATA_BY_LOCALE] ??
    CHART_DATA_BY_LOCALE.fr;

  return (
    <div className="h-[290px] w-full" style={{ direction: "ltr" }}>
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart
          data={[...data]}
          margin={{ top: 10, right: 12, left: 0, bottom: 0 }}
        >
          <defs>
            <linearGradient id="aciRevenueGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="#C8924C" stopOpacity={0.38} />
              <stop offset="95%" stopColor="#C8924C" stopOpacity={0.02} />
            </linearGradient>
            <linearGradient id="aciMarginGrad" x1="0" y1="0" x2="0" y2="1">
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
            name={t("revenueSeries")}
            stroke="#C8924C"
            strokeWidth={2.2}
            fill="url(#aciRevenueGrad)"
          />
          <Area
            type="monotone"
            dataKey="margin"
            name={t("marginSeries")}
            stroke="#2D6F4E"
            strokeWidth={2}
            fill="url(#aciMarginGrad)"
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
