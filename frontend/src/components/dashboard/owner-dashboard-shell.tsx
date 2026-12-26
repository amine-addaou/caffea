"use client";

import * as React from "react";
import dynamic from "next/dynamic";
import { useTranslations } from "next-intl";
import {
  Activity,
  BarChart3,
  Boxes,
  Building2,
  CalendarClock,
  Camera,
  CheckCircle2,
  Coffee,
  CreditCard,
  KeyRound,
  LogIn,
  LogOut,
  Palette,
  Plus,
  QrCode,
  ShieldCheck,
  Users,
  Workflow,
  Wrench,
} from "lucide-react";
import { Link, useRouter } from "@/i18n/navigation";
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
import {
  ApiClientError,
  confirmMfa,
  createBranch,
  fetchAnalyticsOverview,
  fetchAuditLogs,
  fetchAuthMe,
  fetchBackendLiveness,
  fetchBranches,
  fetchCurrentOrganization,
  fetchFinancialSummary,
  logoutUser,
  setupMfa,
  switchOrganization,
  type AnalyticsOverviewData,
  type AuditLogEntry,
  type AuthMeResponse,
  type BranchData,
  type FinancialSummaryData,
  type MfaSetupData,
  type OrganizationData,
} from "@/lib/api";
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
  const tAuth = useTranslations("auth");
  const tBrand = useTranslations("brand");
  const router = useRouter();

  const [branch, setBranch] = React.useState<string>("all");
  const [backendOnline, setBackendOnline] = React.useState<boolean | null>(null);
  const [decisions, setDecisions] = React.useState<Record<string, ApprovalDecision>>({});

  // Live Phase 2 authenticated tenant state
  const [authMe, setAuthMe] = React.useState<AuthMeResponse | null>(null);
  const [org, setOrg] = React.useState<OrganizationData | null>(null);
  const [branches, setBranches] = React.useState<BranchData[]>([]);
  const [auditLogs, setAuditLogs] = React.useState<AuditLogEntry[]>([]);
  const [liveOverview, setLiveOverview] = React.useState<AnalyticsOverviewData | null>(null);
  const [liveFinancial, setLiveFinancial] = React.useState<FinancialSummaryData | null>(null);

  // Inline Create Branch & MFA enrollment state
  const [showAddBranch, setShowAddBranch] = React.useState(false);
  const [newBranchName, setNewBranchName] = React.useState("");
  const [newBranchCode, setNewBranchCode] = React.useState("");
  const [newBranchCity, setNewBranchCity] = React.useState("");

  const [mfaSetup, setMfaSetup] = React.useState<MfaSetupData | null>(null);
  const [mfaCode, setMfaCode] = React.useState("");
  const [actionMessage, setActionMessage] = React.useState<string | null>(null);
  const [actionError, setActionError] = React.useState<string | null>(null);

  const [refreshTick, setRefreshTick] = React.useState(0);
  const triggerRefresh = React.useCallback(() => setRefreshTick((n) => n + 1), []);

  React.useEffect(() => {
    let active = true;
    const controller = new AbortController();

    async function sync() {
      const live = await fetchBackendLiveness(controller.signal);
      if (!active) return;
      setBackendOnline(live !== null && live.status === "ok");
      if (!live) return;

      try {
        const me = await fetchAuthMe(controller.signal);
        if (!active) return;
        setAuthMe(me);
        if (me.active_organization_id) {
          const [orgData, branchList] = await Promise.all([
            fetchCurrentOrganization(controller.signal),
            fetchBranches(controller.signal),
          ]);
          if (!active) return;
          setOrg(orgData);
          setBranches(branchList);
          if (me.permissions.includes("audit_logs.read")) {
            const logs = await fetchAuditLogs(12, controller.signal);
            if (active) setAuditLogs(logs);
          } else {
            setAuditLogs([]);
          }
          const branchParam =
            branch !== "all" && branchList.some((b) => b.id === branch) ? branch : undefined;
          if (me.permissions.includes("reports.operational.read")) {
            const ov = await fetchAnalyticsOverview(
              { period: "7d", branch_id: branchParam },
              controller.signal
            );
            if (active) setLiveOverview(ov);
          } else {
            setLiveOverview(null);
          }
          if (me.permissions.includes("reports.financial.read")) {
            const fin = await fetchFinancialSummary(
              { period: "7d", branch_id: branchParam },
              controller.signal
            );
            if (active) setLiveFinancial(fin);
          } else {
            setLiveFinancial(null);
          }
        } else {
          setOrg(null);
          setBranches([]);
          setAuditLogs([]);
          setLiveOverview(null);
          setLiveFinancial(null);
        }
      } catch {
        if (!active) return;
        setAuthMe(null);
        setOrg(null);
        setBranches([]);
        setAuditLogs([]);
        setLiveOverview(null);
        setLiveFinancial(null);
      }
    }

    void sync();
    return () => {
      active = false;
      controller.abort();
    };
  }, [refreshTick, branch]);

  const handleLogout = async () => {
    try {
      await logoutUser();
    } finally {
      setAuthMe(null);
      setOrg(null);
      setBranches([]);
      setAuditLogs([]);
      router.push("/login");
    }
  };

  const handleSwitchOrg = async (orgId: string) => {
    setActionError(null);
    try {
      await switchOrganization(orgId);
      triggerRefresh();
    } catch (err) {
      setActionError(err instanceof ApiClientError ? err.detail : "Organization switch failed.");
    }
  };

  const handleCreateBranch = async (e: React.FormEvent) => {
    e.preventDefault();
    setActionError(null);
    setActionMessage(null);
    try {
      await createBranch({
        name: newBranchName,
        code: newBranchCode,
        city: newBranchCity || undefined,
        table_capacity: 12,
      });
      setNewBranchName("");
      setNewBranchCode("");
      setNewBranchCity("");
      setShowAddBranch(false);
      setActionMessage("Branch created cleanly under PostgreSQL RLS scope.");
      triggerRefresh();
    } catch (err) {
      setActionError(err instanceof ApiClientError ? err.detail : "Unable to create branch.");
    }
  };

  const handleStartMfa = async () => {
    setActionError(null);
    try {
      const data = await setupMfa();
      setMfaSetup(data);
    } catch (err) {
      setActionError(err instanceof ApiClientError ? err.detail : "Unable to start MFA setup.");
    }
  };

  const handleConfirmMfa = async (e: React.FormEvent) => {
    e.preventDefault();
    setActionError(null);
    try {
      await confirmMfa(mfaCode);
      setMfaSetup(null);
      setMfaCode("");
      setActionMessage("TOTP Multi-Factor Authentication is now active on your account.");
      triggerRefresh();
    } catch (err) {
      setActionError(err instanceof ApiClientError ? err.detail : "Invalid verification code.");
    }
  };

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
    { key: "employees", icon: Users, active: false, href: "/employees" as const },
    { key: "menu", icon: QrCode, active: false, href: "/operations" as const },
    { key: "tables", icon: CalendarClock, active: false, href: "/operations" as const },
    { key: "inventory", icon: Boxes, active: false, href: "/inventory" as const },
    { key: "equipment", icon: Wrench, active: false, href: "/equipment" as const },
    { key: "automation", icon: Workflow, active: false, href: "/automations" as const },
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
            <span className="leading-tight">{org ? org.name : tBrand("name")}</span>
          </Link>

          <nav aria-label="Workspace navigation" className="space-y-1">
            {navItems.map((item) => {
              const Icon = item.icon;
              return (
                <Link
                  key={item.key}
                  href={item.href}
                  className={cn(
                    "flex items-center justify-between rounded-xl px-3.5 py-2.5 text-sm transition-colors",
                    item.active
                      ? "bg-primary/10 font-semibold text-primary"
                      : "text-foreground hover:bg-muted/70"
                  )}
                >
                  <span className="flex items-center gap-2.5">
                    <Icon className="h-4 w-4" aria-hidden="true" />
                    {t(`nav.${item.key}`)}
                  </span>
                </Link>
              );
            })}

            <Link
              href="/assistant"
              className="mt-2 flex items-center gap-2.5 rounded-xl border border-primary/35 bg-primary/10 px-3.5 py-2.5 text-sm font-semibold text-primary hover:bg-primary/15 transition-colors"
            >
              <ShieldCheck className="h-4 w-4" aria-hidden="true" />
              <span>AI Assistant</span>
            </Link>

            <Link
              href="/analytics"
              className="mt-2 flex items-center gap-2.5 rounded-xl border border-brass/30 bg-brass/5 px-3.5 py-2.5 text-sm font-medium text-foreground hover:bg-brass/15 transition-colors"
            >
              <BarChart3 className="h-4 w-4 text-brass" aria-hidden="true" />
              <span>BI & Reports</span>
            </Link>

            <Link
              href="/customers"
              className="mt-2 flex items-center gap-2.5 rounded-xl border border-border px-3.5 py-2.5 text-sm text-foreground hover:bg-muted/70 transition-colors"
            >
              <Users className="h-4 w-4 text-brass" aria-hidden="true" />
              <span>Loyalty & CX</span>
            </Link>

            <Link
              href="/vision"
              className="mt-2 flex items-center justify-between rounded-xl border border-border px-3.5 py-2.5 text-sm text-foreground hover:bg-muted/70 transition-colors"
            >
              <span className="flex items-center gap-2.5">
                <Camera className="h-4 w-4 text-brass" aria-hidden="true" />
                <span>Smart Vision</span>
              </span>
              <Badge variant="outline" className="text-[10px]">
                Optional
              </Badge>
            </Link>

            <Link
              href="/billing"
              className="mt-2 flex items-center gap-2.5 rounded-xl border border-border px-3.5 py-2.5 text-sm text-foreground hover:bg-muted/70 transition-colors"
            >
              <CreditCard className="h-4 w-4 text-brass" aria-hidden="true" />
              <span>Plan & Billing</span>
            </Link>

            <Link
              href="/design-system"
              className="mt-4 flex items-center gap-2.5 rounded-xl border border-border px-3.5 py-2.5 text-sm text-foreground hover:bg-muted/70 transition-colors"
            >
              <Palette className="h-4 w-4 text-brass" aria-hidden="true" />
              <span>{t("nav.designSystem")}</span>
            </Link>
          </nav>
        </div>

        <div className="space-y-3">
          {authMe ? (
            <Button
              variant="secondary"
              size="sm"
              onClick={handleLogout}
              className="w-full justify-center"
            >
              <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{tAuth("logout")}</span>
            </Button>
          ) : (
            <Link
              href="/login"
              className={cn(buttonVariants({ variant: "primary", size: "sm" }), "w-full")}
            >
              <LogIn className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{tAuth("loginLink")}</span>
            </Link>
          )}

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
                {org ? `${org.name} · ${authMe?.active_role_slug ?? ""}` : t("eyebrow")}
              </p>
              <h1 className="font-editorial text-2xl sm:text-3xl font-semibold leading-tight">
                {authMe ? authMe.user.full_name : t("title")}
              </h1>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {authMe && authMe.memberships.length > 1 ? (
              <select
                aria-label="Active organization"
                value={authMe.active_organization_id ?? ""}
                onChange={(e) => void handleSwitchOrg(e.target.value)}
                className="h-9 rounded-full border border-brass/40 bg-brass/10 px-3.5 text-xs font-semibold text-foreground focus:outline-none focus:ring-2 focus:ring-brass"
              >
                {authMe.memberships.map((m) => (
                  <option key={m.organization_id} value={m.organization_id}>
                    {m.organization_name} ({m.role_name})
                  </option>
                ))}
              </select>
            ) : null}

            <select
              aria-label={t("branchLabel")}
              value={branch}
              onChange={(e) => setBranch(e.target.value)}
              className="h-9 rounded-full border border-border bg-background px-3.5 text-xs font-medium text-foreground focus:outline-none focus:ring-2 focus:ring-brass"
            >
              {branches.length > 0 ? (
                <>
                  <option value="all">{`${t("branches.all").split("(")[0]?.trim() ?? "All"} (${branches.length})`}</option>
                  {branches.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name} ({b.code})
                    </option>
                  ))}
                </>
              ) : (
                <>
                  <option value="all">{t("branches.all")}</option>
                  <option value="anfa">{t("branches.anfa")}</option>
                  <option value="agdal">{t("branches.agdal")}</option>
                </>
              )}
            </select>
            <LocaleSwitcher />
            <ThemeToggle />
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 space-y-6 p-5 sm:p-8">
          {/* Authenticated Onboarding Prompt or Unauthenticated Preview Banner */}
          {!authMe ? (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-brass/35 bg-brass/10 px-4 py-3 text-xs sm:text-sm text-foreground">
              <div className="flex items-start gap-3">
                <Activity className="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
                <p>{t("previewBanner")}</p>
              </div>
              <div className="flex items-center gap-2">
                <Link
                  href="/login"
                  className={cn(buttonVariants({ variant: "secondary", size: "sm" }))}
                >
                  {tAuth("loginLink")}
                </Link>
                <Link
                  href="/register"
                  className={cn(buttonVariants({ variant: "primary", size: "sm" }))}
                >
                  {tAuth("registerLink")}
                </Link>
              </div>
            </div>
          ) : !org ? (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-brass/40 bg-brass/12 px-5 py-4">
              <div className="space-y-1">
                <p className="text-sm font-semibold text-foreground">
                  Complete your café onboarding to provision branches & RBAC roles.
                </p>
                <p className="text-xs text-muted-foreground">
                  Zero cameras or special hardware required.
                </p>
              </div>
              <Link
                href="/onboarding"
                className={cn(buttonVariants({ variant: "gold", size: "sm" }))}
              >
                Launch Onboarding Wizard
              </Link>
            </div>
          ) : null}

          {actionMessage ? (
            <div className="rounded-xl border border-sage/40 bg-sage/10 px-4 py-3 text-sm text-sage">
              {actionMessage}
            </div>
          ) : null}
          {actionError ? (
            <div
              role="alert"
              className="rounded-xl border border-terracotta/40 bg-terracotta/10 px-4 py-3 text-sm text-terracotta"
            >
              {actionError}
            </div>
          ) : null}

          {/* 4 Precision KPI Cards — Live PostgreSQL 18 when authenticated */}
          <section className="space-y-2">
            {liveOverview ? (
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-mono text-sage">
                  LIVE POSTGRESQL LEDGER ({liveOverview.provenance.period_start} →{" "}
                  {liveOverview.provenance.period_end})
                </span>
                <Link
                  href="/analytics"
                  className={buttonVariants({ variant: "secondary", size: "sm" })}
                >
                  <BarChart3 className="h-3.5 w-3.5 text-brass" aria-hidden="true" />
                  <span>Full BI & Reports</span>
                </Link>
              </div>
            ) : null}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
              {kpiKeys.map((key) => {
                const isEstimated = key === "margin";
                const currency = liveOverview?.provenance.currency ?? org?.currency ?? "MAD";
                let displayValue = t(`kpis.${key}.value`);
                let displayDelta = t(`kpis.${key}.delta`);
                if (liveOverview) {
                  if (key === "revenue") {
                    displayValue = `${liveOverview.total_revenue} ${currency}`;
                    displayDelta = `${liveOverview.qr_orders_count} QR`;
                  } else if (key === "orders") {
                    displayValue = String(liveOverview.orders_count);
                    displayDelta = `${liveOverview.completed_orders_count} done`;
                  } else if (key === "basket") {
                    displayValue = `${liveOverview.average_basket} ${currency}`;
                    displayDelta = `${liveOverview.low_stock_count} low stk`;
                  } else if (key === "margin") {
                    displayValue =
                      liveFinancial?.estimated_operating_margin_percent !== null &&
                      liveFinancial?.estimated_operating_margin_percent !== undefined
                        ? `${liveFinancial.estimated_operating_margin_percent}%`
                        : "N/A";
                    displayDelta = liveFinancial
                      ? `${liveFinancial.estimated_operating_margin_amount} ${currency}`
                      : "Restricted";
                  }
                }
                return (
                  <Card key={key} className="hover:border-brass/45">
                    <CardHeader className="pb-2">
                      <div className="flex items-center justify-between gap-2">
                        <CardDescription className="text-xs font-medium uppercase tracking-wider">
                          {t(`kpis.${key}.label`)}
                        </CardDescription>
                        <Badge variant={isEstimated ? "brass" : "sage"}>
                          {liveOverview ? (isEstimated ? "EST." : "LIVE") : t(`kpis.${key}.badge`)}
                        </Badge>
                      </div>
                    </CardHeader>
                    <CardContent className="flex items-baseline justify-between gap-2 pt-1">
                      <span className="font-mono text-2xl font-semibold tabular-nums-clean text-foreground">
                        {displayValue}
                      </span>
                      <span className="font-mono text-xs font-semibold text-sage">
                        {displayDelta}
                      </span>
                    </CardContent>
                  </Card>
                );
              })}
            </div>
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

          {/* Live Phase 2 Branches, MFA & Immutable Audit Trail Panels (when signed in) */}
          {authMe && org ? (
            <section className="grid grid-cols-1 gap-6 xl:grid-cols-12">
              <Card className="xl:col-span-5">
                <CardHeader className="flex-row items-center justify-between gap-2">
                  <div>
                    <CardTitle className="flex items-center gap-2">
                      <Building2 className="h-4 w-4 text-primary" aria-hidden="true" />
                      <span>Branches ({branches.length})</span>
                    </CardTitle>
                    <CardDescription>Tenant-isolated via PostgreSQL 18 RLS</CardDescription>
                  </div>
                  {authMe.permissions.includes("branches.manage") ? (
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => setShowAddBranch((v) => !v)}
                    >
                      <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Add</span>
                    </Button>
                  ) : null}
                </CardHeader>
                <CardContent className="space-y-3">
                  {showAddBranch ? (
                    <form
                      onSubmit={handleCreateBranch}
                      className="rounded-xl border border-brass/35 bg-muted/40 p-3.5 space-y-3"
                    >
                      <Input
                        label="Branch name"
                        required
                        value={newBranchName}
                        onChange={(e) => setNewBranchName(e.target.value)}
                        placeholder="Rabat — Agdal"
                      />
                      <div className="grid grid-cols-2 gap-2.5">
                        <Input
                          label="Code"
                          required
                          value={newBranchCode}
                          onChange={(e) => setNewBranchCode(e.target.value.toUpperCase())}
                          placeholder="RBT01"
                        />
                        <Input
                          label="City"
                          value={newBranchCity}
                          onChange={(e) => setNewBranchCity(e.target.value)}
                          placeholder="Rabat"
                        />
                      </div>
                      <Button type="submit" size="sm" variant="primary" className="w-full">
                        Save Branch
                      </Button>
                    </form>
                  ) : null}

                  {branches.map((b) => (
                    <div
                      key={b.id}
                      className="flex items-center justify-between rounded-xl border border-border bg-background px-3.5 py-2.5 text-sm"
                    >
                      <div>
                        <p className="font-semibold text-foreground">{b.name}</p>
                        <p className="text-xs text-muted-foreground">
                          {b.code} {b.city ? `· ${b.city}` : ""}
                        </p>
                      </div>
                      <Badge variant={b.is_primary ? "brass" : "default"}>
                        {b.is_primary ? "Primary" : "Active"}
                      </Badge>
                    </div>
                  ))}

                  {/* MFA Control Box */}
                  <div className="mt-4 rounded-xl border border-border bg-muted/35 p-4 space-y-3">
                    <div className="flex items-center justify-between">
                      <span className="flex items-center gap-2 text-xs font-semibold">
                        <KeyRound className="h-4 w-4 text-primary" aria-hidden="true" />
                        {tAuth("mfa.title")}
                      </span>
                      <Badge variant={authMe.user.mfa_enabled ? "sage" : "brass"}>
                        {authMe.user.mfa_enabled
                          ? tAuth("mfa.enabled")
                          : tAuth("mfa.disabled")}
                      </Badge>
                    </div>
                    {!authMe.user.mfa_enabled && !mfaSetup ? (
                      <Button size="sm" variant="secondary" onClick={handleStartMfa}>
                        {tAuth("mfa.setupBtn")}
                      </Button>
                    ) : null}
                    {mfaSetup ? (
                      <form onSubmit={handleConfirmMfa} className="space-y-3 text-xs">
                        <div>
                          <p className="font-medium text-muted-foreground">
                            {tAuth("mfa.secretLabel")}
                          </p>
                          <p className="mt-1 rounded-lg bg-background p-2 font-mono select-all border border-border">
                            {mfaSetup.secret}
                          </p>
                        </div>
                        <div>
                          <p className="font-medium text-muted-foreground">
                            {tAuth("mfa.recoveryLabel")}
                          </p>
                          <div className="mt-1 grid grid-cols-2 gap-1 font-mono text-[11px]">
                            {mfaSetup.recovery_codes.map((code) => (
                              <span key={code} className="rounded bg-background px-2 py-1 border border-border">
                                {code}
                              </span>
                            ))}
                          </div>
                        </div>
                        <Input
                          label={tAuth("mfa.codeLabel")}
                          required
                          value={mfaCode}
                          onChange={(e) => setMfaCode(e.target.value)}
                          placeholder="123456"
                        />
                        <Button type="submit" size="sm" variant="gold" className="w-full">
                          {tAuth("mfa.confirmBtn")}
                        </Button>
                      </form>
                    ) : null}
                  </div>
                </CardContent>
              </Card>

              <Card className="xl:col-span-7">
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <ShieldCheck className="h-5 w-5 text-sage" aria-hidden="true" />
                    <span>Append-Only Security Audit Log</span>
                  </CardTitle>
                  <CardDescription>
                    Protected by PostgreSQL prevent_audit_mutation() trigger & FORCE RLS
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-2.5">
                  {auditLogs.length === 0 ? (
                    <p className="text-sm text-muted-foreground">
                      No audit events visible for your current permission set.
                    </p>
                  ) : (
                    auditLogs.map((entry) => (
                      <div
                        key={entry.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-background px-3.5 py-2.5 text-xs"
                      >
                        <div className="space-y-0.5">
                          <p className="font-mono font-semibold text-foreground">
                            {entry.action}
                          </p>
                          <p className="text-muted-foreground">
                            {entry.resource_type}
                            {entry.resource_id ? ` · ${entry.resource_id.slice(0, 8)}…` : ""}
                          </p>
                        </div>
                        <div className="flex items-center gap-2">
                          <Badge
                            variant={entry.status === "success" ? "sage" : "terracotta"}
                          >
                            {entry.status}
                          </Badge>
                          <span className="font-mono text-[11px] text-muted-foreground">
                            {new Date(entry.created_at).toLocaleTimeString()}
                          </span>
                        </div>
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>
            </section>
          ) : null}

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
