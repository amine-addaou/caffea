"use client";

import * as React from "react";
import dynamic from "next/dynamic";
import Image from "next/image";
import { useLocale, useTranslations } from "next-intl";
import {
  ArrowRight,
  BarChart3,
  Boxes,
  Building2,
  CalendarClock,
  Camera,
  Check,
  CheckCircle2,
  Clock,
  CreditCard,
  HeartHandshake,
  LogOut,
  Menu,
  MessageSquareText,
  Plus,
  QrCode,
  Search,
  ShieldCheck,
  Sparkles,
  UserCircle2,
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
import { WorkspaceBackdrop, WorkspacePhotoBanner } from "@/components/ui/workspace-hero";
import {
  createBranch,
  fetchAnalyticsOverview,
  fetchAuditLogs,
  fetchAuthMe,
  fetchBackendLiveness,
  fetchBranches,
  fetchCurrentOrganization,
  fetchFinancialSummary,
  logoutUser,
  switchOrganization,
  type AnalyticsOverviewData,
  type AuditLogEntry,
  type AuthMeResponse,
  type BranchData,
  type FinancialSummaryData,
  type OrganizationData,
} from "@/lib/api";
import { apiErrorText, type UiTranslator } from "@/lib/ui-text";
import { cn } from "@/lib/utils";

const RevenueChart = dynamic(
  () => import("@/components/dashboard/revenue-chart").then((mod) => mod.RevenueChart),
  {
    ssr: false,
    loading: () => <div className="h-[290px] w-full animate-pulse rounded-xl bg-muted/70" />,
  }
);

function formatAuditAction(tx: UiTranslator, action: string): string {
  const map: Record<string, string> = {
    "auth.login": "signedIn",
    "auth.logout": "signedOut",
    "auth.register": "accountCreated",
    "auth.mfa_enabled": "twoStepProtectionOn",
    "vision.camera_created": "cameraAdded",
    "vision.camera_updated": "cameraUpdated",
    "vision.camera_activated": "cameraTrackingOn",
    "vision.cndp_acknowledged": "cndpComplianceConfirmed",
    "vision.token_rotated": "cameraKeyRenewed",
    "branch.created": "branchAdded",
    "organization.created": "cafeSetUp",
    "employee.invited": "teamMemberInvited",
    "employee.removed": "staffAccessRemoved",
    "product.created": "productAddedToTheMenu",
    "order.created": "newOrder2",
  };
  const key = map[action];
  return key ? tx(key) : action.replaceAll(".", " · ").replaceAll("_", " ");
}

function formatAuditResource(tx: UiTranslator, resource: string): string {
  const map: Record<string, string> = {
    camera_device: "camera",
    user: "account",
    organization: "cafe",
    branch: "branch2",
    employee_profile: "team",
    product: "menu2",
    order: "order",
  };
  const key = map[resource];
  return key ? tx(key) : resource.replaceAll("_", " ");
}

function getInitials(name: string): string {
  const parts = name
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  const first = parts[0] ?? "";
  const last = parts[parts.length - 1] ?? "";
  if (!first) return "CA";
  if (parts.length === 1) return first.slice(0, 2).toUpperCase();
  return `${first[0] ?? ""}${last[0] ?? ""}`.toUpperCase();
}

type DashboardNavKey =
  | "overview"
  | "analytics"
  | "advisor"
  | "menu"
  | "tables"
  | "customers"
  | "inventory"
  | "employees"
  | "workforce"
  | "equipment"
  | "automation"
  | "vision"
  | "billing"
  | "profile";

interface DashboardNavItem {
  key: DashboardNavKey;
  icon: typeof BarChart3;
  href: string;
  active: boolean;
  badge: string | null;
}

interface DashboardNavGroup {
  groupKey: "pilotage" | "service" | "operations" | "account";
  items: DashboardNavItem[];
}

export function OwnerDashboardShell() {
  const tx = useTranslations("ui");
  const t = useTranslations("dashboard");
  const tAuth = useTranslations("auth");
  const tBrand = useTranslations("brand");
  const locale = useLocale();
  const router = useRouter();

  const [authChecked, setAuthChecked] = React.useState(false);
  const [branch, setBranch] = React.useState<string>("all");
  const [backendOnline, setBackendOnline] = React.useState<boolean | null>(null);
  const [mobileNavOpen, setMobileNavOpen] = React.useState(false);
  const [commandOpen, setCommandOpen] = React.useState(false);
  const [commandQuery, setCommandQuery] = React.useState("");
  const [checklistHidden, setChecklistHidden] = React.useState(false);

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

  const [actionMessage, setActionMessage] = React.useState<string | null>(null);
  const [actionError, setActionError] = React.useState<string | null>(null);

  const [refreshTick, setRefreshTick] = React.useState(0);
  const triggerRefresh = React.useCallback(() => setRefreshTick((n) => n + 1), []);

  // Keyboard shortcut Ctrl+K / Cmd+K for Quick-Command Launcher
  React.useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCommandOpen((prev) => !prev);
      } else if (e.key === "Escape") {
        setCommandOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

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
      setActionError(apiErrorText(err, tx, tx("organizationSwitchFailed")));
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
      setActionMessage(tx("branchAdded2"));
      triggerRefresh();
    } catch (err) {
      setActionError(apiErrorText(err, tx, tx("unableToCreateBranch")));
    }
  };

  if (!authChecked || !authMe) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-4 bg-background p-6">
        <div className="animate-pulse">
          <BrandLogo size="lg" title={tBrand("name")} />
        </div>
      </div>
    );
  }

  // Categorized, Crystal-Clear Hospitality Navigation Groups
  const navGroups: DashboardNavGroup[] = [
    {
      groupKey: "pilotage",
      items: [
        { key: "overview", icon: BarChart3, href: "/dashboard", active: true, badge: null },
        { key: "analytics", icon: BarChart3, href: "/analytics", active: false, badge: null },
        { key: "advisor", icon: MessageSquareText, href: "/assistant", active: false, badge: null },
      ],
    },
    {
      groupKey: "service",
      items: [
        { key: "menu", icon: QrCode, href: "/operations", active: false, badge: null },
        {
          key: "tables",
          icon: CalendarClock,
          href: "/operations?tab=tablesQr",
          active: false,
          badge: null,
        },
        { key: "customers", icon: HeartHandshake, href: "/customers", active: false, badge: null },
      ],
    },
    {
      groupKey: "operations",
      items: [
        { key: "inventory", icon: Boxes, href: "/inventory", active: false, badge: null },
        { key: "employees", icon: Users, href: "/employees", active: false, badge: null },
        { key: "workforce", icon: Clock, href: "/workforce", active: false, badge: null },
        { key: "equipment", icon: Wrench, href: "/equipment", active: false, badge: null },
      ],
    },
    {
      groupKey: "account",
      items: [
        { key: "automation", icon: Workflow, href: "/automations", active: false, badge: null },
        {
          key: "vision",
          icon: Camera,
          href: "/vision",
          active: false,
          badge: t("nav.visionOptional"),
        },
        { key: "billing", icon: CreditCard, href: "/billing", active: false, badge: null },
        { key: "profile", icon: UserCircle2, href: "/profile", active: false, badge: null },
      ],
    },
  ];

  const allNavItems = navGroups.flatMap((g) => g.items);
  const filteredCommands = allNavItems.filter((item) =>
    t(`nav.${item.key}`).toLowerCase().includes(commandQuery.trim().toLowerCase())
  );

  // Dynamic Greeting & Today's Date
  const hour = new Date().getHours();
  const greetingKey = hour < 12 ? "morning" : hour < 18 ? "afternoon" : "evening";
  const firstName = authMe.user.full_name.trim().split(/\s+/)[0] || authMe.user.full_name;
  const formattedDate = new Intl.DateTimeFormat(
    locale === "en" ? "en-US" : locale === "ar" || locale === "ary" ? "ar-MA" : "fr-FR",
    { weekday: "long", day: "numeric", month: "long" }
  ).format(new Date());

  // Guided 4-Step Launch Checklist (live backend state)
  const setupSteps = [
    {
      id: "verified",
      done: authMe.user.email_verified,
      label: t("checklist.stepVerified"),
      href: "/profile" as const,
    },
    {
      id: "cafe",
      done: org !== null && branches.length > 0,
      label: t("checklist.stepCafe"),
      href: "/onboarding" as const,
    },
    {
      id: "menu",
      done: (liveOverview?.orders_count ?? 0) > 0,
      label: t("checklist.stepMenu"),
      href: "/operations" as const,
    },
    {
      id: "mfa",
      done: authMe.user.mfa_enabled,
      label: t("checklist.stepMfa"),
      href: "/profile" as const,
    },
  ];
  const completedStepsCount = setupSteps.filter((s) => s.done).length;
  const setupProgressPct = Math.round((completedStepsCount / setupSteps.length) * 100);

  const currency = liveOverview?.provenance.currency ?? org?.currency ?? "MAD";
  const kpiCards = [
    {
      key: "revenue" as const,
      value: `${liveOverview?.total_revenue ?? "0.00"} ${currency}`,
      sub: `${liveOverview?.qr_orders_count ?? 0} QR`,
      badgeVariant: "sage" as const,
      delayClass: "animate-hero-enter",
    },
    {
      key: "orders" as const,
      value: String(liveOverview?.orders_count ?? 0),
      sub: `${liveOverview?.completed_orders_count ?? 0} ✓`,
      badgeVariant: "sage" as const,
      delayClass: "animate-hero-enter-delay-1",
    },
    {
      key: "basket" as const,
      value: `${liveOverview?.average_basket ?? "0.00"} ${currency}`,
      sub: `${branches.length} ${branches.length > 1 ? "sites" : "site"}`,
      badgeVariant: "sage" as const,
      delayClass: "animate-hero-enter-delay-2",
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
      delayClass: "animate-hero-enter-delay-3",
    },
  ];

  const initials = getInitials(authMe.user.full_name);

  const renderSidebarNav = () => (
    <nav aria-label={tx("mainNavigation")} className="space-y-5">
      {navGroups.map((group) => (
        <div key={group.groupKey} className="space-y-1">
          <p className="px-3 text-[10px] font-semibold uppercase tracking-[0.18em] text-primary/70 dark:text-brass-soft/75">
            {t(`navGroups.${group.groupKey}`)}
          </p>
          {group.items.map((item) => {
            const Icon = item.icon;
            return (
              <Link
                key={item.key}
                href={item.href}
                onClick={() => setMobileNavOpen(false)}
                className={cn(
                  "group relative flex items-center justify-between rounded-xl px-3.5 py-2.5 text-[13.5px] transition-all duration-300 ease-[cubic-bezier(0.16,1,0.3,1)]",
                  item.active
                    ? "bg-linear-to-r from-espresso to-[#6A2812] text-cream font-semibold shadow-[0_8px_22px_rgba(74,25,12,0.22)] dark:from-brass dark:to-[#B87C38] dark:text-[#180A04] dark:shadow-[0_8px_24px_rgba(200,146,76,0.36)]"
                    : "text-foreground/80 hover:bg-espresso/[0.06] hover:text-foreground hover:translate-x-1 rtl:hover:-translate-x-1 dark:text-cream/80 dark:hover:bg-white/[0.08] dark:hover:text-cream"
                )}
              >
                <span className="flex items-center gap-2.5 min-w-0">
                  <Icon
                    className={cn(
                      "h-4 w-4 shrink-0 transition-transform duration-300 group-hover:scale-110",
                      item.active
                        ? "text-brass-soft dark:text-[#180A04]"
                        : "text-primary/80 group-hover:text-primary dark:text-brass-soft/85 dark:group-hover:text-brass-soft"
                    )}
                    aria-hidden="true"
                  />
                  <span className="truncate">{t(`nav.${item.key}`)}</span>
                </span>
                {item.badge ? (
                  <span
                    className={cn(
                      "rounded-full border px-2 py-0.5 text-[9px] font-semibold uppercase tracking-wider shrink-0",
                      item.active
                        ? "border-cream/30 bg-cream/15 text-cream dark:border-[#180A04]/25 dark:bg-[#180A04]/10 dark:text-[#180A04]"
                        : "border-brass/40 bg-brass/10 text-primary dark:border-brass/35 dark:bg-brass/12 dark:text-brass-soft"
                    )}
                  >
                    {item.badge}
                  </span>
                ) : null}
              </Link>
            );
          })}
        </div>
      ))}
    </nav>
  );

  return (
    <WorkspaceBackdrop>
      <div className="flex min-h-screen text-foreground">
        {/* Desktop Theme-Adaptive Luxury Sidebar (Light Cream-Linen & Dark Espresso) */}
        <aside className="sidebar-scroll relative hidden lg:flex w-72 shrink-0 flex-col justify-between overflow-y-auto overflow-x-hidden border-e border-border/70 bg-linear-to-b from-[#FBF7F0] via-[#F6EEE2] to-[#EFE4D4] p-5 text-foreground shadow-[4px_0_28px_rgba(74,25,12,0.05)] dark:border-brass/25 dark:from-[#1A0A05] dark:via-[#150804] dark:to-[#100502] dark:text-cream dark:shadow-[8px_0_40px_rgba(20,7,3,0.22)]">
          <Image
            src="/images/hero/chapter-1-cream.jpg"
            alt=""
            fill
            sizes="300px"
            aria-hidden="true"
            className="pointer-events-none object-cover object-center opacity-28 dark:hidden animate-ken-burns"
          />
          <Image
            src="/images/hero/chapter-2-espresso.jpg"
            alt=""
            fill
            sizes="300px"
            aria-hidden="true"
            className="pointer-events-none hidden object-cover object-center dark:block dark:opacity-22 animate-ken-burns"
          />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 bg-linear-to-b from-[#FBF7F0]/78 via-[#F6EEE2]/72 to-[#EFE4D4]/84 dark:from-[#1A0A05]/86 dark:via-[#150804]/90 dark:to-[#100502]/94"
          />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -top-16 -end-16 h-52 w-52 rounded-full bg-brass/15 dark:bg-brass/20 blur-3xl animate-ambient-orb"
          />

          <div className="relative z-10 space-y-6">
            <Link
              href="/"
              className="block rounded-2xl border border-border/70 bg-card/80 p-3 backdrop-blur-md transition-all hover:border-brass/50 hover:shadow-xs dark:border-cream/10 dark:bg-white/[0.04] dark:hover:bg-white/[0.07]"
            >
              {org?.logo_data_url ? (
                <div className="flex items-center gap-3">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={org.logo_data_url}
                    alt={org.name}
                    className="h-10 w-10 shrink-0 rounded-xl border border-brass/50 bg-white object-cover shadow-xs"
                  />
                  <div className="min-w-0">
                    <p className="truncate font-editorial text-base font-semibold leading-tight text-foreground dark:text-cream">
                      {org.name}
                    </p>
                    <p className="truncate text-[11px] text-muted-foreground dark:text-cream/65">
                      {authMe.user.full_name}
                    </p>
                  </div>
                </div>
              ) : (
                <BrandLogo
                  size="sm"
                  title={org ? org.name : tBrand("name")}
                  subtitle={authMe.user.full_name}
                />
              )}
            </Link>
            {renderSidebarNav()}
          </div>

          <div className="relative z-10 space-y-3 pt-5 border-t border-border/70 dark:border-cream/12 mt-6">
            <button
              type="button"
              onClick={handleLogout}
              className="flex w-full items-center justify-center gap-2 rounded-xl border border-border bg-card/85 px-3.5 py-2.5 text-xs font-semibold text-foreground transition-all hover:border-brass/55 hover:bg-card dark:border-cream/18 dark:bg-white/[0.06] dark:text-cream dark:hover:bg-white/[0.12] cursor-pointer"
            >
              <LogOut className="h-3.5 w-3.5 text-primary dark:text-brass-soft" aria-hidden="true" />
              <span>{tAuth("logout")}</span>
            </button>

            <div className="rounded-xl border border-border/70 bg-card/75 p-3 text-xs backdrop-blur-md dark:border-cream/12 dark:bg-white/[0.05] space-y-1">
              <div className="flex items-center justify-between">
                <span className="font-medium text-muted-foreground dark:text-cream/70">
                  {t("backendStatusLabel")}
                </span>
                <span
                  className={cn(
                    "inline-flex items-center gap-1.5 font-mono text-[11px] font-semibold",
                    backendOnline
                      ? "text-sage dark:text-emerald-400"
                      : "text-muted-foreground dark:text-cream/65"
                  )}
                >
                  <span
                    className={cn(
                      "h-2 w-2 rounded-full",
                      backendOnline === true
                        ? "bg-sage dark:bg-emerald-400 animate-pulse"
                        : backendOnline === false
                          ? "bg-terracotta"
                          : "bg-brass animate-pulse"
                    )}
                  />
                  {backendOnline ? t("backendOnline") : t("backendOffline")}
                </span>
              </div>
              <p className="text-[11px] text-muted-foreground dark:text-cream/55">
                {tBrand("shortName")}
              </p>
            </div>
          </div>
        </aside>

        {/* Mobile Navigation Drawer */}
        {mobileNavOpen ? (
          <div className="fixed inset-0 z-50 flex lg:hidden bg-obsidian/65 backdrop-blur-sm">
            <div className="sidebar-scroll relative flex h-full w-72 flex-col justify-between overflow-y-auto bg-linear-to-b from-[#FBF7F0] to-[#EFE4D4] p-5 text-foreground shadow-2xl dark:from-[#1A0A05] dark:to-[#100502] dark:text-cream">
              <div className="space-y-5">
                <div className="flex items-center justify-between">
                  {org?.logo_data_url ? (
                    <div className="flex items-center gap-2.5 min-w-0">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img
                        src={org.logo_data_url}
                        alt={org.name}
                        className="h-9 w-9 shrink-0 rounded-xl border border-brass/50 bg-white object-cover"
                      />
                      <span className="truncate font-editorial text-base font-semibold">
                        {org.name}
                      </span>
                    </div>
                  ) : (
                    <BrandLogo size="sm" title={org ? org.name : tBrand("name")} />
                  )}
                  <button
                    type="button"
                    onClick={() => setMobileNavOpen(false)}
                    aria-label={tx("close")}
                    className="rounded-lg p-1.5 text-muted-foreground hover:bg-muted dark:text-cream/80 dark:hover:bg-white/10 cursor-pointer"
                  >
                    <X className="h-4 w-4" aria-hidden="true" />
                  </button>
                </div>
                {renderSidebarNav()}
              </div>
              <button
                type="button"
                onClick={handleLogout}
                className="mt-4 flex w-full items-center justify-center gap-2 rounded-xl border border-border bg-card px-3.5 py-2.5 text-xs font-semibold text-foreground dark:border-cream/18 dark:bg-white/[0.06] dark:text-cream cursor-pointer"
              >
                <LogOut className="h-3.5 w-3.5 text-primary dark:text-brass-soft" aria-hidden="true" />
                <span>{tAuth("logout")}</span>
              </button>
            </div>
            <button
              type="button"
              aria-label={tx("closeOverlay")}
              onClick={() => setMobileNavOpen(false)}
              className="flex-1 cursor-pointer"
            />
          </div>
        ) : null}

      {/* Quick-Command Launcher Modal (Ctrl+K) */}
      {commandOpen ? (
        <div
          className="fixed inset-0 z-50 flex items-start justify-center bg-obsidian/65 p-4 pt-20 backdrop-blur-sm animate-hero-enter"
          role="dialog"
          aria-modal="true"
          aria-label={t("quickSearchPlaceholder")}
        >
          <div className="w-full max-w-lg overflow-hidden rounded-2xl border border-brass/45 bg-card shadow-2xl">
            <div className="flex items-center gap-2.5 border-b border-border px-4 py-3">
              <Search className="h-4 w-4 text-primary shrink-0" aria-hidden="true" />
              <input
                type="text"
                autoFocus
                value={commandQuery}
                onChange={(e) => setCommandQuery(e.target.value)}
                placeholder={t("quickSearchPlaceholder")}
                className="w-full bg-transparent text-sm text-foreground placeholder:text-muted-foreground focus:outline-none"
              />
              <button
                type="button"
                onClick={() => setCommandOpen(false)}
                className="rounded-lg p-1 text-muted-foreground hover:bg-muted cursor-pointer"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
            <div className="max-h-80 overflow-y-auto p-2 space-y-1">
              {filteredCommands.map((item) => {
                const Icon = item.icon;
                return (
                  <Link
                    key={item.key}
                    href={item.href}
                    onClick={() => {
                      setCommandOpen(false);
                      setCommandQuery("");
                    }}
                    className="flex items-center justify-between rounded-xl px-3.5 py-2.5 text-sm text-foreground hover:bg-muted transition-colors"
                  >
                    <span className="flex items-center gap-2.5">
                      <Icon className="h-4 w-4 text-primary" aria-hidden="true" />
                      <span className="font-medium">{t(`nav.${item.key}`)}</span>
                    </span>
                    <ArrowRight className="h-3.5 w-3.5 text-muted-foreground rtl:rotate-180" />
                  </Link>
                );
              })}
            </div>
          </div>
          <button
            type="button"
            aria-label={tx("closeSearch")}
            onClick={() => setCommandOpen(false)}
            className="fixed inset-0 -z-10 cursor-pointer"
          />
        </div>
      ) : null}

      {/* Main Content */}
      <div className="flex flex-1 flex-col min-w-0">
        {/* Sticky Top Command Header */}
        <header className="sticky top-0 z-30 flex flex-wrap items-center justify-between gap-3 border-b border-border bg-card/90 px-5 py-3 backdrop-blur-md sm:px-8">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              aria-label={tx("menu")}
              className="lg:hidden inline-flex h-10 w-10 items-center justify-center rounded-xl border border-border bg-background cursor-pointer"
            >
              <Menu className="h-4 w-4" aria-hidden="true" />
            </button>

            <button
              type="button"
              onClick={() => setCommandOpen(true)}
              className="inline-flex items-center gap-2.5 rounded-full border border-border bg-background px-4 py-2 text-xs text-muted-foreground hover:border-brass/60 hover:text-foreground transition-all cursor-pointer"
            >
              <Search className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
              <span className="hidden sm:inline">{t("quickSearchBtn")}</span>
              <kbd className="hidden md:inline rounded bg-muted px-1.5 py-0.5 font-mono text-[10px] text-foreground">
                Ctrl K
              </kbd>
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {authMe.memberships.length > 1 ? (
              <select
                aria-label={tx("activeOrganization")}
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

            {/* Clickable Owner Profile Pill */}
            <Link
              href="/profile"
              className="group inline-flex items-center gap-2 rounded-full border border-brass/35 bg-background ps-1.5 pe-3 py-1 text-xs font-semibold text-foreground hover:border-brass hover:bg-muted/50 transition-all"
            >
              <span className="flex h-7 w-7 items-center justify-center rounded-full bg-linear-to-br from-brass-soft to-espresso font-editorial text-xs font-bold text-cream">
                {initials}
              </span>
              <span className="hidden sm:inline max-w-[120px] truncate">{firstName}</span>
            </Link>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 space-y-6 p-5 sm:p-8">
          {/* ============================================================
              PERSONALIZED ANIMATED PHOTOGRAPHIC COMMAND BANNER
          ============================================================ */}
          <WorkspacePhotoBanner
            imageSrc="/images/hero/chapter-4-lounge.jpg"
            eyebrow={
              <>
                <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{org ? org.name : t("eyebrow")}</span>
                <span className="text-cream/35">·</span>
                <span className="capitalize text-cream/85">{formattedDate}</span>
              </>
            }
            title={t(`welcome.${greetingKey}`, { name: firstName })}
            subtitle={org ? t("welcome.subtitleReady") : t("welcome.subtitleSetup")}
            badges={
              <span className="inline-flex items-center gap-1.5 rounded-full border border-cream/20 bg-white/10 px-3 py-1 text-[11px] font-medium text-cream backdrop-blur-md">
                <span
                  className={cn(
                    "h-2 w-2 rounded-full",
                    backendOnline ? "bg-emerald-400 animate-pulse" : "bg-brass animate-pulse"
                  )}
                />
                <span>{backendOnline ? t("backendOnline") : t("backendOffline")}</span>
              </span>
            }
            actions={
              <>
                <Link
                  href={org ? "/operations" : "/onboarding"}
                  className={cn(
                    buttonVariants({ variant: "gold", size: "md" }),
                    "btn-sheen shadow-[0_10px_28px_rgba(200,146,76,0.42)]"
                  )}
                >
                  <span>{org ? t("welcome.primaryAction") : t("welcome.setupAction")}</span>
                  <ArrowRight className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />
                </Link>
                <Link
                  href="/profile"
                  className="inline-flex items-center gap-1.5 rounded-full border border-cream/30 bg-white/10 px-4 py-2.5 text-xs font-semibold text-cream backdrop-blur-md hover:bg-white/20 transition-all"
                >
                  <UserCircle2 className="h-4 w-4 text-brass-soft" aria-hidden="true" />
                  <span>{t("nav.profile")}</span>
                </Link>
              </>
            }
          />

          {/* INTERACTIVE PHOTOGRAPHIC QUICK-ACCESS SHOWCASE */}
          <section
            aria-label={tx("quickAccessByArea")}
            className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-4 animate-hero-enter-delay-1"
          >
            {(
              [
                {
                  href: "/operations",
                  img: "/images/hero/chapter-1-cream.jpg",
                  title: t("nav.menu"),
                  desc: tx("digitalMenuTableQrCodesLive"),
                  icon: QrCode,
                },
                {
                  href: "/inventory",
                  img: "/images/hero/chapter-2-espresso.jpg",
                  title: t("nav.inventory"),
                  desc: tx("ingredientStockAlertsSuppliers"),
                  icon: Boxes,
                },
                {
                  href: "/assistant",
                  img: "/images/hero/chapter-3-olive.jpg",
                  title: t("nav.advisor"),
                  desc: tx("yourKeyFiguresAndInstantAnswers"),
                  icon: MessageSquareText,
                },
                {
                  href: "/vision",
                  img: "/images/hero/chapter-4-lounge.jpg",
                  title: t("nav.vision"),
                  desc: tx("roomTrafficCamerasIn1Click"),
                  icon: Camera,
                },
              ] as const
            ).map((tile) => {
              const Icon = tile.icon;
              return (
                <Link
                  key={tile.href}
                  href={tile.href}
                  className="group relative flex min-h-[124px] flex-col justify-end overflow-hidden rounded-2xl border border-brass/30 bg-[#1B0C06] p-4 text-cream shadow-sm transition-all duration-300 hover:-translate-y-1 hover:border-brass hover:shadow-[0_18px_36px_rgba(44,14,6,0.22)]"
                >
                  <Image
                    src={tile.img}
                    alt=""
                    fill
                    sizes="320px"
                    aria-hidden="true"
                    className="object-cover object-center opacity-50 transition-transform duration-700 ease-out group-hover:scale-110"
                  />
                  <div
                    aria-hidden="true"
                    className="absolute inset-0 bg-linear-to-t from-[#140703]/95 via-[#1C0B05]/65 to-[#140703]/25"
                  />
                  <div className="relative z-10 flex items-start justify-between gap-2">
                    <div className="space-y-0.5">
                      <div className="flex items-center gap-1.5 text-brass-soft">
                        <Icon className="h-4 w-4" aria-hidden="true" />
                        <span className="text-sm font-semibold text-cream">{tile.title}</span>
                      </div>
                      <p className="text-[11px] leading-snug text-cream/80">{tile.desc}</p>
                    </div>
                    <ArrowRight
                      className="mt-1 h-4 w-4 shrink-0 text-brass-soft transition-transform duration-300 group-hover:translate-x-1 rtl:rotate-180 rtl:group-hover:-translate-x-1"
                      aria-hidden="true"
                    />
                  </div>
                </Link>
              );
            })}
          </section>

          {/* SMART GUIDED 4-STEP LAUNCH CHECKLIST (AUTO-TRACKED) */}
          {!checklistHidden && completedStepsCount < setupSteps.length ? (
            <section className="rounded-2xl border border-brass/35 bg-card p-5 shadow-xs animate-hero-enter-delay-1 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="space-y-0.5">
                  <p className="text-sm font-semibold text-foreground">{t("checklist.title")}</p>
                  <p className="text-xs text-muted-foreground">
                    {t("checklist.subtitle", {
                      done: completedStepsCount,
                      total: setupSteps.length,
                    })}
                  </p>
                </div>
                <div className="flex items-center gap-3">
                  <div className="flex items-center gap-2">
                    <div className="h-2 w-24 overflow-hidden rounded-full bg-muted">
                      <div
                        className="h-full rounded-full bg-linear-to-r from-brass to-sage transition-all duration-500"
                        style={{ width: `${setupProgressPct}%` }}
                      />
                    </div>
                    <span className="font-mono text-xs font-semibold text-primary">
                      {setupProgressPct}%
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => setChecklistHidden(true)}
                    aria-label={t("checklist.hide")}
                    className="rounded-lg p-1 text-muted-foreground hover:bg-muted cursor-pointer"
                  >
                    <X className="h-4 w-4" aria-hidden="true" />
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
                {setupSteps.map((step) => (
                  <Link
                    key={step.id}
                    href={step.href}
                    className={cn(
                      "flex items-center justify-between gap-2 rounded-xl border px-3.5 py-3 text-xs font-semibold transition-all duration-200",
                      step.done
                        ? "border-sage/35 bg-sage/8 text-sage"
                        : "border-border bg-background text-foreground hover:border-brass/60 hover:-translate-y-0.5"
                    )}
                  >
                    <span className="flex items-center gap-2 min-w-0">
                      {step.done ? (
                        <CheckCircle2 className="h-4 w-4 shrink-0 text-sage" aria-hidden="true" />
                      ) : (
                        <span className="inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full border border-brass/60 text-[10px]">
                          <Check className="h-2.5 w-2.5 opacity-0" />
                        </span>
                      )}
                      <span className="truncate">{step.label}</span>
                    </span>
                    {!step.done ? (
                      <ArrowRight className="h-3.5 w-3.5 shrink-0 text-primary rtl:rotate-180" />
                    ) : null}
                  </Link>
                ))}
              </div>
            </section>
          ) : null}

          {actionMessage ? (
            <div className="animate-pop-spring rounded-xl border border-sage/40 bg-sage/10 px-4 py-3 text-sm text-sage">
              {actionMessage}
            </div>
          ) : null}
          {actionError ? (
            <div
              role="alert"
              className="animate-pop-spring rounded-xl border border-terracotta/40 bg-terracotta/10 px-4 py-3 text-sm text-terracotta"
            >
              {actionError}
            </div>
          ) : null}

          {/* 4 Live Verified KPI Cards with Editorial Typography & Staggered Motion */}
          <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {kpiCards.map((card) => (
              <Card
                key={card.key}
                className={cn(
                  card.delayClass,
                  "group relative overflow-hidden transition-all duration-300 hover:-translate-y-1 hover:border-brass/65 hover:shadow-[0_16px_38px_rgba(74,25,12,0.1)]"
                )}
              >
                <div
                  aria-hidden="true"
                  className="h-[3px] w-full bg-linear-to-r from-espresso/60 via-brass to-espresso/60 opacity-70 transition-opacity group-hover:opacity-100"
                />
                <CardHeader className="pb-2 pt-4">
                  <div className="flex items-center justify-between gap-2">
                    <CardDescription className="text-[11px] font-semibold uppercase tracking-[0.12em] text-muted-foreground">
                      {t(`kpis.${card.key}.label`)}
                    </CardDescription>
                    <Badge variant={card.badgeVariant} className="shrink-0">
                      {t(`kpis.${card.key}.badge`)}
                    </Badge>
                  </div>
                </CardHeader>
                <CardContent className="flex items-baseline justify-between gap-2 pt-1">
                  <span className="font-editorial text-3xl font-semibold tracking-tight tabular-nums-clean text-foreground whitespace-nowrap">
                    {card.value}
                  </span>
                  <span className="font-mono text-xs font-semibold text-sage whitespace-nowrap">
                    {card.sub}
                  </span>
                </CardContent>
              </Card>
            ))}
          </section>

          {/* Live Sales Curve + Operational Priorities */}
          <section className="grid grid-cols-1 gap-6 xl:grid-cols-12">
            <Card className="xl:col-span-7 animate-hero-enter-delay-1">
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

            <Card className="xl:col-span-5 animate-hero-enter-delay-2">
              <CardHeader>
                <CardTitle>{t("quickActions.title")}</CardTitle>
                <CardDescription>{t("quickActions.subtitle")}</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid grid-cols-3 gap-2.5 text-center">
                  <div className="rounded-xl border border-border bg-muted/35 p-3 hover:border-brass/45 transition-colors">
                    <p className="font-mono text-xl font-semibold text-foreground">
                      {liveOverview?.low_stock_count ?? 0}
                    </p>
                    <p className="mt-1 text-[11px] text-muted-foreground">
                      {t("quickActions.lowStock")}
                    </p>
                  </div>
                  <div className="rounded-xl border border-border bg-muted/35 p-3 hover:border-brass/45 transition-colors">
                    <p className="font-mono text-xl font-semibold text-foreground">
                      {liveOverview?.open_maintenance_incidents_count ?? 0}
                    </p>
                    <p className="mt-1 text-[11px] text-muted-foreground">
                      {t("quickActions.openMaintenance")}
                    </p>
                  </div>
                  <div className="rounded-xl border border-border bg-muted/35 p-3 hover:border-brass/45 transition-colors">
                    <p className="font-mono text-xl font-semibold text-foreground">
                      {liveOverview?.reservations_count ?? 0}
                    </p>
                    <p className="mt-1 text-[11px] text-muted-foreground">
                      {t("quickActions.pendingReservations")}
                    </p>
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  <Link
                    href="/operations"
                    className={cn(
                      buttonVariants({ variant: "secondary", size: "sm" }),
                      "justify-between px-4"
                    )}
                  >
                    <span className="truncate">{tx("menuQr")}</span>
                    <ArrowRight className="h-3.5 w-3.5 shrink-0 rtl:rotate-180" aria-hidden="true" />
                  </Link>
                  <Link
                    href="/inventory"
                    className={cn(
                      buttonVariants({ variant: "secondary", size: "sm" }),
                      "justify-between px-4"
                    )}
                  >
                    <span className="truncate">{tx("stock")}</span>
                    <ArrowRight className="h-3.5 w-3.5 shrink-0 rtl:rotate-180" aria-hidden="true" />
                  </Link>
                  <Link
                    href="/employees"
                    className={cn(
                      buttonVariants({ variant: "secondary", size: "sm" }),
                      "justify-between px-4"
                    )}
                  >
                    <span className="truncate">{tx("team")}</span>
                    <ArrowRight className="h-3.5 w-3.5 shrink-0 rtl:rotate-180" aria-hidden="true" />
                  </Link>
                  <Link
                    href="/assistant"
                    className={cn(
                      buttonVariants({ variant: "primary", size: "sm" }),
                      "justify-between px-4 btn-sheen"
                    )}
                  >
                    <span className="truncate">{tx("advisor")}</span>
                    <ArrowRight className="h-3.5 w-3.5 shrink-0 rtl:rotate-180" aria-hidden="true" />
                  </Link>
                </div>
              </CardContent>
            </Card>
          </section>

          {/* Branches & Recent Activity History */}
          {org ? (
            <section className="grid grid-cols-1 gap-6 xl:grid-cols-12">
              <Card className="xl:col-span-5">
                <CardHeader className="flex-row items-center justify-between gap-2">
                  <CardTitle className="flex items-center gap-2">
                    <Building2 className="h-4 w-4 text-primary" aria-hidden="true" />
                    <span>
                      {t("branches.all")} ({branches.length})
                    </span>
                  </CardTitle>
                  {authMe.permissions.includes("branches.manage") ? (
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => setShowAddBranch((v) => !v)}
                    >
                      <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>{tx("add")}</span>
                    </Button>
                  ) : null}
                </CardHeader>
                <CardContent className="space-y-3">
                  {showAddBranch ? (
                    <form
                      onSubmit={handleCreateBranch}
                      className="animate-hero-enter rounded-xl border border-brass/35 bg-muted/40 p-3.5 space-y-3"
                    >
                      <Input
                        label={tx("branchName")}
                        required
                        value={newBranchName}
                        onChange={(e) => setNewBranchName(e.target.value)}
                        placeholder="Casablanca — Centre"
                      />
                      <div className="grid grid-cols-2 gap-2.5">
                        <Input
                          label={tx("code")}
                          required
                          value={newBranchCode}
                          onChange={(e) => setNewBranchCode(e.target.value.toUpperCase())}
                          placeholder="CAS02"
                        />
                        <Input
                          label={tx("city")}
                          value={newBranchCity}
                          onChange={(e) => setNewBranchCity(e.target.value)}
                          placeholder="Casablanca"
                        />
                      </div>
                      <Button type="submit" size="sm" variant="primary" className="w-full">
                        {tx("save")}
                      </Button>
                    </form>
                  ) : null}

                  {branches.map((b) => (
                    <div
                      key={b.id}
                      className="flex items-center justify-between rounded-xl border border-border bg-background px-3.5 py-2.5 text-sm hover:border-brass/45 transition-colors"
                    >
                      <div>
                        <p className="font-semibold text-foreground">{b.name}</p>
                        <p className="text-xs text-muted-foreground">
                          {b.code} {b.city ? `· ${b.city}` : ""}
                        </p>
                      </div>
                      <Badge variant={b.is_primary ? "brass" : "sage"}>
                        {b.is_primary ? tx("main") : tx("active")}
                      </Badge>
                    </div>
                  ))}

                  {/* Clean Bridge to Dedicated Profile & Security Center */}
                  <Link
                    href="/profile"
                    className="mt-2 flex items-center justify-between rounded-xl border border-brass/35 bg-brass/8 px-4 py-3 text-xs font-semibold text-foreground hover:bg-brass/15 transition-colors"
                  >
                    <span className="flex items-center gap-2">
                      <ShieldCheck className="h-4 w-4 text-primary" aria-hidden="true" />
                      <span>{t("securityShortcut")}</span>
                    </span>
                    <ArrowRight className="h-3.5 w-3.5 text-primary rtl:rotate-180" />
                  </Link>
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
                        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border/70 bg-background/80 px-3.5 py-2.5 text-xs transition-colors hover:border-brass/40"
                      >
                        <div className="flex items-center gap-2">
                          <Badge variant={entry.status === "success" ? "sage" : "terracotta"}>
                            {formatAuditAction(tx, entry.action)}
                          </Badge>
                          <span className="font-medium text-muted-foreground">
                            {formatAuditResource(tx, entry.resource_type)}
                          </span>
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
    </WorkspaceBackdrop>
  );
}
