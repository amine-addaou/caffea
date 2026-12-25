"use client";

import * as React from "react";
import dynamic from "next/dynamic";
import { useTranslations } from "next-intl";
import {
  Activity,
  BarChart3,
  Boxes,
  CalendarClock,
  CheckCircle2,
  Coffee,
  Palette,
  QrCode,
  ShieldCheck,
  Users,
  Workflow,
  Wrench,
} from "lucide-react";
import { Link } from "@/i18n/navigation";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { LocaleSwitcher } from "@/components/ui/locale-switcher";
import { ThemeToggle } from "@/components/ui/theme-provider";
import { fetchBackendLiveness } from "@/lib/api";
import { cn } from "@/lib/utils";

const RevenueChart = dynamic(
  () => import("@/components/dashboard/revenue-chart").then((mod) => mod.RevenueChart),
  {
    ssr: false,
    loading: () => (
      <div className="h-[290px] w-full animate-pulse rounded-xl bg-muted/70" />
    ),
  }
);

type ApprovalDecision = "pending" | "approved" | "deferred";

export function OwnerDashboardShell() {
  const t = useTranslations("dashboard");
  const tBrand = useTranslations("brand");
  const [branch, setBranch] = React.useState<"all" | "anfa" | "agdal">("all");
  const [backendOnline, setBackendOnline] = React.useState<boolean | null>(null);
  const [decisions, setDecisions] = React.useState<Record<string, ApprovalDecision>>({});

  React.useEffect(() => {
    const controller = new AbortController();
    fetchBackendLiveness(controller.signal).then((result) => {
      setBackendOnline(result !== null && result.status === "ok");
    });
    return () => controller.abort();
  }, []);

  const approvalItems = t.raw("approvals.items") as Array<{
    id: string;
    type: string;
    title: string;
    meta: string;
  }>;
  const securityItems = t.raw("security.items") as Array<{
    label: string;
    status: string;
  }>;

  const navItems = [
    { key: "overview", icon: BarChart3, active: true, href: "/dashboard" as const },
    { key: "menu", icon: QrCode, active: false, phase: "P4" },
    { key: "tables", icon: CalendarClock, active: false, phase: "P4" },
    { key: "inventory", icon: Boxes, active: false, phase: "P5" },
    { key: "employees", icon: Users, active: false, phase: "P3" },
    { key: "equipment", icon: Wrench, active: false, phase: "P6" },
    { key: "automation", icon: Workflow, active: false, phase: "P9" },
  ];

  const kpiKeys = ["revenue", "orders", "basket", "margin"] as const;

  const setDecision = (id: string, next: ApprovalDecision) => {
    setDecisions((prev) => ({ ...prev, [id]: next }));
  };

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      {/* Sidebar — RTL-safe logical border-e */}
      <aside className="hidden lg:flex w-68 shrink-0 flex-col justify-between border-e border-border bg-card p-5">
        <div className="space-y-8">
          <Link
            href="/"
            className="flex items-center gap-3 text-xs font-semibold tracking-[0.16em] uppercase"
          >
            <span className="inline-flex h-9 w-9 items-center justify-center rounded-xl bg-espresso text-brass-soft">
              <Coffee className="h-4 w-4" aria-hidden="true" />
            </span>
            <span className="leading-tight">{tBrand("name")}</span>
          </Link>

          <nav aria-label="Workspace navigation" className="space-y-1">
            {navItems.map((item) => {
              const Icon = item.icon;
              if (item.href) {
                return (
                  <Link
                    key={item.key}
                    href={item.href}
                    className="flex items-center justify-between rounded-xl bg-primary/10 px-3.5 py-2.5 text-sm font-semibold text-primary"
                  >
                    <span className="flex items-center gap-2.5">
                      <Icon className="h-4 w-4" aria-hidden="true" />
                      {t(`nav.${item.key}`)}
                    </span>
                  </Link>
                );
              }
              return (
                <div
                  key={item.key}
                  className="flex items-center justify-between rounded-xl px-3.5 py-2.5 text-sm text-muted-foreground/80"
                >
                  <span className="flex items-center gap-2.5">
                    <Icon className="h-4 w-4 opacity-70" aria-hidden="true" />
                    {t(`nav.${item.key}`)}
                  </span>
                  <span className="rounded-md bg-muted px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground">
                    {item.phase}
                  </span>
                </div>
              );
            })}

            <Link
              href="/design-system"
              className="mt-4 flex items-center gap-2.5 rounded-xl border border-border px-3.5 py-2.5 text-sm text-foreground hover:bg-muted/70 transition-colors"
            >
              <Palette className="h-4 w-4 text-brass" aria-hidden="true" />
              <span>{t("nav.designSystem")}</span>
            </Link>
          </nav>
        </div>

        <div className="rounded-xl border border-border bg-muted/50 p-3.5 text-xs space-y-1.5">
          <div className="flex items-center justify-between">
            <span className="font-medium text-muted-foreground">
              {t("backendStatusLabel")}
            </span>
            <span
              className={cn(
                "inline-flex items-center gap-1.5 font-mono text-[11px] font-semibold",
                backendOnline ? "text-sage" : "text-muted-foreground"
              )}
            >
              <span
                className={cn(
                  "h-2 w-2 rounded-full",
                  backendOnline === true
                    ? "bg-sage"
                    : backendOnline === false
                      ? "bg-terracotta"
                      : "bg-brass animate-pulse"
                )}
              />
              {backendOnline ? t("backendOnline") : t("backendOffline")}
            </span>
          </div>
          <p className="text-[11px] text-muted-foreground">{tBrand("author")}</p>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex flex-1 flex-col min-w-0">
        <header className="sticky top-0 z-30 flex flex-wrap items-center justify-between gap-3 border-b border-border bg-card/85 px-5 py-3.5 backdrop-blur-md sm:px-8">
          <div className="flex items-center gap-3">
            <Link
              href="/"
              className="lg:hidden inline-flex h-9 w-9 items-center justify-center rounded-xl bg-espresso text-brass-soft"
              aria-label={tBrand("name")}
            >
              <Coffee className="h-4 w-4" aria-hidden="true" />
            </Link>
            <div>
              <p className="text-[11px] font-mono tracking-[0.18em] uppercase text-primary">
                {t("eyebrow")}
              </p>
              <h1 className="font-editorial text-2xl sm:text-3xl font-semibold leading-tight">
                {t("title")}
              </h1>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <select
              aria-label={t("branchLabel")}
              value={branch}
              onChange={(e) => setBranch(e.target.value as "all" | "anfa" | "agdal")}
              className="h-9 rounded-full border border-border bg-background px-3.5 text-xs font-medium text-foreground focus:outline-none focus:ring-2 focus:ring-brass"
            >
              <option value="all">{t("branches.all")}</option>
              <option value="anfa">{t("branches.anfa")}</option>
              <option value="agdal">{t("branches.agdal")}</option>
            </select>
            <LocaleSwitcher />
            <ThemeToggle />
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 space-y-6 p-5 sm:p-8">
          {/* Transparent Phase 1 Synthetic Data Notice */}
          <div className="flex items-start gap-3 rounded-2xl border border-brass/35 bg-brass/10 px-4 py-3 text-xs sm:text-sm text-foreground">
            <Activity className="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
            <p>{t("previewBanner")}</p>
          </div>

          {/* 4 Precision KPI Cards */}
          <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {kpiKeys.map((key) => {
              const isEstimated = key === "margin";
              return (
                <Card key={key} className="hover:border-brass/45">
                  <CardHeader className="pb-2">
                    <div className="flex items-center justify-between gap-2">
                      <CardDescription className="text-xs font-medium uppercase tracking-wider">
                        {t(`kpis.${key}.label`)}
                      </CardDescription>
                      <Badge variant={isEstimated ? "brass" : "sage"}>
                        {t(`kpis.${key}.badge`)}
                      </Badge>
                    </div>
                  </CardHeader>
                  <CardContent className="flex items-baseline justify-between gap-2 pt-1">
                    <span className="font-mono text-2xl font-semibold tabular-nums-clean text-foreground">
                      {t(`kpis.${key}.value`)}
                    </span>
                    <span className="font-mono text-xs font-semibold text-sage">
                      {t(`kpis.${key}.delta`)}
                    </span>
                  </CardContent>
                </Card>
              );
            })}
          </section>

          {/* Bento Analytics + Governance Row */}
          <section className="grid grid-cols-1 gap-6 xl:grid-cols-12">
            <Card className="xl:col-span-7">
              <CardHeader>
                <CardTitle>{t("chart.title")}</CardTitle>
                <CardDescription>{t("chart.subtitle")}</CardDescription>
              </CardHeader>
              <CardContent>
                <RevenueChart />
              </CardContent>
            </Card>

            <Card className="xl:col-span-5">
              <CardHeader>
                <CardTitle>{t("approvals.title")}</CardTitle>
                <CardDescription>{t("approvals.subtitle")}</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3.5">
                {approvalItems.map((item) => {
                  const status = decisions[item.id] ?? "pending";
                  return (
                    <div
                      key={item.id}
                      className="rounded-xl border border-border bg-background p-4 space-y-3"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <Badge variant="brass">{item.type}</Badge>
                        {status === "approved" ? (
                          <Badge variant="sage">{t("approvals.approvedTag")}</Badge>
                        ) : status === "deferred" ? (
                          <Badge variant="default">{t("approvals.deferredTag")}</Badge>
                        ) : null}
                      </div>
                      <div className="space-y-1">
                        <p className="text-sm font-semibold text-foreground">
                          {item.title}
                        </p>
                        <p className="text-xs text-muted-foreground">{item.meta}</p>
                      </div>
                      <div className="flex items-center gap-2 pt-1">
                        <Button
                          size="sm"
                          variant="primary"
                          disabled={status === "approved"}
                          onClick={() => setDecision(item.id, "approved")}
                        >
                          {t("approvals.approve")}
                        </Button>
                        <Button
                          size="sm"
                          variant="secondary"
                          disabled={status === "deferred"}
                          onClick={() => setDecision(item.id, "deferred")}
                        >
                          {t("approvals.defer")}
                        </Button>
                      </div>
                    </div>
                  );
                })}
              </CardContent>
            </Card>
          </section>

          {/* Security & Architecture Posture Card */}
          <Card>
            <CardHeader>
              <div className="flex items-center gap-2">
                <ShieldCheck className="h-5 w-5 text-sage" aria-hidden="true" />
                <CardTitle>{t("security.title")}</CardTitle>
              </div>
            </CardHeader>
            <CardContent className="grid grid-cols-1 gap-3 md:grid-cols-2">
              {securityItems.map((item) => (
                <div
                  key={item.label}
                  className="flex items-center justify-between gap-3 rounded-xl border border-border bg-background px-4 py-3"
                >
                  <span className="flex items-center gap-2.5 text-sm text-foreground">
                    <CheckCircle2 className="h-4 w-4 shrink-0 text-sage" aria-hidden="true" />
                    {item.label}
                  </span>
                  <Badge variant="sage">{item.status}</Badge>
                </div>
              ))}
            </CardContent>
          </Card>
        </main>
      </div>
    </div>
  );
}
