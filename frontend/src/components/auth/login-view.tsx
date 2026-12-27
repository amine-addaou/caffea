"use client";

import * as React from "react";
import Image from "next/image";
import { useTranslations } from "next-intl";
import {
  ArrowLeft,
  ArrowRight,
  BarChart3,
  Boxes,
  Eye,
  EyeOff,
  KeyRound,
  Lock,
  QrCode,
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
  confirmPasswordReset,
  fetchAuthMe,
  loginUser,
  requestPasswordReset,
} from "@/lib/api";
import { cn } from "@/lib/utils";

const HIGHLIGHT_ICONS = [BarChart3, Boxes, QrCode] as const;

export function LoginView() {
  const t = useTranslations("auth.login");
  const tAuth = useTranslations("auth");
  const tBrand = useTranslations("brand");
  const router = useRouter();

  const [mode, setMode] = React.useState<"login" | "reset">("login");
  const [email, setEmail] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [showPassword, setShowPassword] = React.useState(false);
  const [showNewPassword, setShowNewPassword] = React.useState(false);
  const [mfaRequired, setMfaRequired] = React.useState(false);
  const [mfaCode, setMfaCode] = React.useState("");

  const [resetRequested, setResetRequested] = React.useState(false);
  const [resetToken, setResetToken] = React.useState("");
  const [newPassword, setNewPassword] = React.useState("");

  const [activeSlide, setActiveSlide] = React.useState(0);
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [info, setInfo] = React.useState<string | null>(null);

  React.useEffect(() => {
    const timer = window.setInterval(() => {
      setActiveSlide((prev) => (prev + 1) % 3);
    }, 4500);
    return () => window.clearInterval(timer);
  }, []);

  // Auto-redirect already authenticated users across tabs so they never see the login form again
  React.useEffect(() => {
    let active = true;
    const controller = new AbortController();
    fetchAuthMe(controller.signal)
      .then((me) => {
        if (!active) return;
        if (!me.active_organization_id) {
          router.replace("/onboarding");
          return;
        }
        const params = new URLSearchParams(window.location.search);
        const nextPath = params.get("next");
        if (nextPath && nextPath.startsWith("/") && !nextPath.startsWith("//")) {
          const stripped = nextPath.replace(/^\/(fr|en|ar|ary)(?=\/|$)/, "") || "/dashboard";
          router.replace(stripped);
        } else {
          router.replace("/dashboard");
        }
      })
      .catch(() => {
        // Not logged in — stay on login page
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [router]);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfo(null);
    setLoading(true);
    try {
      const res = await loginUser({
        email,
        password,
        mfa_code: mfaRequired ? mfaCode : undefined,
      });
      if (res.status === "mfa_required") {
        setMfaRequired(true);
        return;
      }
      if (!res.active_organization_id) {
        router.push("/onboarding");
      } else {
        const params = new URLSearchParams(window.location.search);
        const nextPath = params.get("next");
        if (nextPath && nextPath.startsWith("/") && !nextPath.startsWith("//")) {
          const stripped = nextPath.replace(/^\/(fr|en|ar|ary)(?=\/|$)/, "") || "/dashboard";
          router.push(stripped);
        } else {
          router.push("/dashboard");
        }
      }
    } catch (err) {
      if (err instanceof ApiClientError && err.status === 401) {
        setError(
          "Adresse e-mail ou mot de passe incorrect. Vérifiez votre saisie ou utilisez « Mot de passe oublié »."
        );
      } else {
        setError(err instanceof ApiClientError ? err.detail : "Échec de la connexion.");
      }
    } finally {
      setLoading(false);
    }
  };

  const handleResetRequest = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await requestPasswordReset(email);
      setResetRequested(true);
      setInfo(res.message);
      if (res.dev_reset_token) {
        setResetToken(res.dev_reset_token);
      }
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Unable to process request.");
    } finally {
      setLoading(false);
    }
  };

  const handleResetConfirm = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await confirmPasswordReset(resetToken, newPassword);
      setMode("login");
      setResetRequested(false);
      setPassword("");
      setInfo("Mot de passe mis à jour. Toutes les sessions précédentes ont été fermées.");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Password reset failed.");
    } finally {
      setLoading(false);
    }
  };

  const highlightKeys = ["sales", "stock", "service"] as const;

  return (
    <div className="grid min-h-screen grid-cols-1 lg:grid-cols-12 bg-background text-foreground">
      {/* ============================================================
          LEFT: CINEMATIC BOTANICAL OLIVE + GOLD ANIMATED SHOWCASE
      ============================================================ */}
      <div className="relative hidden lg:flex lg:col-span-5 flex-col justify-between overflow-hidden bg-olive p-10 text-cream">
        <Image
          src="/images/hero/chapter-3-olive.jpg"
          alt=""
          fill
          priority
          sizes="45vw"
          className="animate-ken-burns object-cover object-center opacity-75 rtl:-scale-x-100"
        />
        <div className="absolute inset-0 bg-linear-to-t from-olive-deep/97 via-olive/68 to-olive-deep/80" />

        {/* Synchronized Ambient Floating Glows */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -top-24 -start-24 h-80 w-80 rounded-full bg-brass/25 blur-3xl animate-ambient-orb"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -bottom-24 -end-16 h-80 w-80 rounded-full bg-sage/30 blur-3xl animate-ambient-orb-reverse"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-y-0 end-0 w-[2px] bg-linear-to-b from-transparent via-brass-soft/80 to-transparent animate-gold-beam"
        />

        <div className="relative z-10">
          <Link href="/" className="inline-flex">
            <BrandLogo size="md" title={tBrand("name")} onDark />
          </Link>
        </div>

        <div className="relative z-10 space-y-6">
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

          {/* Interactive Auto-Rotating Hospitality Highlights Carousel */}
          <div className="rounded-2xl border border-cream/15 bg-black/35 p-4 backdrop-blur-xl space-y-3">
            {highlightKeys.map((key, idx) => {
              const Icon = HIGHLIGHT_ICONS[idx] ?? BarChart3;
              const isCurrent = activeSlide === idx;
              return (
                <button
                  key={key}
                  type="button"
                  onClick={() => setActiveSlide(idx)}
                  className={cn(
                    "w-full flex items-start gap-3 rounded-xl px-3.5 py-2.5 text-start transition-all duration-300 cursor-pointer",
                    isCurrent
                      ? "border border-brass/50 bg-brass/18 shadow-sm"
                      : "border border-transparent opacity-65 hover:opacity-95 hover:bg-white/[0.04]"
                  )}
                >
                  <span
                    className={cn(
                      "mt-0.5 inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-xl transition-colors",
                      isCurrent
                        ? "bg-brass text-obsidian"
                        : "bg-white/10 text-brass-soft"
                    )}
                  >
                    <Icon className="h-4 w-4" aria-hidden="true" />
                  </span>
                  <div className="min-w-0">
                    <p className="text-xs font-semibold text-cream">
                      {t(`highlights.${key}.title`)}
                    </p>
                    <p className="mt-0.5 text-[11px] leading-snug text-cream/75">
                      {t(`highlights.${key}.desc`)}
                    </p>
                  </div>
                </button>
              );
            })}
          </div>

          {email.includes("@") ? (
            <div className="animate-pop-spring flex items-center gap-2 rounded-full border border-brass/40 bg-brass/15 px-3.5 py-1.5 text-xs text-brass-soft w-fit">
              <Sparkles className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span className="truncate max-w-[260px]">
                {t("readyFor", { email: email.trim() })}
              </span>
            </div>
          ) : null}
        </div>

        <div className="relative z-10 flex items-center gap-2 text-xs text-cream/70">
          <Lock className="h-3.5 w-3.5 text-brass-soft" aria-hidden="true" />
          <span>{tBrand("tagline")}</span>
        </div>
      </div>

      {/* ============================================================
          RIGHT: SYNCHRONIZED AMBIENT PORCELAIN SIGN-IN STUDIO
      ============================================================ */}
      <div className="relative flex flex-col justify-between overflow-hidden lg:col-span-7 p-5 sm:p-8 lg:p-10 bg-linear-to-br from-background via-background to-muted/55">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -top-28 end-0 h-96 w-96 rounded-full bg-brass/12 blur-3xl animate-ambient-orb"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute bottom-0 -start-24 h-80 w-80 rounded-full bg-sage/10 blur-3xl animate-ambient-orb-reverse"
        />

        {/* Top Bar */}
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

        {/* Frosted Porcelain Auth Card */}
        <div className="relative z-10 mx-auto my-6 w-full max-w-md animate-hero-enter">
          <div className="overflow-hidden rounded-[26px] border border-brass/25 bg-card/95 backdrop-blur-md shadow-[0_24px_70px_rgba(34,49,30,0.1)]">
            <div className="h-1 w-full bg-linear-to-r from-olive via-brass to-espresso animate-gold-beam" />

            <div className="p-6 sm:p-8 space-y-6">
              <div className="space-y-1.5">
                <p className="text-[11px] font-mono tracking-[0.2em] uppercase text-primary">
                  {t("eyebrow")}
                </p>
                <h1 className="font-editorial text-3xl sm:text-4xl font-semibold tracking-tight text-foreground">
                  {mode === "login" ? t("title") : t("resetTitle")}
                </h1>
                <p className="text-sm text-muted-foreground">
                  {mode === "login" ? t("subtitle") : t("resetSubtitle")}
                </p>
              </div>

              {error ? (
                <div
                  role="alert"
                  className="animate-pop-spring rounded-xl border border-terracotta/40 bg-terracotta/10 px-4 py-3 text-sm text-terracotta"
                >
                  {error}
                </div>
              ) : null}

              {info ? (
                <div className="animate-pop-spring rounded-xl border border-sage/40 bg-sage/10 px-4 py-3 text-sm text-sage">
                  {info}
                </div>
              ) : null}

              {mode === "login" ? (
                <form onSubmit={handleLogin} className="space-y-4">
                  <Input
                    label={t("email")}
                    type="email"
                    required
                    autoComplete="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="contact@moncafe.ma"
                  />
                  <div className="relative">
                    <Input
                      label={t("password")}
                      type={showPassword ? "text" : "password"}
                      required
                      autoComplete="current-password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      className="pe-11"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((v) => !v)}
                      aria-label={showPassword ? "Hide password" : "Show password"}
                      className="absolute end-3 top-[34px] text-muted-foreground hover:text-primary cursor-pointer transition-colors"
                    >
                      {showPassword ? (
                        <EyeOff className="h-4 w-4" aria-hidden="true" />
                      ) : (
                        <Eye className="h-4 w-4" aria-hidden="true" />
                      )}
                    </button>
                  </div>

                  {mfaRequired ? (
                    <div className="animate-pop-spring rounded-2xl border border-brass/45 bg-brass/10 p-4 space-y-3">
                      <div className="flex items-center gap-2 text-xs font-semibold text-primary">
                        <ShieldCheck className="h-4 w-4 animate-pulse" aria-hidden="true" />
                        <span>{t("mfaLabel")}</span>
                      </div>
                      <Input
                        label={t("mfaLabel")}
                        required
                        value={mfaCode}
                        onChange={(e) => setMfaCode(e.target.value)}
                        placeholder="123456"
                      />
                    </div>
                  ) : null}

                  <div className="flex justify-end">
                    <button
                      type="button"
                      onClick={() => {
                        setMode("reset");
                        setError(null);
                      }}
                      className="text-xs font-medium text-primary hover:underline cursor-pointer"
                    >
                      {t("forgotLink")}
                    </button>
                  </div>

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
              ) : !resetRequested ? (
                <form onSubmit={handleResetRequest} className="space-y-4 animate-hero-enter">
                  <Input
                    label={t("email")}
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                  />
                  <Button
                    type="submit"
                    variant="primary"
                    size="lg"
                    disabled={loading}
                    className="btn-sheen w-full"
                  >
                    <KeyRound className="h-4 w-4" aria-hidden="true" />
                    <span>{t("resetRequestBtn")}</span>
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    className="w-full"
                    onClick={() => setMode("login")}
                  >
                    {tAuth("loginLink")}
                  </Button>
                </form>
              ) : (
                <form onSubmit={handleResetConfirm} className="space-y-4 animate-hero-enter">
                  <Input
                    label={t("resetTokenLabel")}
                    required
                    value={resetToken}
                    onChange={(e) => setResetToken(e.target.value)}
                  />
                  <div className="relative">
                    <Input
                      label={t("newPasswordLabel")}
                      type={showNewPassword ? "text" : "password"}
                      required
                      minLength={10}
                      value={newPassword}
                      onChange={(e) => setNewPassword(e.target.value)}
                      className="pe-11"
                    />
                    <button
                      type="button"
                      onClick={() => setShowNewPassword((v) => !v)}
                      aria-label={showNewPassword ? "Hide password" : "Show password"}
                      className="absolute end-3 top-[34px] text-muted-foreground hover:text-primary cursor-pointer transition-colors"
                    >
                      {showNewPassword ? (
                        <EyeOff className="h-4 w-4" aria-hidden="true" />
                      ) : (
                        <Eye className="h-4 w-4" aria-hidden="true" />
                      )}
                    </button>
                  </div>
                  <Button
                    type="submit"
                    variant="gold"
                    size="lg"
                    disabled={loading}
                    className="btn-sheen w-full"
                  >
                    {t("resetConfirmBtn")}
                  </Button>
                </form>
              )}

              <p className="text-center text-sm text-muted-foreground pt-1">
                {t("noAccount")}{" "}
                <Link href="/register" className="font-semibold text-primary hover:underline">
                  {tAuth("registerLink")}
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
