"use client";

import * as React from "react";
import Image from "next/image";
import { useLocale, useTranslations } from "next-intl";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  ArrowRight,
  BarChart3,
  Building2,
  Calculator,
  CalendarDays,
  Check,
  Clock,
  Coffee,
  Coins,
  Copy,
  Eye,
  Flame,
  Gauge,
  LayoutGrid,
  Printer,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  Store,
  Target,
  TrendingUp,
  Users,
  Utensils,
  Wallet,
  X,
} from "lucide-react";
import { Link } from "@/i18n/navigation";
import { buttonVariants } from "@/components/ui/button";
import {
  CURRENCY_CONFIGS,
  buildInputFromProfile,
  calculateCafeSimulation,
  clampToStep,
  formatSimulatorMoney,
  type CafeSimulationInput,
  type SimulatorChallengeKey,
  type SimulatorCurrency,
  type SimulatorProfileId,
  type SimulatorScenario,
} from "@/lib/cafe-simulator";
import { cn } from "@/lib/utils";

export type EstimatorPreset = "solo" | "multi" | "vision" | "margins";

interface CafeEstimatorModalProps {
  open: boolean;
  onClose: () => void;
  initialPreset?: EstimatorPreset;
}

type InputTab = "activity" | "costs" | "priorities";
type ResultView = "pnl" | "projection";

const ALL_CHALLENGES: SimulatorChallengeKey[] = [
  "waste",
  "rush",
  "loyalty",
  "margins",
  "tables",
  "suppliers",
];

const PROFILE_META: {
  id: SimulatorProfileId;
  icon: typeof Coffee;
}[] = [
  { id: "neighborhood", icon: Coffee },
  { id: "specialty", icon: Sparkles },
  { id: "bistro", icon: Utensils },
  { id: "chain", icon: Building2 },
];

function escapeHtml(text: string): string {
  return text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function presetToProfile(preset: EstimatorPreset): {
  profile: SimulatorProfileId;
  includeVision: boolean;
} {
  if (preset === "multi") return { profile: "chain", includeVision: false };
  if (preset === "margins") return { profile: "bistro", includeVision: false };
  if (preset === "vision") return { profile: "chain", includeVision: true };
  return { profile: "specialty", includeVision: false };
}

export function CafeEstimatorModal({
  open,
  onClose,
  initialPreset = "solo",
}: CafeEstimatorModalProps) {
  const t = useTranslations("estimator");
  const locale = useLocale();

  const [activeProfile, setActiveProfile] = React.useState<SimulatorProfileId>("specialty");
  const [input, setInput] = React.useState<CafeSimulationInput>(() =>
    buildInputFromProfile("specialty", "MAD", "realistic")
  );
  const [inputTab, setInputTab] = React.useState<InputTab>("activity");
  const [resultView, setResultView] = React.useState<ResultView>("pnl");
  const [copied, setCopied] = React.useState(false);

  React.useEffect(() => {
    if (!open) return;
    const syncPreset = () => {
      const mapped = presetToProfile(initialPreset);
      setActiveProfile(mapped.profile);
      setInput((prev) => ({
        ...buildInputFromProfile(mapped.profile, prev.currency, prev.scenario),
        includeVision: mapped.includeVision,
      }));
    };
    void Promise.resolve().then(syncPreset);
  }, [open, initialPreset]);

  React.useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  const result = React.useMemo(() => calculateCafeSimulation(input), [input]);

  if (!open) return null;

  const currencyCfg = CURRENCY_CONFIGS[input.currency];
  const fmt = (amount: number) => formatSimulatorMoney(amount, input.currency, locale);

  const handleSelectProfile = (profileId: SimulatorProfileId) => {
    setActiveProfile(profileId);
    setInput((prev) => buildInputFromProfile(profileId, prev.currency, prev.scenario));
  };

  const handleCurrencyChange = (nextCurrency: SimulatorCurrency) => {
    if (nextCurrency === input.currency) return;
    const prevCfg = CURRENCY_CONFIGS[input.currency];
    const nextCfg = CURRENCY_CONFIGS[nextCurrency];
    const ratio = nextCfg.scaleFromMad / prevCfg.scaleFromMad;
    setInput((prev) => ({
      ...prev,
      currency: nextCurrency,
      avgTicket: clampToStep(
        prev.avgTicket * ratio,
        nextCfg.ticketMin,
        nextCfg.ticketMax,
        nextCfg.ticketStep
      ),
      fixedMonthlyCostPerBranch: clampToStep(
        prev.fixedMonthlyCostPerBranch * ratio,
        nextCfg.fixedMin,
        nextCfg.fixedMax,
        nextCfg.fixedStep
      ),
    }));
  };

  const handleToggleChallenge = (key: SimulatorChallengeKey) => {
    setInput((prev) => {
      const exists = prev.challenges.includes(key);
      if (exists && prev.challenges.length === 1) return prev;
      return {
        ...prev,
        challenges: exists
          ? prev.challenges.filter((c) => c !== key)
          : [...prev.challenges, key],
      };
    });
  };

  const recommendedTierLabel = t(`tiers.${result.recommendedTier}`);

  const actionPlan: string[] = [
    input.challenges.includes("rush") || input.challenges.includes("tables")
      ? t("roadmap.qrService")
      : t("roadmap.menuSetup"),
    input.challenges.includes("waste") || input.challenges.includes("suppliers")
      ? t("roadmap.stockControl")
      : t("roadmap.supplierPortal"),
    input.challenges.includes("loyalty")
      ? t("roadmap.loyaltyLaunch")
      : t("roadmap.marginReview"),
  ];

  const maxLever = Math.max(
    1,
    result.monthlyWasteSavings,
    result.monthlyBasketNetGain,
    result.monthlyThroughputNetGain
  );

  const buildPlainSummary = () =>
    [
      `AI CAFÉ INTELLIGENCE — ${t("badge")}`,
      `${t("profileLabel")}: ${t(`profiles.${activeProfile}.name`)} · ${recommendedTierLabel} · ${t(`scenarios.${input.scenario}`)}`,
      "",
      `--- ${t("pnlTitle")} ---`,
      `${t("monthlyRevenueLabel")}: ${fmt(result.monthlyRevenue)} -> ${fmt(result.optimizedMonthlyRevenue)}`,
      `${t("netProfitLabel")}: ${fmt(result.currentNetProfit)} (${result.currentNetMarginPct}%) -> ${fmt(result.optimizedNetProfit)} (${result.optimizedNetMarginPct}%)`,
      `${t("primeCostLabel")}: ${result.primeCostPct}% (${t(`primeStatus.${result.primeCostStatus}`)})`,
      `${t("breakEvenLabel")}: ${t("dayPrefix")} ${result.breakEvenDayOfMonth} -> ${t("dayPrefix")} ${result.optimizedBreakEvenDay} (${result.breakEvenDailyOrdersPerBranch} ${t("ordersPerDayShort")})`,
      "",
      `--- ${t("monthlyImpactLabel")} ---`,
      `+${fmt(result.totalMonthlyNetGain)} / ${t("monthUnit")} (+${fmt(result.totalAnnualNetGain)} / ${t("yearUnit")})`,
      `• ${t("leverWaste")}: +${fmt(result.monthlyWasteSavings)}`,
      `• ${t("leverBasket")}: +${fmt(result.monthlyBasketNetGain)}`,
      `• ${t("leverRush")}: +${fmt(result.monthlyThroughputNetGain)}`,
      `• ${t("leverHours")}: ${result.monthlyHoursSaved}h / ${t("monthUnit")} (~${result.equivalentWorkDaysSaved} ${t("workDaysUnit")})`,
      `• ${t("rentMonthsLabel")}: ${result.rentMonthsRecoveredPerYear} ${t("monthsShort")}`,
      "",
      `--- ${t("roadmapTitle")} ---`,
      ...actionPlan.map((step, idx) => `${idx + 1}. ${step}`),
    ].join("\n");

  const handleCopySummary = async () => {
    try {
      await navigator.clipboard.writeText(buildPlainSummary());
      setCopied(true);
      setTimeout(() => setCopied(false), 2400);
    } catch {
      // Clipboard unavailable
    }
  };

  const handlePrintReport = () => {
    const win = window.open("", "_blank", "width=920,height=780");
    if (!win) return;
    const isRtl = locale === "ar" || locale === "ary";
    const html = `<!doctype html>
<html lang="${escapeHtml(locale)}" dir="${isRtl ? "rtl" : "ltr"}">
<head>
  <meta charset="utf-8" />
  <title>AI CAFÉ INTELLIGENCE — ${escapeHtml(t("badge"))}</title>
  <style>
    body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #1a1512; background: #faf7f2; margin: 0; padding: 32px; }
    .sheet { max-width: 820px; margin: 0 auto; background: #ffffff; border: 1px solid #e5dbce; border-radius: 16px; overflow: hidden; }
    .head { background: linear-gradient(135deg, #2a1007, #140804); color: #f3ece1; padding: 28px 32px; border-bottom: 3px solid #c8924c; }
    .head h1 { margin: 6px 0 4px; font-size: 26px; font-weight: 600; }
    .eyebrow { color: #dfb67e; font-size: 11px; letter-spacing: 0.16em; text-transform: uppercase; }
    .body { padding: 28px 32px; }
    .grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; margin-bottom: 22px; }
    .kpi { background: #faf7f2; border: 1px solid #e5dbce; border-radius: 12px; padding: 14px; }
    .kpi .lbl { font-size: 11px; color: #665b52; text-transform: uppercase; letter-spacing: 0.06em; }
    .kpi .val { font-size: 22px; font-weight: 700; color: #4a190c; margin-top: 4px; }
    table { width: 100%; border-collapse: collapse; margin: 14px 0 22px; font-size: 13px; }
    th, td { padding: 10px 12px; border-bottom: 1px solid #ece3d7; text-align: start; }
    th { background: #f6efe6; color: #4a190c; font-weight: 600; }
    .bold { font-weight: 700; color: #2d6f4e; }
    ol { padding-inline-start: 20px; font-size: 13px; line-height: 1.6; }
    .foot { margin-top: 22px; padding-top: 14px; border-top: 1px solid #e5dbce; font-size: 11px; color: #665b52; }
  </style>
</head>
<body>
  <div class="sheet">
    <div class="head">
      <div class="eyebrow">AI CAFÉ INTELLIGENCE · ${escapeHtml(t("badge"))}</div>
      <h1>${escapeHtml(t("title"))}</h1>
      <div style="font-size:13px;opacity:0.85">${escapeHtml(t(`profiles.${activeProfile}.name`))} · ${escapeHtml(recommendedTierLabel)} · ${escapeHtml(t(`scenarios.${input.scenario}`))}</div>
    </div>
    <div class="body">
      <div class="grid">
        <div class="kpi"><div class="lbl">${escapeHtml(t("monthlyImpactLabel"))}</div><div class="val">+${escapeHtml(fmt(result.totalMonthlyNetGain))}</div></div>
        <div class="kpi"><div class="lbl">${escapeHtml(t("annualImpactLabel"))}</div><div class="val">+${escapeHtml(fmt(result.totalAnnualNetGain))}</div></div>
        <div class="kpi"><div class="lbl">${escapeHtml(t("breakEvenLabel"))}</div><div class="val">${escapeHtml(t("dayPrefix"))} ${result.breakEvenDayOfMonth} → ${result.optimizedBreakEvenDay}</div></div>
      </div>
      <h3 style="margin:0 0 8px;color:#4a190c">${escapeHtml(t("pnlTitle"))}</h3>
      <table>
        <thead><tr><th>${escapeHtml(t("pnlColMetric"))}</th><th>${escapeHtml(t("pnlColCurrent"))}</th><th>${escapeHtml(t("pnlColOptimized"))}</th></tr></thead>
        <tbody>
          <tr><td>${escapeHtml(t("monthlyRevenueLabel"))}</td><td>${escapeHtml(fmt(result.monthlyRevenue))}</td><td class="bold">${escapeHtml(fmt(result.optimizedMonthlyRevenue))}</td></tr>
          <tr><td>${escapeHtml(t("foodCostRow"))} (${input.foodCostPct}%)</td><td>-${escapeHtml(fmt(result.monthlyFoodCost))}</td><td>-${escapeHtml(fmt(Math.max(0, result.monthlyFoodCost - result.monthlyWasteSavings)))}</td></tr>
          <tr><td>${escapeHtml(t("laborRow"))} (${input.laborPct}%)</td><td>-${escapeHtml(fmt(result.monthlyLaborCost))}</td><td>-${escapeHtml(fmt(result.monthlyLaborCost))}</td></tr>
          <tr><td>${escapeHtml(t("fixedRow"))}</td><td>-${escapeHtml(fmt(result.totalFixedCosts))}</td><td>-${escapeHtml(fmt(result.totalFixedCosts))}</td></tr>
          <tr><td><strong>${escapeHtml(t("netProfitLabel"))}</strong></td><td><strong>${escapeHtml(fmt(result.currentNetProfit))} (${result.currentNetMarginPct}%)</strong></td><td class="bold">${escapeHtml(fmt(result.optimizedNetProfit))} (${result.optimizedNetMarginPct}%)</td></tr>
        </tbody>
      </table>
      <h3 style="margin:0 0 8px;color:#4a190c">${escapeHtml(t("roadmapTitle"))}</h3>
      <ol>${actionPlan.map((s) => `<li>${escapeHtml(s)}</li>`).join("")}</ol>
      <div class="foot">${escapeHtml(t("disclaimer"))}</div>
    </div>
  </div>
  <script>window.onload = function(){ window.print(); };</script>
</body>
</html>`;
    win.document.open();
    win.document.write(html);
    win.document.close();
  };

  const handleSaveAndRegister = () => {
    try {
      sessionStorage.setItem(
        "aci_simulator_snapshot",
        JSON.stringify({
          profile: activeProfile,
          currency: input.currency,
          branches: input.branches,
          dailyOrders: input.dailyOrdersPerBranch,
          recommendedTier: result.recommendedTier,
        })
      );
    } catch {
      // Ignore storage restrictions
    }
    onClose();
  };

  const primeBadgeStyle =
    result.primeCostStatus === "healthy"
      ? "border-sage/40 bg-sage/12 text-sage"
      : result.primeCostStatus === "watch"
        ? "border-brass/50 bg-brass/15 text-primary"
        : "border-terracotta/45 bg-terracotta/12 text-terracotta";

  const leverItems = [
    {
      key: "waste",
      title: t("leverWaste"),
      sub: t("leverWasteSub", { pct: input.wastePct }),
      value: result.monthlyWasteSavings,
      badge: null as string | null,
      pctWidth: Math.min(100, Math.round((result.monthlyWasteSavings / maxLever) * 100)),
    },
    {
      key: "basket",
      title: t("leverBasket"),
      sub: t("leverBasketSub"),
      value: result.monthlyBasketNetGain,
      badge: `+${fmt(result.monthlyBasketRevenueLift)} ${t("revShort")}`,
      pctWidth: Math.min(100, Math.round((result.monthlyBasketNetGain / maxLever) * 100)),
    },
    {
      key: "rush",
      title: t("leverRush"),
      sub: t("leverRushSub"),
      value: result.monthlyThroughputNetGain,
      badge: `+${fmt(result.monthlyThroughputRevenueLift)} ${t("revShort")}`,
      pctWidth: Math.min(100, Math.round((result.monthlyThroughputNetGain / maxLever) * 100)),
    },
  ];

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-obsidian/80 p-2 sm:p-4 backdrop-blur-md animate-hero-enter"
      role="dialog"
      aria-modal="true"
      aria-labelledby="estimator-modal-title"
    >
      <div className="relative flex max-h-[94vh] w-full max-w-[1160px] flex-col overflow-hidden rounded-[26px] border border-brass/45 bg-card text-foreground shadow-[0_38px_110px_rgba(0,0,0,0.72)]">
        {/* ============================================================
            1. COMPACT LUXURY MAHOGANY HEADER (STICKY TOP)
        ============================================================ */}
        <header className="relative shrink-0 overflow-hidden bg-[#190A05] text-cream border-b border-brass/35">
          <Image
            src="/images/hero/chapter-4-lounge.jpg"
            alt=""
            fill
            sizes="1200px"
            aria-hidden="true"
            className="object-cover object-center opacity-22 animate-ken-burns"
          />
          <div
            aria-hidden="true"
            className="absolute inset-0 bg-linear-to-r from-[#170803]/97 via-[#291108]/92 to-[#130602]/95"
          />
          <div
            aria-hidden="true"
            className="relative z-10 h-[2px] w-full bg-linear-to-r from-espresso via-brass-soft to-espresso animate-gold-beam"
          />

          <div className="relative z-10 flex flex-wrap items-center justify-between gap-3 px-5 py-3.5 sm:px-7">
            <div className="flex items-center gap-3.5 min-w-0">
              <div className="relative hidden h-11 w-11 shrink-0 overflow-hidden rounded-xl border border-brass/55 shadow-[0_0_20px_rgba(200,146,76,0.3)] sm:block">
                <Image
                  src="/images/brand-logo.jpg"
                  alt="AI CAFÉ INTELLIGENCE"
                  fill
                  sizes="44px"
                  className="object-cover scale-110"
                />
              </div>
              <div className="min-w-0">
                <div className="inline-flex items-center gap-1.5 text-[10px] font-mono font-semibold uppercase tracking-[0.2em] text-brass-soft">
                  <Calculator className="h-3 w-3 shrink-0" aria-hidden="true" />
                  <span>{t("badge")}</span>
                </div>
                <h2
                  id="estimator-modal-title"
                  className="font-editorial text-xl sm:text-2xl font-semibold leading-tight text-cream truncate"
                >
                  {t("title")}
                </h2>
              </div>
            </div>

            {/* Right Controls: Scenario + Currency + Close */}
            <div className="flex flex-wrap items-center gap-2 shrink-0">
              {/* Scenario Switcher */}
              <div
                role="group"
                aria-label={t("scenarioAria")}
                className="hidden md:inline-flex items-center rounded-full border border-cream/15 bg-black/35 p-0.5"
              >
                {(["conservative", "realistic", "ambitious"] as SimulatorScenario[]).map((sc) => (
                  <button
                    key={sc}
                    type="button"
                    onClick={() => setInput((p) => ({ ...p, scenario: sc }))}
                    className={cn(
                      "rounded-full px-2.5 py-1 text-[11px] font-semibold transition-all duration-200 cursor-pointer",
                      input.scenario === sc
                        ? "bg-cream text-obsidian shadow-xs"
                        : "text-cream/70 hover:text-cream"
                    )}
                  >
                    {t(`scenarios.${sc}`)}
                  </button>
                ))}
              </div>

              {/* Multi-Currency Switcher */}
              <div
                role="group"
                aria-label={t("currencyLabel")}
                className="inline-flex items-center rounded-full border border-brass/40 bg-black/40 p-0.5"
              >
                {(["MAD", "EUR", "USD"] as SimulatorCurrency[]).map((curr) => (
                  <button
                    key={curr}
                    type="button"
                    onClick={() => handleCurrencyChange(curr)}
                    className={cn(
                      "rounded-full px-2.5 py-1 text-[11px] font-mono font-semibold transition-all duration-200 cursor-pointer",
                      input.currency === curr
                        ? "bg-linear-to-b from-brass-soft to-brass text-obsidian shadow-xs"
                        : "text-cream/70 hover:text-cream"
                    )}
                  >
                    {curr}
                  </button>
                ))}
              </div>

              <button
                type="button"
                onClick={onClose}
                aria-label={t("close")}
                className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-cream/20 bg-white/[0.06] text-cream/85 hover:bg-white/15 hover:border-brass/50 transition-all cursor-pointer"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
          </div>
        </header>

        {/* ============================================================
            2. SLEEK ONE-CLICK PROFILE TEMPLATE RIBBON
        ============================================================ */}
        <div className="shrink-0 border-b border-border bg-muted/45 px-5 py-2.5 sm:px-7">
          <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
            {PROFILE_META.map(({ id, icon: Icon }) => {
              const isSelected = activeProfile === id;
              return (
                <button
                  key={id}
                  type="button"
                  onClick={() => handleSelectProfile(id)}
                  className={cn(
                    "group flex items-center gap-2.5 rounded-xl border px-3 py-2 text-start transition-all duration-200 cursor-pointer",
                    isSelected
                      ? "border-brass bg-espresso text-cream shadow-sm"
                      : "border-border bg-card text-foreground hover:border-brass/50"
                  )}
                >
                  <span
                    className={cn(
                      "inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-lg transition-colors",
                      isSelected
                        ? "bg-brass text-obsidian"
                        : "bg-muted text-primary group-hover:bg-brass/15"
                    )}
                  >
                    <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                  </span>
                  <div className="min-w-0">
                    <p className="truncate text-xs font-semibold">
                      {t(`profiles.${id}.name`)}
                    </p>
                    <p
                      className={cn(
                        "truncate text-[10px]",
                        isSelected ? "text-cream/75" : "text-muted-foreground"
                      )}
                    >
                      {t(`profiles.${id}.hint`)}
                    </p>
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {/* ============================================================
            3. SINGLE BALANCED SCROLLABLE 2-COLUMN BODY
        ============================================================ */}
        <div className="flex-1 overflow-y-auto">
          <div className="grid grid-cols-1 lg:grid-cols-12 min-h-full">
            {/* LEFT COLUMN: Clean 3-Tab Parameter Studio */}
            <div className="flex flex-col justify-between bg-background p-5 sm:p-6 lg:col-span-5 lg:border-e lg:border-border space-y-5">
              <div className="space-y-4">
                {/* 3-Tab Selector */}
                <div
                  role="tablist"
                  aria-label={t("tabsAria")}
                  className="grid grid-cols-3 gap-1 rounded-xl border border-border bg-muted/60 p-1"
                >
                  {(
                    [
                      { id: "activity", icon: Store, label: t("tabs.activity") },
                      { id: "costs", icon: Wallet, label: t("tabs.costs") },
                      { id: "priorities", icon: SlidersHorizontal, label: t("tabs.priorities") },
                    ] as const
                  ).map((tab) => {
                    const TabIcon = tab.icon;
                    const active = inputTab === tab.id;
                    return (
                      <button
                        key={tab.id}
                        type="button"
                        role="tab"
                        aria-selected={active}
                        onClick={() => setInputTab(tab.id)}
                        className={cn(
                          "flex items-center justify-center gap-1.5 rounded-lg px-2 py-2 text-xs font-semibold transition-all duration-200 cursor-pointer",
                          active
                            ? "bg-espresso text-cream shadow-xs"
                            : "text-muted-foreground hover:text-foreground"
                        )}
                      >
                        <TabIcon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                        <span className="truncate">{tab.label}</span>
                      </button>
                    );
                  })}
                </div>

                {/* Mobile Scenario Switcher */}
                <div className="flex md:hidden items-center justify-center gap-1 rounded-xl border border-border bg-card p-1">
                  {(["conservative", "realistic", "ambitious"] as SimulatorScenario[]).map((sc) => (
                    <button
                      key={sc}
                      type="button"
                      onClick={() => setInput((p) => ({ ...p, scenario: sc }))}
                      className={cn(
                        "flex-1 rounded-lg py-1.5 text-[11px] font-semibold transition-all cursor-pointer",
                        input.scenario === sc
                          ? "bg-brass text-obsidian"
                          : "text-muted-foreground"
                      )}
                    >
                      {t(`scenarios.${sc}`)}
                    </button>
                  ))}
                </div>

                {/* TAB 1: ACTIVITY & VOLUME */}
                {inputTab === "activity" ? (
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 animate-hero-enter">
                    <SliderCard
                      icon={Store}
                      label={t("branchesLabel")}
                      displayValue={`${input.branches}`}
                      min={1}
                      max={25}
                      step={1}
                      value={input.branches}
                      onChange={(v) => setInput((p) => ({ ...p, branches: v }))}
                    />
                    <SliderCard
                      icon={CalendarDays}
                      label={t("openDaysLabel")}
                      displayValue={`${input.openDaysPerMonth} ${t("daysUnit")}`}
                      min={20}
                      max={30}
                      step={1}
                      value={input.openDaysPerMonth}
                      onChange={(v) => setInput((p) => ({ ...p, openDaysPerMonth: v }))}
                    />
                    <SliderCard
                      icon={TrendingUp}
                      label={t("ordersLabel")}
                      displayValue={`${input.dailyOrdersPerBranch}`}
                      min={20}
                      max={600}
                      step={10}
                      value={input.dailyOrdersPerBranch}
                      onChange={(v) => setInput((p) => ({ ...p, dailyOrdersPerBranch: v }))}
                    />
                    <SliderCard
                      icon={Coins}
                      label={t("ticketLabel")}
                      displayValue={fmt(input.avgTicket)}
                      min={currencyCfg.ticketMin}
                      max={currencyCfg.ticketMax}
                      step={currencyCfg.ticketStep}
                      value={input.avgTicket}
                      onChange={(v) => setInput((p) => ({ ...p, avgTicket: v }))}
                    />
                    <SliderCard
                      icon={LayoutGrid}
                      label={t("tablesLabel")}
                      displayValue={`${input.tablesPerBranch}`}
                      min={4}
                      max={100}
                      step={2}
                      value={input.tablesPerBranch}
                      onChange={(v) => setInput((p) => ({ ...p, tablesPerBranch: v }))}
                    />
                    <SliderCard
                      icon={Users}
                      label={t("staffLabel")}
                      displayValue={`${input.staffCount}`}
                      min={2}
                      max={60}
                      step={1}
                      value={input.staffCount}
                      onChange={(v) => setInput((p) => ({ ...p, staffCount: v }))}
                    />
                  </div>
                ) : null}

                {/* TAB 2: REAL COSTS & PRIME COST */}
                {inputTab === "costs" ? (
                  <div className="space-y-3 animate-hero-enter">
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                      <SliderCard
                        icon={Coffee}
                        label={t("foodCostLabel")}
                        hint={t("foodCostHint")}
                        displayValue={`${input.foodCostPct} %`}
                        min={18}
                        max={48}
                        step={1}
                        value={input.foodCostPct}
                        onChange={(v) => setInput((p) => ({ ...p, foodCostPct: v }))}
                      />
                      <SliderCard
                        icon={Users}
                        label={t("laborCostLabel")}
                        hint={t("laborCostHint")}
                        displayValue={`${input.laborPct} %`}
                        min={12}
                        max={42}
                        step={1}
                        value={input.laborPct}
                        onChange={(v) => setInput((p) => ({ ...p, laborPct: v }))}
                      />
                      <SliderCard
                        icon={Building2}
                        label={t("fixedCostLabel")}
                        hint={t("fixedCostHint")}
                        displayValue={fmt(input.fixedMonthlyCostPerBranch)}
                        min={currencyCfg.fixedMin}
                        max={currencyCfg.fixedMax}
                        step={currencyCfg.fixedStep}
                        value={input.fixedMonthlyCostPerBranch}
                        onChange={(v) =>
                          setInput((p) => ({ ...p, fixedMonthlyCostPerBranch: v }))
                        }
                      />
                      <SliderCard
                        icon={Flame}
                        label={t("wasteRateLabel")}
                        hint={t("wasteRateHint")}
                        displayValue={`${input.wastePct.toFixed(1)} %`}
                        min={2}
                        max={12}
                        step={0.5}
                        value={input.wastePct}
                        onChange={(v) => setInput((p) => ({ ...p, wastePct: v }))}
                      />
                    </div>

                    <div className="rounded-xl border border-border bg-card p-3.5 space-y-1.5">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="inline-flex items-center gap-1.5 text-xs font-semibold">
                          <Gauge className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                          {t("primeCostLabel")}
                        </span>
                        <span
                          className={cn(
                            "rounded-full border px-2.5 py-0.5 text-[11px] font-mono font-semibold",
                            primeBadgeStyle
                          )}
                        >
                          {result.primeCostPct} % · {t(`primeStatus.${result.primeCostStatus}`)}
                        </span>
                      </div>
                      <p className="text-[11px] leading-relaxed text-muted-foreground">
                        {t("primeCostExplain")}
                      </p>
                    </div>
                  </div>
                ) : null}

                {/* TAB 3: PRIORITIES & OPTIONAL VISION */}
                {inputTab === "priorities" ? (
                  <div className="space-y-3.5 animate-hero-enter">
                    <p className="text-xs font-medium text-muted-foreground">
                      {t("challengesLabel")}
                    </p>
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                      {ALL_CHALLENGES.map((key) => {
                        const active = input.challenges.includes(key);
                        return (
                          <button
                            key={key}
                            type="button"
                            onClick={() => handleToggleChallenge(key)}
                            className={cn(
                              "flex items-center justify-between gap-2 rounded-xl border px-3 py-2.5 text-start text-xs font-semibold transition-all duration-200 cursor-pointer",
                              active
                                ? "border-brass bg-espresso text-cream shadow-xs"
                                : "border-border bg-card text-foreground hover:border-brass/55"
                            )}
                          >
                            <span className="leading-snug">{t(`challenges.${key}`)}</span>
                            {active ? (
                              <Check
                                className="h-3.5 w-3.5 shrink-0 text-brass-soft animate-pop-spring"
                                aria-hidden="true"
                              />
                            ) : null}
                          </button>
                        );
                      })}
                    </div>

                    <label className="flex items-start gap-3 rounded-xl border border-border bg-card p-3.5 cursor-pointer hover:border-brass/50 transition-colors">
                      <input
                        type="checkbox"
                        checked={input.includeVision}
                        onChange={(e) =>
                          setInput((p) => ({ ...p, includeVision: e.target.checked }))
                        }
                        className="mt-0.5 h-4 w-4 rounded accent-brass cursor-pointer"
                      />
                      <div className="space-y-0.5">
                        <p className="flex items-center gap-1.5 text-xs font-semibold text-foreground">
                          <Eye className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                          <span>{t("visionOptionTitle")}</span>
                        </p>
                        <p className="text-[11px] leading-relaxed text-muted-foreground">
                          {t("visionOptionSub")}
                        </p>
                      </div>
                    </label>
                  </div>
                ) : null}
              </div>

              {/* Financial Balance Health Bar */}
              <div className="rounded-xl border border-border bg-card p-4 space-y-2.5">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold text-foreground">{t("healthScoreLabel")}</span>
                  <span className="font-mono font-bold text-primary">
                    {result.healthScore} / 100
                  </span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-muted">
                  <div
                    className="h-full rounded-full bg-linear-to-r from-espresso via-brass to-sage transition-all duration-500"
                    style={{ width: `${result.healthScore}%` }}
                  />
                </div>
                <div className="grid grid-cols-2 gap-2 pt-1 text-[11px] text-muted-foreground">
                  <div className="flex items-center justify-between rounded-lg bg-muted/50 px-2.5 py-1.5">
                    <span>{t("monthlyOrdersShort")}</span>
                    <strong className="font-mono text-foreground">
                      {new Intl.NumberFormat(locale === "en" ? "en-US" : "fr-FR").format(
                        result.monthlyOrders
                      )}
                    </strong>
                  </div>
                  <div className="flex items-center justify-between rounded-lg bg-muted/50 px-2.5 py-1.5">
                    <span>{t("revPerTableShort")}</span>
                    <strong className="font-mono text-foreground">
                      {fmt(result.revenuePerTablePerDay)}/{t("dayShort")}
                    </strong>
                  </div>
                </div>
              </div>
            </div>

            {/* RIGHT COLUMN: Executive Dark Mahogany CFO Dashboard */}
            <div className="bg-linear-to-br from-[#231009] via-[#170A06] to-[#100603] p-5 sm:p-6 text-cream lg:col-span-7 space-y-4">
              {/* SINGLE WIDE HERO GAIN BANNER (NEVER WRAPS UGLY!) */}
              <div className="rounded-2xl border border-brass/45 bg-linear-to-r from-brass/18 via-white/[0.04] to-white/[0.02] p-5">
                <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-[10px] font-mono uppercase tracking-[0.18em] text-brass-soft">
                        {t("monthlyImpactLabel")}
                      </span>
                      <span className="rounded-full border border-brass/40 bg-brass/15 px-2.5 py-0.5 text-[10px] font-semibold text-brass-soft">
                        {recommendedTierLabel}
                      </span>
                    </div>
                    <p className="font-editorial text-4xl sm:text-[42px] font-semibold leading-none text-brass-soft tabular-nums-clean">
                      +{fmt(result.totalMonthlyNetGain)}
                    </p>
                    <p className="text-xs text-cream/80 pt-0.5">
                      {t("annualImpactLabel")} :{" "}
                      <strong className="font-mono text-cream">
                        +{fmt(result.totalAnnualNetGain)}
                      </strong>{" "}
                      <span className="text-cream/55">
                        · {result.rentMonthsRecoveredPerYear} {t("monthsShort")}{" "}
                        {t("fixedShort")}
                      </span>
                    </p>
                  </div>

                  {/* Two Clean Side Metric Pills */}
                  <div className="grid grid-cols-2 gap-2.5 sm:w-[270px] shrink-0">
                    <div className="rounded-xl border border-cream/15 bg-black/30 px-3 py-2.5">
                      <p className="text-[10px] uppercase tracking-wider text-cream/60">
                        {t("optimizedMarginLabel")}
                      </p>
                      <p className="mt-1 font-mono text-lg font-bold text-cream tabular-nums-clean">
                        {result.optimizedNetMarginPct.toFixed(1)}%
                      </p>
                      <p className="text-[10px] font-mono text-[#7CE0AD]">
                        +{result.marginPointGain.toFixed(1)} pts
                      </p>
                    </div>
                    <div className="rounded-xl border border-cream/15 bg-black/30 px-3 py-2.5">
                      <p className="text-[10px] uppercase tracking-wider text-cream/60">
                        {t("breakEvenLabel")}
                      </p>
                      <p className="mt-1 font-mono text-lg font-bold text-cream tabular-nums-clean">
                        {t("dayPrefix")} {result.optimizedBreakEvenDay}
                      </p>
                      <p className="text-[10px] text-cream/65 truncate">
                        {t("breakEvenOrdersHint", {
                          orders: result.breakEvenDailyOrdersPerBranch,
                        })}
                      </p>
                    </div>
                  </div>
                </div>
              </div>

              {/* CLEAN VIEW SWITCHER BAR */}
              <div className="flex items-center justify-between gap-2">
                <div className="inline-flex w-full sm:w-auto items-center gap-1 rounded-xl border border-cream/15 bg-black/30 p-1">
                  <button
                    type="button"
                    onClick={() => setResultView("pnl")}
                    className={cn(
                      "flex-1 sm:flex-initial inline-flex items-center justify-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition-all cursor-pointer",
                      resultView === "pnl"
                        ? "bg-cream text-obsidian shadow-xs"
                        : "text-cream/75 hover:text-cream"
                    )}
                  >
                    <Target className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{t("views.pnl")}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => setResultView("projection")}
                    className={cn(
                      "flex-1 sm:flex-initial inline-flex items-center justify-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition-all cursor-pointer",
                      resultView === "projection"
                        ? "bg-cream text-obsidian shadow-xs"
                        : "text-cream/75 hover:text-cream"
                    )}
                  >
                    <BarChart3 className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{t("views.projection")}</span>
                  </button>
                </div>

                <span className="hidden sm:inline-flex items-center gap-1.5 text-[11px] text-cream/65">
                  <Clock className="h-3.5 w-3.5 text-brass-soft" aria-hidden="true" />
                  <span>
                    {t("leverHours")}:{" "}
                    <strong className="font-mono text-cream">{result.monthlyHoursSaved}h</strong>
                  </span>
                </span>
              </div>

              {/* VIEW 1: P&L TABLE + LEVERS */}
              {resultView === "pnl" ? (
                <div className="space-y-3.5 animate-hero-enter">
                  {/* Comparative Monthly P&L */}
                  <div className="overflow-hidden rounded-2xl border border-cream/12 bg-white/[0.025]">
                    <div className="grid grid-cols-12 border-b border-cream/10 bg-white/[0.03] px-4 py-2 text-[10px] font-mono uppercase tracking-wider text-cream/55">
                      <span className="col-span-6">{t("pnlTitle")}</span>
                      <span className="col-span-3 text-end">{t("pnlColCurrent")}</span>
                      <span className="col-span-3 text-end text-brass-soft">
                        {t("pnlColOptimized")}
                      </span>
                    </div>
                    <div className="divide-y divide-cream/8 text-xs">
                      <div className="grid grid-cols-12 px-4 py-2.5">
                        <span className="col-span-6 text-cream/90">{t("monthlyRevenueLabel")}</span>
                        <span className="col-span-3 text-end font-mono text-cream/75">
                          {fmt(result.monthlyRevenue)}
                        </span>
                        <span className="col-span-3 text-end font-mono font-semibold text-cream">
                          {fmt(result.optimizedMonthlyRevenue)}
                        </span>
                      </div>
                      <div className="grid grid-cols-12 px-4 py-2.5">
                        <span className="col-span-6 text-cream/75">
                          {t("foodCostRow")} ({input.foodCostPct}%)
                        </span>
                        <span className="col-span-3 text-end font-mono text-cream/65">
                          -{fmt(result.monthlyFoodCost)}
                        </span>
                        <span className="col-span-3 text-end font-mono text-[#7CE0AD]">
                          -{fmt(Math.max(0, result.monthlyFoodCost - result.monthlyWasteSavings))}
                        </span>
                      </div>
                      <div className="grid grid-cols-12 px-4 py-2.5">
                        <span className="col-span-6 text-cream/75">
                          {t("overheadRow")} ({input.laborPct}% + {t("fixedShort")})
                        </span>
                        <span className="col-span-3 text-end font-mono text-cream/65">
                          -{fmt(result.monthlyLaborCost + result.totalFixedCosts)}
                        </span>
                        <span className="col-span-3 text-end font-mono text-cream/75">
                          -{fmt(result.monthlyLaborCost + result.totalFixedCosts)}
                        </span>
                      </div>
                      <div className="grid grid-cols-12 bg-brass/12 px-4 py-2.5 font-semibold">
                        <span className="col-span-6 text-cream">{t("netProfitLabel")}</span>
                        <span
                          className={cn(
                            "col-span-3 text-end font-mono",
                            result.currentNetProfit < 0 ? "text-[#F29C8E]" : "text-cream/85"
                          )}
                        >
                          {fmt(result.currentNetProfit)}
                        </span>
                        <span className="col-span-3 text-end font-mono text-brass-soft">
                          {fmt(result.optimizedNetProfit)}
                        </span>
                      </div>
                    </div>
                  </div>

                  {/* Proportional Animated Value Levers */}
                  <div className="space-y-2">
                    {leverItems.map((lever) => (
                      <div
                        key={lever.key}
                        className="rounded-xl border border-cream/10 bg-white/[0.03] px-4 py-2.5 space-y-1.5"
                      >
                        <div className="flex items-center justify-between gap-2 text-xs">
                          <div className="min-w-0">
                            <p className="font-semibold text-cream">{lever.title}</p>
                            <p className="text-[11px] text-cream/60">{lever.sub}</p>
                          </div>
                          <div className="text-end shrink-0">
                            <p className="font-mono text-sm font-semibold text-brass-soft">
                              +{fmt(lever.value)}
                            </p>
                            {lever.badge ? (
                              <p className="text-[10px] font-mono text-cream/55">{lever.badge}</p>
                            ) : null}
                          </div>
                        </div>
                        <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/10">
                          <div
                            className="h-full rounded-full bg-linear-to-r from-brass to-brass-soft transition-all duration-500"
                            style={{ width: `${Math.max(12, lever.pctWidth)}%` }}
                          />
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              ) : (
                /* VIEW 2: 12-MONTH CURVE + UNIT ECONOMICS + 30-DAY PLAN */
                <div className="space-y-3.5 animate-hero-enter">
                  <div className="rounded-2xl border border-cream/12 bg-white/[0.03] p-4 space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p className="text-xs font-semibold text-cream">{t("chartTitle")}</p>
                        <p className="text-[11px] text-cream/60">{t("chartSubtitle")}</p>
                      </div>
                      <div className="flex items-center gap-3 text-[10px] font-mono">
                        <span className="inline-flex items-center gap-1 text-brass-soft">
                          <span className="h-2 w-2 rounded-full bg-brass" />
                          {t("pnlColOptimized")}
                        </span>
                        <span className="inline-flex items-center gap-1 text-cream/60">
                          <span className="h-2 w-2 rounded-full bg-cream/45" />
                          {t("pnlColCurrent")}
                        </span>
                      </div>
                    </div>

                    <div className="h-[185px] w-full min-w-0">
                      <ResponsiveContainer width="100%" height="100%">
                        <AreaChart
                          data={result.projection12m}
                          margin={{ top: 8, right: 8, left: 0, bottom: 0 }}
                        >
                          <defs>
                            <linearGradient id="simGoldFill" x1="0" y1="0" x2="0" y2="1">
                              <stop offset="5%" stopColor="#DFB67E" stopOpacity={0.45} />
                              <stop offset="95%" stopColor="#C8924C" stopOpacity={0.02} />
                            </linearGradient>
                          </defs>
                          <CartesianGrid
                            stroke="rgba(243,236,225,0.08)"
                            strokeDasharray="3 3"
                            vertical={false}
                          />
                          <XAxis
                            dataKey="label"
                            tick={{ fill: "rgba(243,236,225,0.6)", fontSize: 10 }}
                            axisLine={false}
                            tickLine={false}
                          />
                          <YAxis hide domain={["auto", "auto"]} />
                          <Tooltip
                            contentStyle={{
                              backgroundColor: "#1A0B06",
                              border: "1px solid rgba(200,146,76,0.45)",
                              borderRadius: "12px",
                              fontSize: "11px",
                              color: "#F3ECE1",
                            }}
                            formatter={(val) => fmt(Number(val ?? 0))}
                          />
                          <Area
                            type="monotone"
                            dataKey="currentCumulative"
                            name={t("pnlColCurrent")}
                            stroke="rgba(243,236,225,0.45)"
                            strokeWidth={1.5}
                            strokeDasharray="4 4"
                            fill="none"
                          />
                          <Area
                            type="monotone"
                            dataKey="optimizedCumulative"
                            name={t("pnlColOptimized")}
                            stroke="#DFB67E"
                            strokeWidth={2.5}
                            fill="url(#simGoldFill)"
                          />
                        </AreaChart>
                      </ResponsiveContainer>
                    </div>
                  </div>

                  {/* Unit Economics + Rent Months Strip */}
                  <div className="grid grid-cols-3 gap-2.5 text-center">
                    <div className="rounded-xl border border-cream/10 bg-white/[0.03] p-3">
                      <p className="text-[10px] text-cream/60">{t("revPerStaffShort")}</p>
                      <p className="mt-1 font-mono text-sm font-semibold text-cream">
                        {fmt(result.revenuePerStaffPerMonth)}
                      </p>
                    </div>
                    <div className="rounded-xl border border-cream/10 bg-white/[0.03] p-3">
                      <p className="text-[10px] text-cream/60">{t("leverHours")}</p>
                      <p className="mt-1 font-mono text-sm font-semibold text-cream">
                        {result.monthlyHoursSaved}h ({result.equivalentWorkDaysSaved}j)
                      </p>
                    </div>
                    <div className="rounded-xl border border-brass/35 bg-brass/12 p-3">
                      <p className="text-[10px] text-brass-soft">{t("rentMonthsLabel")}</p>
                      <p className="mt-1 font-mono text-sm font-semibold text-brass-soft">
                        {result.rentMonthsRecoveredPerYear} {t("monthsShort")}
                      </p>
                    </div>
                  </div>

                  {/* 30-Day Roadmap */}
                  <div className="rounded-2xl border border-cream/12 bg-white/[0.03] p-4 space-y-2.5">
                    <p className="text-[11px] font-mono uppercase tracking-[0.14em] text-brass-soft">
                      {t("roadmapTitle")}
                    </p>
                    <ol className="space-y-2 text-xs text-cream/90">
                      {actionPlan.map((step, i) => (
                        <li key={step} className="flex items-start gap-2.5">
                          <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full border border-brass/50 bg-brass/20 text-[10px] font-mono font-semibold text-brass-soft">
                            {i + 1}
                          </span>
                          <span className="leading-snug">{step}</span>
                        </li>
                      ))}
                    </ol>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* ============================================================
            4. STICKY FULL-WIDTH EXECUTIVE ACTION FOOTER
        ============================================================ */}
        <footer className="shrink-0 flex flex-wrap items-center justify-between gap-3 border-t border-border bg-card px-5 py-3.5 sm:px-7">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => void handleCopySummary()}
              className="inline-flex items-center gap-1.5 rounded-full border border-border bg-background px-3.5 py-2 text-xs font-semibold text-foreground hover:border-brass/60 transition-colors cursor-pointer"
            >
              {copied ? (
                <>
                  <Check className="h-3.5 w-3.5 text-sage" aria-hidden="true" />
                  <span>{t("copied")}</span>
                </>
              ) : (
                <>
                  <Copy className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                  <span>{t("copySummary")}</span>
                </>
              )}
            </button>

            <button
              type="button"
              onClick={handlePrintReport}
              className="inline-flex items-center gap-1.5 rounded-full border border-border bg-background px-3.5 py-2 text-xs font-semibold text-foreground hover:border-brass/60 transition-colors cursor-pointer"
            >
              <Printer className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
              <span>{t("printReport")}</span>
            </button>
          </div>

          <p className="hidden xl:flex items-center gap-1.5 text-[11px] text-muted-foreground max-w-md truncate">
            <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-sage" aria-hidden="true" />
            <span className="truncate">{t("disclaimer")}</span>
          </p>

          <Link
            href="/register"
            onClick={handleSaveAndRegister}
            className={cn(
              buttonVariants({ variant: "gold", size: "md" }),
              "btn-sheen shadow-[0_8px_24px_rgba(200,146,76,0.35)]"
            )}
          >
            <span>{t("ctaStart")}</span>
            <ArrowRight className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />
          </Link>
        </footer>
      </div>
    </div>
  );
}

interface SliderCardProps {
  icon: typeof Store;
  label: string;
  hint?: string;
  displayValue: string;
  min: number;
  max: number;
  step: number;
  value: number;
  onChange: (value: number) => void;
}

function SliderCard({
  icon: Icon,
  label,
  hint,
  displayValue,
  min,
  max,
  step,
  value,
  onChange,
}: SliderCardProps) {
  return (
    <div className="rounded-xl border border-border bg-card p-3.5 space-y-2 shadow-[0_1px_3px_rgba(26,21,18,0.04)] hover:border-brass/50 transition-colors">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <span className="flex items-center gap-1.5 text-[11px] font-semibold text-foreground">
            <Icon className="h-3.5 w-3.5 shrink-0 text-primary" aria-hidden="true" />
            <span className="truncate">{label}</span>
          </span>
          {hint ? (
            <p className="mt-0.5 text-[10px] text-muted-foreground truncate">{hint}</p>
          ) : null}
        </div>
        <span className="font-mono text-sm font-bold text-primary shrink-0 tabular-nums-clean">
          {displayValue}
        </span>
      </div>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="range-luxury"
      />
    </div>
  );
}
