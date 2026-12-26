"use client";

import * as React from "react";
import { useLocale, useTranslations } from "next-intl";
import {
  ArrowRight,
  Calculator,
  Check,
  Clock,
  Coins,
  Copy,
  Sparkles,
  Store,
  TrendingUp,
  Users,
  X,
} from "lucide-react";
import { Link } from "@/i18n/navigation";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export type EstimatorPreset = "solo" | "multi" | "vision" | "margins";
type ChallengeKey = "waste" | "rush" | "loyalty" | "margins";

interface CafeEstimatorModalProps {
  open: boolean;
  onClose: () => void;
  initialPreset?: EstimatorPreset;
}

export function CafeEstimatorModal({
  open,
  onClose,
  initialPreset = "solo",
}: CafeEstimatorModalProps) {
  const t = useTranslations("estimator");
  const locale = useLocale();

  const [branches, setBranches] = React.useState(1);
  const [dailyOrders, setDailyOrders] = React.useState(120);
  const [avgTicket, setAvgTicket] = React.useState(40);
  const [staffCount, setStaffCount] = React.useState(6);
  const [challenges, setChallenges] = React.useState<ChallengeKey[]>(["waste", "rush"]);
  const [copied, setCopied] = React.useState(false);

  React.useEffect(() => {
    if (!open) return;
    const applyPreset = () => {
      if (initialPreset === "multi") {
        setBranches(3);
        setDailyOrders(160);
        setAvgTicket(45);
        setStaffCount(18);
        setChallenges(["margins", "waste"]);
      } else if (initialPreset === "margins") {
        setBranches(1);
        setDailyOrders(140);
        setAvgTicket(42);
        setStaffCount(7);
        setChallenges(["waste", "margins"]);
      } else if (initialPreset === "vision") {
        setBranches(2);
        setDailyOrders(200);
        setAvgTicket(48);
        setStaffCount(14);
        setChallenges(["rush", "margins"]);
      }
    };
    void Promise.resolve().then(applyPreset);
  }, [open, initialPreset]);

  React.useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  const toggleChallenge = (key: ChallengeKey) => {
    setChallenges((prev) => {
      if (prev.includes(key)) {
        return prev.length > 1 ? prev.filter((k) => k !== key) : prev;
      }
      return [...prev, key];
    });
  };

  // Transparent, real hospitality financial projection based strictly on user inputs
  const monthlyRevenue = branches * dailyOrders * avgTicket * 30;
  const estFoodCostBase = monthlyRevenue * 0.32;
  const wasteRate = challenges.includes("waste") ? 0.05 : 0.035;
  const monthlyWasteSavings = Math.round(estFoodCostBase * wasteRate);

  const basketLiftRate = challenges.includes("loyalty") || challenges.includes("rush") ? 0.055 : 0.035;
  const monthlyBasketGain = Math.round(monthlyRevenue * 0.45 * basketLiftRate);

  const totalMonthlyValue = monthlyWasteSavings + monthlyBasketGain;
  const totalAnnualValue = totalMonthlyValue * 12;
  const monthlyHoursSaved = Math.round(
    branches * 18 + Math.min(28, Math.round(staffCount * 1.4)) + Math.round(dailyOrders / 30) * 2
  );

  const recommendedTier =
    branches >= 4
      ? t("tiers.multi")
      : branches >= 2 || dailyOrders >= 200
        ? t("tiers.pro")
        : t("tiers.solo");

  const numLocale = locale === "en" ? "en-US" : "fr-FR";
  const fmtMad = (n: number) => `${new Intl.NumberFormat(numLocale).format(n)} MAD`;

  const actionPlan: string[] = [
    challenges.includes("rush")
      ? t("roadmap.qrService")
      : t("roadmap.menuSetup"),
    challenges.includes("waste")
      ? t("roadmap.stockControl")
      : t("roadmap.supplierPortal"),
    challenges.includes("loyalty")
      ? t("roadmap.loyaltyLaunch")
      : t("roadmap.marginReview"),
  ];

  const handleCopySummary = async () => {
    const lines = [
      `${t("title")} — ${recommendedTier}`,
      `${t("monthlyRevenueLabel")}: ${fmtMad(monthlyRevenue)}`,
      `${t("monthlyImpactLabel")}: +${fmtMad(totalMonthlyValue)} (+${fmtMad(totalAnnualValue)} / ${t("yearUnit")})`,
      `• ${t("leverWaste")}: +${fmtMad(monthlyWasteSavings)}`,
      `• ${t("leverBasket")}: +${fmtMad(monthlyBasketGain)}`,
      `• ${t("leverHours")}: ${monthlyHoursSaved}h / ${t("monthUnit")}`,
    ].join("\n");
    try {
      await navigator.clipboard.writeText(lines);
      setCopied(true);
      setTimeout(() => setCopied(false), 2400);
    } catch {
      // Clipboard unavailable in restricted contexts
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-obsidian/70 p-3 sm:p-6 backdrop-blur-md animate-hero-enter"
      role="dialog"
      aria-modal="true"
      aria-labelledby="estimator-modal-title"
    >
      <div className="relative flex max-h-[92vh] w-full max-w-5xl flex-col overflow-hidden rounded-3xl border border-brass/40 bg-card text-foreground shadow-[0_32px_90px_rgba(0,0,0,0.55)]">
        {/* Top Brass Accent */}
        <div
          aria-hidden="true"
          className="h-1 w-full bg-linear-to-r from-espresso via-brass to-espresso"
        />

        {/* Header */}
        <div className="flex items-start justify-between gap-4 border-b border-border px-6 py-4">
          <div className="space-y-1">
            <Badge variant="brass" className="inline-flex items-center gap-1.5">
              <Calculator className="h-3 w-3" aria-hidden="true" />
              <span>{t("badge")}</span>
            </Badge>
            <h2
              id="estimator-modal-title"
              className="font-editorial text-2xl sm:text-3xl font-semibold text-foreground"
            >
              {t("title")}
            </h2>
            <p className="text-xs sm:text-sm text-muted-foreground">{t("subtitle")}</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={t("close")}
            className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-border hover:bg-muted cursor-pointer transition-colors"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        {/* 2-Column Executive Split Body */}
        <div className="grid flex-1 grid-cols-1 overflow-y-auto lg:grid-cols-12">
          {/* LEFT — Interactive Café Parameters */}
          <div className="space-y-5 p-6 lg:col-span-6 lg:border-e lg:border-border">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="rounded-2xl border border-border bg-background p-4 space-y-2.5">
                <div className="flex items-center justify-between text-xs font-semibold">
                  <span className="flex items-center gap-1.5 text-muted-foreground">
                    <Store className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                    {t("branchesLabel")}
                  </span>
                  <span className="font-mono text-base text-primary">{branches}</span>
                </div>
                <input
                  type="range"
                  min={1}
                  max={15}
                  value={branches}
                  onChange={(e) => setBranches(Number(e.target.value))}
                  className="w-full accent-brass cursor-pointer"
                />
              </div>

              <div className="rounded-2xl border border-border bg-background p-4 space-y-2.5">
                <div className="flex items-center justify-between text-xs font-semibold">
                  <span className="flex items-center gap-1.5 text-muted-foreground">
                    <TrendingUp className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                    {t("ordersLabel")}
                  </span>
                  <span className="font-mono text-base text-primary">{dailyOrders}</span>
                </div>
                <input
                  type="range"
                  min={30}
                  max={500}
                  step={10}
                  value={dailyOrders}
                  onChange={(e) => setDailyOrders(Number(e.target.value))}
                  className="w-full accent-brass cursor-pointer"
                />
              </div>

              <div className="rounded-2xl border border-border bg-background p-4 space-y-2.5">
                <div className="flex items-center justify-between text-xs font-semibold">
                  <span className="flex items-center gap-1.5 text-muted-foreground">
                    <Coins className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                    {t("ticketLabel")}
                  </span>
                  <span className="font-mono text-base text-primary">{avgTicket} MAD</span>
                </div>
                <input
                  type="range"
                  min={15}
                  max={120}
                  step={5}
                  value={avgTicket}
                  onChange={(e) => setAvgTicket(Number(e.target.value))}
                  className="w-full accent-brass cursor-pointer"
                />
              </div>

              <div className="rounded-2xl border border-border bg-background p-4 space-y-2.5">
                <div className="flex items-center justify-between text-xs font-semibold">
                  <span className="flex items-center gap-1.5 text-muted-foreground">
                    <Users className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                    {t("staffLabel")}
                  </span>
                  <span className="font-mono text-base text-primary">{staffCount}</span>
                </div>
                <input
                  type="range"
                  min={2}
                  max={40}
                  value={staffCount}
                  onChange={(e) => setStaffCount(Number(e.target.value))}
                  className="w-full accent-brass cursor-pointer"
                />
              </div>
            </div>

            {/* Challenges Multi-Select */}
            <div className="space-y-2.5">
              <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                {t("challengesLabel")}
              </p>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {(["waste", "rush", "loyalty", "margins"] as ChallengeKey[]).map((key) => {
                  const active = challenges.includes(key);
                  return (
                    <button
                      key={key}
                      type="button"
                      onClick={() => toggleChallenge(key)}
                      className={cn(
                        "flex items-center justify-between rounded-xl border px-3.5 py-2.5 text-start text-xs font-semibold transition-all duration-200 cursor-pointer",
                        active
                          ? "border-brass bg-espresso text-cream shadow-sm"
                          : "border-border bg-background text-foreground hover:border-brass/50"
                      )}
                    >
                      <span>{t(`challenges.${key}`)}</span>
                      {active ? (
                        <Check className="h-3.5 w-3.5 shrink-0 text-brass-soft" />
                      ) : null}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Personalized 30-Day Action Plan */}
            <div className="rounded-2xl border border-border bg-muted/35 p-4 space-y-2.5">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-primary">
                {t("roadmapTitle")}
              </p>
              <ol className="space-y-2 text-xs text-foreground">
                {actionPlan.map((step, i) => (
                  <li key={step} className="flex items-start gap-2.5">
                    <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-espresso text-[10px] font-mono font-semibold text-brass-soft">
                      {i + 1}
                    </span>
                    <span className="leading-snug">{step}</span>
                  </li>
                ))}
              </ol>
            </div>
          </div>

          {/* RIGHT — Live Dark Espresso Executive Financial Results */}
          <div className="flex flex-col justify-between bg-linear-to-br from-[#23100A] via-[#180B07] to-[#120805] p-6 text-cream lg:col-span-6 space-y-5">
            <div className="space-y-4">
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-[11px] font-mono uppercase tracking-[0.18em] text-brass-soft">
                  <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                  {t("resultsEyebrow")}
                </span>
                <span className="rounded-full border border-brass/40 bg-brass/15 px-3 py-1 text-[11px] font-semibold text-brass-soft">
                  {recommendedTier}
                </span>
              </div>

              {/* Hero Financial Value Card */}
              <div className="rounded-2xl border border-brass/35 bg-white/[0.04] p-5 space-y-1.5">
                <p className="text-xs text-cream/70">{t("monthlyImpactLabel")}</p>
                <p className="font-editorial text-4xl sm:text-5xl font-semibold text-brass-soft tabular-nums-clean">
                  +{fmtMad(totalMonthlyValue)}
                </p>
                <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-cream/12 text-xs">
                  <span className="text-cream/75">
                    {t("annualImpactLabel")}:{" "}
                    <strong className="font-mono text-cream">+{fmtMad(totalAnnualValue)}</strong>
                  </span>
                  <span className="text-cream/65">
                    {t("monthlyRevenueLabel")}:{" "}
                    <strong className="font-mono text-cream/90">{fmtMad(monthlyRevenue)}</strong>
                  </span>
                </div>
              </div>

              {/* 3 Concrete Financial & Time Levers */}
              <div className="space-y-2.5">
                <div className="flex items-center justify-between rounded-xl border border-cream/12 bg-white/[0.03] px-4 py-3 text-xs">
                  <div>
                    <p className="font-semibold text-cream">{t("leverWaste")}</p>
                    <p className="text-[11px] text-cream/65">{t("leverWasteSub")}</p>
                  </div>
                  <span className="font-mono text-sm font-semibold text-brass-soft">
                    +{fmtMad(monthlyWasteSavings)}
                  </span>
                </div>

                <div className="flex items-center justify-between rounded-xl border border-cream/12 bg-white/[0.03] px-4 py-3 text-xs">
                  <div>
                    <p className="font-semibold text-cream">{t("leverBasket")}</p>
                    <p className="text-[11px] text-cream/65">{t("leverBasketSub")}</p>
                  </div>
                  <span className="font-mono text-sm font-semibold text-brass-soft">
                    +{fmtMad(monthlyBasketGain)}
                  </span>
                </div>

                <div className="flex items-center justify-between rounded-xl border border-cream/12 bg-white/[0.03] px-4 py-3 text-xs">
                  <div className="flex items-center gap-2">
                    <Clock className="h-4 w-4 text-brass" aria-hidden="true" />
                    <div>
                      <p className="font-semibold text-cream">{t("leverHours")}</p>
                      <p className="text-[11px] text-cream/65">{t("leverHoursSub")}</p>
                    </div>
                  </div>
                  <span className="font-mono text-sm font-semibold text-cream">
                    {monthlyHoursSaved}h / {t("monthUnit")}
                  </span>
                </div>
              </div>

              <p className="text-[11px] leading-relaxed text-cream/55">{t("disclaimer")}</p>
            </div>

            {/* Action Buttons */}
            <div className="flex flex-wrap items-center justify-between gap-2.5 pt-2 border-t border-cream/12">
              <button
                type="button"
                onClick={() => void handleCopySummary()}
                className="inline-flex items-center gap-1.5 rounded-full border border-cream/25 px-4 py-2 text-xs font-medium text-cream/85 hover:bg-cream/10 transition-colors cursor-pointer"
              >
                {copied ? (
                  <>
                    <Check className="h-3.5 w-3.5 text-sage" aria-hidden="true" />
                    <span>{t("copied")}</span>
                  </>
                ) : (
                  <>
                    <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{t("copySummary")}</span>
                  </>
                )}
              </button>

              <Link
                href="/register"
                onClick={onClose}
                className={cn(
                  buttonVariants({ variant: "gold", size: "md" }),
                  "btn-sheen shadow-lg"
                )}
              >
                <span>{t("ctaStart")}</span>
                <ArrowRight className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />
              </Link>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
