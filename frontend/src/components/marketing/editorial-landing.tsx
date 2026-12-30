"use client";

import * as React from "react";
import Image from "next/image";
import { useTranslations } from "next-intl";
import {
  ArrowRight,
  ArrowUp,
  BellRing,
  Calculator,
  Check,
  Clock,
  Menu,
  ShieldCheck,
  Sparkles,
  TrendingUp,
  Users,
  X,
} from "lucide-react";
import { Link } from "@/i18n/navigation";
import { BrandLogo } from "@/components/ui/brand-logo";
import { buttonVariants } from "@/components/ui/button";
import { LocaleSwitcher } from "@/components/ui/locale-switcher";
import { Reveal } from "@/components/ui/motion-primitives";
import { ThemeToggle } from "@/components/ui/theme-provider";
import {
  CafeEstimatorModal,
  type EstimatorPreset,
} from "@/components/marketing/cafe-estimator-modal";
import { SiteFooter } from "@/components/marketing/site-footer";
import { fetchAuthMe } from "@/lib/api";
import { cn } from "@/lib/utils";

type ProfileKey = "solo" | "multi" | "vision";

interface ChapterMeta {
  id: string;
  num: string;
  navKey: "platform" | "operations" | "modules" | "architecture";
  isDarkSurface: boolean;
}

const CHAPTERS: ChapterMeta[] = [
  { id: "chapter-01", num: "01", navKey: "platform", isDarkSurface: false },
  { id: "chapter-02", num: "02", navKey: "operations", isDarkSurface: true },
  { id: "chapter-03", num: "03", navKey: "modules", isDarkSurface: true },
  { id: "architecture", num: "04", navKey: "architecture", isDarkSurface: true },
];

const CHAPTER2_ICONS = [TrendingUp, ShieldCheck, Users, BellRing] as const;

export function EditorialLanding() {
  const t = useTranslations();
  const [activeChapter, setActiveChapter] = React.useState<string>("chapter-01");
  const [selectedProfile, setSelectedProfile] = React.useState<ProfileKey>("solo");
  const [activeMoment, setActiveMoment] = React.useState<number>(0);
  const [scrolled, setScrolled] = React.useState(false);
  const [deepScrolled, setDeepScrolled] = React.useState(false);
  const [footerVisible, setFooterVisible] = React.useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = React.useState(false);
  const [estimatorOpen, setEstimatorOpen] = React.useState(false);
  const [estimatorPreset, setEstimatorPreset] = React.useState<EstimatorPreset>("solo");
  const [loggedInFirstName, setLoggedInFirstName] = React.useState<string | null>(null);

  React.useEffect(() => {
    let active = true;
    const controller = new AbortController();
    fetchAuthMe(controller.signal)
      .then((me) => {
        if (!active) return;
        const first = me.user.full_name.trim().split(/\s+/)[0] || me.user.full_name;
        setLoggedInFirstName(first);
      })
      .catch(() => {
        if (active) setLoggedInFirstName(null);
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, []);

  const openEstimatorWith = (preset: EstimatorPreset) => {
    setEstimatorPreset(preset);
    setEstimatorOpen(true);
  };

  React.useEffect(() => {
    const onScroll = () => {
      setScrolled(window.scrollY > 28);
      setDeepScrolled(window.scrollY > 560);
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  React.useEffect(() => {
    const sections = CHAPTERS.map((c) => document.getElementById(c.id)).filter(
      (el): el is HTMLElement => el !== null
    );
    if (sections.length === 0) return;

    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries
          .filter((entry) => entry.isIntersecting)
          .sort((a, b) => b.intersectionRatio - a.intersectionRatio);
        if (visible[0]?.target.id) {
          setActiveChapter(visible[0].target.id);
        }
      },
      { threshold: [0.3, 0.55], rootMargin: "-12% 0px -12% 0px" }
    );

    sections.forEach((section) => observer.observe(section));
    return () => observer.disconnect();
  }, []);

  React.useEffect(() => {
    const footerEl = document.getElementById("contact");
    if (!footerEl || typeof IntersectionObserver === "undefined") return;
    const obs = new IntersectionObserver(
      (entries) => {
        setFooterVisible(Boolean(entries[0]?.isIntersecting));
      },
      { threshold: 0.1 }
    );
    obs.observe(footerEl);
    return () => obs.disconnect();
  }, []);

  const currentChapterMeta =
    CHAPTERS.find((c) => c.id === activeChapter) ?? CHAPTERS[0]!;
  const navOnDark = currentChapterMeta.isDarkSurface;

  const chapter2Highlights = t.raw("hero.chapter2.highlights") as Array<{
    title: string;
    detail: string;
  }>;
  const pillarItems = t.raw("pillars.items") as Array<{
    time: string;
    tag: string;
    title: string;
    body: string;
    outcome: string;
  }>;
  const activeProfileModules = t.raw(
    `hero.chapter3.profiles.${selectedProfile}.modules`
  ) as string[];

  const jumpTo = (id: string) => {
    setMobileMenuOpen(false);
    document.getElementById(id)?.scrollIntoView({ behavior: "smooth" });
  };

  return (
    <div className="relative min-h-screen bg-background text-foreground selection:bg-brass/30">
      {/* Interactive Floating Glassmorphic Navigation Bar */}
      <header
        className={cn(
          "fixed inset-x-0 top-0 z-40 transition-all duration-500 ease-[cubic-bezier(0.16,1,0.3,1)]",
          scrolled ? "px-3 pt-3 sm:px-6" : "px-0 pt-0"
        )}
      >
        <div
          className={cn(
            "mx-auto max-w-7xl transition-all duration-500 ease-[cubic-bezier(0.16,1,0.3,1)] backdrop-blur-xl",
            scrolled
              ? "rounded-2xl border shadow-[0_14px_44px_rgba(18,12,8,0.16)]"
              : "border-b",
            navOnDark
              ? "bg-obsidian/65 text-cream border-cream/15"
              : "bg-cream/85 text-obsidian border-obsidian/10 dark:bg-obsidian/80 dark:text-cream dark:border-cream/15"
          )}
        >
          <div className="flex h-[68px] items-center justify-between gap-4 px-4 sm:px-6">
            <Link href="/" className="shrink-0">
              <BrandLogo size="sm" title={t("brand.name")} onDark={navOnDark} />
            </Link>

            {/* Interactive Animated Pill Navigation */}
            <nav
              aria-label="Navigation principale"
              className={cn(
                "hidden lg:flex items-center gap-1 rounded-full p-1 border transition-colors duration-300",
                navOnDark
                  ? "border-cream/15 bg-white/5"
                  : "border-obsidian/10 bg-white/55 dark:border-cream/15 dark:bg-white/5"
              )}
            >
              {CHAPTERS.map((ch) => {
                const isActive = activeChapter === ch.id;
                return (
                  <button
                    key={ch.id}
                    type="button"
                    onClick={() => jumpTo(ch.id)}
                    className={cn(
                      "relative rounded-full px-4 py-1.5 text-xs font-medium tracking-wide transition-all duration-300 ease-[cubic-bezier(0.34,1.56,0.64,1)] cursor-pointer",
                      isActive
                        ? navOnDark
                          ? "bg-brass text-obsidian font-semibold shadow-sm"
                          : "bg-espresso text-cream font-semibold shadow-sm"
                        : "opacity-80 hover:opacity-100 hover:bg-current/8"
                    )}
                  >
                    {t(`nav.${ch.navKey}`)}
                  </button>
                );
              })}
              <button
                type="button"
                onClick={() => jumpTo("contact")}
                className="rounded-full px-4 py-1.5 text-xs font-medium tracking-wide opacity-80 transition-all duration-200 hover:opacity-100 hover:bg-current/8 cursor-pointer"
              >
                {t("nav.contact")}
              </button>
            </nav>

            {/* Actions */}
            <div className="flex items-center gap-2">
              <div className="hidden sm:flex items-center gap-2">
                <LocaleSwitcher />
                <ThemeToggle />
              </div>

              {loggedInFirstName ? (
                <Link
                  href="/dashboard"
                  className={cn(
                    buttonVariants({
                      variant: navOnDark ? "gold" : "editorialSolid",
                      size: "sm",
                    }),
                    "btn-sheen hidden sm:inline-flex shadow-md"
                  )}
                >
                  <span>Mon espace ({loggedInFirstName})</span>
                  <ArrowRight className="h-3.5 w-3.5 rtl:rotate-180" aria-hidden="true" />
                </Link>
              ) : (
                <>
                  <Link
                    href="/login"
                    className={cn(
                      "hidden md:inline-flex items-center rounded-full px-3.5 py-2 text-xs font-semibold transition-all duration-200",
                      navOnDark
                        ? "text-cream/90 hover:bg-cream/12 hover:text-cream"
                        : "text-obsidian/85 hover:bg-obsidian/8 hover:text-obsidian dark:text-cream/90 dark:hover:bg-cream/12"
                    )}
                  >
                    {t("auth.loginLink")}
                  </Link>

                  <Link
                    href="/register"
                    className={cn(
                      buttonVariants({
                        variant: navOnDark ? "gold" : "editorialSolid",
                        size: "sm",
                      }),
                      "btn-sheen hidden sm:inline-flex shadow-md"
                    )}
                  >
                    <span>{t("auth.registerLink")}</span>
                    <ArrowRight className="h-3.5 w-3.5 rtl:rotate-180" aria-hidden="true" />
                  </Link>
                </>
              )}

              <button
                type="button"
                onClick={() => setMobileMenuOpen((v) => !v)}
                aria-label="Menu"
                aria-expanded={mobileMenuOpen}
                className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-current/15 lg:hidden cursor-pointer transition-transform active:scale-95"
              >
                {mobileMenuOpen ? (
                  <X className="h-4 w-4" aria-hidden="true" />
                ) : (
                  <Menu className="h-4 w-4" aria-hidden="true" />
                )}
              </button>
            </div>
          </div>

          {/* Smooth Animated Mobile Drawer */}
          <div
            className={cn(
              "overflow-hidden transition-all duration-300 ease-[cubic-bezier(0.16,1,0.3,1)] lg:hidden",
              mobileMenuOpen
                ? "max-h-[420px] opacity-100 border-t border-current/10"
                : "max-h-0 opacity-0"
            )}
          >
            <div className="space-y-3 p-4">
              <div className="grid grid-cols-2 gap-2">
                {CHAPTERS.map((ch) => (
                  <button
                    key={ch.id}
                    type="button"
                    onClick={() => jumpTo(ch.id)}
                    className={cn(
                      "rounded-xl px-3 py-2.5 text-start text-xs font-medium transition-colors cursor-pointer",
                      activeChapter === ch.id
                        ? "bg-brass/20 font-semibold text-brass"
                        : "hover:bg-current/8"
                    )}
                  >
                    {t(`nav.${ch.navKey}`)}
                  </button>
                ))}
              </div>
              <div className="flex items-center justify-between gap-2 pt-2 border-t border-current/10">
                <LocaleSwitcher />
                <ThemeToggle />
              </div>
              <div className="grid grid-cols-2 gap-2 pt-1">
                <Link
                  href="/login"
                  className={cn(buttonVariants({ variant: "secondary", size: "sm" }), "w-full")}
                >
                  {t("auth.loginLink")}
                </Link>
                <Link
                  href="/register"
                  className={cn(buttonVariants({ variant: "gold", size: "sm" }), "w-full")}
                >
                  {t("auth.registerLink")}
                </Link>
              </div>
            </div>
          </div>
        </div>
      </header>

      {/* Vertical Chapter Progress Rail — auto-hides gracefully when Footer is visible */}
      <aside
        aria-label="Chapter progress"
        className={cn(
          "fixed end-4 top-1/2 z-30 hidden -translate-y-1/2 lg:flex flex-col items-center gap-3 rounded-full px-2 py-3.5 backdrop-blur-sm transition-all duration-500",
          navOnDark ? "text-cream/85" : "text-obsidian/70 dark:text-cream/75",
          footerVisible ? "pointer-events-none opacity-0 translate-x-4" : "opacity-100 translate-x-0"
        )}
      >
        <span className="text-[10px] font-mono tracking-widest opacity-65">
          {currentChapterMeta.num}
        </span>
        <div className="flex flex-col items-center gap-2.5">
          {CHAPTERS.map((chapter) => {
            const isCurrent = chapter.id === activeChapter;
            return (
              <button
                key={chapter.id}
                type="button"
                onClick={() => jumpTo(chapter.id)}
                aria-label={`Section ${chapter.num}`}
                aria-current={isCurrent ? "step" : undefined}
                className={cn(
                  "rounded-full transition-all duration-300 ease-[cubic-bezier(0.34,1.56,0.64,1)] cursor-pointer",
                  isCurrent
                    ? "h-7 w-2 bg-brass shadow-[0_0_14px_rgba(200,146,76,0.75)]"
                    : "h-2 w-2 border border-current/45 hover:scale-125 hover:border-current"
                )}
              />
            );
          })}
        </div>
      </aside>

      <main>
        {/* CHAPTER 01 — WARM ALABASTER OAT CREAM (#F3ECE1) */}
        <section
          id="chapter-01"
          className="relative flex min-h-screen items-center overflow-hidden bg-cream text-obsidian pt-24 pb-20"
        >
          <div className="pointer-events-none absolute inset-0 overflow-hidden">
            <Image
              src="/images/hero/chapter-1-cream.jpg"
              alt=""
              fill
              priority
              sizes="100vw"
              className="animate-ken-burns object-cover object-center rtl:-scale-x-100 opacity-95"
            />
            <div className="absolute inset-y-0 start-0 w-full md:w-3/5 bg-linear-to-r rtl:bg-linear-to-l from-cream via-cream/90 to-transparent" />
          </div>

          <div className="relative z-10 mx-auto grid w-full max-w-7xl grid-cols-1 items-center gap-12 px-5 sm:px-8 lg:grid-cols-12">
            <div className="lg:col-span-6 space-y-6">
              <div className="animate-hero-enter inline-flex items-center gap-2 rounded-full border border-obsidian/15 bg-white/80 px-4 py-1.5 text-[11px] font-semibold tracking-[0.14em] uppercase text-obsidian/85 shadow-xs backdrop-blur-md">
                <span className="h-2 w-2 rounded-full bg-sage animate-pulse" />
                <span>{t("hero.chapter1.pill")}</span>
              </div>

              <p className="animate-hero-enter-delay-1 text-xs font-mono tracking-[0.22em] uppercase text-espresso/75">
                {t("hero.chapter1.eyebrow")}
              </p>

              <h1 className="animate-hero-enter-delay-1 font-editorial text-5xl sm:text-6xl lg:text-7xl font-semibold leading-[0.98] tracking-[-0.02em] text-obsidian">
                <span className="block">{t("hero.chapter1.headlineLine1")}</span>
                <span className="block text-espresso">{t("hero.chapter1.headlineLine2")}</span>
              </h1>

              <p className="animate-hero-enter-delay-2 max-w-xl text-base sm:text-lg leading-relaxed text-obsidian/80">
                {t("hero.chapter1.description")}
              </p>

              <div className="animate-hero-enter-delay-3 flex flex-wrap items-center gap-3.5 pt-2">
                <Link
                  href="/register"
                  className={cn(
                    buttonVariants({ variant: "editorialSolid", size: "lg" }),
                    "btn-sheen group shadow-lg"
                  )}
                >
                  <span>{t("hero.chapter1.primaryCta")}</span>
                  <ArrowRight
                    className="h-4 w-4 transition-transform duration-300 group-hover:translate-x-1 rtl:rotate-180 rtl:group-hover:-translate-x-1"
                    aria-hidden="true"
                  />
                </Link>
                <button
                  type="button"
                  onClick={() => openEstimatorWith("solo")}
                  className={cn(
                    buttonVariants({ variant: "editorial", size: "lg" }),
                    "border-obsidian/30 bg-white/80 text-obsidian hover:bg-white shadow-sm backdrop-blur-sm cursor-pointer"
                  )}
                >
                  <Calculator className="h-4 w-4 text-primary" aria-hidden="true" />
                  <span>{t("hero.chapter1.secondaryCta")}</span>
                </button>
              </div>
            </div>

            <div className="hidden lg:flex lg:col-span-6 justify-end items-end self-end pb-4">
              <div className="animate-subtle-float rounded-2xl border border-obsidian/12 bg-white/85 p-5 shadow-2xl backdrop-blur-md transition-transform duration-300 hover:scale-[1.03]">
                <div className="flex items-center gap-3.5">
                  <span className="inline-flex h-11 w-11 items-center justify-center rounded-xl bg-espresso text-cream shadow-md">
                    <Sparkles className="h-5 w-5 text-brass-soft" aria-hidden="true" />
                  </span>
                  <div>
                    <p className="text-[11px] font-medium uppercase tracking-wider text-obsidian/65">
                      {t("hero.chapter1.metricLabel")}
                    </p>
                    <p className="font-mono text-2xl font-semibold text-obsidian tabular-nums-clean">
                      {t("hero.chapter1.metricValue")}
                    </p>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* CHAPTER 02 — DEEP ROASTED MAHOGANY ESPRESSO (#4A190C) — ZERO DUPLICATE REGISTER CTA */}
        <section
          id="chapter-02"
          className="relative flex min-h-screen items-center overflow-hidden bg-espresso text-cream py-24"
        >
          <div className="pointer-events-none absolute inset-0 overflow-hidden">
            <Image
              src="/images/hero/chapter-2-espresso.jpg"
              alt=""
              fill
              sizes="100vw"
              className="animate-ken-burns object-cover object-center rtl:-scale-x-100 opacity-95"
            />
            <div className="absolute inset-0 bg-linear-to-r rtl:bg-linear-to-l from-espresso-deep/95 via-espresso/82 to-espresso/20" />
          </div>

          <div className="relative z-10 mx-auto w-full max-w-7xl px-5 sm:px-8">
            <div className="max-w-2xl space-y-7">
              <Reveal>
                <p className="text-xs font-mono tracking-[0.24em] uppercase text-brass-soft">
                  {t("hero.chapter2.eyebrow")}
                </p>
              </Reveal>

              <Reveal delayMs={80}>
                <h2 className="font-editorial text-5xl sm:text-6xl lg:text-7xl font-semibold leading-[0.98] text-cream">
                  <span className="block">{t("hero.chapter2.headlineLine1")}</span>
                  <span className="block text-brass-soft">{t("hero.chapter2.headlineLine2")}</span>
                </h2>
              </Reveal>

              <Reveal delayMs={140}>
                <p className="text-base sm:text-lg leading-relaxed text-cream/85">
                  {t("hero.chapter2.description")}
                </p>
              </Reveal>

              <ul className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2">
                {chapter2Highlights.map((item, idx) => {
                  const Icon = CHAPTER2_ICONS[idx % CHAPTER2_ICONS.length] ?? ShieldCheck;
                  return (
                    <Reveal key={item.title} delayMs={180 + idx * 70}>
                      <li className="group relative flex h-full items-start gap-3.5 overflow-hidden rounded-2xl border border-cream/15 border-t-brass/40 bg-linear-to-br from-white/[0.10] via-white/[0.04] to-black/25 p-4.5 shadow-[0_12px_32px_rgba(0,0,0,0.28)] backdrop-blur-xl transition-all duration-300 ease-[cubic-bezier(0.16,1,0.3,1)] hover:-translate-y-1 hover:border-brass/65 hover:shadow-[0_18px_40px_rgba(200,146,76,0.18)]">
                        <span className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-brass/35 bg-brass/18 text-brass-soft shadow-inner transition-transform duration-300 group-hover:scale-110 group-hover:bg-brass group-hover:text-obsidian">
                          <Icon className="h-4.5 w-4.5" aria-hidden="true" />
                        </span>
                        <div className="space-y-1">
                          <p className="text-sm font-semibold tracking-tight text-cream">
                            {item.title}
                          </p>
                          <p className="text-xs leading-relaxed text-cream/75">{item.detail}</p>
                        </div>
                      </li>
                    </Reveal>
                  );
                })}
              </ul>

              <Reveal delayMs={380}>
                <div className="pt-2">
                  <button
                    type="button"
                    onClick={() => openEstimatorWith("margins")}
                    className={cn(
                      buttonVariants({ variant: "editorial", size: "lg" }),
                      "border-brass/50 bg-brass/15 text-cream hover:bg-brass/25 cursor-pointer"
                    )}
                  >
                    <Calculator className="h-4 w-4 text-brass-soft" aria-hidden="true" />
                    <span>{t("hero.chapter2.cta")}</span>
                  </button>
                </div>
              </Reveal>
            </div>
          </div>
        </section>

        {/* CHAPTER 03 — DEEP BOTANICAL FOREST OLIVE (#22311E) + SYMMETRIC PROFILE CONFIGURATOR */}
        <section
          id="chapter-03"
          className="relative flex min-h-screen items-center overflow-hidden bg-olive text-cream py-24"
        >
          <div className="pointer-events-none absolute inset-0 overflow-hidden">
            <Image
              src="/images/hero/chapter-3-olive.jpg"
              alt=""
              fill
              sizes="100vw"
              className="animate-ken-burns object-cover object-center rtl:-scale-x-100 opacity-90"
            />
            <div className="absolute inset-0 bg-linear-to-r rtl:bg-linear-to-l from-olive-deep/95 via-olive/85 to-olive/25" />
          </div>

          <div className="relative z-10 mx-auto w-full max-w-7xl px-5 sm:px-8">
            <div className="max-w-2xl space-y-7">
              <Reveal>
                <p className="text-xs font-mono tracking-[0.24em] uppercase text-brass-soft">
                  {t("hero.chapter3.eyebrow")}
                </p>
              </Reveal>

              <Reveal delayMs={80}>
                <h2 className="font-editorial text-5xl sm:text-6xl lg:text-7xl font-semibold leading-[0.98] text-cream">
                  <span className="block">{t("hero.chapter3.headlineLine1")}</span>
                  <span className="block text-brass-soft">{t("hero.chapter3.headlineLine2")}</span>
                </h2>
              </Reveal>

              <Reveal delayMs={140}>
                <p className="text-base sm:text-lg leading-relaxed text-cream/85">
                  {t("hero.chapter3.description")}
                </p>
              </Reveal>

              <Reveal delayMs={200}>
                <div className="rounded-3xl border border-cream/18 border-t-brass/40 bg-linear-to-br from-obsidian/70 via-obsidian/55 to-olive-deep/70 p-5 sm:p-6 shadow-[0_24px_60px_rgba(0,0,0,0.38)] backdrop-blur-2xl space-y-5">
                  <div
                    className="grid grid-cols-1 gap-2 rounded-2xl border border-cream/12 bg-black/35 p-1.5 sm:grid-cols-3"
                    role="tablist"
                  >
                    {(["solo", "multi", "vision"] as ProfileKey[]).map((key) => {
                      const active = selectedProfile === key;
                      return (
                        <button
                          key={key}
                          type="button"
                          role="tab"
                          aria-selected={active}
                          onClick={() => setSelectedProfile(key)}
                          className={cn(
                            "flex flex-col items-start justify-center rounded-xl px-3.5 py-2.5 text-start transition-all duration-300 ease-[cubic-bezier(0.16,1,0.3,1)] cursor-pointer",
                            active
                              ? "bg-linear-to-r from-brass to-brass-soft text-obsidian shadow-[0_6px_20px_rgba(200,146,76,0.35)]"
                              : "text-cream/85 hover:bg-white/[0.08] hover:text-cream"
                          )}
                        >
                          <span className="text-xs font-semibold leading-snug">
                            {t(`hero.chapter3.profiles.${key}.label`)}
                          </span>
                          <span
                            className={cn(
                              "mt-0.5 text-[10px] font-medium uppercase tracking-wider",
                              active ? "text-obsidian/75" : "text-brass-soft/85"
                            )}
                          >
                            {t(`hero.chapter3.profiles.${key}.badge`)}
                          </span>
                        </button>
                      );
                    })}
                  </div>

                  <p
                    key={selectedProfile}
                    className="animate-hero-enter text-sm leading-relaxed text-cream/90 px-1"
                  >
                    {t(`hero.chapter3.profiles.${selectedProfile}.summary`)}
                  </p>

                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    {activeProfileModules.map((mod) => (
                      <div
                        key={mod}
                        className="group flex items-center gap-3 rounded-xl border border-brass/30 bg-linear-to-r from-brass/15 via-white/[0.05] to-transparent px-4 py-3 text-xs font-medium text-cream transition-all duration-200 hover:-translate-y-0.5 hover:border-brass/65 hover:from-brass/24"
                      >
                        <span className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-brass/25 text-brass-soft transition-transform duration-200 group-hover:scale-110">
                          <Check className="h-3.5 w-3.5" aria-hidden="true" />
                        </span>
                        <span className="leading-snug">{mod}</span>
                      </div>
                    ))}
                  </div>

                  <div className="flex justify-end pt-1">
                    <button
                      type="button"
                      onClick={() => openEstimatorWith(selectedProfile)}
                      className="inline-flex items-center gap-2 text-xs font-semibold text-brass-soft hover:text-cream transition-colors cursor-pointer"
                    >
                      <Calculator className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>{t("hero.chapter3.cta")}</span>
                      <ArrowRight className="h-3.5 w-3.5 rtl:rotate-180" aria-hidden="true" />
                    </button>
                  </div>
                </div>
              </Reveal>
            </div>
          </div>
        </section>

        {/* CHAPTER 04 — FULL-BLEED GOLDEN-HOUR CAFÉ INTERIOR + OPEN EDITORIAL DAY-IN-THE-LIFE TIMELINE */}
        <section
          id="architecture"
          className="relative flex min-h-screen items-center overflow-hidden bg-[#140B08] py-28 text-cream"
        >
          {/* Full-Bleed Architectural Golden-Hour Café Backdrop */}
          <div className="pointer-events-none absolute inset-0 overflow-hidden">
            <Image
              src="/images/hero/chapter-4-lounge.jpg"
              alt=""
              fill
              sizes="100vw"
              className="animate-ken-burns object-cover object-center rtl:-scale-x-100 opacity-95"
            />
            <div className="absolute inset-0 bg-linear-to-r rtl:bg-linear-to-l from-[#120A07]/95 via-[#160B07]/78 to-[#120A07]/15" />
            <div className="absolute inset-x-0 bottom-0 h-28 bg-linear-to-t from-[#120A07] to-transparent" />
          </div>

          <div className="relative z-10 mx-auto w-full max-w-7xl px-5 sm:px-8 space-y-12">
            {/* Editorial Headline */}
            <div className="max-w-xl space-y-4">
              <Reveal>
                <p className="text-xs font-mono tracking-[0.24em] uppercase text-brass-soft">
                  {t("pillars.eyebrow")}
                </p>
              </Reveal>
              <Reveal delayMs={70}>
                <h2 className="font-editorial text-5xl sm:text-6xl font-semibold leading-[0.98] tracking-tight text-cream">
                  <span className="block">{t("pillars.titleLine1")}</span>
                  <span className="block text-brass-soft">{t("pillars.titleLine2")}</span>
                </h2>
              </Reveal>
              <Reveal delayMs={130}>
                <p className="text-base text-cream/80 leading-relaxed">{t("pillars.subtitle")}</p>
              </Reveal>
            </div>

            {/* Open Architectural Hairline Timeline (NO heavy dark boxes — photo breathes on the right!) */}
            <div className="max-w-xl divide-y divide-cream/15 border-t border-b border-cream/15">
              {pillarItems.map((item, idx) => {
                const isOpen = activeMoment === idx;
                return (
                  <Reveal key={item.title} delayMs={150 + idx * 60}>
                    <button
                      type="button"
                      onClick={() => setActiveMoment(idx)}
                      onMouseEnter={() => setActiveMoment(idx)}
                      className="group relative w-full py-5 text-start transition-all duration-300 cursor-pointer"
                    >
                      {/* Luminous Vertical Brass Rail for Active Row */}
                      <span
                        aria-hidden="true"
                        className={cn(
                          "absolute inset-y-3 start-0 w-0.5 rounded-full transition-all duration-300",
                          isOpen
                            ? "bg-brass-soft shadow-[0_0_12px_rgba(223,182,126,0.8)]"
                            : "bg-transparent group-hover:bg-cream/25"
                        )}
                      />

                      <div className="ps-5 space-y-2">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-3">
                            <span
                              className={cn(
                                "inline-flex items-center gap-1.5 font-mono text-xs tracking-wider transition-colors",
                                isOpen ? "text-brass-soft font-semibold" : "text-cream/55"
                              )}
                            >
                              <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                              {item.time}
                            </span>
                            <span className="text-[11px] font-mono uppercase tracking-[0.18em] text-cream/50">
                              {item.tag}
                            </span>
                          </div>
                          <span
                            className={cn(
                              "rounded-full border px-2.5 py-0.5 text-[10px] font-medium transition-all duration-300",
                              isOpen
                                ? "border-brass/50 bg-brass/20 text-brass-soft"
                                : "border-cream/15 text-cream/55"
                            )}
                          >
                            {item.outcome}
                          </span>
                        </div>

                        <h3
                          className={cn(
                            "font-editorial text-2xl sm:text-[26px] font-semibold leading-snug transition-colors duration-300",
                            isOpen ? "text-cream" : "text-cream/72 group-hover:text-cream"
                          )}
                        >
                          {item.title}
                        </h3>

                        <div
                          className={cn(
                            "overflow-hidden transition-all duration-400 ease-[cubic-bezier(0.16,1,0.3,1)]",
                            isOpen ? "max-h-32 opacity-100 pt-1" : "max-h-0 opacity-0"
                          )}
                        >
                          <p className="text-sm leading-relaxed text-cream/80">{item.body}</p>
                        </div>
                      </div>
                    </button>
                  </Reveal>
                );
              })}
            </div>

            {/* Single Clean Closing Decision Strip */}
            <Reveal delayMs={320}>
              <div className="flex flex-wrap items-center gap-4 pt-2">
                <Link
                  href="/register"
                  className={cn(
                    buttonVariants({ variant: "gold", size: "lg" }),
                    "btn-sheen shadow-[0_12px_32px_rgba(200,146,76,0.35)]"
                  )}
                >
                  <span>{t("ctaBanner.primaryCta")}</span>
                  <ArrowRight className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />
                </Link>
                <Link
                  href="/login"
                  className={cn(
                    buttonVariants({ variant: "editorial", size: "lg" }),
                    "border-cream/30 bg-black/25 text-cream hover:bg-cream/12 backdrop-blur-md"
                  )}
                >
                  <span>{t("ctaBanner.secondaryCta")}</span>
                </Link>
              </div>
            </Reveal>
          </div>
        </section>
      </main>

      {/* Flagship Animated Executive Footer */}
      <SiteFooter />

      {/* Interactive Financial Profitability Simulator Modal */}
      <CafeEstimatorModal
        open={estimatorOpen}
        onClose={() => setEstimatorOpen(false)}
        initialPreset={estimatorPreset}
      />

      {/* Compact Scroll-to-Top Button */}
      <button
        type="button"
        onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}
        aria-label="Retour en haut"
        className={cn(
          "fixed bottom-6 end-6 z-40 inline-flex h-11 w-11 items-center justify-center rounded-full border border-brass/50 bg-espresso text-brass-soft shadow-[0_12px_30px_rgba(44,14,6,0.4)] transition-all duration-300 ease-[cubic-bezier(0.34,1.56,0.64,1)] hover:scale-110 active:scale-95 cursor-pointer",
          deepScrolled
            ? "translate-y-0 opacity-100"
            : "pointer-events-none translate-y-6 opacity-0"
        )}
      >
        <ArrowUp className="h-4 w-4" aria-hidden="true" />
      </button>
    </div>
  );
}
