"use client";

import * as React from "react";
import dynamic from "next/dynamic";
import { useTranslations } from "next-intl";
import {
  ArrowRight,
  BarChart3,
  Boxes,
  Building2,
  CalendarClock,
  Camera,
  Clock,
  CreditCard,
  HeartHandshake,
  KeyRound,
  LogOut,
  Menu,
  MessageSquareText,
  Plus,
  QrCode,
  ShieldCheck,
  Users,
  Workflow,
  Wrench,
  X,
} from "lucide-react";
import { Link, useRouter } from "@/i18n/navigation";
import { Badge } from "@/components/ui/badge";
import { BrandLogo } from "@/components/ui/brand-logo";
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
    loading: () => <div className="h-[290px] w-full animate-pulse rounded-xl bg-muted/70" />,
  }
);

export function OwnerDashboardShell() {
  const t = useTranslations("dashboard");
  const tAuth = useTranslations("auth");
  const tBrand = useTranslations("brand");
  const router = useRouter();

  const [authChecked, setAuthChecked] = React.useState(false);
  const [branch, setBranch] = React.useState<string>("all");
  const [backendOnline, setBackendOnline] = React.useState<boolean | null>(null);
  const [mobileNavOpen, setMobileNavOpen] = React.useState(false);

  const [authMe, setAuthMe] = React.useState<AuthMeResponse | null>(null);
  const [org, setOrg] = React.useState<OrganizationData | null>(null);
  const [branches, setBranches] = React.useState<BranchData[]>([]);
  const [auditLogs, setAuditLogs] = React.useState<AuditLogEntry[]>([]);
  const [liveOverview, setLiveOverview] = React.useState<AnalyticsOverviewData | null>(null);
  const [liveFinancial, setLiveFinancial] = React.useState<FinancialSummaryData | null>(null);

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

      try {
        const me = await fetchAuthMe(controller.signal);
        if (!active) return;
        setAuthMe(me);
        setAuthChecked(true);

        if (me.active_organization_id) {
          const [orgData, branchList] = await Promise.all([
            fetchCurrentOrganization(controller.signal),
            fetchBranches(controller.signal),
          ]);
          if (!active) return;
          setOrg(orgData);
          setBranches(branchList);

          if (me.permissions.includes("audit_logs.read")) {
            const logs = await fetchAuditLogs(10, controller.signal);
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
        // Strict authentication gate: never show fake demo data to unauthenticated visitors
        setAuthMe(null);
        router.replace("/login");
      }
    }

    void sync();
    return () => {
      active = false;
      controller.abort();
    };
  }, [refreshTick, branch, router]);

  const handleLogout = async () => {
    try {
      await logoutUser();
    } finally {
      setAuthMe(null);
      setOrg(null);
      router.replace("/login");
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
      setActionMessage("Établissement ajouté avec succès.");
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
      setActionMessage("Double protection activée sur votre compte.");
      triggerRefresh();
    } catch (err) {
      setActionError(err instanceof ApiClientError ? err.detail : "Invalid verification code.");
    }
  };

  // Show clean branded loading state while verifying session (zero demo flash!)
  if (!authChecked || !authMe) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-4 bg-background p-6">
        <div className="animate-pulse">
          <BrandLogo size="lg" title={tBrand("name")} />
        </div>
      </div>
    );
  }

  const navLinks = [
    { key: "overview", icon: BarChart3, href: "/dashboard" as const, active: true, badge: null },
    { key: "menu", icon: QrCode, href: "/operations" as const, active: false, badge: null },
    {
      key: "tables",
      icon: CalendarClock,
      href: "/operations?tab=tablesQr" as const,
      active: false,
      badge: null,
    },
    { key: "inventory", icon: Boxes, href: "/inventory" as const, active: false, badge: null },
    { key: "employees", icon: Users, href: "/employees" as const, active: false, badge: null },
    { key: "workforce", icon: Clock, href: "/workforce" as const, active: false, badge: null },
    { key: "equipment", icon: Wrench, href: "/equipment" as const, active: false, badge: null },
    { key: "analytics", icon: BarChart3, href: "/analytics" as const, active: false, badge: null },
    { key: "advisor", icon: MessageSquareText, href: "/assistant" as const, active: false, badge: null },
    { key: "automation", icon: Workflow, href: "/automations" as const, active: false, badge: null },
    { key: "customers", icon: HeartHandshake, href: "/customers" as const, active: false, badge: null },
    {
      key: "vision",
      icon: Camera,
      href: "/vision" as const,
      active: false,
      badge: t("nav.visionOptional"),
    },
    { key: "billing", icon: CreditCard, href: "/billing" as const, active: false, badge: null },
  ] as const;

  const currency = liveOverview?.provenance.currency ?? org?.currency ?? "MAD";
  const kpiCards = [
    {
      key: "revenue" as const,
      value: `${liveOverview?.total_revenue ?? "0.00"} ${currency}`,
      sub: `${liveOverview?.qr_orders_count ?? 0} QR`,
      badgeVariant: "sage" as const,
    },
    {
      key: "orders" as const,
      value: String(liveOverview?.orders_count ?? 0),
      sub: `${liveOverview?.completed_orders_count ?? 0} ✓`,
      badgeVariant: "sage" as const,
    },
    {
      key: "basket" as const,
      value: `${liveOverview?.average_basket ?? "0.00"} ${currency}`,
      sub: `${branches.length} ${branches.length > 1 ? "sites" : "site"}`,
      badgeVariant: "sage" as const,
    },
    {
      key: "margin" as const,
      value:
        liveFinancial?.estimated_operating_margin_percent !== null &&
        liveFinancial?.estimated_operating_margin_percent !== undefined
          ? `${liveFinancial.estimated_operating_margin_percent}%`
          : "—",
      sub: liveFinancial
        ? `${liveFinancial.estimated_operating_margin_amount} ${currency}`
        : "—",
      badgeVariant: "brass" as const,
    },
  ];

  const renderSidebarNav = () => (
    <nav aria-label="Navigation principale" className="space-y-1">
      {navLinks.map((item) => {
        const Icon = item.icon;
        return (
          <Link
            key={item.key}
            href={item.href}
            onClick={() => setMobileNavOpen(false)}
            className={cn(
              "group flex items-center justify-between rounded-xl px-3.5 py-2.5 text-sm transition-all duration-200",
              item.active
                ? "bg-espresso text-cream font-semibold shadow-sm"
                : "text-foreground/85 hover:bg-muted/80 hover:text-foreground hover:translate-x-0.5 rtl:hover:-translate-x-0.5"
            )}
          >
            <span className="flex items-center gap-2.5">
              <Icon
                className={cn(
                  "h-4 w-4 shrink-0 transition-transform duration-200 group-hover:scale-110",
                  item.active ? "text-brass-soft" : "text-primary/80"
                )}
                aria-hidden="true"
              />
              <span>{t(`nav.${item.key}`)}</span>
            </span>
            {item.badge ? (
              <Badge variant="outline" className="text-[10px]">
                {item.badge}
              </Badge>
            ) : null}
          </Link>
        );
      })}
    </nav>
  );

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      {/* Desktop Sidebar — RTL-safe logical border-e */}
      <aside className="hidden lg:flex w-72 shrink-0 flex-col justify-between border-e border-border bg-card p-5">
        <div className="space-y-6">
          <Link href="/" className="block">
            <BrandLogo
              size="sm"
              title={org ? org.name : tBrand("name")}
              subtitle={authMe.user.full_name}
            />
          </Link>
          {renderSidebarNav()}
        </div>

        <div className="space-y-3 pt-4">
          <Button
            variant="secondary"
            size="sm"
            onClick={handleLogout}
            className="w-full justify-center"
          >
            <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{tAuth("logout")}</span>
          </Button>

          <div className="rounded-xl border border-border bg-muted/45 p-3 text-xs space-y-1">
            <div className="flex items-center justify-between">
              <span className="font-medium text-muted-foreground">{t("backendStatusLabel")}</span>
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
                      ? "bg-sage animate-pulse"
                      : backendOnline === false
                        ? "bg-terracotta"
                        : "bg-brass animate-pulse"
                  )}
                />
                {backendOnline ? t("backendOnline") : t("backendOffline")}
              </span>
            </div>
            <p className="text-[11px] text-muted-foreground">{tBrand("shortName")}</p>
          </div>
        </div>
      </aside>

      {/* Mobile Navigation Drawer */}
      {mobileNavOpen ? (
        <div className="fixed inset-0 z-50 flex lg:hidden bg-obsidian/55 backdrop-blur-xs">
          <div className="flex h-full w-72 flex-col justify-between bg-card p-5 shadow-2xl overflow-y-auto">
            <div className="space-y-5">
              <div className="flex items-center justify-between">
                <BrandLogo size="sm" title={org ? org.name : tBrand("name")} />
                <button
                  type="button"
                  onClick={() => setMobileNavOpen(false)}
                  aria-label="Fermer"
                  className="rounded-lg p-1.5 hover:bg-muted cursor-pointer"
                >
                  <X className="h-4 w-4" aria-hidden="true" />
                </button>
              </div>
              {renderSidebarNav()}
            </div>
            <Button variant="secondary" size="sm" onClick={handleLogout} className="mt-4 w-full">
              <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{tAuth("logout")}</span>
            </Button>
          </div>
          <button
            type="button"
            aria-label="Close overlay"
            onClick={() => setMobileNavOpen(false)}
            className="flex-1 cursor-pointer"
          />
        </div>
      ) : null}

      {/* Main Content */}
      <div className="flex flex-1 flex-col min-w-0">
        <header className="sticky top-0 z-30 flex flex-wrap items-center justify-between gap-3 border-b border-border bg-card/90 px-5 py-3.5 backdrop-blur-md sm:px-8">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              aria-label="Menu"
              className="lg:hidden inline-flex h-10 w-10 items-center justify-center rounded-xl border border-border bg-background cursor-pointer"
            >
              <Menu className="h-4 w-4" aria-hidden="true" />
            </button>
            <div>
              <p className="text-[11px] font-mono tracking-[0.18em] uppercase text-primary">
                {org ? org.name : t("eyebrow")}
              </p>
              <h1 className="font-editorial text-2xl sm:text-3xl font-semibold leading-tight">
                {authMe.user.full_name}
              </h1>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {authMe.memberships.length > 1 ? (
              <select
                aria-label="Active organization"
                value={authMe.active_organization_id ?? ""}
                onChange={(e) => void handleSwitchOrg(e.target.value)}
                className="h-9 rounded-full border border-brass/40 bg-brass/10 px-3.5 text-xs font-semibold text-foreground focus:outline-none focus:ring-2 focus:ring-brass"
              >
                {authMe.memberships.map((m) => (
                  <option key={m.organization_id} value={m.organization_id}>
                    {m.organization_name}
                  </option>
                ))}
              </select>
            ) : null}

            {branches.length > 0 ? (
              <select
                aria-label={t("branchLabel")}
                value={branch}
                onChange={(e) => setBranch(e.target.value)}
                className="h-9 rounded-full border border-border bg-background px-3.5 text-xs font-medium text-foreground focus:outline-none focus:ring-2 focus:ring-brass"
              >
                <option value="all">{`${t("branches.all")} (${branches.length})`}</option>
                {branches.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name} ({b.code})
                  </option>
                ))}
              </select>
            ) : null}

            <LocaleSwitcher />
            <ThemeToggle />
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 space-y-6 p-5 sm:p-8">
          {!org ? (
            <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-brass/40 bg-brass/10 px-6 py-5">
              <div className="space-y-1">
                <p className="text-base font-semibold text-foreground">
                  Finalisez la configuration de votre café pour démarrer.
                </p>
                <p className="text-xs text-muted-foreground">
                  Quelques instants suffisent — aucun matériel requis.
                </p>
              </div>
              <Link
                href="/onboarding"
                className={cn(buttonVariants({ variant: "gold", size: "md" }), "btn-sheen")}
              >
                <span>Configurer mon café</span>
                <ArrowRight className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />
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

          {/* 4 Live Verified KPI Cards */}
          <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {kpiCards.map((card) => (
              <Card
                key={card.key}
                className="transition-all duration-300 hover:-translate-y-0.5 hover:border-brass/55 hover:shadow-md"
              >
                <CardHeader className="pb-2">
                  <div className="flex items-center justify-between gap-2">
                    <CardDescription className="text-xs font-medium uppercase tracking-wider">
                      {t(`kpis.${card.key}.label`)}
                    </CardDescription>
                    <Badge variant={card.badgeVariant}>{t(`kpis.${card.key}.badge`)}</Badge>
                  </div>
                </CardHeader>
                <CardContent className="flex items-baseline justify-between gap-2 pt-1">
                  <span className="font-mono text-2xl font-semibold tabular-nums-clean text-foreground">
                    {card.value}
                  </span>
                  <span className="font-mono text-xs font-semibold text-sage">{card.sub}</span>
                </CardContent>
              </Card>
            ))}
          </section>

          {/* Live Sales Curve + Operational Priorities */}
          <section className="grid grid-cols-1 gap-6 xl:grid-cols-12">
            <Card className="xl:col-span-7">
              <CardHeader className="flex-row items-center justify-between gap-2">
                <div>
                  <CardTitle>{t("chart.title")}</CardTitle>
                  <CardDescription>{t("chart.subtitle")}</CardDescription>
                </div>
                <Link
                  href="/analytics"
                  className={buttonVariants({ variant: "secondary", size: "sm" })}
                >
                  <span>{t("nav.analytics")}</span>
                </Link>
              </CardHeader>
              <CardContent>
                <RevenueChart
                  dailySeries={liveOverview?.daily_series ?? []}
                  currency={currency}
                />
              </CardContent>
            </Card>

            <Card className="xl:col-span-5">
              <CardHeader>
                <CardTitle>{t("quickActions.title")}</CardTitle>
                <CardDescription>{t("quickActions.subtitle")}</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid grid-cols-3 gap-2.5 text-center">
                  <div className="rounded-xl border border-border bg-muted/35 p-3">
                    <p className="font-mono text-xl font-semibold text-foreground">
                      {liveOverview?.low_stock_count ?? 0}
                    </p>
                    <p className="mt-1 text-[11px] text-muted-foreground">
                      {t("quickActions.lowStock")}
                    </p>
                  </div>
                  <div className="rounded-xl border border-border bg-muted/35 p-3">
                    <p className="font-mono text-xl font-semibold text-foreground">
                      {liveOverview?.open_maintenance_incidents_count ?? 0}
                    </p>
                    <p className="mt-1 text-[11px] text-muted-foreground">
                      {t("quickActions.openMaintenance")}
                    </p>
                  </div>
                  <div className="rounded-xl border border-border bg-muted/35 p-3">
                    <p className="font-mono text-xl font-semibold text-foreground">
                      {liveOverview?.reservations_count ?? 0}
                    </p>
                    <p className="mt-1 text-[11px] text-muted-foreground">
                      {t("quickActions.pendingReservations")}
                    </p>
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  <Link
                    href="/operations"
                    className={cn(
                      buttonVariants({ variant: "secondary", size: "sm" }),
                      "justify-between"
                    )}
                  >
                    <span>{t("quickActions.openMenu")}</span>
                    <ArrowRight className="h-3.5 w-3.5 rtl:rotate-180" aria-hidden="true" />
                  </Link>
                  <Link
                    href="/inventory"
                    className={cn(
                      buttonVariants({ variant: "secondary", size: "sm" }),
                      "justify-between"
                    )}
                  >
                    <span>{t("quickActions.openStock")}</span>
                    <ArrowRight className="h-3.5 w-3.5 rtl:rotate-180" aria-hidden="true" />
                  </Link>
                  <Link
                    href="/employees"
                    className={cn(
                      buttonVariants({ variant: "secondary", size: "sm" }),
                      "justify-between"
                    )}
                  >
                    <span>{t("quickActions.openTeam")}</span>
                    <ArrowRight className="h-3.5 w-3.5 rtl:rotate-180" aria-hidden="true" />
                  </Link>
                  <Link
                    href="/assistant"
                    className={cn(
                      buttonVariants({ variant: "primary", size: "sm" }),
                      "justify-between"
                    )}
                  >
                    <span>{t("quickActions.openAdvisor")}</span>
                    <ArrowRight className="h-3.5 w-3.5 rtl:rotate-180" aria-hidden="true" />
                  </Link>
                </div>
              </CardContent>
            </Card>
          </section>

          {/* Branches, Account Security & Activity History */}
          {org ? (
            <section className="grid grid-cols-1 gap-6 xl:grid-cols-12">
              <Card className="xl:col-span-5">
                <CardHeader className="flex-row items-center justify-between gap-2">
                  <div>
                    <CardTitle className="flex items-center gap-2">
                      <Building2 className="h-4 w-4 text-primary" aria-hidden="true" />
                      <span>
                        {t("branches.all")} ({branches.length})
                      </span>
                    </CardTitle>
                  </div>
                  {authMe.permissions.includes("branches.manage") ? (
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => setShowAddBranch((v) => !v)}
                    >
                      <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>+</span>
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
                        label="Nom de l'établissement"
                        required
                        value={newBranchName}
                        onChange={(e) => setNewBranchName(e.target.value)}
                        placeholder="Casablanca — Centre"
                      />
                      <div className="grid grid-cols-2 gap-2.5">
                        <Input
                          label="Code"
                          required
                          value={newBranchCode}
                          onChange={(e) => setNewBranchCode(e.target.value.toUpperCase())}
                          placeholder="CAS02"
                        />
                        <Input
                          label="Ville"
                          value={newBranchCity}
                          onChange={(e) => setNewBranchCity(e.target.value)}
                          placeholder="Casablanca"
                        />
                      </div>
                      <Button type="submit" size="sm" variant="primary" className="w-full">
                        Enregistrer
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
                      <Badge variant={b.is_primary ? "brass" : "sage"}>
                        {b.is_primary ? "Principal" : "Actif"}
                      </Badge>
                    </div>
                  ))}

                  {/* Account Protection Box */}
                  <div className="mt-4 rounded-xl border border-border bg-muted/35 p-4 space-y-3">
                    <div className="flex items-center justify-between">
                      <span className="flex items-center gap-2 text-xs font-semibold">
                        <KeyRound className="h-4 w-4 text-primary" aria-hidden="true" />
                        {tAuth("mfa.title")}
                      </span>
                      <Badge variant={authMe.user.mfa_enabled ? "sage" : "brass"}>
                        {authMe.user.mfa_enabled ? tAuth("mfa.enabled") : tAuth("mfa.disabled")}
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
                              <span
                                key={code}
                                className="rounded bg-background px-2 py-1 border border-border"
                              >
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
                    <span>{t("security.title")}</span>
                  </CardTitle>
                  <CardDescription>{t("security.subtitle")}</CardDescription>
                </CardHeader>
                <CardContent className="space-y-2.5">
                  {auditLogs.length === 0 ? (
                    <p className="text-sm text-muted-foreground">{t("security.empty")}</p>
                  ) : (
                    auditLogs.map((entry) => (
                      <div
                        key={entry.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-background px-3.5 py-2.5 text-xs"
                      >
                        <div className="flex items-center gap-2">
                          <Badge variant={entry.status === "success" ? "sage" : "terracotta"}>
                            {entry.action}
                          </Badge>
                          <span className="text-muted-foreground">{entry.resource_type}</span>
                        </div>
                        <span className="font-mono text-[11px] text-muted-foreground">
                          {new Date(entry.created_at).toLocaleString()}
                        </span>
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>
            </section>
          ) : null}
        </main>
      </div>
    </div>
  );
}
