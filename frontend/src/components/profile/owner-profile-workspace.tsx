"use client";

import * as React from "react";
import Image from "next/image";
import { useLocale, useTranslations } from "next-intl";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Building2,
  Check,
  CheckCircle2,
  Clock,
  Copy,
  CreditCard,
  Eye,
  FileBarChart2,
  Globe,
  ImagePlus,
  KeyRound,
  Laptop,
  Lock,
  LogOut,
  Mail,
  MessageSquareText,
  Plus,
  QrCode,
  Send,
  Shield,
  ShieldCheck,
  Sparkles,
  Trash2,
  Users,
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
  changeMyPassword,
  confirmMfa,
  createBranch,
  deleteMyAccount,
  fetchActiveSessions,
  fetchAuthMe,
  fetchBranches,
  fetchCurrentOrganization,
  fetchDailyReportPreview,
  logoutUser,
  revokeActiveSession,
  sendDailyReportEmailNow,
  setupMfa,
  switchOrganization,
  updateCurrentOrganization,
  updateMyProfile,
  type ActiveSessionData,
  type AuthMeResponse,
  type BranchData,
  type DailyCafeReportData,
  type MfaSetupData,
  type OpeningHoursMap,
  type OrganizationData,
} from "@/lib/api";
import { apiErrorText, labelText } from "@/lib/ui-text";
import { cn } from "@/lib/utils";

const WEEK_DAYS: ReadonlyArray<{ key: string; label: string }> = [
  { key: "mon", label: "monday" },
  { key: "tue", label: "tuesday" },
  { key: "wed", label: "wednesday" },
  { key: "thu", label: "thursday" },
  { key: "fri", label: "friday" },
  { key: "sat", label: "saturday" },
  { key: "sun", label: "sunday" },
];

const DEFAULT_HOURS: OpeningHoursMap = {
  mon: { open: "07:00", close: "23:00", closed: false },
  tue: { open: "07:00", close: "23:00", closed: false },
  wed: { open: "07:00", close: "23:00", closed: false },
  thu: { open: "07:00", close: "23:00", closed: false },
  fri: { open: "07:00", close: "23:00", closed: false },
  sat: { open: "08:00", close: "23:30", closed: false },
  sun: { open: "08:00", close: "23:00", closed: false },
};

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

async function compressLogoToDataUrl(file: File): Promise<string> {
  if (!["image/png", "image/jpeg", "image/webp"].includes(file.type)) {
    throw new Error("acceptedFormatsOnlyPngJpegOr");
  }
  return new Promise((resolve, reject) => {
    const img = new window.Image();
    const url = URL.createObjectURL(file);
    img.onload = () => {
      try {
        const maxDim = 320;
        const scale = Math.min(1, maxDim / Math.max(img.width, img.height));
        const w = Math.max(64, Math.round(img.width * scale));
        const h = Math.max(64, Math.round(img.height * scale));
        const canvas = document.createElement("canvas");
        canvas.width = w;
        canvas.height = h;
        const ctx = canvas.getContext("2d");
        if (!ctx) {
          URL.revokeObjectURL(url);
          reject(new Error("Canvas indisponible."));
          return;
        }
        ctx.drawImage(img, 0, 0, w, h);
        const out = canvas.toDataURL("image/webp", 0.88);
        URL.revokeObjectURL(url);
        resolve(out.startsWith("data:image/webp") ? out : canvas.toDataURL("image/png"));
      } catch (err) {
        URL.revokeObjectURL(url);
        reject(err);
      }
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("thisImageCannotBeRead"));
    };
    img.src = url;
  });
}

export function OwnerProfileWorkspace() {
  const tx = useTranslations("ui");
  const t = useTranslations("profile");
  const tAuth = useTranslations("auth");
  const tBrand = useTranslations("brand");
  const locale = useLocale();
  const router = useRouter();

  const [authChecked, setAuthChecked] = React.useState(false);
  const [authMe, setAuthMe] = React.useState<AuthMeResponse | null>(null);
  const [org, setOrg] = React.useState<OrganizationData | null>(null);
  const [branches, setBranches] = React.useState<BranchData[]>([]);
  const [sessions, setSessions] = React.useState<ActiveSessionData[]>([]);

  // Editable personal profile
  const [profName, setProfName] = React.useState("");
  const [profPhone, setProfPhone] = React.useState("");
  const [savingProfile, setSavingProfile] = React.useState(false);

  // Editable cafe identity, logo & daily report settings
  const [cafeName, setCafeName] = React.useState("");
  const [cafeCity, setCafeCity] = React.useState("");
  const [cafeDesc, setCafeDesc] = React.useState("");
  const [cafePhone, setCafePhone] = React.useState("");
  const [cafeLogoUrl, setCafeLogoUrl] = React.useState<string | null>(null);
  const [hours, setHours] = React.useState<OpeningHoursMap>(DEFAULT_HOURS);
  const [dailyEnabled, setDailyEnabled] = React.useState(true);
  const [dailyEmail, setDailyEmail] = React.useState("");
  const [dailyTelegramEnabled, setDailyTelegramEnabled] = React.useState(true);
  const [dailyTelegramChatId, setDailyTelegramChatId] = React.useState("");
  const [ownerTelegramUsername, setOwnerTelegramUsername] = React.useState("");
  const [savingOrg, setSavingOrg] = React.useState(false);

  // Daily report preview & dispatch
  const [dailyPreview, setDailyPreview] = React.useState<DailyCafeReportData | null>(null);
  const [loadingReport, setLoadingReport] = React.useState(false);
  const [sendingReport, setSendingReport] = React.useState(false);

  // Password change
  const [curPass, setCurPass] = React.useState("");
  const [newPass, setNewPass] = React.useState("");
  const [confPass, setConfPass] = React.useState("");
  const [changingPass, setChangingPass] = React.useState(false);

  // MFA
  const [mfaSetup, setMfaSetup] = React.useState<MfaSetupData | null>(null);
  const [mfaCode, setMfaCode] = React.useState("");
  const [copiedSecret, setCopiedSecret] = React.useState(false);
  const [copiedCodes, setCopiedCodes] = React.useState(false);

  // Branches
  const [showAddBranch, setShowAddBranch] = React.useState(false);
  const [newBranchName, setNewBranchName] = React.useState("");
  const [newBranchCode, setNewBranchCode] = React.useState("");
  const [newBranchCity, setNewBranchCity] = React.useState("");

  // Delete Account Modal
  const [deleteOpen, setDeleteOpen] = React.useState(false);
  const [deletePass, setDeletePass] = React.useState("");
  const [deletePhrase, setDeletePhrase] = React.useState("");
  const [deleteMfa, setDeleteMfa] = React.useState("");
  const [deleting, setDeleting] = React.useState(false);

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
        setProfName(me.user.full_name);
        setProfPhone(me.user.phone_number ?? "");

        const sessList = await fetchActiveSessions(controller.signal).catch(() => []);
        if (!active) return;
        setSessions(sessList);

        if (me.active_organization_id) {
          const [orgData, branchList] = await Promise.all([
            fetchCurrentOrganization(controller.signal),
            fetchBranches(controller.signal),
          ]);
          if (!active) return;
          setOrg(orgData);
          setBranches(branchList);
          setCafeName(orgData.name);
          setCafeCity(orgData.city ?? "");
          setCafeDesc(orgData.description ?? "");
          setCafePhone(orgData.contact_phone ?? "");
          setCafeLogoUrl(orgData.logo_data_url ?? null);
          setHours(
            orgData.opening_hours && Object.keys(orgData.opening_hours).length > 0
              ? { ...DEFAULT_HOURS, ...orgData.opening_hours }
              : DEFAULT_HOURS
          );
          setDailyEnabled(orgData.daily_report_enabled ?? true);
          setDailyEmail(orgData.daily_report_email ?? me.user.email);
          setDailyTelegramEnabled(orgData.daily_report_telegram_enabled ?? true);
          setDailyTelegramChatId(orgData.daily_report_telegram_chat_id ?? "");
          setOwnerTelegramUsername(orgData.owner_telegram_username ?? "");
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

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setSavingProfile(true);
    try {
      await updateMyProfile({
        full_name: profName.trim(),
        phone_number: profPhone.trim() || null,
      });
      setNotice(tx("yourPersonalDetailsWereSaved"));
      setRefreshTick((n) => n + 1);
    } catch (err) {
      setError(apiErrorText(err, tx, tx("yourProfileCouldNotBeUpdated")));
    } finally {
      setSavingProfile(false);
    }
  };

  const handleLogoFile = async (file: File | undefined) => {
    if (!file) return;
    setError(null);
    setNotice(null);
    try {
      const dataUrl = await compressLogoToDataUrl(file);
      setCafeLogoUrl(dataUrl);
      await updateCurrentOrganization({ logo_data_url: dataUrl });
      setNotice(tx("cafeLogoSavedItNowShows"));
      setRefreshTick((n) => n + 1);
    } catch (err) {
      setError(err instanceof Error ? labelText(tx, err.message) : tx("thisLogoCouldNotBeSaved"));
    }
  };

  const handleSaveCafeIdentity = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setSavingOrg(true);
    try {
      await updateCurrentOrganization({
        name: cafeName.trim(),
        city: cafeCity.trim() || null,
        description: cafeDesc.trim() || null,
        contact_phone: cafePhone.trim() || null,
        logo_data_url: cafeLogoUrl,
      });
      setNotice(tx("cafeDetailsUpdatedEverywhere"));
      setRefreshTick((n) => n + 1);
    } catch (err) {
      setError(apiErrorText(err, tx, tx("updateFailed")));
    } finally {
      setSavingOrg(false);
    }
  };

  const handleSaveOpeningHours = async () => {
    setError(null);
    setNotice(null);
    setSavingOrg(true);
    try {
      await updateCurrentOrganization({ opening_hours: hours });
      setNotice(
        tx("openingHoursSavedAiCamerasCustomer")
      );
      setRefreshTick((n) => n + 1);
    } catch (err) {
      setError(apiErrorText(err, tx, tx("theHoursCouldNotBeSaved")));
    } finally {
      setSavingOrg(false);
    }
  };

  const handleSaveDailyReportPrefs = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setSavingOrg(true);
    try {
      await updateCurrentOrganization({
        daily_report_enabled: dailyEnabled,
        daily_report_email: dailyEmail.trim() || null,
        daily_report_telegram_enabled: dailyTelegramEnabled,
        daily_report_telegram_chat_id: dailyTelegramChatId.trim() || null,
        owner_telegram_username: ownerTelegramUsername.trim().replace(/^@+/, "") || null,
      });
      setNotice(tx("dailyReportEmailSettingsSaved"));
      setRefreshTick((n) => n + 1);
    } catch (err) {
      setError(apiErrorText(err, tx, tx("couldNotSave")));
    } finally {
      setSavingOrg(false);
    }
  };

  const handlePreviewDailyReport = async () => {
    setError(null);
    setLoadingReport(true);
    try {
      const rep = await fetchDailyReportPreview();
      setDailyPreview(rep);
    } catch (err) {
      setError(apiErrorText(err, tx, tx("thePreviewCouldNotBeLoaded")));
    } finally {
      setLoadingReport(false);
    }
  };

  const handleSendDailyReportNow = async () => {
    setError(null);
    setNotice(null);
    setSendingReport(true);
    try {
      const rep = await sendDailyReportEmailNow();
      setDailyPreview(rep);
      const emailPart =
        rep.email_delivery_status === "sent"
          ? tx("dailyReportSentByEmailTo", { v0: rep.recipient_email ?? "" })
          : tx("dailyReportCreatedForStatus", { v0: rep.recipient_email ?? "", v1: rep.email_delivery_status ?? "ok" });
      const tgPart =
        rep.telegram_delivery_status === "sent" ? ` · ${tx("dailyReportTelegramSentBadge")}` : "";
      setNotice(`${emailPart}${tgPart}`);
    } catch (err) {
      setError(apiErrorText(err, tx, tx("theReportCouldNotBeSent")));
    } finally {
      setSendingReport(false);
    }
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setChangingPass(true);
    try {
      const res = await changeMyPassword({
        current_password: curPass,
        new_password: newPass,
        confirm_new_password: confPass,
        revoke_other_sessions: true,
      });
      setCurPass("");
      setNewPass("");
      setConfPass("");
      setNotice(
        tx("passwordChangedOtherSessionSSigned", { v0: res.other_sessions_revoked })
      );
      setRefreshTick((n) => n + 1);
    } catch (err) {
      setError(
        apiErrorText(err, tx, tx("thePasswordCouldNotBeChanged"))
      );
    } finally {
      setChangingPass(false);
    }
  };

  const handleRevokeSession = async (sessionId: string) => {
    setError(null);
    try {
      await revokeActiveSession(sessionId);
      setNotice(tx("sessionClosed"));
      setRefreshTick((n) => n + 1);
    } catch (err) {
      setError(apiErrorText(err, tx, tx("thisSessionCouldNotBeClosed")));
    }
  };

  const handleConfirmDeleteAccount = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setDeleting(true);
    try {
      await deleteMyAccount({
        confirm_password: deletePass,
        confirmation_phrase: deletePhrase,
        mfa_code: deleteMfa.trim() || undefined,
      });
      router.replace("/login");
    } catch (err) {
      setError(
        apiErrorText(err, tx, tx("theAccountCouldNotBeDeleted"))
      );
      setDeleting(false);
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
      setError(apiErrorText(err, tx, tx("unableToSwitchOrganization")));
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
      setError(apiErrorText(err, tx, tx("unableToCreateBranch")));
    }
  };

  const handleStartMfa = async () => {
    setError(null);
    setNotice(null);
    try {
      const data = await setupMfa();
      setMfaSetup(data);
    } catch (err) {
      setError(apiErrorText(err, tx, tx("unableToStartMfa")));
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
      setError(apiErrorText(err, tx, tx("invalidVerificationCode")));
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
  const canManageOrg = authMe.permissions.includes("org.settings.manage");
  const canReadReports = authMe.permissions.includes("reports.operational.read");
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
        {/* CINEMATIC MAHOGANY-GOLD OWNER PROFILE HERO BANNER */}
        <section className="relative overflow-hidden rounded-[26px] border border-brass/45 bg-[#1A0A05] text-cream shadow-[0_24px_70px_rgba(26,10,5,0.28)] animate-hero-enter">
          <Image
            src="/images/hero/chapter-4-lounge.jpg"
            alt=""
            fill
            sizes="1200px"
            aria-hidden="true"
            className="object-cover object-center opacity-45 animate-ken-burns"
          />
          <div
            aria-hidden="true"
            className="absolute inset-0 bg-linear-to-r from-[#140703]/92 via-[#240F07]/78 to-[#130602]/75"
          />
          <div
            aria-hidden="true"
            className="relative z-10 h-[2px] w-full bg-linear-to-r from-espresso via-brass-soft to-espresso animate-gold-beam"
          />

          <div className="relative z-10 flex flex-col gap-6 p-6 sm:p-8 lg:flex-row lg:items-center lg:justify-between">
            <div className="flex items-center gap-4 sm:gap-5">
              {cafeLogoUrl ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={cafeLogoUrl}
                  alt={org?.name ?? tx("cafeLogo")}
                  className="h-16 w-16 sm:h-20 sm:w-20 shrink-0 rounded-3xl border-2 border-brass/65 bg-white/10 object-cover shadow-[0_0_32px_rgba(200,146,76,0.4)]"
                />
              ) : (
                <div className="flex h-16 w-16 sm:h-20 sm:w-20 shrink-0 items-center justify-center rounded-3xl border-2 border-brass/65 bg-linear-to-br from-brass-soft via-brass to-espresso font-editorial text-2xl sm:text-3xl font-bold text-cream shadow-[0_0_32px_rgba(200,146,76,0.4)]">
                  {initials}
                </div>
              )}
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
                <p className="flex flex-wrap items-center gap-2 text-xs sm:text-sm text-cream/75">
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

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* CARD 1: PERSONAL PROFILE (EDITABLE) */}
          <Card className="lg:col-span-5 hover:border-brass/45 transition-all">
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Globe className="h-4 w-4 text-primary" aria-hidden="true" />
                <span>{t("identityTitle")}</span>
              </CardTitle>
              <CardDescription>{t("identitySubtitle")}</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <form onSubmit={handleSaveProfile} className="space-y-3">
                <Input
                  label={tx("fullName2")}
                  required
                  value={profName}
                  onChange={(e) => setProfName(e.target.value)}
                />
                <Input
                  label={tx("personalPhoneWhatsapp212")}
                  placeholder="+212 6 00 00 00 00"
                  value={profPhone}
                  onChange={(e) => setProfPhone(e.target.value)}
                />
                <div className="flex items-center justify-between rounded-xl border border-border bg-muted/35 px-3.5 py-2.5 text-xs">
                  <span className="text-muted-foreground">{tx("emailLanguage")}{locale.toUpperCase()})</span>
                  <span className="font-mono text-foreground">{authMe.user.email}</span>
                </div>
                <Button
                  type="submit"
                  variant="primary"
                  size="sm"
                  disabled={savingProfile}
                  className="w-full"
                >
                  {savingProfile ? tx("saving") : tx("saveMyDetails")}
                </Button>
              </form>

              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-muted/40 p-3.5">
                <span className="text-xs font-medium text-foreground">{t("switchAppearance")}</span>
                <div className="flex items-center gap-2">
                  <LocaleSwitcher />
                  <ThemeToggle />
                </div>
              </div>
            </CardContent>
          </Card>

          {/* CARD 2: CAFÉ LOGO & BRANDING (SYNCED WITH MENU & EMAILS) */}
          {org && canManageOrg ? (
            <Card className="lg:col-span-7 hover:border-brass/45 transition-all">
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <ImagePlus className="h-4 w-4 text-primary" aria-hidden="true" />
                  <span>{tx("cafeDetailsLogo")}</span>
                </CardTitle>
                <CardDescription>
                  {tx("yourLogoShowsAutomaticallyOnThe")}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="flex flex-wrap items-center gap-4 rounded-2xl border border-brass/35 bg-muted/30 p-4">
                  {cafeLogoUrl ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={cafeLogoUrl}
                      alt={org.name}
                      className="h-16 w-16 rounded-2xl border border-border bg-white object-cover shadow-xs"
                    />
                  ) : (
                    <div className="flex h-16 w-16 items-center justify-center rounded-2xl border border-dashed border-brass/60 bg-background text-muted-foreground">
                      <ImagePlus className="h-6 w-6" />
                    </div>
                  )}
                  <div className="flex-1 min-w-[200px] space-y-2">
                    <p className="text-xs font-semibold text-foreground">{tx("officialCafeLogo")}</p>
                    <p className="text-[11px] text-muted-foreground">
                      {tx("pngJpegOrWebpOptimisedAutomatically")}
                    </p>
                    <div className="flex flex-wrap gap-2">
                      <label
                        className={cn(
                          buttonVariants({ variant: "gold", size: "sm" }),
                          "cursor-pointer"
                        )}
                      >
                        <ImagePlus className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>{cafeLogoUrl ? tx("changeLogo") : tx("addALogo")}</span>
                        <input
                          type="file"
                          accept="image/png,image/jpeg,image/webp"
                          className="hidden"
                          onChange={(e) => {
                            void handleLogoFile(e.target.files?.[0]);
                            e.target.value = "";
                          }}
                        />
                      </label>
                      {cafeLogoUrl ? (
                        <Button
                          type="button"
                          size="sm"
                          variant="ghost"
                          onClick={() => {
                            setCafeLogoUrl(null);
                            void updateCurrentOrganization({ logo_data_url: "" }).then(() => {
                              setNotice(tx("logoRemoved"));
                              setRefreshTick((n) => n + 1);
                            });
                          }}
                        >
                          {tx("remove")}
                        </Button>
                      ) : null}
                    </div>
                  </div>
                </div>

                <form onSubmit={handleSaveCafeIdentity} className="space-y-3">
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <Input
                      label={tx("cafeName")}
                      required
                      value={cafeName}
                      onChange={(e) => setCafeName(e.target.value)}
                    />
                    <Input
                      label={tx("city")}
                      value={cafeCity}
                      onChange={(e) => setCafeCity(e.target.value)}
                    />
                  </div>
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <Input
                      label={tx("cafePhone")}
                      placeholder="+212 5..."
                      value={cafePhone}
                      onChange={(e) => setCafePhone(e.target.value)}
                    />
                    <Input
                      label={tx("descriptionShownOnTheCustomerMenu")}
                      placeholder={tx("houseRoastHandmadePastries")}
                      value={cafeDesc}
                      onChange={(e) => setCafeDesc(e.target.value)}
                    />
                  </div>
                  <Button type="submit" variant="primary" size="sm" disabled={savingOrg}>
                    {savingOrg ? tx("saving") : tx("saveCafeDetails")}
                  </Button>
                </form>
              </CardContent>
            </Card>
          ) : null}

          {/* CARD 3: CAFÉ OPENING & CLOSING HOURS (DRIVES AI, CAMERAS, MENU & CRON) */}
          {org && canManageOrg ? (
            <Card className="lg:col-span-7 hover:border-brass/45 transition-all">
              <CardHeader className="flex-row flex-wrap items-center justify-between gap-3">
                <div>
                  <CardTitle className="flex items-center gap-2">
                    <Clock className="h-4 w-4 text-primary" aria-hidden="true" />
                    <span>{tx("cafeOpeningClosingHours")}</span>
                  </CardTitle>
                  <CardDescription>
                    {tx("theAiYourCamerasTheQr")}
                  </CardDescription>
                </div>
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  onClick={() => {
                    const mon = hours.mon ?? { open: "07:00", close: "23:00", closed: false };
                    const next: OpeningHoursMap = {};
                    for (const d of WEEK_DAYS) {
                      next[d.key] = { ...mon };
                    }
                    setHours(next);
                  }}
                >
                  {tx("applyMondayToTheWholeWeek")}
                </Button>
              </CardHeader>
              <CardContent className="space-y-3">
                <div className="space-y-2">
                  {WEEK_DAYS.map((day) => {
                    const entry = hours[day.key] ?? { open: "07:00", close: "23:00", closed: false };
                    return (
                      <div
                        key={day.key}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-background px-3.5 py-2 text-xs"
                      >
                        <div className="flex items-center gap-3 min-w-[120px]">
                          <label className="flex cursor-pointer items-center gap-2 font-semibold text-foreground">
                            <input
                              type="checkbox"
                              checked={!entry.closed}
                              onChange={(e) =>
                                setHours((prev) => ({
                                  ...prev,
                                  [day.key]: { ...entry, closed: !e.target.checked },
                                }))
                              }
                            />
                            <span>{tx(day.label)}</span>
                          </label>
                        </div>
                        {entry.closed ? (
                          <Badge variant="outline">{tx("closed")}</Badge>
                        ) : (
                          <div className="flex items-center gap-2">
                            <input
                              type="time"
                              aria-label={tx("opening", { v0: tx(day.label) })}
                              value={entry.open}
                              onChange={(e) =>
                                setHours((prev) => ({
                                  ...prev,
                                  [day.key]: { ...entry, open: e.target.value },
                                }))
                              }
                              className="h-8 rounded-lg border border-border bg-card px-2 font-mono text-xs"
                            />
                            <span className="text-muted-foreground">→</span>
                            <input
                              type="time"
                              aria-label={tx("closing", { v0: tx(day.label) })}
                              value={entry.close}
                              onChange={(e) =>
                                setHours((prev) => ({
                                  ...prev,
                                  [day.key]: { ...entry, close: e.target.value },
                                }))
                              }
                              className="h-8 rounded-lg border border-border bg-card px-2 font-mono text-xs"
                            />
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
                <Button
                  type="button"
                  variant="gold"
                  size="sm"
                  disabled={savingOrg}
                  onClick={() => void handleSaveOpeningHours()}
                  className="w-full"
                >
                  {savingOrg ? tx("saving") : tx("saveOpeningHours")}
                </Button>
              </CardContent>
            </Card>
          ) : null}

          {/* CARD 4: END-OF-DAY DETAILED EMAIL REPORT */}
          {org && canReadReports ? (
            <Card className="lg:col-span-5 hover:border-brass/45 transition-all">
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <FileBarChart2 className="h-4 w-4 text-primary" aria-hidden="true" />
                  <span>{tx("dailyReportByEmail")}</span>
                </CardTitle>
                <CardDescription>
                  {tx("receivedAutomaticallyAtClosingTimeSales")}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <form onSubmit={handleSaveDailyReportPrefs} className="space-y-3">
                  <label className="flex cursor-pointer items-center gap-2.5 rounded-xl border border-sage/35 bg-sage/8 p-3 text-xs font-medium text-foreground">
                    <input
                      type="checkbox"
                      checked={dailyEnabled}
                      onChange={(e) => setDailyEnabled(e.target.checked)}
                    />
                    <span>{tx("sendAutomaticallyEveryEveningAtClosing")}</span>
                  </label>
                  <Input
                    label={tx("emailThatReceivesTheReport")}
                    type="email"
                    value={dailyEmail}
                    onChange={(e) => setDailyEmail(e.target.value)}
                    placeholder={authMe.user.email}
                  />
                  <label className="flex cursor-pointer items-center gap-2.5 rounded-xl border border-brass/35 bg-brass/8 p-3 text-xs font-medium text-foreground">
                    <input
                      type="checkbox"
                      checked={dailyTelegramEnabled}
                      onChange={(e) => setDailyTelegramEnabled(e.target.checked)}
                    />
                    <span>{tx("sendDailySynthesisOnTelegram")}</span>
                  </label>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    <Input
                      label={tx("telegramChatIdManagerGroup")}
                      value={dailyTelegramChatId}
                      onChange={(e) => setDailyTelegramChatId(e.target.value)}
                      placeholder="123456789"
                    />
                    <Input
                      label={tx("telegramUsernameOptional")}
                      value={ownerTelegramUsername}
                      onChange={(e) => setOwnerTelegramUsername(e.target.value)}
                      placeholder="@responsable_cafe"
                    />
                  </div>
                  <p className="text-[11px] text-muted-foreground">
                    {tx("telegramSynthesisHint")}
                  </p>
                  {canManageOrg ? (
                    <Button type="submit" size="sm" variant="secondary" disabled={savingOrg} className="w-full">
                      {tx("saveSendingSettings")}
                    </Button>
                  ) : null}
                </form>

                <div className="flex flex-wrap gap-2 border-t border-border pt-3">
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    disabled={loadingReport}
                    onClick={() => void handlePreviewDailyReport()}
                    className="flex-1"
                  >
                    <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{loadingReport ? tx("loading") : tx("todaySPreview")}</span>
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="gold"
                    disabled={sendingReport}
                    onClick={() => void handleSendDailyReportNow()}
                    className="flex-1"
                  >
                    <Send className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{sendingReport ? tx("sending") : tx("sendNow")}</span>
                  </Button>
                </div>

                {dailyPreview ? (
                  <div className="space-y-2.5 rounded-2xl border border-brass/40 bg-muted/30 p-3.5 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-foreground">
                        {tx("reportOf")} {dailyPreview.report_date}
                      </span>
                      <Badge variant="brass">
                        {dailyPreview.total_revenue} {dailyPreview.currency}
                      </Badge>
                    </div>
                    <div className="grid grid-cols-2 gap-2 text-[11px]">
                      <div className="rounded-lg bg-background p-2">
                        {tx("orders2")} <strong>{dailyPreview.orders_count}</strong> (QR{" "}
                        {dailyPreview.qr_orders_count})
                      </div>
                      <div className="rounded-lg bg-background p-2">
                        {tx("traffic")} <strong>{dailyPreview.people_entries_today}</strong> {tx("entries")}
                      </div>
                      <div className="rounded-lg bg-background p-2">
                        {tx("team2")} <strong>{dailyPreview.staff_on_time}/{dailyPreview.shifts_scheduled}</strong>{" "}
                        {tx("onTime")}
                      </div>
                      <div className="rounded-lg bg-background p-2">
                        {tx("lowStock3")} <strong>{dailyPreview.low_stock_count}</strong>
                      </div>
                    </div>
                    {dailyPreview.recommendations_fr.length > 0 ? (
                      <ul className="list-disc pl-4 space-y-1 text-[11px] text-muted-foreground">
                        {dailyPreview.recommendations_fr.slice(0, 3).map((rec, i) => (
                          <li key={i}>{rec}</li>
                        ))}
                      </ul>
                    ) : null}
                  </div>
                ) : null}
              </CardContent>
            </Card>
          ) : null}

          {/* CARD 5: CHANGE PASSWORD */}
          <Card className="lg:col-span-5 hover:border-brass/45 transition-all">
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Lock className="h-4 w-4 text-primary" aria-hidden="true" />
                <span>{tx("changePassword")}</span>
              </CardTitle>
              <CardDescription>
                {tx("atLeast10CharactersOtherConnected")}
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleChangePassword} className="space-y-3">
                <Input
                  label={tx("currentPassword")}
                  type="password"
                  required
                  value={curPass}
                  onChange={(e) => setCurPass(e.target.value)}
                />
                <Input
                  label={tx("newPassword10Characters")}
                  type="password"
                  required
                  minLength={10}
                  value={newPass}
                  onChange={(e) => setNewPass(e.target.value)}
                />
                <Input
                  label={tx("confirmTheNewPassword")}
                  type="password"
                  required
                  minLength={10}
                  value={confPass}
                  onChange={(e) => setConfPass(e.target.value)}
                />
                <Button
                  type="submit"
                  variant="primary"
                  size="sm"
                  disabled={changingPass}
                  className="w-full"
                >
                  {changingPass ? tx("updating") : tx("updatePassword")}
                </Button>
              </form>
            </CardContent>
          </Card>

          {/* CARD 6: TWO-FACTOR SECURITY CENTER & ACTIVE DEVICES */}
          <Card className="lg:col-span-7 hover:border-brass/45 transition-all">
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
            <CardContent className="space-y-5">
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

              {/* Active Connected Devices */}
              {sessions.length > 0 ? (
                <div className="space-y-2 border-t border-border pt-4">
                  <p className="flex items-center gap-1.5 text-xs font-semibold text-foreground">
                    <Laptop className="h-3.5 w-3.5 text-primary" />
                    <span>{tx("connectedDevices")}{sessions.length})</span>
                  </p>
                  <div className="space-y-1.5">
                    {sessions.slice(0, 5).map((s) => (
                      <div
                        key={s.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-background px-3 py-2 text-xs"
                      >
                        <div className="min-w-0">
                          <p className="truncate font-medium text-foreground">
                            {s.user_agent ? s.user_agent.slice(0, 62) : tx("webBrowser")}
                          </p>
                          <p className="font-mono text-[10px] text-muted-foreground">
                            {s.ip_address ?? tx("ipHidden")} ·{" "}
                            {new Date(s.created_at).toLocaleString()}
                          </p>
                        </div>
                        {s.is_current ? (
                          <Badge variant="sage">{tx("thisSession")}</Badge>
                        ) : (
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => void handleRevokeSession(s.id)}
                          >
                            {tx("signOut")}
                          </Button>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              ) : null}
            </CardContent>
          </Card>

          {/* CARD 7: MY CAFÉS & BRANCHES */}
          <Card className="lg:col-span-7 hover:border-brass/45 transition-all">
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

          {/* CARD 8: SHORTCUTS, LOGOUT & DANGER ZONE (DELETE ACCOUNT) */}
          <Card className="lg:col-span-5 hover:border-brass/45 transition-all">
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

              <div className="pt-2 border-t border-border space-y-2.5">
                <Button
                  variant="secondary"
                  size="md"
                  onClick={() => void handleLogout()}
                  className="w-full justify-center text-foreground"
                >
                  <LogOut className="h-4 w-4" aria-hidden="true" />
                  <span>{tAuth("logout")}</span>
                </Button>

                <div className="rounded-2xl border border-terracotta/40 bg-terracotta/8 p-3.5 space-y-2">
                  <div className="flex items-center gap-2 text-xs font-semibold text-terracotta">
                    <AlertTriangle className="h-4 w-4" />
                    <span>{tx("dangerZoneDeleteAccount")}</span>
                  </div>
                  <p className="text-[11px] text-muted-foreground">
                    {tx("permanentlyTurnsOffYourAccountCloses")}
                  </p>
                  <Button
                    type="button"
                    variant="destructive"
                    size="sm"
                    onClick={() => setDeleteOpen(true)}
                    className="w-full"
                  >
                    <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{tx("deleteMyAccount")}</span>
                  </Button>
                </div>
              </div>
            </CardContent>
          </Card>
        </div>
      </main>

      {/* SECURE ACCOUNT DELETION MODAL */}
      {deleteOpen ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-obsidian/70 p-4 backdrop-blur-sm"
          role="dialog"
          aria-modal="true"
          aria-label={tx("deleteMyAccount")}
        >
          <Card className="w-full max-w-md border-terracotta/55 shadow-2xl">
            <CardHeader className="flex-row items-start justify-between gap-2">
              <div className="space-y-1">
                <CardTitle className="flex items-center gap-2 text-terracotta">
                  <AlertTriangle className="h-5 w-5" />
                  <span>{tx("permanentlyDeleteMyAccount")}</span>
                </CardTitle>
                <CardDescription>
                  {tx("thisCannotBeUndoneAllYour")}
                </CardDescription>
              </div>
              <Button variant="ghost" size="icon" onClick={() => setDeleteOpen(false)}>
                <X className="h-4 w-4" />
              </Button>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleConfirmDeleteAccount} className="space-y-3.5">
                <Input
                  label={tx("confirmYourPassword")}
                  type="password"
                  required
                  value={deletePass}
                  onChange={(e) => setDeletePass(e.target.value)}
                />
                {authMe.user.mfa_enabled ? (
                  <Input
                    label={tx("mfaCode6Digits")}
                    required
                    value={deleteMfa}
                    onChange={(e) => setDeleteMfa(e.target.value)}
                    placeholder="123456"
                  />
                ) : null}
                <Input
                  label={tx("typeSupprimerToConfirm")}
                  required
                  value={deletePhrase}
                  onChange={(e) => setDeletePhrase(e.target.value)}
                  placeholder="SUPPRIMER"
                />
                <div className="flex justify-end gap-2 pt-2">
                  <Button type="button" variant="secondary" onClick={() => setDeleteOpen(false)}>
                    {tx("cancel")}
                  </Button>
                  <Button
                    type="submit"
                    variant="destructive"
                    disabled={
                      deleting || deletePhrase.trim().toUpperCase() !== "SUPPRIMER" || !deletePass
                    }
                  >
                    <Trash2 className="h-4 w-4" />
                    <span>{deleting ? tx("deleting") : tx("confirmDeletion")}</span>
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>
        </div>
      ) : null}
    </div>
  );
}
