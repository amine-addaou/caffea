"use client";

import * as React from "react";
import Image from "next/image";
import { useTranslations } from "next-intl";
import { ArrowRight, Eye, EyeOff, KeyRound, Lock } from "lucide-react";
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
  loginUser,
  requestPasswordReset,
} from "@/lib/api";

export function LoginView() {
  const t = useTranslations("auth.login");
  const tAuth = useTranslations("auth");
  const tBrand = useTranslations("brand");
  const router = useRouter();

  const [mode, setMode] = React.useState<"login" | "reset">("login");
  const [email, setEmail] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [showPassword, setShowPassword] = React.useState(false);
  const [mfaRequired, setMfaRequired] = React.useState(false);
  const [mfaCode, setMfaCode] = React.useState("");

  const [resetRequested, setResetRequested] = React.useState(false);
  const [resetToken, setResetToken] = React.useState("");
  const [newPassword, setNewPassword] = React.useState("");

  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [info, setInfo] = React.useState<string | null>(null);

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
      setError(err instanceof ApiClientError ? err.detail : "Authentication failed.");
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
      setInfo("Password updated. All previous sessions have been revoked.");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Password reset failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="grid min-h-screen grid-cols-1 lg:grid-cols-12 bg-background text-foreground">
      {/* Botanical Forest Olive Visual Panel */}
      <div className="relative hidden lg:flex lg:col-span-5 flex-col justify-between overflow-hidden bg-olive p-10 text-cream">
        <Image
          src="/images/hero/chapter-3-olive.jpg"
          alt=""
          fill
          priority
          sizes="45vw"
          className="animate-ken-burns object-cover object-center opacity-80 rtl:-scale-x-100"
        />
        <div className="absolute inset-0 bg-linear-to-t from-olive-deep/96 via-olive/60 to-olive-deep/75" />

        <div className="relative z-10">
          <Link href="/">
            <BrandLogo size="md" title={tBrand("name")} onDark />
          </Link>
        </div>

        <div className="relative z-10 space-y-4">
          <Badge variant="outline" className="border-brass/50 text-brass-soft">
            {t("trustBadge")}
          </Badge>
          <h2 className="font-editorial text-4xl font-semibold leading-tight text-cream">
            {t("title")}
          </h2>
          <p className="text-sm leading-relaxed text-cream/80">{t("subtitle")}</p>
          <div className="flex items-center gap-2 text-xs text-cream/70 pt-2">
            <Lock className="h-3.5 w-3.5 text-brass-soft" aria-hidden="true" />
            <span>{tBrand("tagline")}</span>
          </div>
        </div>
      </div>

      {/* Form Column */}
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

        <div className="mx-auto w-full max-w-md py-8 space-y-6">
          <div className="space-y-2">
            <p className="text-xs font-mono tracking-[0.2em] uppercase text-primary">
              {t("eyebrow")}
            </p>
            <h1 className="font-editorial text-4xl font-semibold tracking-tight">
              {mode === "login" ? t("title") : t("resetTitle")}
            </h1>
            <p className="text-sm text-muted-foreground">
              {mode === "login" ? t("subtitle") : t("resetSubtitle")}
            </p>
          </div>

          {error ? (
            <div
              role="alert"
              className="rounded-xl border border-terracotta/40 bg-terracotta/10 px-4 py-3 text-sm text-terracotta"
            >
              {error}
            </div>
          ) : null}

          {info ? (
            <div className="rounded-xl border border-sage/40 bg-sage/10 px-4 py-3 text-sm text-sage">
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
                placeholder="owner@cafe.ma"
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
                  className="absolute end-3 top-[34px] text-muted-foreground hover:text-foreground cursor-pointer transition-colors"
                >
                  {showPassword ? (
                    <EyeOff className="h-4 w-4" aria-hidden="true" />
                  ) : (
                    <Eye className="h-4 w-4" aria-hidden="true" />
                  )}
                </button>
              </div>
              {mfaRequired ? (
                <Input
                  label={t("mfaLabel")}
                  required
                  value={mfaCode}
                  onChange={(e) => setMfaCode(e.target.value)}
                  placeholder="123456"
                />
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
                className="w-full"
              >
                <span>{t("submit")}</span>
                <ArrowRight className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />
              </Button>
            </form>
          ) : !resetRequested ? (
            <form onSubmit={handleResetRequest} className="space-y-4">
              <Input
                label={t("email")}
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
              <Button type="submit" variant="primary" size="lg" disabled={loading} className="w-full">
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
            <form onSubmit={handleResetConfirm} className="space-y-4">
              <Input
                label={t("resetTokenLabel")}
                required
                value={resetToken}
                onChange={(e) => setResetToken(e.target.value)}
              />
              <Input
                label={t("newPasswordLabel")}
                type="password"
                required
                minLength={10}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
              />
              <Button type="submit" variant="gold" size="lg" disabled={loading} className="w-full">
                {t("resetConfirmBtn")}
              </Button>
            </form>
          )}

          <p className="text-center text-sm text-muted-foreground">
            {t("noAccount")}{" "}
            <Link href="/register" className="font-semibold text-primary hover:underline">
              {tAuth("registerLink")}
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
