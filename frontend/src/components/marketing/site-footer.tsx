"use client";

import * as React from "react";
import { useTranslations } from "next-intl";
import { ArrowRight, ArrowUpRight, Calculator, Mail, ShieldCheck } from "lucide-react";
import { Link } from "@/i18n/navigation";
import { BrandLogo } from "@/components/ui/brand-logo";
import { buttonVariants } from "@/components/ui/button";
import { LocaleSwitcher } from "@/components/ui/locale-switcher";
import { cn } from "@/lib/utils";

interface SiteFooterProps {
  onOpenEstimator?: () => void;
}

const PLATFORM_ROUTES = [
  "/operations",
  "/operations?tab=tablesQr",
  "/inventory",
  "/workforce",
  "/analytics",
] as const;

const SOLUTION_ROUTES = [
  "/register",
  "/dashboard",
  "/customers",
  "/supplier-portal",
  "/billing",
] as const;

export function SiteFooter({ onOpenEstimator }: SiteFooterProps) {
  const t = useTranslations();

  const platformItems = t.raw("footer.columns.platform.items") as string[];
  const solutionItems = t.raw("footer.columns.solutions.items") as string[];
  const trustPills = t.raw("footer.trustPills") as string[];

  return (
    <footer
      id="contact"
      className="relative overflow-hidden bg-[#140D0A] text-cream border-t border-brass/25"
    >
      {/* Top Burnished Brass Hairline Accent */}
      <div
        aria-hidden="true"
        className="h-px w-full bg-linear-to-r from-transparent via-brass/75 to-transparent"
      />

      {/* Subtle Ambient Espresso Glow */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-24 start-1/2 h-64 w-[36rem] -translate-x-1/2 rounded-full bg-brass/10 blur-3xl"
      />

      <div className="relative z-10 mx-auto max-w-7xl px-5 pt-16 pb-10 sm:px-8">
        <div className="grid grid-cols-1 gap-12 lg:grid-cols-12">
          {/* Column 1 — Brand Signature */}
          <div className="space-y-5 lg:col-span-4">
            <Link href="/" className="inline-flex">
              <BrandLogo
                size="lg"
                title={t("brand.name")}
                subtitle={t("brand.tagline")}
                onDark
              />
            </Link>

            <p className="max-w-sm text-sm leading-relaxed text-cream/72">
              {t("footer.description")}
            </p>

            <div className="flex flex-wrap gap-2 pt-1">
              {trustPills.map((pill) => (
                <span
                  key={pill}
                  className="inline-flex items-center gap-1.5 rounded-full border border-cream/15 bg-white/5 px-3 py-1 text-[11px] font-medium text-brass-soft"
                >
                  <ShieldCheck className="h-3 w-3 shrink-0 text-brass" aria-hidden="true" />
                  <span>{pill}</span>
                </span>
              ))}
            </div>
          </div>

          {/* Column 2 — Direct Functional Platform Links */}
          <div className="space-y-4 lg:col-span-3">
            <h3 className="text-xs font-semibold uppercase tracking-[0.2em] text-brass-soft">
              {t("footer.columns.platform.title")}
            </h3>
            <ul className="space-y-2.5 text-sm text-cream/75">
              {platformItems.map((item, idx) => (
                <li key={item}>
                  <Link
                    href={PLATFORM_ROUTES[idx] ?? "/operations"}
                    className="group inline-flex items-center gap-1.5 text-start transition-colors hover:text-cream"
                  >
                    <ArrowRight
                      className="h-3.5 w-3.5 text-brass/60 transition-transform duration-200 group-hover:translate-x-0.5 rtl:rotate-180 rtl:group-hover:-translate-x-0.5"
                      aria-hidden="true"
                    />
                    <span>{item}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </div>

          {/* Column 3 — Direct Functional Solution Links */}
          <div className="space-y-4 lg:col-span-2">
            <h3 className="text-xs font-semibold uppercase tracking-[0.2em] text-brass-soft">
              {t("footer.columns.solutions.title")}
            </h3>
            <ul className="space-y-2.5 text-sm text-cream/75">
              {solutionItems.map((item, idx) => (
                <li key={item}>
                  <Link
                    href={SOLUTION_ROUTES[idx] ?? "/register"}
                    className="text-start transition-colors hover:text-cream"
                  >
                    {item}
                  </Link>
                </li>
              ))}
            </ul>
          </div>

          {/* Column 4 — Start, Smart Estimator & Contact */}
          <div className="space-y-4 lg:col-span-3">
            <h3 className="text-xs font-semibold uppercase tracking-[0.2em] text-brass-soft">
              {t("footer.columns.start.title")}
            </h3>

            <div className="flex flex-col gap-2.5">
              <Link
                href="/register"
                className={cn(
                  buttonVariants({ variant: "gold", size: "md" }),
                  "btn-sheen w-full justify-between"
                )}
              >
                <span>{t("footer.columns.start.register")}</span>
                <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
              </Link>
              {onOpenEstimator ? (
                <button
                  type="button"
                  onClick={onOpenEstimator}
                  className={cn(
                    buttonVariants({ variant: "editorial", size: "md" }),
                    "w-full justify-between border-brass/35 text-brass-soft hover:bg-brass/15 cursor-pointer"
                  )}
                >
                  <span>{t("hero.chapter1.secondaryCta")}</span>
                  <Calculator className="h-4 w-4" aria-hidden="true" />
                </button>
              ) : null}
              <Link
                href="/login"
                className={cn(
                  buttonVariants({ variant: "editorial", size: "md" }),
                  "w-full justify-between border-cream/25 text-cream hover:bg-cream/10"
                )}
              >
                <span>{t("footer.columns.start.login")}</span>
                <ArrowRight className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />
              </Link>
            </div>

            <div className="rounded-2xl border border-cream/12 bg-white/[0.03] p-4 space-y-1.5">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-brass-soft">
                {t("footer.columns.start.contactTitle")}
              </p>
              <a
                href={`mailto:${t("footer.columns.start.contactValue")}`}
                className="inline-flex items-center gap-2 text-xs text-cream/85 hover:text-brass-soft transition-colors"
              >
                <Mail className="h-3.5 w-3.5 text-brass" aria-hidden="true" />
                <span>{t("footer.columns.start.contactValue")}</span>
              </a>
            </div>
          </div>
        </div>

        {/* Bottom Legal & Language Bar */}
        <div className="mt-14 flex flex-col items-start justify-between gap-4 border-t border-cream/12 pt-7 text-xs text-cream/65 sm:flex-row sm:items-center">
          <p>{t("footer.rights")}</p>
          <div className="flex items-center gap-3">
            <LocaleSwitcher />
          </div>
        </div>
      </div>
    </footer>
  );
}
