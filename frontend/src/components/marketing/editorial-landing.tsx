"use client";

import * as React from "react";
import Image from "next/image";
import { useTranslations } from "next-intl";
import {
  ArrowRight,
  ArrowUp,
  Check,
  ChevronRight,
  Globe2,
  Lock,
  Menu,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  TrendingUp,
  X,
} from "lucide-react";
import { Link } from "@/i18n/navigation";
import { Badge } from "@/components/ui/badge";
import { BrandLogo } from "@/components/ui/brand-logo";
import { buttonVariants } from "@/components/ui/button";
import { LocaleSwitcher } from "@/components/ui/locale-switcher";
import { Reveal } from "@/components/ui/motion-primitives";
import { ThemeToggle } from "@/components/ui/theme-provider";
import { SiteFooter } from "@/components/marketing/site-footer";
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
  { id: "architecture", num: "04", navKey: "architecture", isDarkSurface: false },
];

const PILLAR_ICONS = [Lock, Globe2, ShieldCheck, TrendingUp] as const;

export function EditorialLanding() {
  const t = useTranslations();
  const [activeChapter, setActiveChapter] = React.useState<string>("chapter-01");
  const [selectedProfile, setSelectedProfile] = React.useState<ProfileKey>("solo");
  const [scrolled, setScrolled] = React.useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = React.useState(false);

  React.useEffect(() => {
    const onScroll = () => {
      setScrolled(window.scrollY > 28);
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

  const currentChapterMeta =
    CHAPTERS.find((c) => c.id === activeChapter) ?? CHAPTERS[0]!;
  const navOnDark = currentChapterMeta.isDarkSurface;

  const chapter2Highlights = t.raw("hero.chapter2.highlights") as string[];
  const pillarItems = t.raw("pillars.items") as Array<{
    tag: string;
    title: string;
    body: string;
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
              ? "bg-obsidian/60 text-cream border-cream/15"
              : "bg-cream/85 text-obsidian border-obsidian/10 dark:bg-obsidian/80 dark:text-cream dark:border-cream/15"
          )}
        >
          <div className="flex h-[68px] items-center justify-between gap-4 px-4 sm:px-6">
            <Link href="/" className="shrink-0">
              <BrandLogo
                size="sm"
                title={t("brand.name")}
                onDark={navOnDark}
              />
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

              {/* Animated Mobile Drawer Toggle */}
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
              mobileMenuOpen ? "max-h-[420px] opacity-100 border-t border-current/10" : "max-h-0 opacity-0"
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
                  className={cn(
                    buttonVariants({ variant: "secondary", size: "sm" }),
                    "w-full"
                  )}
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

      {/* Vertical Chapter Progress Rail (end-side, RTL-aware) */}
      <aside
        aria-label="Chapter progress"
        className={cn(
          "fixed end-4 top-1/2 z-30 hidden -translate-y-1/2 lg:flex flex-col items-center gap-3 rounded-full px-2 py-3.5 backdrop-blur-sm transition-colors duration-500",
          navOnDark ? "text-cream/85" : "text-obsidian/70 dark:text-cream/75"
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
          {/* Preserved Studio Backdrop Image with Subtle Cinematic Ken Burns Motion */}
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
                  onClick={() => jumpTo("chapter-02")}
                  className={cn(
                    buttonVariants({ variant: "editorial", size: "lg" }),
                    "border-obsidian/30 bg-white/55 text-obsidian hover:bg-white/85 backdrop-blur-sm cursor-pointer"
                  )}
                >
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

          <button
            type="button"
            onClick={() => jumpTo("chapter-02")}
            className="animate-pulse-ring absolute bottom-7 start-1/2 -translate-x-1/2 rtl:translate-x-1/2 z-10 inline-flex items-center gap-2 rounded-full border border-obsidian/15 bg-cream/90 px-5 py-2 text-[11px] font-semibold tracking-widest uppercase text-obsidian/80 hover:text-obsidian backdrop-blur-md transition-transform hover:scale-105 cursor-pointer"
          >
            <span>{t("hero.scrollCue")}</span>
          </button>
        </section>

        {/* CHAPTER 02 — DEEP ROASTED MAHOGANY ESPRESSO (#4A190C) */}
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

              <ul className="grid grid-cols-1 sm:grid-cols-2 gap-3.5 pt-2">
                {chapter2Highlights.map((item, idx) => (
                  <Reveal key={item} delayMs={180 + idx * 65}>
                    <li className="group flex h-full items-start gap-3 rounded-2xl border border-cream/15 bg-obsidian/40 p-4 text-sm text-cream/92 backdrop-blur-md transition-all duration-300 hover:-translate-y-1 hover:border-brass/50 hover:bg-obsidian/55">
                      <span className="mt-0.5 inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-brass/20 text-brass-soft transition-transform duration-300 group-hover:scale-110">
                        <Check className="h-3.5 w-3.5" aria-hidden="true" />
                      </span>
                      <span>{item}</span>
                    </li>
                  </Reveal>
                ))}
              </ul>

              <Reveal delayMs={380}>
                <div className="pt-2">
                  <Link
                    href="/register"
                    className={cn(
                      buttonVariants({ variant: "gold", size: "lg" }),
                      "btn-sheen group shadow-lg"
                    )}
                  >
                    <span>{t("hero.chapter2.cta")}</span>
                    <ChevronRight
                      className="h-4 w-4 transition-transform group-hover:translate-x-1 rtl:rotate-180 rtl:group-hover:-translate-x-1"
                      aria-hidden="true"
                    />
                  </Link>
                </div>
              </Reveal>
            </div>
          </div>
        </section>

        {/* CHAPTER 03 — DEEP BOTANICAL FOREST OLIVE (#22311E) + INTERACTIVE MODULAR CONFIGURATOR */}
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

              {/* Interactive Profile Switcher with Smooth State Transitions */}
              <Reveal delayMs={200}>
                <div className="rounded-2xl border border-cream/18 bg-obsidian/50 p-5 sm:p-6 shadow-2xl backdrop-blur-xl space-y-5">
                  <div className="flex flex-wrap items-center gap-2" role="tablist">
                    <SlidersHorizontal
                      className="me-1 hidden h-4 w-4 text-brass-soft sm:inline"
                      aria-hidden="true"
                    />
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
                            "inline-flex items-center gap-2 rounded-full px-4 py-2 text-xs font-semibold transition-all duration-300 ease-[cubic-bezier(0.34,1.56,0.64,1)] cursor-pointer",
                            active
                              ? "scale-[1.03] bg-brass text-obsidian shadow-md"
                              : "border border-cream/25 text-cream/85 hover:bg-cream/12 hover:border-cream/40"
                          )}
                        >
                          <span>{t(`hero.chapter3.profiles.${key}.label`)}</span>
                          <span
                            className={cn(
                              "rounded-full px-2 py-0.5 text-[10px]",
                              active
                                ? "bg-obsidian/15 text-obsidian"
                                : "bg-cream/12 text-brass-soft"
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
                    className="animate-hero-enter text-sm leading-relaxed text-cream/88"
                  >
                    {t(`hero.chapter3.profiles.${selectedProfile}.summary`)}
                  </p>

                  <div className="flex flex-wrap gap-2">
                    {activeProfileModules.map((mod) => (
                      <span
                        key={mod}
                        className="inline-flex items-center gap-1.5 rounded-xl border border-brass/35 bg-brass/14 px-3.5 py-1.5 text-xs font-medium text-cream transition-transform duration-200 hover:-translate-y-0.5"
                      >
                        <Check className="h-3.5 w-3.5 text-brass-soft" aria-hidden="true" />
                        {mod}
                      </span>
                    ))}
                  </div>
                </div>
              </Reveal>

              <Reveal delayMs={280}>
                <div className="pt-1">
                  <Link
                    href="/register"
                    className={cn(
                      buttonVariants({ variant: "gold", size: "lg" }),
                      "btn-sheen group shadow-lg"
                    )}
                  >
                    <span>{t("hero.chapter3.cta")}</span>
                    <ArrowRight
                      className="h-4 w-4 transition-transform group-hover:translate-x-1 rtl:rotate-180"
                      aria-hidden="true"
                    />
                  </Link>
                </div>
              </Reveal>
            </div>
          </div>
        </section>

        {/* SECTION 04 — WHY CAFÉ OWNERS CHOOSE US (BUSINESS VALUE BENTO) */}
        <section
          id="architecture"
          className="border-t border-border bg-background py-24 text-foreground"
        >
          <div className="mx-auto max-w-7xl px-5 sm:px-8 space-y-14">
            <Reveal>
              <div className="max-w-2xl space-y-4">
                <Badge variant="brass">{t("pillars.eyebrow")}</Badge>
                <h2 className="font-editorial text-4xl sm:text-5xl font-semibold tracking-tight text-foreground">
                  {t("pillars.title")}
                </h2>
                <p className="text-base text-muted-foreground leading-relaxed">
                  {t("pillars.subtitle")}
                </p>
              </div>
            </Reveal>

            <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-4">
              {pillarItems.map((item, idx) => {
                const Icon = PILLAR_ICONS[idx % PILLAR_ICONS.length] ?? ShieldCheck;
                return (
                  <Reveal key={item.title} delayMs={idx * 75}>
                    <article className="group relative flex h-full flex-col justify-between overflow-hidden rounded-2xl border border-border bg-card p-6 transition-all duration-300 ease-[cubic-bezier(0.16,1,0.3,1)] hover:-translate-y-1.5 hover:border-brass/60 hover:shadow-[0_18px_40px_rgba(74,25,12,0.09)]">
                      <div
                        aria-hidden="true"
                        className="absolute inset-x-0 top-0 h-0.5 bg-linear-to-r from-transparent via-brass/0 to-transparent transition-all duration-300 group-hover:via-brass"
                      />
                      <div className="space-y-4">
                        <div className="flex items-center justify-between">
                          <span className="inline-flex h-11 w-11 items-center justify-center rounded-xl border border-brass/25 bg-brass/10 text-primary transition-transform duration-300 group-hover:scale-110 group-hover:bg-espresso group-hover:text-brass-soft">
                            <Icon className="h-5 w-5" aria-hidden="true" />
                          </span>
                          <span className="font-mono text-[10px] font-semibold tracking-[0.18em] uppercase text-primary/80">
                            {item.tag}
                          </span>
                        </div>
                        <h3 className="text-lg font-semibold tracking-tight text-foreground">
                          {item.title}
                        </h3>
                        <p className="text-sm leading-relaxed text-muted-foreground">
                          {item.body}
                        </p>
                      </div>
                    </article>
                  </Reveal>
                );
              })}
            </div>

            {/* High-Conversion Luxury Closing Banner */}
            <Reveal delayMs={120}>
              <div className="relative overflow-hidden rounded-3xl border border-brass/35 bg-linear-to-br from-espresso via-espresso-deep to-obsidian p-8 sm:p-12 text-cream shadow-2xl">
                <div
                  aria-hidden="true"
                  className="pointer-events-none absolute -end-20 -top-20 h-72 w-72 rounded-full bg-brass/20 blur-3xl"
                />
                <div className="relative z-10 flex flex-col items-start justify-between gap-8 lg:flex-row lg:items-center">
                  <div className="max-w-2xl space-y-3">
                    <p className="font-mono text-xs uppercase tracking-[0.2em] text-brass-soft">
                      {t("ctaBanner.eyebrow")}
                    </p>
                    <h2 className="font-editorial text-3xl sm:text-4xl font-semibold leading-tight text-cream">
                      {t("ctaBanner.title")}
                    </h2>
                    <p className="text-sm sm:text-base text-cream/80 leading-relaxed">
                      {t("ctaBanner.subtitle")}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-3 shrink-0">
                    <Link
                      href="/register"
                      className={cn(
                        buttonVariants({ variant: "gold", size: "lg" }),
                        "btn-sheen shadow-lg"
                      )}
                    >
                      <span>{t("ctaBanner.primaryCta")}</span>
                      <ArrowRight className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />
                    </Link>
                    <Link
                      href="/login"
                      className={cn(
                        buttonVariants({ variant: "editorial", size: "lg" }),
                        "border-cream/35 text-cream hover:bg-cream/12"
                      )}
                    >
                      <span>{t("ctaBanner.secondaryCta")}</span>
                    </Link>
                  </div>
                </div>
              </div>
            </Reveal>
          </div>
        </section>
      </main>

      {/* Flagship Executive Hospitality Footer */}
      <SiteFooter onJumpTo={jumpTo} />

      {/* Tasteful Animated Scroll-to-Top Brass Button (zero fake demo chat widget) */}
      <button
        type="button"
        onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}
        aria-label="Retour en haut"
        className={cn(
          "fixed bottom-6 end-6 z-40 inline-flex h-12 w-12 items-center justify-center rounded-full border border-brass/50 bg-espresso text-brass-soft shadow-[0_12px_30px_rgba(44,14,6,0.4)] transition-all duration-300 ease-[cubic-bezier(0.34,1.56,0.64,1)] hover:scale-110 active:scale-95 cursor-pointer",
          scrolled
            ? "translate-y-0 opacity-100"
            : "pointer-events-none translate-y-6 opacity-0"
        )}
      >
        <ArrowUp className="h-5 w-5" aria-hidden="true" />
      </button>
    </div>
  );
}
