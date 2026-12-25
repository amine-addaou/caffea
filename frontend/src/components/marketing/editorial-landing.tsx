"use client";

import * as React from "react";
import Image from "next/image";
import { useTranslations } from "next-intl";
import {
  ArrowRight,
  Check,
  ChevronRight,
  Coffee,
  MessageSquare,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";
import { Link } from "@/i18n/navigation";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { LocaleSwitcher } from "@/components/ui/locale-switcher";
import { ThemeToggle } from "@/components/ui/theme-provider";
import { cn } from "@/lib/utils";

type ProfileKey = "solo" | "multi" | "vision";

interface ChapterMeta {
  id: string;
  num: string;
  isDarkSurface: boolean;
}

const CHAPTERS: ChapterMeta[] = [
  { id: "chapter-01", num: "01", isDarkSurface: false },
  { id: "chapter-02", num: "02", isDarkSurface: true },
  { id: "chapter-03", num: "03", isDarkSurface: true },
  { id: "architecture", num: "04", isDarkSurface: false },
];

export function EditorialLanding() {
  const t = useTranslations();
  const [activeChapter, setActiveChapter] = React.useState<string>("chapter-01");
  const [selectedProfile, setSelectedProfile] = React.useState<ProfileKey>("solo");
  const [assistantOpen, setAssistantOpen] = React.useState(false);
  const [selectedPromptIdx, setSelectedPromptIdx] = React.useState<number>(0);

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
      { threshold: [0.35, 0.6], rootMargin: "-10% 0px -10% 0px" }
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
  const assistantPrompts = t.raw("assistantPreview.prompts") as Array<{
    question: string;
    answer: string;
  }>;
  const activeProfileModules = t.raw(
    `hero.chapter3.profiles.${selectedProfile}.modules`
  ) as string[];

  const jumpTo = (id: string) => {
    document.getElementById(id)?.scrollIntoView({ behavior: "smooth" });
  };

  return (
    <div className="relative min-h-screen bg-background text-foreground selection:bg-brass/30">
      {/* Translucent Editorial Top Bar — adapts seamlessly to Cream / Espresso / Olive chapters */}
      <header
        className={cn(
          "fixed inset-x-0 top-0 z-40 transition-colors duration-500 backdrop-blur-md border-b",
          navOnDark
            ? "bg-obsidian/35 text-cream border-cream/15"
            : "bg-cream/80 text-obsidian border-obsidian/10 dark:bg-obsidian/75 dark:text-cream dark:border-cream/15"
        )}
      >
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-5 sm:px-8">
          <div className="flex items-center gap-7">
            <Link
              href="/"
              className="flex items-center gap-2.5 text-sm font-semibold tracking-[0.18em] uppercase"
            >
              <span className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-current/25 bg-brass/20">
                <Coffee className="h-4 w-4 text-brass" aria-hidden="true" />
              </span>
              <span className="hidden sm:inline">{t("brand.name")}</span>
            </Link>

            <nav
              aria-label="Primary"
              className="hidden md:flex items-center gap-5 text-xs tracking-wide opacity-85"
            >
              <button
                type="button"
                onClick={() => jumpTo("chapter-01")}
                className="hover:opacity-100 transition-opacity cursor-pointer"
              >
                {t("nav.platform")}
              </button>
              <span className="opacity-30" aria-hidden="true">/</span>
              <button
                type="button"
                onClick={() => jumpTo("chapter-03")}
                className="hover:opacity-100 transition-opacity cursor-pointer"
              >
                {t("nav.modules")}
              </button>
              <span className="opacity-30" aria-hidden="true">/</span>
              <button
                type="button"
                onClick={() => jumpTo("architecture")}
                className="hover:opacity-100 transition-opacity cursor-pointer"
              >
                {t("nav.architecture")}
              </button>
              <span className="opacity-30" aria-hidden="true">/</span>
              <Link href="/design-system" className="hover:opacity-100 transition-opacity">
                {t("nav.designSystem")}
              </Link>
            </nav>
          </div>

          <div className="flex items-center gap-2.5">
            <LocaleSwitcher />
            <ThemeToggle />
            <Link
              href="/login"
              className="hidden sm:inline-flex px-3 py-1.5 text-xs font-medium opacity-85 hover:opacity-100 transition-opacity"
            >
              {t("auth.loginLink")}
            </Link>
            <Link
              href="/register"
              className={cn(
                buttonVariants({ variant: "editorial", size: "sm" }),
                "hidden sm:inline-flex"
              )}
            >
              <span>{t("auth.registerLink")}</span>
            </Link>
          </div>
        </div>
      </header>

      {/* Vertical Chapter Progress Rail (end-side, RTL-aware) */}
      <aside
        aria-label="Chapter progress"
        className={cn(
          "fixed end-4 top-1/2 z-30 hidden -translate-y-1/2 lg:flex flex-col items-center gap-3 rounded-full px-2 py-3.5 backdrop-blur-sm transition-colors duration-500",
          navOnDark ? "text-cream/80" : "text-obsidian/70 dark:text-cream/75"
        )}
      >
        <span className="text-[10px] font-mono tracking-widest opacity-60">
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
                aria-label={`Jump to chapter ${chapter.num}`}
                aria-current={isCurrent ? "step" : undefined}
                className={cn(
                  "rounded-full transition-all duration-300 cursor-pointer",
                  isCurrent
                    ? "h-6 w-2 bg-brass shadow-[0_0_12px_rgba(200,146,76,0.6)]"
                    : "h-2 w-2 border border-current/45 hover:border-current"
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
          className="relative flex min-h-screen items-center overflow-hidden bg-cream text-obsidian pt-20 pb-16"
        >
          {/* Seamless Studio Backdrop Image (auto-flipped in RTL so typography sits on open canvas) */}
          <div className="pointer-events-none absolute inset-0">
            <Image
              src="/images/hero/chapter-1-cream.jpg"
              alt=""
              fill
              priority
              sizes="100vw"
              className="object-cover object-center rtl:-scale-x-100 opacity-95"
            />
            <div className="absolute inset-y-0 start-0 w-full md:w-3/5 bg-linear-to-r rtl:bg-linear-to-l from-cream via-cream/88 to-transparent" />
          </div>

          <div className="relative z-10 mx-auto grid w-full max-w-7xl grid-cols-1 items-center gap-12 px-5 sm:px-8 lg:grid-cols-12">
            <div className="lg:col-span-6 space-y-7">
              <div className="inline-flex items-center gap-2 rounded-full border border-obsidian/15 bg-white/70 px-3.5 py-1.5 text-[11px] font-semibold tracking-[0.14em] uppercase text-obsidian/80 backdrop-blur-sm">
                <ShieldCheck className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                <span>{t("hero.chapter1.pill")}</span>
              </div>

              <p className="text-xs font-mono tracking-[0.22em] uppercase text-obsidian/65">
                {t("hero.chapter1.eyebrow")}
              </p>

              <h1 className="font-editorial text-5xl sm:text-6xl lg:text-7xl font-semibold leading-[0.98] tracking-[-0.02em] text-obsidian">
                <span className="block">{t("hero.chapter1.headlineLine1")}</span>
                <span className="block text-espresso">{t("hero.chapter1.headlineLine2")}</span>
              </h1>

              <p className="max-w-xl text-base sm:text-lg leading-relaxed text-obsidian/78">
                {t("hero.chapter1.description")}
              </p>

              <div className="flex flex-wrap items-center gap-3.5 pt-2">
                <Link
                  href="/dashboard"
                  className={cn(
                    buttonVariants({ variant: "editorialSolid", size: "lg" }),
                    "group"
                  )}
                >
                  <span>{t("hero.chapter1.primaryCta")}</span>
                  <ArrowRight
                    className="h-4 w-4 transition-transform group-hover:translate-x-0.5 rtl:rotate-180 rtl:group-hover:-translate-x-0.5"
                    aria-hidden="true"
                  />
                </Link>
                <Link
                  href="/design-system"
                  className={cn(
                    buttonVariants({ variant: "editorial", size: "lg" }),
                    "border-obsidian/35 text-obsidian hover:bg-obsidian/8"
                  )}
                >
                  <span>{t("hero.chapter1.secondaryCta")}</span>
                </Link>
              </div>
            </div>

            <div className="hidden lg:flex lg:col-span-6 justify-end items-end self-end pb-4">
              <div className="animate-subtle-float rounded-2xl border border-obsidian/12 bg-white/80 p-5 shadow-xl backdrop-blur-md">
                <div className="flex items-center gap-3">
                  <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-espresso text-cream">
                    <Sparkles className="h-5 w-5 text-brass-soft" aria-hidden="true" />
                  </span>
                  <div>
                    <p className="text-[11px] uppercase tracking-wider text-obsidian/60">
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
            className="absolute bottom-6 start-1/2 -translate-x-1/2 rtl:translate-x-1/2 z-10 inline-flex items-center gap-2 rounded-full border border-obsidian/15 bg-cream/85 px-4 py-1.5 text-[11px] font-medium tracking-widest uppercase text-obsidian/70 hover:text-obsidian backdrop-blur-sm cursor-pointer"
          >
            <span>{t("hero.scrollCue")}</span>
          </button>
        </section>

        {/* CHAPTER 02 — DEEP ROASTED MAHOGANY ESPRESSO (#4A190C) */}
        <section
          id="chapter-02"
          className="relative flex min-h-screen items-center overflow-hidden bg-espresso text-cream py-24"
        >
          <div className="pointer-events-none absolute inset-0">
            <Image
              src="/images/hero/chapter-2-espresso.jpg"
              alt=""
              fill
              sizes="100vw"
              className="object-cover object-center rtl:-scale-x-100 opacity-95"
            />
            <div className="absolute inset-0 bg-linear-to-r rtl:bg-linear-to-l from-espresso-deep/95 via-espresso/80 to-espresso/20" />
          </div>

          <div className="relative z-10 mx-auto w-full max-w-7xl px-5 sm:px-8">
            <div className="max-w-2xl space-y-7">
              <p className="text-xs font-mono tracking-[0.24em] uppercase text-brass-soft">
                {t("hero.chapter2.eyebrow")}
              </p>

              <h2 className="font-editorial text-5xl sm:text-6xl lg:text-7xl font-semibold leading-[0.98] text-cream">
                <span className="block">{t("hero.chapter2.headlineLine1")}</span>
                <span className="block text-brass-soft">{t("hero.chapter2.headlineLine2")}</span>
              </h2>

              <p className="text-base sm:text-lg leading-relaxed text-cream/82">
                {t("hero.chapter2.description")}
              </p>

              <ul className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2">
                {chapter2Highlights.map((item) => (
                  <li
                    key={item}
                    className="flex items-start gap-2.5 rounded-xl border border-cream/15 bg-obsidian/35 p-3.5 text-sm text-cream/90 backdrop-blur-md"
                  >
                    <Check
                      className="mt-0.5 h-4 w-4 shrink-0 text-brass-soft"
                      aria-hidden="true"
                    />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>

              <div className="pt-2">
                <Link
                  href="/dashboard"
                  className={cn(
                    buttonVariants({ variant: "editorial", size: "lg" }),
                    "border-cream/45 text-cream hover:bg-cream/12"
                  )}
                >
                  <span>{t("hero.chapter2.cta")}</span>
                  <ChevronRight className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />
                </Link>
              </div>
            </div>
          </div>
        </section>

        {/* CHAPTER 03 — DEEP BOTANICAL FOREST OLIVE (#22311E) + INTERACTIVE MODULAR CONFIGURATOR */}
        <section
          id="chapter-03"
          className="relative flex min-h-screen items-center overflow-hidden bg-olive text-cream py-24"
        >
          <div className="pointer-events-none absolute inset-0">
            <Image
              src="/images/hero/chapter-3-olive.jpg"
              alt=""
              fill
              sizes="100vw"
              className="object-cover object-center rtl:-scale-x-100 opacity-90"
            />
            <div className="absolute inset-0 bg-linear-to-r rtl:bg-linear-to-l from-olive-deep/95 via-olive/85 to-olive/25" />
          </div>

          <div className="relative z-10 mx-auto w-full max-w-7xl px-5 sm:px-8">
            <div className="max-w-2xl space-y-7">
              <p className="text-xs font-mono tracking-[0.24em] uppercase text-brass-soft">
                {t("hero.chapter3.eyebrow")}
              </p>

              <h2 className="font-editorial text-5xl sm:text-6xl lg:text-7xl font-semibold leading-[0.98] text-cream">
                <span className="block">{t("hero.chapter3.headlineLine1")}</span>
                <span className="block text-brass-soft">{t("hero.chapter3.headlineLine2")}</span>
              </h2>

              <p className="text-base sm:text-lg leading-relaxed text-cream/82">
                {t("hero.chapter3.description")}
              </p>

              {/* Interactive Modular Profile Switcher */}
              <div className="rounded-2xl border border-cream/15 bg-obsidian/45 p-5 backdrop-blur-md space-y-4">
                <div className="flex flex-wrap gap-2" role="tablist" aria-label="Cafe profiles">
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
                          "inline-flex items-center gap-2 rounded-full px-4 py-2 text-xs font-semibold transition-all cursor-pointer",
                          active
                            ? "bg-brass text-obsidian shadow-sm"
                            : "border border-cream/25 text-cream/85 hover:bg-cream/10"
                        )}
                      >
                        <span>{t(`hero.chapter3.profiles.${key}.label`)}</span>
                        <span
                          className={cn(
                            "rounded-full px-2 py-0.5 text-[10px]",
                            active ? "bg-obsidian/15 text-obsidian" : "bg-cream/12 text-brass-soft"
                          )}
                        >
                          {t(`hero.chapter3.profiles.${key}.badge`)}
                        </span>
                      </button>
                    );
                  })}
                </div>

                <p className="text-sm leading-relaxed text-cream/85">
                  {t(`hero.chapter3.profiles.${selectedProfile}.summary`)}
                </p>

                <div className="flex flex-wrap gap-2">
                  {activeProfileModules.map((mod) => (
                    <span
                      key={mod}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-brass/30 bg-brass/12 px-3 py-1.5 text-xs font-medium text-cream"
                    >
                      <Check className="h-3.5 w-3.5 text-brass-soft" aria-hidden="true" />
                      {mod}
                    </span>
                  ))}
                </div>
              </div>

              <div className="pt-1">
                <Link
                  href="/dashboard"
                  className={cn(buttonVariants({ variant: "gold", size: "lg" }), "group")}
                >
                  <span>{t("hero.chapter3.cta")}</span>
                  <ArrowRight
                    className="h-4 w-4 transition-transform group-hover:translate-x-0.5 rtl:rotate-180"
                    aria-hidden="true"
                  />
                </Link>
              </div>
            </div>
          </div>
        </section>

        {/* SECTION 04 — ARCHITECTURAL PILLARS & TRUST BENTO */}
        <section
          id="architecture"
          className="border-t border-border bg-background py-24 text-foreground"
        >
          <div className="mx-auto max-w-7xl px-5 sm:px-8 space-y-14">
            <div className="max-w-2xl space-y-4">
              <Badge variant="brass">{t("pillars.eyebrow")}</Badge>
              <h2 className="font-editorial text-4xl sm:text-5xl font-semibold tracking-tight text-foreground">
                {t("pillars.title")}
              </h2>
              <p className="text-base text-muted-foreground leading-relaxed">
                {t("pillars.subtitle")}
              </p>
            </div>

            <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-4">
              {pillarItems.map((item) => (
                <article
                  key={item.title}
                  className="group flex flex-col justify-between rounded-2xl border border-border bg-card p-6 transition-all duration-200 hover:border-brass/50 hover:shadow-md"
                >
                  <div className="space-y-4">
                    <span className="inline-block font-mono text-[11px] font-semibold tracking-[0.18em] uppercase text-primary">
                      {item.tag}
                    </span>
                    <h3 className="text-lg font-semibold tracking-tight text-foreground">
                      {item.title}
                    </h3>
                    <p className="text-sm leading-relaxed text-muted-foreground">
                      {item.body}
                    </p>
                  </div>
                </article>
              ))}
            </div>
          </div>
        </section>
      </main>

      {/* Luxury Editorial Footer */}
      <footer className="border-t border-border bg-muted/40 py-10 text-sm text-muted-foreground">
        <div className="mx-auto flex max-w-7xl flex-col gap-3 px-5 sm:flex-row sm:items-center sm:justify-between sm:px-8">
          <p className="font-medium text-foreground">{t("footer.rights")}</p>
          <p className="text-xs">{t("footer.phase")}</p>
        </div>
      </footer>

      {/* Floating Burnished-Gold AI Assistant FAB (elevating the golden FAB motif from the reel) */}
      <button
        type="button"
        onClick={() => setAssistantOpen(true)}
        aria-label={t("assistantPreview.buttonLabel")}
        className="fixed bottom-6 end-6 z-40 inline-flex h-14 w-14 items-center justify-center rounded-full bg-brass text-obsidian shadow-[0_12px_30px_rgba(200,146,76,0.45)] transition-transform duration-200 hover:scale-105 active:scale-95 cursor-pointer"
      >
        <MessageSquare className="h-6 w-6" aria-hidden="true" />
      </button>

      {/* Interactive AI Owner Assistant Preview Drawer */}
      {assistantOpen ? (
        <div
          className="fixed inset-0 z-50 flex justify-end bg-obsidian/55 backdrop-blur-xs"
          role="dialog"
          aria-modal="true"
          aria-label={t("assistantPreview.title")}
        >
          <div className="flex h-full w-full max-w-md flex-col border-s border-border bg-card text-foreground shadow-2xl">
            <div className="flex items-start justify-between gap-4 border-b border-border p-5">
              <div className="space-y-1">
                <Badge variant="brass">{t("assistantPreview.badge")}</Badge>
                <h3 className="font-editorial text-2xl font-semibold">
                  {t("assistantPreview.title")}
                </h3>
                <p className="text-xs text-muted-foreground">
                  {t("assistantPreview.subtitle")}
                </p>
              </div>
              <Button
                variant="ghost"
                size="icon"
                aria-label="Close assistant preview"
                onClick={() => setAssistantOpen(false)}
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </Button>
            </div>

            <div className="flex-1 space-y-4 overflow-y-auto p-5">
              <div className="space-y-2">
                {assistantPrompts.map((item, idx) => {
                  const active = idx === selectedPromptIdx;
                  return (
                    <button
                      key={item.question}
                      type="button"
                      onClick={() => setSelectedPromptIdx(idx)}
                      className={cn(
                        "w-full rounded-xl border px-4 py-3 text-start text-sm transition-colors cursor-pointer",
                        active
                          ? "border-brass bg-brass/10 font-medium text-foreground"
                          : "border-border bg-background text-muted-foreground hover:border-brass/40 hover:text-foreground"
                      )}
                    >
                      {item.question}
                    </button>
                  );
                })}
              </div>

              {assistantPrompts[selectedPromptIdx] ? (
                <div className="rounded-2xl border border-brass/30 bg-muted/60 p-4 space-y-2">
                  <div className="flex items-center gap-2 text-xs font-semibold text-primary">
                    <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{t("assistantPreview.title")}</span>
                  </div>
                  <p className="text-sm leading-relaxed text-foreground">
                    {assistantPrompts[selectedPromptIdx]!.answer}
                  </p>
                </div>
              ) : null}
            </div>

            <div className="border-t border-border p-4 text-xs text-muted-foreground">
              {t("assistantPreview.footerNote")}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
