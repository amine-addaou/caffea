"use client";

import * as React from "react";
import Image from "next/image";
import { useLocale, useTranslations } from "next-intl";
import {
  ArrowRight,
  Check,
  CheckCircle2,
  Eye,
  EyeOff,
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

export function RegisterView() {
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
      }
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err.detail);
      } else {
        setError("Unable to reach the authentication service.");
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
      setError(err instanceof ApiClientError ? err.detail : "Verification failed.");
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
      setError(err instanceof ApiClientError ? err.detail : "Unable to resend verification code.");
    }
  };

  const stepItems = [
    { num: 1, label: t("steps.account") },
    { num: 2, label: t("steps.verify") },
    { num: 3, label: t("steps.ready") },
  ] as const;

  return (
    <div className="grid min-h-screen grid-cols-1 lg:grid-cols-12 bg-background text-foreground">
      {/* Cinematic Animated Mahogany Espresso Showcase Panel */}
      <div className="relative hidden lg:flex lg:col-span-5 flex-col justify-between overflow-hidden bg-espresso p-10 text-cream">
        <Image
          src="/images/hero/chapter-2-espresso.jpg"
          alt=""
          fill
          priority
          sizes="45vw"
          className="animate-ken-burns object-cover object-center opacity-80 rtl:-scale-x-100"
        />
        <div className="absolute inset-0 bg-linear-to-t from-[#120704]/96 via-[#2A0E06]/70 to-[#140804]/80" />

        <div className="relative z-10">
          <Link href="/" className="inline-flex">
            <BrandLogo size="md" title={tBrand("name")} onDark />
          </Link>
        </div>

        {/* Live Animated Stepper & Security Highlights */}
        <div className="relative z-10 space-y-6">
          <Badge variant="outline" className="border-brass/55 bg-brass/12 text-brass-soft">
            <ShieldCheck className="me-1.5 h-3.5 w-3.5" aria-hidden="true" />
            {t("trustBadge")}
          </Badge>

          <div className="space-y-2.5">
            <h2 className="font-editorial text-4xl font-semibold leading-tight text-cream">
              {t("title")}
            </h2>
            <p className="text-sm leading-relaxed text-cream/80">{t("subtitle")}</p>
          </div>

          {/* 3-Step Visual Progress Tracker */}
          <div className="rounded-2xl border border-cream/15 bg-black/35 p-4 backdrop-blur-xl space-y-3">
            {stepItems.map((s) => {
              const done = activeStep > s.num;
              const current = activeStep === s.num;
              return (
                <div
                  key={s.num}
                  className={cn(
                    "flex items-center gap-3 rounded-xl px-3 py-2 text-xs transition-all duration-300",
                    current
                      ? "bg-brass/20 text-cream font-semibold border border-brass/40"
                      : done
                        ? "text-sage font-medium"
                        : "text-cream/55"
                  )}
                >
                  <span
                    className={cn(
                      "inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full font-mono text-[11px] transition-all",
                      done
                        ? "bg-sage text-white"
                        : current
                          ? "bg-brass text-obsidian font-bold"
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

      {/* Interactive Registration Form Column */}
      <div className="flex flex-col justify-between lg:col-span-7 p-6 sm:p-10">
        <div className="flex items-center justify-between gap-3">
          <Link href="/" className="lg:hidden">
            <BrandLogo size="sm" title={tBrand("name")} />
          </Link>
          <div className="ms-auto flex items-center gap-2">
            <LocaleSwitcher />
            <ThemeToggle />
          </div>
        </div>

        <div className="mx-auto w-full max-w-xl py-6 space-y-6 animate-hero-enter">
          <div className="space-y-2">
            <p className="text-xs font-mono tracking-[0.2em] uppercase text-primary">
              {t("eyebrow")}
            </p>
            <h1 className="font-editorial text-4xl font-semibold tracking-tight">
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
              className="animate-hero-enter rounded-xl border border-terracotta/40 bg-terracotta/10 px-4 py-3 text-sm text-terracotta"
            >
              {error}
            </div>
          ) : null}

          {info ? (
            <div className="animate-hero-enter rounded-xl border border-sage/40 bg-sage/10 px-4 py-3 text-sm text-sage">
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

              {/* Password Field + Strength Meter + Live Rules */}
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
                    aria-label={showPassword ? "Hide password" : "Show password"}
                    className="absolute end-3 top-[34px] text-muted-foreground hover:text-foreground cursor-pointer transition-colors"
                  >
                    {showPassword ? (
                      <EyeOff className="h-4 w-4" aria-hidden="true" />
                    ) : (
                      <Eye className="h-4 w-4" aria-hidden="true" />
                    )}
                  </button>
                </div>

                {password.length > 0 ? (
                  <div className="space-y-2 rounded-xl border border-border bg-muted/35 p-3 animate-hero-enter">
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
                              ? "bg-sage/15 text-sage"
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
                    aria-label={showConfirmPassword ? "Hide password" : "Show password"}
                    className="absolute end-3 top-[34px] text-muted-foreground hover:text-foreground cursor-pointer transition-colors"
                  >
                    {showConfirmPassword ? (
                      <EyeOff className="h-4 w-4" aria-hidden="true" />
                    ) : (
                      <Eye className="h-4 w-4" aria-hidden="true" />
                    )}
                  </button>
                </div>
                {passwordsMismatch ? (
                  <p className="text-xs font-medium text-terracotta">
                    {t("passwordMismatchError")}
                  </p>
                ) : passwordsMatch ? (
                  <p className="inline-flex items-center gap-1 text-xs font-medium text-sage">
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
                    className="h-10 w-full rounded-xl border border-border bg-background px-3 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-brass"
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
                    className="h-10 w-full rounded-xl border border-border bg-background px-3 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-brass"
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
              <label className="flex items-start gap-3 rounded-xl border border-border bg-muted/25 p-3.5 text-xs leading-relaxed text-muted-foreground cursor-pointer">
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
                className="btn-sheen w-full shadow-md"
              >
                <span>{t("submit")}</span>
                <ArrowRight className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />
              </Button>
            </form>
          ) : !verified ? (
            <form
              onSubmit={handleVerify}
              className="animate-hero-enter space-y-5 rounded-2xl border border-brass/35 bg-card p-6 shadow-md"
            >
              <div className="flex items-center gap-3 text-primary">
                <span className="inline-flex h-11 w-11 items-center justify-center rounded-2xl bg-brass/15">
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

                <Button type="submit" variant="gold" size="lg" disabled={loading} className="btn-sheen">
                  <span>{t("verifySubmit")}</span>
                  <ArrowRight className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />
                </Button>
              </div>
            </form>
          ) : (
            <div className="animate-hero-enter rounded-2xl border border-sage/40 bg-sage/10 p-6 space-y-5">
              <div className="flex items-center gap-3 text-sage">
                <span className="inline-flex h-11 w-11 items-center justify-center rounded-full bg-sage text-white shadow-md">
                  <CheckCircle2 className="h-6 w-6" aria-hidden="true" />
                </span>
                <div>
                  <p className="font-semibold text-foreground">{t("verifiedContinue")}</p>
                  <p className="text-xs text-muted-foreground">{t("verifiedSubtitle")}</p>
                </div>
              </div>
              <Button
                variant="primary"
                size="lg"
                className="btn-sheen w-full"
                onClick={() => router.push("/login")}
              >
                <Sparkles className="h-4 w-4" aria-hidden="true" />
                <span>{tAuth("loginLink")}</span>
              </Button>
            </div>
          )}

          <p className="text-center text-sm text-muted-foreground">
            {t("haveAccount")}{" "}
            <Link href="/login" className="font-semibold text-primary hover:underline">
              {tAuth("loginLink")}
            </Link>
          </p>
        </div>

        <div className="text-center text-xs text-muted-foreground">
          © 2026 {tBrand("name")}
        </div>
      </div>
    </div>
  );
}
