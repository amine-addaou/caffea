"use client";

import * as React from "react";
import { useTranslations } from "next-intl";
import { Mail, ShieldCheck, Sparkles } from "lucide-react";
import { BrandLogo } from "@/components/ui/brand-logo";
import { LocaleSwitcher } from "@/components/ui/locale-switcher";
import { Reveal } from "@/components/ui/motion-primitives";
import { Link } from "@/i18n/navigation";

export function SiteFooter() {
  const t = useTranslations();

  const platformItems = t.raw("footer.columns.platform.items") as string[];
  const solutionItems = t.raw("footer.columns.solutions.items") as string[];
  const trustPills = t.raw("footer.trustPills") as string[];

  return (
    <footer
      id="contact"
      className="relative overflow-hidden bg-[#120A07] text-cream border-t border-brass/25"
    >
      {/* Animated Top Burnished Brass Beam */}
      <div
        aria-hidden="true"
        className="relative h-px w-full overflow-hidden bg-brass/20"
      >
        <div className="h-full w-1/2 bg-linear-to-r from-transparent via-brass-soft to-transparent animate-[shimmer-sweep_6s_ease-in-out_infinite]" />
      </div>

      {/* Warm Ambient Radial Glow */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-28 start-1/3 h-72 w-[38rem] -translate-x-1/2 rounded-full bg-brass/10 blur-3xl animate-subtle-float"
      />

      <div className="relative z-10 mx-auto max-w-7xl px-5 pt-16 pb-10 sm:px-8">
        <div className="grid grid-cols-1 gap-12 lg:grid-cols-12">
          {/* Column 1 — Brand Signature & Trust */}
          <Reveal className="space-y-5 lg:col-span-5">
            <Link href="/" className="inline-flex">
              <BrandLogo
                size="lg"
                title={t("brand.name")}
                subtitle={t("brand.tagline")}
                onDark
              />
            </Link>

            <p className="max-w-md text-sm leading-relaxed text-cream/72">
              {t("footer.description")}
            </p>

            <div className="flex flex-wrap gap-2 pt-1">
              {trustPills.map((pill) => (
                <span
                  key={pill}
                  className="inline-flex items-center gap-1.5 rounded-full border border-cream/15 bg-white/[0.04] px-3.5 py-1.5 text-[11px] font-medium text-brass-soft transition-colors duration-200 hover:border-brass/45 hover:bg-brass/10"
                >
                  <ShieldCheck className="h-3 w-3 shrink-0 text-brass" aria-hidden="true" />
                  <span>{pill}</span>
                </span>
              ))}
            </div>
          </Reveal>

          {/* Column 2 — Clean Non-Clickable Editorial Showcase Columns */}
          <Reveal delayMs={90} className="grid grid-cols-1 gap-8 sm:grid-cols-2 lg:col-span-4">
            <div className="space-y-4">
              <h3 className="text-[11px] font-mono font-semibold uppercase tracking-[0.22em] text-brass-soft">
                {t("footer.columns.platform.title")}
              </h3>
              <ul className="space-y-3 text-sm text-cream/78">
                {platformItems.map((item) => (
                  <li
                    key={item}
                    className="group flex items-center gap-2.5 transition-colors duration-200 hover:text-cream"
                  >
                    <span
                      aria-hidden="true"
                      className="h-1.5 w-1.5 shrink-0 rounded-full bg-brass/65 transition-transform duration-200 group-hover:scale-150 group-hover:bg-brass-soft"
                    />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="space-y-4">
              <h3 className="text-[11px] font-mono font-semibold uppercase tracking-[0.22em] text-brass-soft">
                {t("footer.columns.solutions.title")}
              </h3>
              <ul className="space-y-3 text-sm text-cream/78">
                {solutionItems.map((item) => (
                  <li
                    key={item}
                    className="group flex items-center gap-2.5 transition-colors duration-200 hover:text-cream"
                  >
                    <span
                      aria-hidden="true"
                      className="h-1.5 w-1.5 shrink-0 rounded-full bg-brass/65 transition-transform duration-200 group-hover:scale-150 group-hover:bg-brass-soft"
                    />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </div>
          </Reveal>

          {/* Column 3 — Dedicated Concierge Contact Card */}
          <Reveal delayMs={160} className="space-y-4 lg:col-span-3">
            <h3 className="text-[11px] font-mono font-semibold uppercase tracking-[0.22em] text-brass-soft">
              {t("footer.columns.start.contactTitle")}
            </h3>

            <div className="group rounded-2xl border border-brass/28 bg-linear-to-br from-white/[0.06] to-white/[0.02] p-5 space-y-4 shadow-[0_14px_36px_rgba(0,0,0,0.3)] backdrop-blur-md transition-all duration-300 hover:border-brass/55">
              <div className="inline-flex items-center gap-2 rounded-full border border-sage/35 bg-sage/12 px-3 py-1 text-[11px] font-medium text-cream/90">
                <span className="h-2 w-2 rounded-full bg-sage animate-pulse" />
                <span>{t("footer.columns.start.availability")}</span>
              </div>

              <p className="text-xs leading-relaxed text-cream/75">
                {t("footer.columns.start.contactSubtitle")}
              </p>

              <a
                href={`mailto:${t("footer.columns.start.contactValue")}`}
                className="inline-flex items-center gap-2 text-xs font-semibold text-brass-soft hover:text-cream transition-colors"
              >
                <Mail className="h-4 w-4 text-brass" aria-hidden="true" />
                <span>{t("footer.columns.start.contactValue")}</span>
              </a>
            </div>
          </Reveal>
        </div>

        {/* Bottom Minimalist Legal & Language Bar */}
        <div className="mt-14 flex flex-col items-start justify-between gap-4 border-t border-cream/12 pt-7 text-xs text-cream/60 sm:flex-row sm:items-center">
          <div className="flex items-center gap-2">
            <Sparkles className="h-3.5 w-3.5 text-brass/75" aria-hidden="true" />
            <p>{t("footer.rights")}</p>
          </div>
          <LocaleSwitcher />
        </div>
      </div>
    </footer>
  );
}
