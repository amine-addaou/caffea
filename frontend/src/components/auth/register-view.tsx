"use client";

import * as React from "react";
import Image from "next/image";
import { useLocale, useTranslations } from "next-intl";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  CheckCircle2,
  Eye,
  EyeOff,
  Globe,
  Lock,
  MailCheck,
  RefreshCw,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { Link, useRouter } from "@/i18n/navigation";
import { Badge } from "@/components/ui/badge";
import { BrandLogo } from "@/components/ui/brand-logo";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { LocaleSwitcher } from "@/components/ui/locale-switcher";
import { ThemeToggle } from "@/components/ui/theme-provider";
import {
  ApiClientError,
  registerOwner,
  resendVerificationEmail,
  verifyEmailToken,
  type RegisterResponse,
} from "@/lib/api";
import { apiErrorText } from "@/lib/ui-text";
import type { AppLocale } from "@/i18n/routing";
import { cn } from "@/lib/utils";

const COUNTRIES: ReadonlyArray<{ code: string; label: string; tz: string }> = [
  { code: "MA", label: "Maroc (MA)", tz: "Africa/Casablanca" },
  { code: "FR", label: "France (FR)", tz: "Europe/Paris" },
  { code: "BE", label: "Belgique (BE)", tz: "Europe/Brussels" },
  { code: "CH", label: "Suisse (CH)", tz: "Europe/Zurich" },
  { code: "ES", label: "Espagne (ES)", tz: "Europe/Madrid" },
  { code: "AE", label: "Émirats Arabes Unis (AE)", tz: "Asia/Dubai" },
  { code: "SA", label: "Arabie Saoudite (SA)", tz: "Asia/Riyadh" },
  { code: "CA", label: "Canada (CA)", tz: "America/Toronto" },
  { code: "GB", label: "United Kingdom (GB)", tz: "Europe/London" },
  { code: "US", label: "United States (US)", tz: "America/New_York" },
];

const TIMEZONES: readonly string[] = [
  "Africa/Casablanca",
  "Europe/Paris",
  "Europe/Brussels",
  "Europe/Zurich",
  "Europe/Madrid",
  "Europe/London",
  "Asia/Dubai",
  "Asia/Riyadh",
  "America/Toronto",
  "America/New_York",
];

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

export function RegisterView() {
  const tx = useTranslations("ui");
  const t = useTranslations("auth.register");
  const tAuth = useTranslations("auth");
  const tBrand = useTranslations("brand");
  const locale = useLocale() as AppLocale;
  const router = useRouter();

  const [fullName, setFullName] = React.useState("");
  const [email, setEmail] = React.useState("");
  const [phone, setPhone] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [confirmPassword, setConfirmPassword] = React.useState("");
  const [showPassword, setShowPassword] = React.useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = React.useState(false);
  const [country, setCountry] = React.useState("MA");
  const [timezone, setTimezone] = React.useState("Africa/Casablanca");
  const [acceptedTerms, setAcceptedTerms] = React.useState(false);
  const [honeypot, setHoneypot] = React.useState("");

  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [emailAlreadyExists, setEmailAlreadyExists] = React.useState(false);
  const [info, setInfo] = React.useState<string | null>(null);

  const [registered, setRegistered] = React.useState<RegisterResponse | null>(null);
  const [verificationToken, setVerificationToken] = React.useState("");
  const [verified, setVerified] = React.useState(false);
  const [resendCooldown, setResendCooldown] = React.useState(0);

  React.useEffect(() => {
    if (resendCooldown <= 0) return;
    const timer = window.setInterval(() => {
      setResendCooldown((s) => (s > 0 ? s - 1 : 0));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [resendCooldown]);

  const pwRules = {
    length: password.length >= 10,
    upper: /[A-Z]/.test(password),
    lower: /[a-z]/.test(password),
    digit: /\d/.test(password),
    special: /[^A-Za-z0-9]/.test(password),
  };
  const passedCount = Object.values(pwRules).filter(Boolean).length;
  const allRulesValid = passedCount === 5;
  const passwordsMatch = confirmPassword.length > 0 && password === confirmPassword;
  const passwordsMismatch = confirmPassword.length > 0 && password !== confirmPassword;

  // Live form readiness percentage (drives synchronized progress bar across both panels!)
  const completionChecks = [
    fullName.trim().length >= 2,
    email.includes("@") && email.includes("."),
    allRulesValid,
    passwordsMatch,
    acceptedTerms,
  ];
  const completionPct = verified
    ? 100
    : registered
      ? 85
      : Math.round((completionChecks.filter(Boolean).length / completionChecks.length) * 75);

  const strengthLabel =
    passedCount <= 2
      ? t("strength.weak")
      : passedCount === 3
        ? t("strength.fair")
        : passedCount === 4
          ? t("strength.good")
          : t("strength.strong");

  const activeStep: 1 | 2 | 3 = verified ? 3 : registered ? 2 : 1;

  const handleCountryChange = (nextCode: string) => {
    setCountry(nextCode);
    const matched = COUNTRIES.find((c) => c.code === nextCode);
    if (matched) setTimezone(matched.tz);
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setEmailAlreadyExists(false);
    setInfo(null);

    if (!allRulesValid) {
      setError(t("passwordHint"));
      return;
    }
    if (password !== confirmPassword) {
      setError(t("passwordMismatchError"));
      return;
    }
    if (!acceptedTerms) {
      setError(t("termsRequiredError"));
      return;
    }

    setLoading(true);
    try {
      const res = await registerOwner({
        full_name: fullName.trim(),
        email: email.trim(),
        phone_number: phone.trim() || undefined,
        password,
        password_confirm: confirmPassword,
        preferred_ui_locale: locale,
        preferred_ai_locale: locale,
        country,
        timezone,
        website: honeypot || undefined,
      });
      setRegistered(res);
      setResendCooldown(30);
      if (res.dev_verification_token) {
        setVerificationToken(res.dev_verification_token);
      } else if (res.email_delivery_status === "sent") {
        setInfo(t("emailSentSuccess"));
      } else if (res.email_delivery_status === "not_configured" || res.email_delivery_status === "failed") {
        setInfo(t("emailNotConfigured"));
      }
    } catch (err) {
      if (err instanceof ApiClientError) {
        if (err.code === "email_already_registered") {
          setEmailAlreadyExists(true);
          setError(
            locale === "en"
              ? "A verified account already uses this email address. Please sign in instead."
              : locale === "ar" || locale === "ary"
                ? "هذا البريد الإلكتروني مسجّل ومؤكّد بالفعل. يمكنك تسجيل الدخول مباشرة."
                : tx("aVerifiedAccountAlreadyExistsWith")
          );
        } else {
          setError(err.detail);
        }
      } else {
        setError(tx("unableToReachTheAuthenticationService"));
      }
    } finally {
      setLoading(false);
    }
  };

  const handleVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfo(null);
    setLoading(true);
    try {
      await verifyEmailToken(verificationToken.trim());
      setVerified(true);
    } catch (err) {
      setError(apiErrorText(err, tx, tx("verificationFailed")));
    } finally {
      setLoading(false);
    }
  };

  const handleResendCode = async () => {
    if (!registered || resendCooldown > 0) return;
    setError(null);
    setInfo(null);
    try {
      const res = await resendVerificationEmail(registered.email);
      setResendCooldown(45);
      setInfo(t("codeResentSuccess"));
      if (res.dev_verification_token) {
        setVerificationToken(res.dev_verification_token);
      }
    } catch (err) {
      setError(apiErrorText(err, tx, tx("unableToResendVerificationCode")));
    }
  };

  const stepItems = [
    { num: 1, label: t("steps.account") },
    { num: 2, label: t("steps.verify") },
    { num: 3, label: t("steps.ready") },
  ] as const;

  const initials = getInitials(fullName);

  return (
    <div className="grid min-h-screen grid-cols-1 lg:grid-cols-12 bg-background text-foreground">
      {/* ============================================================
          LEFT: CINEMATIC ANIMATED MAHOGANY ESPRESSO PANEL + LIVE CARD
      ============================================================ */}
      <div className="relative hidden lg:flex lg:col-span-5 flex-col justify-between overflow-hidden bg-[#1A0A05] p-10 text-cream">
        <Image
          src="/images/hero/chapter-2-espresso.jpg"
          alt=""
          fill
          priority
          sizes="45vw"
          className="animate-ken-burns object-cover object-center opacity-75 rtl:-scale-x-100"
        />
        <div className="absolute inset-0 bg-linear-to-t from-[#120603]/97 via-[#2A0E06]/72 to-[#140804]/82" />

        {/* Ambient Synchronized Golden Glow Orbs */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -top-24 -start-24 h-80 w-80 rounded-full bg-brass/25 blur-3xl animate-ambient-orb"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -bottom-24 -end-16 h-80 w-80 rounded-full bg-espresso/60 blur-3xl animate-ambient-orb-reverse"
        />
        {/* Animated Gold Seam along Edge */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-y-0 end-0 w-[2px] bg-linear-to-b from-transparent via-brass-soft/80 to-transparent animate-gold-beam"
        />

        <div className="relative z-10 flex items-center justify-between gap-3">
          <Link href="/" className="inline-flex">
            <BrandLogo size="md" title={tBrand("name")} onDark />
          </Link>
        </div>

        {/* Interactive Live Owner Space Preview + Stepper */}
        <div className="relative z-10 space-y-5">
          <Badge variant="outline" className="border-brass/55 bg-brass/15 text-brass-soft">
            <ShieldCheck className="me-1.5 h-3.5 w-3.5" aria-hidden="true" />
            {t("trustBadge")}
          </Badge>

          <div className="space-y-2">
            <h2 className="font-editorial text-4xl font-semibold leading-tight text-cream">
              {t("title")}
            </h2>
            <p className="text-sm leading-relaxed text-cream/80">{t("subtitle")}</p>
          </div>

          {/* LIVE REACTIVE OWNER MEMBERSHIP CARD */}
          <div className="group rounded-2xl border border-brass/45 bg-linear-to-br from-white/[0.09] via-brass/10 to-black/45 p-4 backdrop-blur-xl shadow-[0_18px_48px_rgba(0,0,0,0.45)] transition-all duration-500 hover:border-brass-soft/80">
            <div className="flex items-center justify-between gap-2 pb-3 border-b border-cream/12">
              <span className="inline-flex items-center gap-1.5 text-[10px] font-mono uppercase tracking-[0.18em] text-brass-soft">
                <Sparkles className="h-3 w-3 animate-pulse" aria-hidden="true" />
                {t("liveCardEyebrow")}
              </span>
              <span className="inline-flex items-center gap-1 rounded-full bg-black/40 border border-brass/35 px-2 py-0.5 font-mono text-[10px] text-brass-soft">
                <Globe className="h-2.5 w-2.5" aria-hidden="true" />
                {country}
              </span>
            </div>

            <div className="flex items-center gap-3.5 py-3">
              <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl border border-brass/60 bg-linear-to-br from-brass-soft to-espresso font-editorial text-lg font-bold text-cream shadow-[0_0_20px_rgba(200,146,76,0.35)] transition-transform duration-300 group-hover:scale-105">
                {initials}
              </div>
              <div className="min-w-0 flex-1">
                <p className="truncate font-editorial text-xl font-semibold text-cream">
                  {fullName.trim() || t("liveCardPlaceholderName")}
                </p>
                <p className="truncate text-xs text-cream/70">
                  {email.trim() || t("liveCardPlaceholderEmail")}
                </p>
              </div>
            </div>

            <div className="space-y-1.5 pt-1">
              <div className="flex items-center justify-between text-[10px] font-mono text-cream/70">
                <span>{t("liveCardProgress")}</span>
                <span className="font-semibold text-brass-soft">{completionPct}%</span>
              </div>
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-black/45">
                <div
                  className="h-full rounded-full bg-linear-to-r from-brass via-brass-soft to-[#7CE0AD] transition-all duration-500 ease-out"
                  style={{ width: `${Math.max(8, completionPct)}%` }}
                />
              </div>
            </div>
          </div>

          {/* 3-Step Visual Progress Tracker */}
          <div className="rounded-2xl border border-cream/15 bg-black/35 p-3.5 backdrop-blur-xl space-y-2">
            {stepItems.map((s) => {
              const done = activeStep > s.num;
              const current = activeStep === s.num;
              return (
                <div
                  key={s.num}
                  className={cn(
                    "flex items-center gap-3 rounded-xl px-3 py-2 text-xs transition-all duration-300",
                    current
                      ? "bg-brass/20 text-cream font-semibold border border-brass/45 shadow-xs"
                      : done
                        ? "text-[#7CE0AD] font-medium"
                        : "text-cream/55"
                  )}
                >
                  <span
                    className={cn(
                      "inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full font-mono text-[11px] transition-all",
                      done
                        ? "bg-sage text-white animate-pop-spring"
                        : current
                          ? "bg-brass text-obsidian font-bold animate-pulse-ring"
                          : "border border-cream/25 text-cream/65"
                    )}
                  >
                    {done ? <Check className="h-3.5 w-3.5" /> : `0${s.num}`}
                  </span>
                  <span>{s.label}</span>
                </div>
              );
            })}
          </div>
        </div>

        <div className="relative z-10 flex items-center gap-2 text-xs text-cream/65">
          <Lock className="h-3.5 w-3.5 text-brass-soft" aria-hidden="true" />
          <span>{t("securityFooter")}</span>
        </div>
      </div>

      {/* ============================================================
          RIGHT: SYNCHRONIZED AMBIENT PORCELAIN STUDIO FORM
      ============================================================ */}
      <div className="relative flex flex-col justify-between overflow-hidden lg:col-span-7 p-5 sm:p-8 lg:p-10 bg-linear-to-br from-background via-background to-muted/55">
        {/* Soft Synchronized Ambient Warm Orbs */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -top-28 end-0 h-96 w-96 rounded-full bg-brass/12 blur-3xl animate-ambient-orb"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute bottom-0 -start-24 h-80 w-80 rounded-full bg-espresso/8 blur-3xl animate-ambient-orb-reverse"
        />

        {/* Top Navigation Row */}
        <div className="relative z-10 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <Link href="/" className="lg:hidden">
              <BrandLogo size="sm" title={tBrand("name")} />
            </Link>
            <Link
              href="/"
              className="hidden lg:inline-flex items-center gap-1.5 rounded-full border border-border bg-card/85 px-3.5 py-1.5 text-xs font-medium text-muted-foreground hover:text-foreground hover:border-brass/50 backdrop-blur-sm transition-all"
            >
              <ArrowLeft className="h-3.5 w-3.5 rtl:rotate-180" aria-hidden="true" />
              <span>{tAuth("backHome")}</span>
            </Link>
          </div>
          <div className="flex items-center gap-2">
            <LocaleSwitcher />
            <ThemeToggle />
          </div>
        </div>

        {/* Elevated Frosted Porcelain Form Card */}
        <div className="relative z-10 mx-auto my-6 w-full max-w-xl animate-hero-enter">
          <div className="overflow-hidden rounded-[26px] border border-brass/25 bg-card/95 backdrop-blur-md shadow-[0_24px_70px_rgba(74,25,12,0.09)]">
            {/* Synchronized Animated Top Progress Rail */}
            <div className="h-1 w-full bg-muted">
              <div
                className="h-full bg-linear-to-r from-espresso via-brass to-sage transition-all duration-500 ease-out"
                style={{ width: `${Math.max(10, completionPct)}%` }}
              />
            </div>

            <div className="p-6 sm:p-8 space-y-6">
              <div className="space-y-1.5">
                <p className="text-[11px] font-mono tracking-[0.2em] uppercase text-primary">
                  {t("eyebrow")}
                </p>
                <h1 className="font-editorial text-3xl sm:text-4xl font-semibold tracking-tight text-foreground">
                  {verified ? t("verifiedTitle") : registered ? t("verifyTitle") : t("title")}
                </h1>
                <p className="text-sm text-muted-foreground">
                  {verified
                    ? t("verifiedSubtitle")
                    : registered
                      ? `${t("verifyBody")} (${registered.email})`
                      : t("subtitle")}
                </p>
              </div>

              {error ? (
                <div
                  role="alert"
                  className="animate-pop-spring rounded-xl border border-terracotta/40 bg-terracotta/10 px-4 py-3 text-sm text-terracotta space-y-2.5"
                >
                  <p>{error}</p>
                  {emailAlreadyExists ? (
                    <div className="flex flex-wrap gap-2">
                      <Link
                        href="/login"
                        className="inline-flex items-center gap-1.5 rounded-lg bg-espresso px-3 py-1.5 text-xs font-semibold text-cream hover:opacity-90"
                      >
                        <span>{t("signInLink")}</span>
                        <ArrowRight className="h-3.5 w-3.5 rtl:rotate-180" aria-hidden="true" />
                      </Link>
                    </div>
                  ) : null}
                </div>
              ) : null}

              {info ? (
                <div className="animate-pop-spring rounded-xl border border-sage/40 bg-sage/10 px-4 py-3 text-sm text-sage">
                  {info}
                </div>
              ) : null}

              {!registered ? (
                <form onSubmit={handleRegister} className="space-y-4">
                  {/* Hidden Anti-Bot Honeypot */}
                  <div className="hidden" aria-hidden="true">
                    <input
                      type="text"
                      name="website"
                      tabIndex={-1}
                      autoComplete="off"
                      value={honeypot}
                      onChange={(e) => setHoneypot(e.target.value)}
                    />
                  </div>

                  <Input
                    label={t("fullName")}
                    required
                    autoComplete="name"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Karim Mansouri"
                  />

                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                    <Input
                      label={t("email")}
                      type="email"
                      required
                      autoComplete="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="contact@moncafe.ma"
                    />
                    <Input
                      label={t("phone")}
                      type="tel"
                      autoComplete="tel"
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                      placeholder="+212 6 00 00 00 00"
                    />
                  </div>

                  {/* Password Field + Strength Meter + Live Animated Rules */}
                  <div className="space-y-2.5">
                    <div className="relative">
                      <Input
                        label={t("password")}
                        type={showPassword ? "text" : "password"}
                        required
                        minLength={10}
                        autoComplete="new-password"
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        className="pe-11"
                      />
                      <button
                        type="button"
                        onClick={() => setShowPassword((v) => !v)}
                        aria-label={showPassword ? tx("hidePassword") : tx("showPassword")}
                        className="absolute end-3 top-[34px] text-muted-foreground hover:text-primary cursor-pointer transition-colors"
                      >
                        {showPassword ? (
                          <EyeOff className="h-4 w-4" aria-hidden="true" />
                        ) : (
                          <Eye className="h-4 w-4" aria-hidden="true" />
                        )}
                      </button>
                    </div>

                    {password.length > 0 ? (
                      <div className="space-y-2 rounded-xl border border-brass/25 bg-muted/45 p-3 animate-hero-enter">
                        <div className="flex items-center justify-between text-[11px] font-semibold">
                          <span className="text-muted-foreground">{t("strengthLabel")}</span>
                          <span
                            className={cn(
                              passedCount <= 2
                                ? "text-terracotta"
                                : passedCount <= 4
                                  ? "text-brass"
                                  : "text-sage"
                            )}
                          >
                            {strengthLabel}
                          </span>
                        </div>
                        <div className="grid grid-cols-5 gap-1.5">
                          {[1, 2, 3, 4, 5].map((bar) => (
                            <div
                              key={bar}
                              className={cn(
                                "h-1.5 rounded-full transition-all duration-300",
                                passedCount >= bar
                                  ? passedCount <= 2
                                    ? "bg-terracotta"
                                    : passedCount <= 4
                                      ? "bg-brass"
                                      : "bg-sage"
                                  : "bg-border"
                              )}
                            />
                          ))}
                        </div>
                        <div className="flex flex-wrap gap-1.5 pt-0.5">
                          {(
                            [
                              { ok: pwRules.length, label: t("rules.length") },
                              { ok: pwRules.upper, label: t("rules.upper") },
                              { ok: pwRules.lower, label: t("rules.lower") },
                              { ok: pwRules.digit, label: t("rules.digit") },
                              { ok: pwRules.special, label: t("rules.special") },
                            ] as const
                          ).map((r) => (
                            <span
                              key={r.label}
                              className={cn(
                                "inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[10px] font-medium transition-all duration-200",
                                r.ok
                                  ? "bg-sage/18 text-sage animate-pop-spring"
                                  : "bg-background text-muted-foreground border border-border"
                              )}
                            >
                              {r.ok ? <Check className="h-2.5 w-2.5" /> : null}
                              {r.label}
                            </span>
                          ))}
                        </div>
                      </div>
                    ) : null}
                  </div>

                  {/* Confirm Password Field + Live Match Feedback */}
                  <div className="space-y-1.5">
                    <div className="relative">
                      <Input
                        label={t("confirmPassword")}
                        type={showConfirmPassword ? "text" : "password"}
                        required
                        minLength={10}
                        autoComplete="new-password"
                        value={confirmPassword}
                        onChange={(e) => setConfirmPassword(e.target.value)}
                        className={cn(
                          "pe-11",
                          passwordsMismatch
                            ? "border-terracotta focus-visible:ring-terracotta"
                            : passwordsMatch
                              ? "border-sage focus-visible:ring-sage"
                              : ""
                        )}
                      />
                      <button
                        type="button"
                        onClick={() => setShowConfirmPassword((v) => !v)}
                        aria-label={showConfirmPassword ? tx("hidePassword") : tx("showPassword")}
                        className="absolute end-3 top-[34px] text-muted-foreground hover:text-primary cursor-pointer transition-colors"
                      >
                        {showConfirmPassword ? (
                          <EyeOff className="h-4 w-4" aria-hidden="true" />
                        ) : (
                          <Eye className="h-4 w-4" aria-hidden="true" />
                        )}
                      </button>
                    </div>
                    {passwordsMismatch ? (
                      <p className="text-xs font-medium text-terracotta animate-pop-spring">
                        {t("passwordMismatchError")}
                      </p>
                    ) : passwordsMatch ? (
                      <p className="inline-flex items-center gap-1 text-xs font-medium text-sage animate-pop-spring">
                        <Check className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>{t("passwordsMatchLabel")}</span>
                      </p>
                    ) : null}
                  </div>

                  {/* Country & Timezone Dropdowns */}
                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                    <div className="space-y-1.5">
                      <label
                        htmlFor="register-country"
                        className="block text-xs font-medium text-foreground"
                      >
                        {t("country")}
                      </label>
                      <select
                        id="register-country"
                        value={country}
                        onChange={(e) => handleCountryChange(e.target.value)}
                        className="h-10 w-full rounded-xl border border-border bg-background px-3 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-brass transition-shadow"
                      >
                        {COUNTRIES.map((c) => (
                          <option key={c.code} value={c.code}>
                            {c.label}
                          </option>
                        ))}
                      </select>
                    </div>

                    <div className="space-y-1.5">
                      <label
                        htmlFor="register-timezone"
                        className="block text-xs font-medium text-foreground"
                      >
                        {t("timezone")}
                      </label>
                      <select
                        id="register-timezone"
                        value={timezone}
                        onChange={(e) => setTimezone(e.target.value)}
                        className="h-10 w-full rounded-xl border border-border bg-background px-3 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-brass transition-shadow"
                      >
                        {TIMEZONES.map((tz) => (
                          <option key={tz} value={tz}>
                            {tz}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>

                  {/* Mandatory Terms & Privacy Consent */}
                  <label className="flex items-start gap-3 rounded-xl border border-border bg-muted/35 p-3.5 text-xs leading-relaxed text-muted-foreground hover:border-brass/45 transition-colors cursor-pointer">
                    <input
                      type="checkbox"
                      checked={acceptedTerms}
                      onChange={(e) => setAcceptedTerms(e.target.checked)}
                      className="mt-0.5 h-4 w-4 shrink-0 accent-brass cursor-pointer"
                    />
                    <span>{t("termsLabel")}</span>
                  </label>

                  <Button
                    type="submit"
                    variant="primary"
                    size="lg"
                    disabled={loading}
                    className="btn-sheen w-full shadow-[0_12px_30px_rgba(74,25,12,0.22)] hover:-translate-y-0.5 transition-transform"
                  >
                    <span>{t("submit")}</span>
                    <ArrowRight className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />
                  </Button>
                </form>
              ) : !verified ? (
                <form
                  onSubmit={handleVerify}
                  className="animate-hero-enter space-y-5 rounded-2xl border border-brass/35 bg-muted/30 p-5"
                >
                  <div className="flex items-center gap-3 text-primary">
                    <span className="inline-flex h-11 w-11 items-center justify-center rounded-2xl bg-brass/18 animate-pulse-ring">
                      <MailCheck className="h-5 w-5" aria-hidden="true" />
                    </span>
                    <div>
                      <p className="text-sm font-semibold text-foreground">{registered.email}</p>
                      <p className="text-xs text-muted-foreground">{t("verifyHint")}</p>
                    </div>
                  </div>

                  <Input
                    label={t("verifyTokenLabel")}
                    required
                    value={verificationToken}
                    onChange={(e) => setVerificationToken(e.target.value)}
                  />

                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <button
                      type="button"
                      disabled={resendCooldown > 0}
                      onClick={() => void handleResendCode()}
                      className="inline-flex items-center gap-1.5 text-xs font-medium text-primary hover:underline disabled:opacity-50 cursor-pointer"
                    >
                      <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>
                        {resendCooldown > 0
                          ? `${t("resendCode")} (${resendCooldown}s)`
                          : t("resendCode")}
                      </span>
                    </button>

                    <Button
                      type="submit"
                      variant="gold"
                      size="lg"
                      disabled={loading}
                      className="btn-sheen"
                    >
                      <span>{t("verifySubmit")}</span>
                      <ArrowRight className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />
                    </Button>
                  </div>
                </form>
              ) : (
                <div className="animate-pop-spring rounded-2xl border border-sage/40 bg-sage/10 p-6 space-y-5">
                  <div className="flex items-center gap-3 text-sage">
                    <span className="inline-flex h-12 w-12 items-center justify-center rounded-full bg-sage text-white shadow-md">
                      <CheckCircle2 className="h-6 w-6" aria-hidden="true" />
                    </span>
                    <div>
                      <p className="font-semibold text-foreground">{t("verifiedContinue")}</p>
                      <p className="text-xs text-muted-foreground">{t("verifiedSubtitle")}</p>
                    </div>
                  </div>
                  <Button
                    variant="gold"
                    size="lg"
                    className="btn-sheen w-full"
                    onClick={() => router.push("/login")}
                  >
                    <Sparkles className="h-4 w-4" aria-hidden="true" />
                    <span>{tAuth("loginLink")}</span>
                  </Button>
                </div>
              )}

              <p className="text-center text-sm text-muted-foreground pt-1">
                {t("haveAccount")}{" "}
                <Link href="/login" className="font-semibold text-primary hover:underline">
                  {tAuth("loginLink")}
                </Link>
              </p>
            </div>
          </div>
        </div>

        <div className="relative z-10 text-center text-xs text-muted-foreground">
          © 2026 {tBrand("name")}
        </div>
      </div>
    </div>
  );
}
