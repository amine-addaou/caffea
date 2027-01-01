"use client";

import * as React from "react";
import { useLocale, useTranslations } from "next-intl";
import {
  AlertTriangle,
  BarChart3,
  Building2,
  CheckCircle2,
  Database,
  Download,
  FileSpreadsheet,
  TrendingDown,
  TrendingUp,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Link } from "@/i18n/navigation";
import { isRTL, type AppLocale } from "@/i18n/routing";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { LocaleSwitcher } from "@/components/ui/locale-switcher";
import { ThemeToggle } from "@/components/ui/theme-provider";
import { WorkspacePhotoBanner } from "@/components/ui/workspace-hero";
import {
  fetchAnalyticsOverview,
  fetchAuthMe,
  fetchBranchComparison,
  fetchBranches,
  fetchBusinessReports,
  fetchFinancialSummary,
  generateBusinessReport,
  getReportCsvExportUrl,
  type AnalyticsOverviewData,
  type AuthMeResponse,
  type BranchComparisonData,
  type BranchData,
  type BusinessReportData,
  type FinancialSummaryData,
} from "@/lib/api";
import { apiErrorText, serverText } from "@/lib/ui-text";
import { cn, formatCurrency } from "@/lib/utils";

type PeriodPreset = "today" | "7d" | "30d" | "custom";

export function AnalyticsWorkspace() {
  const tx = useTranslations("ui");
  const t = useTranslations("analytics");
  const tBrand = useTranslations("brand");
  const locale = useLocale() as AppLocale;
  const rtl = isRTL(locale);

  const [period, setPeriod] = React.useState<PeriodPreset>("7d");
  const [startDate, setStartDate] = React.useState("");
  const [endDate, setEndDate] = React.useState("");
  const [branchId, setBranchId] = React.useState("");

  const [authMe, setAuthMe] = React.useState<AuthMeResponse | null>(null);
  const [branches, setBranches] = React.useState<BranchData[]>([]);
  const [overview, setOverview] = React.useState<AnalyticsOverviewData | null>(null);
  const [financial, setFinancial] = React.useState<FinancialSummaryData | null>(null);
  const [comparison, setComparison] = React.useState<BranchComparisonData | null>(null);
  const [reports, setReports] = React.useState<BusinessReportData[]>([]);

  const [reportType, setReportType] = React.useState<
    "daily" | "weekly" | "monthly" | "branch_comparison" | "financial_summary" | "operational_summary"
  >("operational_summary");
  const [reportTitle, setReportTitle] = React.useState("");
  const [loading, setLoading] = React.useState(true);
  const [banner, setBanner] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [refreshTick, setRefreshTick] = React.useState(0);
  const refresh = React.useCallback(() => setRefreshTick((n) => n + 1), []);

  React.useEffect(() => {
    let active = true;
    const controller = new AbortController();

    async function load() {
      setLoading(true);
      setError(null);
      try {
        const me = await fetchAuthMe(controller.signal);
        if (!active) return;
        setAuthMe(me);
        if (!me.active_organization_id) {
          setLoading(false);
          return;
        }
        if (period === "custom" && (!startDate || !endDate)) {
          setLoading(false);
          return;
        }
        const query = {
          period,
          start_date: period === "custom" ? startDate : undefined,
          end_date: period === "custom" ? endDate : undefined,
          branch_id: branchId || undefined,
        };
        const canFin = me.permissions.includes("reports.financial.read");

        const [brList, ovData, compData, repList, finData] = await Promise.all([
          fetchBranches(controller.signal),
          fetchAnalyticsOverview(query, controller.signal),
          fetchBranchComparison(
            {
              period,
              start_date: query.start_date,
              end_date: query.end_date,
            },
            controller.signal
          ),
          fetchBusinessReports(25, controller.signal),
          canFin ? fetchFinancialSummary(query, controller.signal) : Promise.resolve(null),
        ]);
        if (!active) return;
        setBranches(brList);
        setOverview(ovData);
        setComparison(compData);
        setReports(repList);
        setFinancial(finData);
      } catch (err) {
        if (!active) return;
        setError(
          apiErrorText(err, tx, tx("signInWithReportingPermissionsTo"))
        );
      } finally {
        if (active) setLoading(false);
      }
    }

    void load();
    return () => {
      active = false;
      controller.abort();
    };
  }, [period, startDate, endDate, branchId, refreshTick, tx]);

  const canFinancial = authMe?.permissions.includes("reports.financial.read") ?? false;
  const currency = overview?.provenance.currency ?? "MAD";

  const handleGenerateReport = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBanner(null);
    try {
      const created = await generateBusinessReport({
        report_type: reportType,
        title: reportTitle.trim() || undefined,
        period_preset: period,
        start_date: period === "custom" ? startDate : null,
        end_date: period === "custom" ? endDate : null,
        branch_id: branchId || null,
        locale,
      });
      setReportTitle("");
      setBanner(tx("snapshotSavedToHistoricalArchive", { v0: created.title }));
      refresh();
    } catch (err) {
      setError(apiErrorText(err, tx, tx("failedToGenerateReport")));
    }
  };

  const chartData = (overview?.daily_series ?? []).map((pt) => ({
    day: pt.day.slice(5),
    revenue: Number(pt.revenue),
    orders: pt.orders_count,
  }));

  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="sticky top-0 z-20 border-b border-border bg-background/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-4 sm:px-6">
          <div className="flex items-center gap-3">
            <Link
              href="/dashboard"
              className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-espresso text-brass-soft"
              aria-label={tBrand("name")}
            >
              <BarChart3 className="h-5 w-5" aria-hidden="true" />
            </Link>
            <div>
              <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-brass">
                {t("eyebrow")}
              </p>
              <h1 className="font-serif text-xl font-semibold tracking-tight sm:text-2xl">
                {t("title")}
              </h1>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Link
              href="/dashboard"
              className={buttonVariants({ variant: "secondary", size: "sm" })}
            >
              {tx("dashboard")}
            </Link>
            <LocaleSwitcher />
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6">
        <WorkspacePhotoBanner
          imageSrc="/images/hero/chapter-3-olive.jpg"
          eyebrow={<span>{t("eyebrow")}</span>}
          title={t("title")}
          subtitle={t("subtitle")}
          badges={
            overview ? (
              <>
                <span className="inline-flex items-center gap-1.5 rounded-full border border-cream/25 bg-white/10 px-3 py-1 text-[11px] font-medium text-cream backdrop-blur-md">
                  <Database className="h-3 w-3 text-emerald-400" aria-hidden="true" />
                  <span>{t("liveSource")}</span>
                </span>
                <span className="inline-flex items-center gap-1.5 rounded-full border border-cream/25 bg-white/10 px-3 py-1 text-[11px] font-mono text-cream/90 backdrop-blur-md">
                  {overview.provenance.period_start} → {overview.provenance.period_end}
                </span>
              </>
            ) : null
          }
        />

        {/* Period & branch controls */}
        <div className="flex flex-wrap items-center gap-2">
          {(["today", "7d", "30d", "custom"] as const).map((p) => (
            <button
              key={p}
              type="button"
              onClick={() => setPeriod(p)}
              className={cn(
                "cursor-pointer rounded-xl px-3.5 py-2 text-xs font-medium transition-colors",
                period === p
                  ? "bg-primary text-primary-foreground"
                  : "border border-border bg-card text-muted-foreground hover:text-foreground"
              )}
            >
              {t(`periods.${p}`)}
            </button>
          ))}

          {period === "custom" && (
            <div className="flex items-center gap-2">
              <Input
                type="date"
                aria-label={tx("startDate")}
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                className="h-9 w-auto"
              />
              <Input
                type="date"
                aria-label={tx("endDate")}
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
                className="h-9 w-auto"
              />
            </div>
          )}

          <select
            aria-label={tx("filterByBranch")}
            value={branchId}
            onChange={(e) => setBranchId(e.target.value)}
            className="ms-auto h-9 rounded-xl border border-input bg-card px-3 text-xs"
          >
            <option value="">{tx("allBranches")}</option>
            {branches.map((b) => (
              <option key={b.id} value={b.id}>
                {b.name}
              </option>
            ))}
          </select>
        </div>

        {banner && (
          <div className="flex items-center gap-2 rounded-xl border border-sage/40 bg-sage/10 px-4 py-3 text-sm">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-sage" aria-hidden="true" />
            <span>{banner}</span>
          </div>
        )}
        {error && (
          <div className="flex items-center gap-2 rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
            <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        {loading || !overview ? (
          <div className="h-56 animate-pulse rounded-2xl bg-muted/60" />
        ) : (
          <>
            {/* KPI Row */}
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Card className="animate-hero-enter">
                <CardContent className="pt-5">
                  <p className="text-xs uppercase tracking-wider text-muted-foreground">
                    {tx("realSales")}
                  </p>
                  <p className="mt-1 font-serif text-3xl font-semibold">
                    {formatCurrency(Number(overview.total_revenue), locale, currency)}
                  </p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    {t("unpaidHint", {
                      amount: formatCurrency(Number(overview.unpaid_revenue ?? 0), locale, currency),
                    })}
                  </p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    {tx("qr")} {overview.qr_orders_count} {tx("counter")} {overview.pos_orders_count}
                  </p>
                </CardContent>
              </Card>
              <Card className="animate-hero-enter-delay-1">
                <CardContent className="pt-5">
                  <p className="text-xs uppercase tracking-wider text-muted-foreground">
                    {tx("ordersAverageBasket")}
                  </p>
                  <p className="mt-1 font-serif text-3xl font-semibold">
                    {overview.orders_count}
                  </p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    {tx("averageBasket")}{" "}
                    {formatCurrency(Number(overview.average_basket), locale, currency)}
                  </p>
                </CardContent>
              </Card>
              <Card className="animate-hero-enter-delay-2">
                <CardContent className="pt-5">
                  <p className="text-xs uppercase tracking-wider text-muted-foreground">
                    {tx("stockValueLosses")}
                  </p>
                  <p className="mt-1 font-serif text-3xl font-semibold">
                    {formatCurrency(Number(overview.inventory_estimated_value), locale, currency)}
                  </p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    {tx("lowStock")} {overview.low_stock_count} {tx("losses")}{" "}
                    {formatCurrency(Number(overview.waste_estimated_cost), locale, currency)}
                  </p>
                </CardContent>
              </Card>
              <Card className="animate-hero-enter-delay-3">
                <CardContent className="pt-5">
                  <p className="text-xs uppercase tracking-wider text-muted-foreground">
                    {tx("operationalAlerts")}
                  </p>
                  <p className="mt-1 font-serif text-3xl font-semibold">
                    {overview.pending_po_approvals_count +
                      overview.open_maintenance_incidents_count +
                      overview.overdue_equipment_count}
                  </p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    {tx("purchasesToApprove")} {overview.pending_po_approvals_count} {tx("maintenance")}{" "}
                    {overview.open_maintenance_incidents_count}
                  </p>
                </CardContent>
              </Card>
            </div>

            {/* Live Daily Revenue Chart */}
            <Card>
              <CardHeader>
                <CardTitle>{tx("dailySalesTrend")}{currency})</CardTitle>
                <CardDescription>
                  {tx("salesCheckedAgainstThePaidOrders")}
                </CardDescription>
              </CardHeader>
              <CardContent>
                <div className="h-[260px] w-full" dir="ltr">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={chartData}>
                      <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                      <XAxis dataKey="day" reversed={rtl} fontSize={11} />
                      <YAxis orientation={rtl ? "right" : "left"} fontSize={11} />
                      <Tooltip />
                      <Area
                        type="monotone"
                        dataKey="revenue"
                        stroke="#C8924C"
                        fill="#C8924C"
                        fillOpacity={0.2}
                        strokeWidth={2}
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </CardContent>
            </Card>

            {/* Top vs Underperforming Products */}
            <div className="grid gap-6 lg:grid-cols-2">
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <TrendingUp className="h-4 w-4 text-sage" aria-hidden="true" />
                    {tx("topSellingProducts")}
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-2.5">
                  {overview.top_products.length === 0 ? (
                    <p className="text-sm text-muted-foreground">
                      {tx("noProductSalesRecordedInThis")}
                    </p>
                  ) : (
                    overview.top_products.map((p) => (
                      <div
                        key={`${p.product_id ?? p.product_name}`}
                        className="flex items-center justify-between rounded-xl border border-border p-3 text-sm"
                      >
                        <div>
                          <p className="font-medium">{p.product_name}</p>
                          <p className="text-xs text-muted-foreground">
                            {p.units_sold} {tx("sold")} {p.order_share_percent}{tx("share")}
                          </p>
                        </div>
                        <span className="font-mono font-semibold">
                          {formatCurrency(Number(p.revenue), locale, currency)}
                        </span>
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <TrendingDown className="h-4 w-4 text-brass" aria-hidden="true" />
                    {tx("underperformingActiveMenuItems")}
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-2.5">
                  {overview.underperforming_products.length === 0 ? (
                    <p className="text-sm text-muted-foreground">{tx("noActiveProductsFound")}</p>
                  ) : (
                    overview.underperforming_products.map((p) => (
                      <div
                        key={`under-${p.product_id ?? p.product_name}`}
                        className="flex items-center justify-between rounded-xl border border-border p-3 text-sm"
                      >
                        <div>
                          <p className="font-medium">{p.product_name}</p>
                          <p className="text-xs text-muted-foreground">
                            {p.units_sold} {tx("soldInSelectedPeriod")}
                          </p>
                        </div>
                        <span className="font-mono text-muted-foreground">
                          {formatCurrency(Number(p.revenue), locale, currency)}
                        </span>
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>
            </div>

            {/* Financial Summary (Strictly gated by reports.financial.read) */}
            {financial && (
              <Card>
                <CardHeader>
                  <CardTitle>{tx("financialSummaryTrackedOperatingMargin")}</CardTitle>
                  <CardDescription>
                    {tx("basis")} {financial.provenance.measurement_basis} {tx("restrictedToAuthorizedFinancialRoles")}<code>reports.financial.read</code>).
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
                    <div className="rounded-xl border border-border p-3">
                      <p className="text-[11px] uppercase text-muted-foreground">{tx("grossSales")}</p>
                      <p className="font-mono text-base font-semibold">
                        {formatCurrency(Number(financial.gross_sales_revenue), locale, currency)}
                      </p>
                    </div>
                    <div className="rounded-xl border border-border p-3">
                      <p className="text-[11px] uppercase text-muted-foreground">{tx("netExTax")}</p>
                      <p className="font-mono text-base font-semibold">
                        {formatCurrency(Number(financial.net_sales_ex_tax), locale, currency)}
                      </p>
                    </div>
                    <div className="rounded-xl border border-border p-3">
                      <p className="text-[11px] uppercase text-muted-foreground">{tx("taxCollected")}</p>
                      <p className="font-mono text-base font-semibold">
                        {formatCurrency(Number(financial.tax_collected), locale, currency)}
                      </p>
                    </div>
                    <div className="rounded-xl border border-border p-3">
                      <p className="text-[11px] uppercase text-muted-foreground">
                        {tx("procurementPos")}
                      </p>
                      <p className="font-mono text-base font-semibold">
                        {formatCurrency(
                          Number(financial.approved_procurement_spend),
                          locale,
                          currency
                        )}
                      </p>
                    </div>
                    <div className="rounded-xl border border-border p-3">
                      <p className="text-[11px] uppercase text-muted-foreground">
                        {tx("wasteMaint")}
                      </p>
                      <p className="font-mono text-base font-semibold">
                        {formatCurrency(
                          Number(financial.recorded_waste_cost) +
                            Number(financial.equipment_maintenance_cost),
                          locale,
                          currency
                        )}
                      </p>
                    </div>
                    <div className="rounded-xl border border-brass/40 bg-brass/5 p-3">
                      <p className="text-[11px] uppercase text-brass">{tx("estOpMargin")}</p>
                      <p className="font-mono text-base font-semibold">
                        {formatCurrency(
                          Number(financial.estimated_operating_margin_amount),
                          locale,
                          currency
                        )}
                        {financial.estimated_operating_margin_percent !== null
                          ? ` (${financial.estimated_operating_margin_percent}%)`
                          : " (N/A)"}
                      </p>
                    </div>
                  </div>
                  <ul className="list-disc space-y-1 ps-5 text-xs text-muted-foreground">
                    {financial.provenance.assumptions.map((a, idx) => (
                      <li key={idx}>{serverText(tx, a)}</li>
                    ))}
                  </ul>
                </CardContent>
              </Card>
            )}

            {/* Multi-Branch Comparison */}
            {comparison && comparison.branches.length > 0 && (
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <Building2 className="h-4 w-4 text-brass" aria-hidden="true" />
                    {tx("multiBranchPerformanceComparison")}
                  </CardTitle>
                </CardHeader>
                <CardContent className="overflow-x-auto">
                  <table className="w-full text-start text-sm">
                    <thead>
                      <tr className="border-b border-border text-xs uppercase text-muted-foreground">
                        <th className="py-2 text-start">{tx("branch")}</th>
                        <th className="py-2 text-end">{tx("orders")}</th>
                        <th className="py-2 text-end">{tx("revenue")}</th>
                        <th className="py-2 text-end">{tx("avgBasket")}</th>
                        <th className="py-2 text-end">{tx("lowStock2")}</th>
                        <th className="py-2 text-end">{tx("openIncidents")}</th>
                        <th className="py-2 text-end">{tx("shifts")}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {comparison.branches.map((b) => (
                        <tr key={b.branch_id} className="border-b border-border/50">
                          <td className="py-2.5 font-medium">
                            {b.branch_name}{" "}
                            <span className="font-mono text-xs text-muted-foreground">
                              ({b.branch_code})
                            </span>
                          </td>
                          <td className="py-2.5 text-end font-mono">{b.orders_count}</td>
                          <td className="py-2.5 text-end font-mono">
                            {formatCurrency(Number(b.revenue), locale, currency)}
                          </td>
                          <td className="py-2.5 text-end font-mono">
                            {formatCurrency(Number(b.average_basket), locale, currency)}
                          </td>
                          <td className="py-2.5 text-end font-mono">{b.low_stock_count}</td>
                          <td className="py-2.5 text-end font-mono">
                            {b.open_maintenance_incidents_count}
                          </td>
                          <td className="py-2.5 text-end font-mono">{b.scheduled_shifts_count}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </CardContent>
              </Card>
            )}

            {/* Historical Reports Generator & Archive */}
            <div className="grid gap-6 lg:grid-cols-3">
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <FileSpreadsheet className="h-4 w-4 text-brass" aria-hidden="true" />
                    {t("generateReport")}
                  </CardTitle>
                  <CardDescription>
                    {tx("saveAPointInTimeVerified")}
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <form onSubmit={handleGenerateReport} className="space-y-3">
                    <select
                      aria-label={tx("reportType")}
                      value={reportType}
                      onChange={(e) =>
                        setReportType(
                          e.target.value as
                            | "daily"
                            | "weekly"
                            | "monthly"
                            | "branch_comparison"
                            | "financial_summary"
                            | "operational_summary"
                        )
                      }
                      className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm"
                    >
                      <option value="daily">{tx("dailyOperationalReport")}</option>
                      <option value="weekly">{tx("weeklyOperationalReport")}</option>
                      <option value="monthly">{tx("monthlyOperationalReport")}</option>
                      <option value="branch_comparison">{tx("branchComparisonReport")}</option>
                      {canFinancial && (
                        <option value="financial_summary">{tx("financialSummaryReport")}</option>
                      )}
                      <option value="operational_summary">{tx("customOperationalSummary")}</option>
                    </select>
                    <Input
                      placeholder={tx("optionalReportTitle")}
                      value={reportTitle}
                      onChange={(e) => setReportTitle(e.target.value)}
                    />
                    <Button type="submit" className="w-full">
                      {t("generateReport")}
                    </Button>
                  </form>
                </CardContent>
              </Card>

              <Card className="lg:col-span-2">
                <CardHeader>
                  <CardTitle>{tx("historicalReportArchive")}{reports.length})</CardTitle>
                </CardHeader>
                <CardContent className="space-y-2.5">
                  {reports.length === 0 ? (
                    <p className="text-sm text-muted-foreground">
                      {tx("noReportSnapshotsSavedYet")}
                    </p>
                  ) : (
                    reports.map((rep) => (
                      <div
                        key={rep.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border p-3 text-sm"
                      >
                        <div>
                          <div className="flex flex-wrap items-center gap-2">
                            <Badge variant="outline">{rep.report_type}</Badge>
                            <span className="font-medium">{rep.title}</span>
                          </div>
                          <p className="mt-1 font-mono text-xs text-muted-foreground">
                            {rep.period_start} → {rep.period_end} · {rep.measurement_basis} ·{" "}
                            {rep.generated_at.slice(0, 16).replace("T", " ")} UTC
                          </p>
                        </div>
                        <a
                          href={getReportCsvExportUrl(rep.id)}
                          target="_blank"
                          rel="noreferrer"
                          className={buttonVariants({ variant: "secondary", size: "sm" })}
                        >
                          <Download className="h-3.5 w-3.5" aria-hidden="true" />
                          {t("exportCsv")}
                        </a>
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>
            </div>
          </>
        )}
      </main>
    </div>
  );
}
