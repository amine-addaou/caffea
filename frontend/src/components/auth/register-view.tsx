"use client";

import * as React from "react";
import Image from "next/image";
import { useLocale, useTranslations } from "next-intl";
import { ArrowRight, CheckCircle2, Coffee, ShieldCheck } from "lucide-react";
import { Link, useRouter } from "@/i18n/navigation";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { LocaleSwitcher } from "@/components/ui/locale-switcher";
import { ThemeToggle } from "@/components/ui/theme-provider";
import {
  ApiClientError,
  registerOwner,
  verifyEmailToken,
  type RegisterResponse,
} from "@/lib/api";
import type { AppLocale } from "@/i18n/routing";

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
  const [country, setCountry] = React.useState("MA");
  const [timezone, setTimezone] = React.useState("Africa/Casablanca");
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const [registered, setRegistered] = React.useState<RegisterResponse | null>(null);
  const [verificationToken, setVerificationToken] = React.useState("");
  const [verified, setVerified] = React.useState(false);

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await registerOwner({
        full_name: fullName,
        email,
        phone_number: phone.trim() || undefined,
        password,
        preferred_ui_locale: locale,
        preferred_ai_locale: locale,
        country,
        timezone,
      });
      setRegistered(res);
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
    setLoading(true);
    try {
      await verifyEmailToken(verificationToken);
      setVerified(true);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Verification failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="grid min-h-screen grid-cols-1 lg:grid-cols-12 bg-background text-foreground">
      {/* Editorial Mahogany Espresso Visual Panel */}
      <div className="relative hidden lg:flex lg:col-span-5 flex-col justify-between overflow-hidden bg-espresso p-10 text-cream">
        <Image
          src="/images/hero/chapter-2-espresso.jpg"
          alt=""
          fill
          priority
          sizes="45vw"
          className="object-cover object-center opacity-75 rtl:-scale-x-100"
        />
        <div className="absolute inset-0 bg-gradient-to-t from-espresso-deep/95 via-espresso/55 to-espresso-deep/70" />

        <div className="relative z-10 flex items-center gap-3">
          <Link
            href="/"
            className="inline-flex items-center gap-2.5 text-xs font-semibold tracking-[0.18em] uppercase text-cream"
          >
            <span className="inline-flex h-9 w-9 items-center justify-center rounded-full border border-cream/25 bg-brass/20">
              <Coffee className="h-4 w-4 text-brass-soft" aria-hidden="true" />
            </span>
            <span>{tBrand("name")}</span>
          </Link>
        </div>

        <div className="relative z-10 space-y-5">
          <Badge variant="outline" className="border-brass/50 text-brass-soft">
            Argon2id · PostgreSQL 18 RLS · 0 Cameras Required
          </Badge>
          <h2 className="font-editorial text-4xl font-semibold leading-tight text-cream">
            {t("title")}
          </h2>
          <p className="text-sm leading-relaxed text-cream/80">{t("subtitle")}</p>
          <div className="flex items-center gap-2 text-xs text-cream/70 pt-2">
            <ShieldCheck className="h-4 w-4 text-brass-soft" aria-hidden="true" />
            <span>{tBrand("author")}</span>
          </div>
        </div>
      </div>

      {/* Form Column */}
      <div className="flex flex-col justify-between lg:col-span-7 p-6 sm:p-10">
        <div className="flex items-center justify-between gap-3">
          <Link
            href="/"
            className="lg:hidden inline-flex items-center gap-2 text-xs font-semibold tracking-[0.16em] uppercase"
          >
            <Coffee className="h-4 w-4 text-brass" aria-hidden="true" />
            <span>{tBrand("name")}</span>
          </Link>
          <div className="ms-auto flex items-center gap-2">
            <LocaleSwitcher />
            <ThemeToggle />
          </div>
        </div>

        <div className="mx-auto w-full max-w-lg py-8 space-y-6">
          <div className="space-y-2">
            <p className="text-xs font-mono tracking-[0.2em] uppercase text-primary">
              {t("eyebrow")}
            </p>
            <h1 className="font-editorial text-4xl font-semibold tracking-tight">
              {registered ? t("verifyTitle") : t("title")}
            </h1>
            <p className="text-sm text-muted-foreground">
              {registered ? t("verifyBody") : t("subtitle")}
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

          {!registered ? (
            <form onSubmit={handleRegister} className="space-y-4">
              <Input
                label={t("fullName")}
                required
                autoComplete="name"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Amine ADDAOU"
              />
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <Input
                  label={t("email")}
                  type="email"
                  required
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="owner@cafe.ma"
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
              <Input
                label={t("password")}
                type="password"
                required
                minLength={10}
                autoComplete="new-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                hint={t("passwordHint")}
              />
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <Input
                  label={t("country")}
                  maxLength={2}
                  value={country}
                  onChange={(e) => setCountry(e.target.value.toUpperCase())}
                />
                <Input
                  label={t("timezone")}
                  value={timezone}
                  onChange={(e) => setTimezone(e.target.value)}
                />
              </div>

              <Button
                type="submit"
                variant="primary"
                size="lg"
                disabled={loading}
                className="w-full mt-2"
              >
                <span>{t("submit")}</span>
                <ArrowRight className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />
              </Button>
            </form>
          ) : !verified ? (
            <form onSubmit={handleVerify} className="space-y-4">
              <Input
                label={t("verifyTokenLabel")}
                required
                value={verificationToken}
                onChange={(e) => setVerificationToken(e.target.value)}
              />
              <Button
                type="submit"
                variant="gold"
                size="lg"
                disabled={loading}
                className="w-full"
              >
                {t("verifySubmit")}
              </Button>
            </form>
          ) : (
            <div className="rounded-2xl border border-sage/35 bg-sage/10 p-6 space-y-4">
              <div className="flex items-center gap-2.5 text-sage font-semibold">
                <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
                <span>{t("verifiedContinue")}</span>
              </div>
              <Button
                variant="primary"
                size="lg"
                className="w-full"
                onClick={() => router.push("/login")}
              >
                {tAuth("loginLink")}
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
          {tBrand("author")}
        </div>
      </div>
    </div>
  );
}
