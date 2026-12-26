"use client";

import * as React from "react";
import { useTranslations } from "next-intl";
import {
  ArrowRight,
  Calculator,
  Check,
  Clock,
  Sparkles,
  Store,
  TrendingUp,
  X,
} from "lucide-react";
import { Link } from "@/i18n/navigation";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

type PriorityKey = "service" | "stock" | "loyalty" | "multi";

interface CafeEstimatorModalProps {
  open: boolean;
  onClose: () => void;
}

export function CafeEstimatorModal({ open, onClose }: CafeEstimatorModalProps) {
  const t = useTranslations("estimator");

  const [branches, setBranches] = React.useState(1);
  const [dailyOrders, setDailyOrders] = React.useState(120);
  const [priority, setPriority] = React.useState<PriorityKey>("service");

  React.useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  // Transparent, deterministic personal estimate derived strictly from user inputs
  const weeklyHoursSaved = Math.round(
    branches * (6 + Math.min(10, Math.round(dailyOrders / 45)))
  );
  const wasteReductionPercent = priority === "stock" ? "15–22%" : "10–16%";
  const recommendedTier =
    branches >= 4
      ? t("tiers.multi")
      : branches >= 2 || dailyOrders >= 220
        ? t("tiers.pro")
        : t("tiers.solo");

  const modulesByPriority: Record<PriorityKey, string[]> = {
    service: [
      t("modules.qrMenu"),
      t("modules.tables"),
      t("modules.liveOrders"),
      t("modules.teamShifts"),
    ],
    stock: [
      t("modules.stockAlerts"),
      t("modules.suppliers"),
      t("modules.purchaseOrders"),
      t("modules.marginReports"),
    ],
    loyalty: [
      t("modules.qrMenu"),
      t("modules.loyaltyPoints"),
      t("modules.guestReviews"),
      t("modules.offers"),
    ],
    multi: [
      t("modules.branchCompare"),
      t("modules.stockTransfers"),
      t("modules.suppliers"),
      t("modules.advisor"),
    ],
  };

  const recommendedModules = modulesByPriority[priority];

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-obsidian/65 p-4 backdrop-blur-sm animate-hero-enter"
      role="dialog"
      aria-modal="true"
      aria-labelledby="estimator-modal-title"
    >
      <div className="relative flex max-h-[90vh] w-full max-w-2xl flex-col overflow-hidden rounded-3xl border border-brass/35 bg-card text-foreground shadow-2xl">
        {/* Top Accent */}
        <div
          aria-hidden="true"
          className="h-1 w-full bg-linear-to-r from-espresso via-brass to-espresso"
        />

        {/* Header */}
        <div className="flex items-start justify-between gap-4 border-b border-border px-6 py-5">
          <div className="space-y-1.5">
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

        {/* Interactive Body */}
        <div className="flex-1 overflow-y-auto px-6 py-5 space-y-6">
          {/* Sliders */}
          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2">
            <div className="rounded-2xl border border-border bg-background p-4 space-y-3">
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
              <div className="flex justify-between text-[11px] text-muted-foreground font-mono">
                <span>1</span>
                <span>5</span>
                <span>15+</span>
              </div>
            </div>

            <div className="rounded-2xl border border-border bg-background p-4 space-y-3">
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
              <div className="flex justify-between text-[11px] text-muted-foreground font-mono">
                <span>30</span>
                <span>250</span>
                <span>500+</span>
              </div>
            </div>
          </div>

          {/* Primary Goal Selector */}
          <div className="space-y-2.5">
            <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              {t("priorityLabel")}
            </p>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              {(["service", "stock", "loyalty", "multi"] as PriorityKey[]).map((key) => {
                const active = priority === key;
                return (
                  <button
                    key={key}
                    type="button"
                    onClick={() => setPriority(key)}
                    className={cn(
                      "flex items-center justify-between rounded-xl border px-3.5 py-2.5 text-start text-xs font-semibold transition-all duration-200 cursor-pointer",
                      active
                        ? "border-brass bg-espresso text-cream shadow-sm"
                        : "border-border bg-background text-foreground hover:border-brass/45"
                    )}
                  >
                    <span>{t(`priorities.${key}`)}</span>
                    {active ? <Check className="h-3.5 w-3.5 text-brass-soft" /> : null}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Personalized Recommendation Output */}
          <div className="rounded-2xl border border-brass/35 bg-linear-to-br from-cream/70 to-muted/50 dark:from-espresso-deep/60 dark:to-obsidian/70 p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-primary">
                <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                {t("recommendedPlanLabel")}
              </span>
              <Badge variant="sage">{recommendedTier}</Badge>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-xl border border-border bg-card p-3.5">
                <p className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
                  <Clock className="h-3.5 w-3.5 text-brass" aria-hidden="true" />
                  {t("timeSavedLabel")}
                </p>
                <p className="mt-1 font-mono text-xl font-semibold text-foreground">
                  ~{weeklyHoursSaved}h / {t("weekUnit")}
                </p>
              </div>
              <div className="rounded-xl border border-border bg-card p-3.5">
                <p className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
                  <TrendingUp className="h-3.5 w-3.5 text-sage" aria-hidden="true" />
                  {t("wasteImpactLabel")}
                </p>
                <p className="mt-1 font-mono text-xl font-semibold text-sage">
                  {wasteReductionPercent}
                </p>
              </div>
            </div>

            <div className="space-y-2">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                {t("modulesLabel")}
              </p>
              <div className="flex flex-wrap gap-2">
                {recommendedModules.map((mod) => (
                  <span
                    key={mod}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-brass/30 bg-card px-3 py-1.5 text-xs font-medium text-foreground"
                  >
                    <Check className="h-3 w-3 text-sage" aria-hidden="true" />
                    {mod}
                  </span>
                ))}
              </div>
            </div>

            <p className="text-[11px] leading-relaxed text-muted-foreground">
              {t("disclaimer")}
            </p>
          </div>
        </div>

        {/* Footer CTA */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border bg-muted/30 px-6 py-4">
          <button
            type="button"
            onClick={onClose}
            className="text-xs font-medium text-muted-foreground hover:text-foreground cursor-pointer"
          >
            {t("close")}
          </button>
          <Link
            href="/register"
            onClick={onClose}
            className={cn(
              buttonVariants({ variant: "gold", size: "md" }),
              "btn-sheen shadow-md"
            )}
          >
            <span>{t("ctaStart")}</span>
            <ArrowRight className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />
          </Link>
        </div>
      </div>
    </div>
  );
}
