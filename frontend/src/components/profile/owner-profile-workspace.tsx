"use client";

import * as React from "react";
import Image from "next/image";
import { useLocale, useTranslations } from "next-intl";
import {
  ArrowLeft,
  ArrowRight,
  Building2,
  Check,
  CheckCircle2,
  Copy,
  CreditCard,
  Globe,
  KeyRound,
  LogOut,
  Mail,
  MessageSquareText,
  Plus,
  QrCode,
  Shield,
  ShieldCheck,
  Sparkles,
  Users,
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
  fetchAuthMe,
  fetchBranches,
  fetchCurrentOrganization,
  logoutUser,
  setupMfa,
  switchOrganization,
  type AuthMeResponse,
  type BranchData,
  type MfaSetupData,
  type OrganizationData,
} from "@/lib/api";
import { cn } from "@/lib/utils";

function getInitials(name: string): string {
  const parts = name
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  const first = parts[0] ?? "";
  const last = parts[parts.length - 1] ?? "";
  if (!first) return "AC";
  if (parts.length === 1) return first.slice(0, 2).toUpperCase();
  return `${first[0] ?? ""}${last[0] ?? ""}`.toUpperCase();
}

export function OwnerProfileWorkspace() {
  const t = useTranslations("profile");
  const tAuth = useTranslations("auth");
  const tBrand = useTranslations("brand");
  const locale = useLocale();
  const router = useRouter();

  const [authChecked, setAuthChecked] = React.useState(false);
  const [authMe, setAuthMe] = React.useState<AuthMeResponse | null>(null);
  const [org, setOrg] = React.useState<OrganizationData | null>(null);
  const [branches, setBranches] = React.useState<BranchData[]>([]);

  const [mfaSetup, setMfaSetup] = React.useState<MfaSetupData | null>(null);
  const [mfaCode, setMfaCode] = React.useState("");
  const [copiedSecret, setCopiedSecret] = React.useState(false);
  const [copiedCodes, setCopiedCodes] = React.useState(false);

  const [showAddBranch, setShowAddBranch] = React.useState(false);
  const [newBranchName, setNewBranchName] = React.useState("");
  const [newBranchCode, setNewBranchCode] = React.useState("");
  const [newBranchCity, setNewBranchCity] = React.useState("");

  const [notice, setNotice] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [refreshTick, setRefreshTick] = React.useState(0);

  React.useEffect(() => {
    let active = true;
    const controller = new AbortController();

    async function load() {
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
        }
      } catch {
        if (!active) return;
        router.replace("/login");
      }
    }

    void load();
    return () => {
      active = false;
      controller.abort();
    };
  }, [refreshTick, router]);

  const handleLogout = async () => {
    try {
      await logoutUser();
    } finally {
      router.replace("/login");
    }
  };

  const handleSwitchOrg = async (orgId: string) => {
    setError(null);
    setNotice(null);
    try {
      await switchOrganization(orgId);
      setNotice(t("orgSwitched"));
      setRefreshTick((n) => n + 1);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Unable to switch organization.");
    }
  };

  const handleCreateBranch = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await createBranch({
        name: newBranchName.trim(),
        code: newBranchCode.trim().toUpperCase(),
        city: newBranchCity.trim() || undefined,
        table_capacity: 12,
      });
      setNewBranchName("");
      setNewBranchCode("");
      setNewBranchCity("");
      setShowAddBranch(false);
      setNotice(t("branchCreated"));
      setRefreshTick((n) => n + 1);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Unable to create branch.");
    }
  };

  const handleStartMfa = async () => {
    setError(null);
    setNotice(null);
    try {
      const data = await setupMfa();
      setMfaSetup(data);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Unable to start MFA.");
    }
  };

  const handleConfirmMfa = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await confirmMfa(mfaCode.trim());
      setMfaSetup(null);
      setMfaCode("");
      setNotice(t("mfaEnabledNotice"));
      setRefreshTick((n) => n + 1);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Invalid verification code.");
    }
  };

  const handleCopyText = async (text: string, kind: "secret" | "codes") => {
    try {
      await navigator.clipboard.writeText(text);
      if (kind === "secret") {
        setCopiedSecret(true);
        setTimeout(() => setCopiedSecret(false), 2000);
      } else {
        setCopiedCodes(true);
        setTimeout(() => setCopiedCodes(false), 2000);
      }
    } catch {
      // Clipboard unavailable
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

  const activeMembership = authMe.memberships.find(
    (m) => m.organization_id === authMe.active_organization_id
  );
  const securityScore =
    (authMe.user.email_verified ? 50 : 20) + (authMe.user.mfa_enabled ? 50 : 0);
  const initials = getInitials(authMe.user.full_name);

  return (
    <div className="min-h-screen bg-background text-foreground">
      {/* Top Sticky Bar */}
      <header className="sticky top-0 z-30 border-b border-border bg-card/90 px-5 py-3.5 backdrop-blur-md sm:px-8">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Link
              href="/dashboard"
              className="inline-flex items-center gap-1.5 rounded-full border border-border bg-background px-3.5 py-1.5 text-xs font-semibold text-foreground hover:border-brass/60 transition-all"
            >
              <ArrowLeft className="h-3.5 w-3.5 rtl:rotate-180" aria-hidden="true" />
              <span>{t("backDashboard")}</span>
            </Link>
            <span className="hidden sm:inline text-xs font-mono uppercase tracking-[0.18em] text-primary">
              {t("eyebrow")}
            </span>
          </div>

          <div className="flex items-center gap-2">
            <LocaleSwitcher />
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-6 p-5 sm:p-8">
        {/* ============================================================
            CINEMATIC MAHOGANY-GOLD OWNER PROFILE HERO BANNER
        ============================================================ */}
        <section className="relative overflow-hidden rounded-[26px] border border-brass/45 bg-[#1A0A05] text-cream shadow-[0_24px_70px_rgba(26,10,5,0.28)] animate-hero-enter">
          <Image
            src="/images/hero/chapter-4-lounge.jpg"
            alt=""
            fill
            sizes="1200px"
            aria-hidden="true"
            className="object-cover object-center opacity-22 animate-ken-burns"
          />
          <div
            aria-hidden="true"
            className="absolute inset-0 bg-linear-to-r from-[#170803]/97 via-[#2B1208]/90 to-[#130602]/94"
          />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -top-20 end-10 h-64 w-64 rounded-full bg-brass/25 blur-3xl animate-ambient-orb"
          />
          <div
            aria-hidden="true"
            className="relative z-10 h-[2px] w-full bg-linear-to-r from-espresso via-brass-soft to-espresso animate-gold-beam"
          />

          <div className="relative z-10 flex flex-col gap-6 p-6 sm:p-8 lg:flex-row lg:items-center lg:justify-between">
            <div className="flex items-center gap-4 sm:gap-5">
              <div className="flex h-16 w-16 sm:h-20 sm:w-20 shrink-0 items-center justify-center rounded-3xl border-2 border-brass/65 bg-linear-to-br from-brass-soft via-brass to-espresso font-editorial text-2xl sm:text-3xl font-bold text-cream shadow-[0_0_32px_rgba(200,146,76,0.4)]">
                {initials}
              </div>
              <div className="space-y-1.5 min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="outline" className="border-brass/55 bg-brass/15 text-brass-soft">
                    <Sparkles className="me-1 h-3 w-3" aria-hidden="true" />
                    {activeMembership?.role_name ?? t("ownerRoleFallback")}
                  </Badge>
                  {authMe.user.email_verified ? (
                    <span className="inline-flex items-center gap-1 rounded-full border border-sage/50 bg-sage/20 px-2.5 py-0.5 text-[11px] font-medium text-[#7CE0AD]">
                      <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                      {t("emailVerified")}
                    </span>
                  ) : null}
                </div>
                <h1 className="font-editorial text-3xl sm:text-4xl font-semibold text-cream truncate">
                  {authMe.user.full_name}
                </h1>
                <p className="flex items-center gap-2 text-xs sm:text-sm text-cream/75">
                  <Mail className="h-3.5 w-3.5 text-brass-soft shrink-0" aria-hidden="true" />
                  <span className="truncate">{authMe.user.email}</span>
                  {org ? (
                    <>
                      <span className="text-cream/35">·</span>
                      <span className="font-semibold text-brass-soft truncate">{org.name}</span>
                    </>
                  ) : null}
                </p>
              </div>
            </div>

            {/* Account Security Score Gauge */}
            <div className="w-full lg:w-72 rounded-2xl border border-brass/35 bg-black/35 p-4 backdrop-blur-md space-y-2.5">
              <div className="flex items-center justify-between text-xs">
                <span className="inline-flex items-center gap-1.5 font-semibold text-cream">
                  <ShieldCheck className="h-4 w-4 text-brass-soft" aria-hidden="true" />
                  {t("securityScoreTitle")}
                </span>
                <span className="font-mono font-bold text-brass-soft">{securityScore}%</span>
              </div>
              <div className="h-2 w-full overflow-hidden rounded-full bg-white/10">
                <div
                  className="h-full rounded-full bg-linear-to-r from-brass via-brass-soft to-[#7CE0AD] transition-all duration-700"
                  style={{ width: `${securityScore}%` }}
                />
              </div>
              <p className="text-[11px] text-cream/70">
                {authMe.user.mfa_enabled ? t("securityScoreHigh") : t("securityScoreImprove")}
              </p>
            </div>
          </div>
        </section>

        {notice ? (
          <div className="animate-pop-spring rounded-xl border border-sage/40 bg-sage/10 px-4 py-3 text-sm text-sage">
            {notice}
          </div>
        ) : null}
        {error ? (
          <div
            role="alert"
            className="animate-pop-spring rounded-xl border border-terracotta/40 bg-terracotta/10 px-4 py-3 text-sm text-terracotta"
          >
            {error}
          </div>
        ) : null}

        {/* ============================================================
            4 CLEAR, INTERACTIVE OWNER PROFILE & SECURITY CARDS
        ============================================================ */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* CARD 1: IDENTITY & LANGUAGE PREFERENCES */}
          <Card className="lg:col-span-5 animate-hero-enter-delay-1 hover:border-brass/45 transition-all">
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Globe className="h-4 w-4 text-primary" aria-hidden="true" />
                <span>{t("identityTitle")}</span>
              </CardTitle>
              <CardDescription>{t("identitySubtitle")}</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="divide-y divide-border rounded-xl border border-border bg-background text-sm">
                <div className="flex items-center justify-between px-4 py-3">
                  <span className="text-xs text-muted-foreground">{t("fieldName")}</span>
                  <span className="font-semibold text-foreground">{authMe.user.full_name}</span>
                </div>
                <div className="flex items-center justify-between px-4 py-3">
                  <span className="text-xs text-muted-foreground">{t("fieldEmail")}</span>
                  <span className="font-mono text-xs text-foreground">{authMe.user.email}</span>
                </div>
                <div className="flex items-center justify-between px-4 py-3">
                  <span className="text-xs text-muted-foreground">{t("fieldLocale")}</span>
                  <span className="font-mono text-xs uppercase text-primary font-semibold">
                    {locale}
                  </span>
                </div>
                <div className="flex items-center justify-between px-4 py-3">
                  <span className="text-xs text-muted-foreground">{t("fieldAccess")}</span>
                  <Badge variant="sage">
                    {t("permissionsCount", { count: authMe.permissions.length })}
                  </Badge>
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-muted/40 p-3.5">
                <span className="text-xs font-medium text-foreground">{t("switchAppearance")}</span>
                <div className="flex items-center gap-2">
                  <LocaleSwitcher />
                  <ThemeToggle />
                </div>
              </div>
            </CardContent>
          </Card>

          {/* CARD 2: TWO-FACTOR SECURITY CENTER */}
          <Card className="lg:col-span-7 animate-hero-enter-delay-1 hover:border-brass/45 transition-all">
            <CardHeader className="flex-row items-start justify-between gap-3">
              <div>
                <CardTitle className="flex items-center gap-2">
                  <KeyRound className="h-4 w-4 text-primary" aria-hidden="true" />
                  <span>{tAuth("mfa.title")}</span>
                </CardTitle>
                <CardDescription>{t("mfaExplain")}</CardDescription>
              </div>
              <Badge variant={authMe.user.mfa_enabled ? "sage" : "brass"}>
                {authMe.user.mfa_enabled ? tAuth("mfa.enabled") : tAuth("mfa.disabled")}
              </Badge>
            </CardHeader>
            <CardContent className="space-y-4">
              {authMe.user.mfa_enabled ? (
                <div className="flex items-center gap-3 rounded-2xl border border-sage/35 bg-sage/10 p-4">
                  <Shield className="h-8 w-8 shrink-0 text-sage" aria-hidden="true" />
                  <div className="space-y-0.5">
                    <p className="text-sm font-semibold text-foreground">{t("mfaActiveTitle")}</p>
                    <p className="text-xs text-muted-foreground">{t("mfaActiveSub")}</p>
                  </div>
                </div>
              ) : !mfaSetup ? (
                <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-brass/35 bg-brass/8 p-4">
                  <p className="text-xs leading-relaxed text-foreground max-w-md">
                    {t("mfaPrompt")}
                  </p>
                  <Button
                    variant="gold"
                    size="md"
                    onClick={() => void handleStartMfa()}
                    className="btn-sheen"
                  >
                    <ShieldCheck className="h-4 w-4" aria-hidden="true" />
                    <span>{tAuth("mfa.setupBtn")}</span>
                  </Button>
                </div>
              ) : (
                <form
                  onSubmit={handleConfirmMfa}
                  className="animate-hero-enter space-y-4 rounded-2xl border border-brass/40 bg-muted/35 p-4"
                >
                  <div className="space-y-1.5">
                    <div className="flex items-center justify-between">
                      <p className="text-xs font-semibold text-foreground">
                        {tAuth("mfa.secretLabel")}
                      </p>
                      <button
                        type="button"
                        onClick={() => void handleCopyText(mfaSetup.secret, "secret")}
                        className="inline-flex items-center gap-1 text-[11px] font-medium text-primary hover:underline cursor-pointer"
                      >
                        {copiedSecret ? (
                          <Check className="h-3 w-3 text-sage" />
                        ) : (
                          <Copy className="h-3 w-3" />
                        )}
                        <span>{copiedSecret ? t("copied") : t("copy")}</span>
                      </button>
                    </div>
                    <p className="rounded-xl border border-border bg-background px-3 py-2 font-mono text-xs select-all">
                      {mfaSetup.secret}
                    </p>
                  </div>

                  <div className="space-y-1.5">
                    <div className="flex items-center justify-between">
                      <p className="text-xs font-semibold text-foreground">
                        {tAuth("mfa.recoveryLabel")}
                      </p>
                      <button
                        type="button"
                        onClick={() =>
                          void handleCopyText(mfaSetup.recovery_codes.join("\n"), "codes")
                        }
                        className="inline-flex items-center gap-1 text-[11px] font-medium text-primary hover:underline cursor-pointer"
                      >
                        {copiedCodes ? (
                          <Check className="h-3 w-3 text-sage" />
                        ) : (
                          <Copy className="h-3 w-3" />
                        )}
                        <span>{copiedCodes ? t("copied") : t("copyAll")}</span>
                      </button>
                    </div>
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-1.5 font-mono text-[11px]">
                      {mfaSetup.recovery_codes.map((code) => (
                        <span
                          key={code}
                          className="rounded-lg border border-border bg-background px-2.5 py-1.5 text-center"
                        >
                          {code}
                        </span>
                      ))}
                    </div>
                  </div>

                  <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
                    <div className="flex-1">
                      <Input
                        label={tAuth("mfa.codeLabel")}
                        required
                        value={mfaCode}
                        onChange={(e) => setMfaCode(e.target.value)}
                        placeholder="123456"
                      />
                    </div>
                    <Button type="submit" variant="gold" size="md" className="btn-sheen">
                      {tAuth("mfa.confirmBtn")}
                    </Button>
                  </div>
                </form>
              )}
            </CardContent>
          </Card>

          {/* CARD 3: MY CAFÉS & BRANCHES */}
          <Card className="lg:col-span-7 animate-hero-enter-delay-2 hover:border-brass/45 transition-all">
            <CardHeader className="flex-row items-center justify-between gap-3">
              <div>
                <CardTitle className="flex items-center gap-2">
                  <Building2 className="h-4 w-4 text-primary" aria-hidden="true" />
                  <span>{t("venuesTitle")}</span>
                </CardTitle>
                <CardDescription>{t("venuesSubtitle")}</CardDescription>
              </div>
              {authMe.permissions.includes("branches.manage") ? (
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => setShowAddBranch((v) => !v)}
                >
                  <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{t("addBranchBtn")}</span>
                </Button>
              ) : null}
            </CardHeader>
            <CardContent className="space-y-4">
              {authMe.memberships.length > 1 ? (
                <div className="space-y-1.5">
                  <p className="text-xs font-medium text-muted-foreground">{t("switchOrgLabel")}</p>
                  <div className="flex flex-wrap gap-2">
                    {authMe.memberships.map((m) => (
                      <button
                        key={m.organization_id}
                        type="button"
                        onClick={() => void handleSwitchOrg(m.organization_id)}
                        className={cn(
                          "rounded-full border px-3.5 py-1.5 text-xs font-semibold transition-all cursor-pointer",
                          m.organization_id === authMe.active_organization_id
                            ? "border-brass bg-espresso text-cream"
                            : "border-border bg-background text-foreground hover:border-brass/60"
                        )}
                      >
                        {m.organization_name}
                      </button>
                    ))}
                  </div>
                </div>
              ) : null}

              {showAddBranch ? (
                <form
                  onSubmit={handleCreateBranch}
                  className="animate-hero-enter rounded-2xl border border-brass/35 bg-muted/40 p-4 space-y-3"
                >
                  <Input
                    label={t("branchNameLabel")}
                    required
                    value={newBranchName}
                    onChange={(e) => setNewBranchName(e.target.value)}
                    placeholder="Casablanca — Centre"
                  />
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <Input
                      label={t("branchCodeLabel")}
                      required
                      value={newBranchCode}
                      onChange={(e) => setNewBranchCode(e.target.value.toUpperCase())}
                      placeholder="CAS02"
                    />
                    <Input
                      label={t("branchCityLabel")}
                      value={newBranchCity}
                      onChange={(e) => setNewBranchCity(e.target.value)}
                      placeholder="Casablanca"
                    />
                  </div>
                  <Button type="submit" size="sm" variant="primary" className="btn-sheen w-full">
                    {t("saveBranchBtn")}
                  </Button>
                </form>
              ) : null}

              {branches.length === 0 ? (
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-brass/35 bg-brass/10 p-4">
                  <p className="text-xs text-foreground">{t("noBranchesYet")}</p>
                  <Link
                    href="/onboarding"
                    className={buttonVariants({ variant: "gold", size: "sm" })}
                  >
                    <span>{t("openSetup")}</span>
                    <ArrowRight className="h-3.5 w-3.5 rtl:rotate-180" />
                  </Link>
                </div>
              ) : (
                <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  {branches.map((b) => (
                    <div
                      key={b.id}
                      className="flex items-center justify-between rounded-xl border border-border bg-background px-4 py-3 hover:border-brass/45 transition-colors"
                    >
                      <div className="min-w-0">
                        <p className="font-semibold text-sm text-foreground truncate">{b.name}</p>
                        <p className="text-xs text-muted-foreground truncate">
                          {b.code} {b.city ? `· ${b.city}` : ""}
                        </p>
                      </div>
                      <Badge variant={b.is_primary ? "brass" : "sage"}>
                        {b.is_primary ? t("primaryBadge") : t("activeBadge")}
                      </Badge>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          {/* CARD 4: QUICK SHORTCUTS & SECURE SESSION */}
          <Card className="lg:col-span-5 animate-hero-enter-delay-2 hover:border-brass/45 transition-all">
            <CardHeader>
              <CardTitle>{t("shortcutsTitle")}</CardTitle>
              <CardDescription>{t("shortcutsSubtitle")}</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid grid-cols-1 gap-2">
                {(
                  [
                    { href: "/operations", icon: QrCode, label: t("shortcutMenu") },
                    { href: "/employees", icon: Users, label: t("shortcutTeam") },
                    { href: "/assistant", icon: MessageSquareText, label: t("shortcutAdvisor") },
                    { href: "/billing", icon: CreditCard, label: t("shortcutBilling") },
                  ] as const
                ).map((item) => {
                  const Icon = item.icon;
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      className="group flex items-center justify-between rounded-xl border border-border bg-background px-4 py-2.5 text-xs font-semibold text-foreground hover:border-brass/60 hover:bg-muted/45 transition-all"
                    >
                      <span className="flex items-center gap-2.5">
                        <Icon className="h-4 w-4 text-primary" aria-hidden="true" />
                        <span>{item.label}</span>
                      </span>
                      <ArrowRight
                        className="h-3.5 w-3.5 text-muted-foreground transition-transform group-hover:translate-x-0.5 rtl:rotate-180 rtl:group-hover:-translate-x-0.5"
                        aria-hidden="true"
                      />
                    </Link>
                  );
                })}
              </div>

              <div className="pt-2 border-t border-border">
                <Button
                  variant="secondary"
                  size="md"
                  onClick={() => void handleLogout()}
                  className="w-full justify-center text-terracotta hover:bg-terracotta/10"
                >
                  <LogOut className="h-4 w-4" aria-hidden="true" />
                  <span>{tAuth("logout")}</span>
                </Button>
              </div>
            </CardContent>
          </Card>
        </div>
      </main>
    </div>
  );
}
