"use client";

import * as React from "react";
import { useLocale, useTranslations } from "next-intl";
import {
  ArrowLeft,
  CheckCircle2,
  CreditCard,
  Layers,
  ReceiptText,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import { Link } from "@/i18n/navigation";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { LocaleSwitcher } from "@/components/ui/locale-switcher";
import { ThemeToggle } from "@/components/ui/theme-provider";
import { WorkspacePhotoBanner } from "@/components/ui/workspace-hero";
import {
  ApiClientError,
  changeSubscriptionPlan,
  fetchAuthMe,
  fetchBillingEvents,
  fetchBillingPlans,
  fetchSubscriptionSummary,
  initiateBillingCheckout,
  type AuthMeResponse,
  type BillingEventData,
  type PaymentProviderCode,
  type PlanCatalogResponseData,
  type PlanCode,
  type SubscriptionSummaryData,
} from "@/lib/api";

type BillingTab = "overview" | "plans" | "events";

function usagePercent(used: number, max: number): number {
  if (max <= 0) return used > 0 ? 100 : 0;
  return Math.min(100, Math.round((used / max) * 100));
}

export function BillingWorkspace() {
  const t = useTranslations("billing");
  const locale = useLocale();
  const formatPrice = (amount: string) =>
    new Intl.NumberFormat(locale === "ary" ? "ar-MA" : locale, {
      style: "currency",
      currency: "MAD",
      currencyDisplay: "code",
      maximumFractionDigits: 0,
    }).format(Number(amount));

  const [tab, setTab] = React.useState<BillingTab>("overview");
  const [authMe, setAuthMe] = React.useState<AuthMeResponse | null>(null);
  const [catalog, setCatalog] = React.useState<PlanCatalogResponseData | null>(null);
  const [summary, setSummary] = React.useState<SubscriptionSummaryData | null>(null);
  const [events, setEvents] = React.useState<BillingEventData[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  const [billingCycle, setBillingCycle] = React.useState<"monthly" | "annual">("monthly");
  const [selectedProvider, setSelectedProvider] =
    React.useState<PaymentProviderCode>("cmi_morocco");
  const [addonSmartVision, setAddonSmartVision] = React.useState(false);

  const [refreshTick, setRefreshTick] = React.useState(0);
  const refresh = React.useCallback(() => setRefreshTick((n) => n + 1), []);

  React.useEffect(() => {
    let active = true;
    const controller = new AbortController();

    async function load() {
      try {
        const planCatalog = await fetchBillingPlans(controller.signal);
        if (!active) return;
        setCatalog(planCatalog);

        try {
          const me = await fetchAuthMe(controller.signal);
          if (!active) return;
          setAuthMe(me);
          if (me.active_organization_id) {
            const sub = await fetchSubscriptionSummary(controller.signal);
            if (!active) return;
            setSummary(sub);
            setBillingCycle(sub.subscription.billing_cycle);
            setAddonSmartVision(sub.subscription.addon_modules.includes("smart_vision"));
            if (me.permissions.includes("billing.manage")) {
              const evList = await fetchBillingEvents(controller.signal);
              if (active) setEvents(evList);
            }
          }
        } catch {
          if (active) setAuthMe(null);
        }
        setError(null);
      } catch (err) {
        if (!active) return;
        setError(
          err instanceof ApiClientError ? err.detail : "Unable to load subscription & billing data."
        );
      } finally {
        if (active) setLoading(false);
      }
    }

    void load();
    return () => {
      active = false;
      controller.abort();
    };
  }, [refreshTick]);

  const canManageBilling = Boolean(authMe?.permissions.includes("billing.manage"));

  const handleChangePlan = async (planCode: PlanCode) => {
    setError(null);
    setNotice(null);
    try {
      const updated = await changeSubscriptionPlan({
        plan_code: planCode,
        billing_cycle: billingCycle,
        payment_provider: selectedProvider,
        addon_modules: addonSmartVision ? ["smart_vision"] : [],
        idempotency_key: `ui-plan-${planCode}-${crypto.randomUUID()}`,
      });
      setSummary(updated);
      setNotice(`Subscription updated cleanly to '${planCode}' with live backend entitlements.`);
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Unable to update subscription plan.");
    }
  };

  const handleCheckout = async (planCode: PlanCode) => {
    setError(null);
    setNotice(null);
    try {
      const res = await initiateBillingCheckout({
        plan_code: planCode,
        billing_cycle: billingCycle,
        payment_provider: selectedProvider,
        currency: summary?.subscription.currency ?? "MAD",
        idempotency_key: `ui-chk-${planCode}-${crypto.randomUUID()}`,
      });
      setNotice(`${res.detail} (Status: ${res.status})`);
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Unable to initiate billing checkout.");
    }
  };

  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="sticky top-0 z-30 border-b border-border bg-card/85 px-5 py-4 backdrop-blur-md sm:px-8">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Link
              href="/dashboard"
              className={buttonVariants({ variant: "secondary", size: "sm" })}
            >
              <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Dashboard</span>
            </Link>
            <div>
              <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-primary">
                {t("eyebrow")}
              </p>
              <h1 className="font-editorial text-2xl font-semibold sm:text-3xl">{t("title")}</h1>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <Badge variant="sage">{t("dataSafeBadge")}</Badge>
            <Button size="sm" variant="secondary" onClick={refresh}>
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            </Button>
            <LocaleSwitcher />
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 p-5 sm:p-8">
        <WorkspacePhotoBanner
          imageSrc="/images/hero/chapter-3-olive.jpg"
          eyebrow={<span>{t("dataSafeBadge")}</span>}
          title={t("title")}
          subtitle={t("subtitle")}
        />

        {/* Grace-Period & Zero-Deletion Data Preservation Notice */}
        <Card className="border-sage/35 bg-sage/5">
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center gap-2 text-base">
              <ShieldCheck className="h-4 w-4 text-sage" aria-hidden="true" />
              <span>Protection de vos données &amp; Abonnement</span>
            </CardTitle>
            <CardDescription>
              Vos données commerciales restent protégées à tout moment.
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-3 text-xs text-muted-foreground md:grid-cols-2">
            <div className="rounded-xl border border-border bg-card p-3.5">
              <p className="font-semibold text-foreground">Aucune suppression automatique</p>
              <p className="mt-1">
                CAFFÉA ne supprime jamais vos commandes, clients ou rapports si un abonnement arrive à échéance.
              </p>
            </div>
            <div className="rounded-xl border border-border bg-card p-3.5">
              <p className="font-semibold text-foreground">Tarification claire et évolutive</p>
              <p className="mt-1">
                Activez uniquement les options dont votre établissement a besoin, sans frais cachés.
              </p>
            </div>
          </CardContent>
        </Card>

        {notice ? (
          <div className="rounded-xl border border-sage/40 bg-sage/10 px-4 py-3 text-sm text-sage">
            {notice}
          </div>
        ) : null}
        {error ? (
          <div
            role="alert"
            className="rounded-xl border border-terracotta/40 bg-terracotta/10 px-4 py-3 text-sm text-terracotta"
          >
            {error}
          </div>
        ) : null}

        {/* Tabs */}
        <div className="flex flex-wrap gap-2 border-b border-border pb-3">
          {(
            [
              { id: "overview", label: t("tabs.overview"), icon: Layers },
              { id: "plans", label: t("tabs.plans"), icon: CreditCard },
              { id: "events", label: t("tabs.events"), icon: ReceiptText },
            ] as const
          ).map((item) => {
            const Icon = item.icon;
            return (
              <Button
                key={item.id}
                size="sm"
                variant={tab === item.id ? "primary" : "secondary"}
                onClick={() => setTab(item.id)}
              >
                <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{item.label}</span>
              </Button>
            );
          })}
        </div>

        {loading ? (
          <div className="h-40 animate-pulse rounded-2xl bg-muted/60" />
        ) : null}

        {!loading && tab === "overview" ? (
          summary ? (
            <section className="space-y-6">
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <Card>
                  <CardHeader className="pb-1">
                    <CardDescription className="text-xs uppercase">Active Plan</CardDescription>
                  </CardHeader>
                  <CardContent className="flex items-baseline justify-between">
                    <span className="font-editorial text-2xl font-semibold uppercase">
                      {summary.subscription.plan_code.replace("_", " ")}
                    </span>
                    <Badge
                      variant={
                        summary.subscription.status === "suspended"
                          ? "terracotta"
                          : summary.subscription.status === "grace_period"
                            ? "brass"
                            : "sage"
                      }
                    >
                      {summary.subscription.status}
                    </Badge>
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader className="pb-1">
                    <CardDescription className="text-xs uppercase">Branches Quota</CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-2">
                    <div className="flex items-baseline justify-between font-mono text-xl font-semibold">
                      <span>
                        {summary.usage.active_branches} / {summary.entitlements.max_branches}
                      </span>
                      <span className="text-xs text-muted-foreground">
                        {usagePercent(
                          summary.usage.active_branches,
                          summary.entitlements.max_branches
                        )}
                        %
                      </span>
                    </div>
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader className="pb-1">
                    <CardDescription className="text-xs uppercase">Employees Quota</CardDescription>
                  </CardHeader>
                  <CardContent className="flex items-baseline justify-between font-mono text-xl font-semibold">
                    <span>
                      {summary.usage.active_employees} / {summary.entitlements.max_employees}
                    </span>
                    <span className="text-xs text-muted-foreground">
                      {usagePercent(
                        summary.usage.active_employees,
                        summary.entitlements.max_employees
                      )}
                      %
                    </span>
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader className="pb-1">
                    <CardDescription className="text-xs uppercase">
                      AI Requests (Month)
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="flex items-baseline justify-between font-mono text-xl font-semibold">
                    <span>
                      {summary.usage.monthly_ai_requests_used} /{" "}
                      {summary.entitlements.monthly_ai_requests}
                    </span>
                    <Badge variant="outline">
                      {summary.usage.registered_cameras}/{summary.entitlements.max_camera_channels}{" "}
                      cams
                    </Badge>
                  </CardContent>
                </Card>
              </div>

              <Card>
                <CardHeader>
                  <CardTitle>Payment Providers & Tokenized Settlement Readiness</CardTitle>
                  <CardDescription>
                    Raw card credentials are never stored. External gateways activate only once
                    approved merchant keys are configured.
                  </CardDescription>
                </CardHeader>
                <CardContent className="grid gap-3 md:grid-cols-2">
                  {(catalog?.providers ?? []).map((prov) => (
                    <div
                      key={prov.provider}
                      className="flex flex-col justify-between gap-2 rounded-xl border border-border bg-background p-4"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <p className="text-sm font-semibold">{prov.display_name}</p>
                        <Badge variant={prov.configured ? "sage" : "brass"}>
                          {prov.configured ? "Configured" : "Awaiting Credentials"}
                        </Badge>
                      </div>
                      <p className="text-xs text-muted-foreground">
                        {prov.region} · Currencies: {prov.currencies.join(", ")}
                      </p>
                      <p className="text-xs text-muted-foreground">{prov.notes}</p>
                    </div>
                  ))}
                </CardContent>
              </Card>
            </section>
          ) : (
            <Card>
              <CardContent className="flex items-center justify-between py-6">
                <p className="text-sm text-muted-foreground">
                  Sign in to inspect your café&apos;s live backend-enforced quotas and subscription
                  state.
                </p>
                <Link href="/login" className={buttonVariants({ variant: "primary", size: "sm" })}>
                  Sign In
                </Link>
              </CardContent>
            </Card>
          )
        ) : null}

        {!loading && tab === "plans" && catalog ? (
          <section className="space-y-5">
            <Card>
              <CardContent className="flex flex-wrap items-center justify-between gap-4 py-4">
                <div className="flex flex-wrap items-center gap-3 text-xs">
                  <label className="font-semibold text-foreground">Cycle:</label>
                  <select
                    value={billingCycle}
                    onChange={(e) => setBillingCycle(e.target.value as "monthly" | "annual")}
                    className="h-9 rounded-xl border border-border bg-background px-3 text-xs"
                  >
                    <option value="monthly">Monthly</option>
                    <option value="annual">Annual</option>
                  </select>

                  <label className="font-semibold text-foreground">Provider:</label>
                  <select
                    value={selectedProvider}
                    onChange={(e) => setSelectedProvider(e.target.value as PaymentProviderCode)}
                    className="h-9 rounded-xl border border-border bg-background px-3 text-xs"
                  >
                    {catalog.providers.map((p) => (
                      <option key={p.provider} value={p.provider}>
                        {p.display_name}
                      </option>
                    ))}
                  </select>

                  <label className="inline-flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={addonSmartVision}
                      onChange={(e) => setAddonSmartVision(e.target.checked)}
                    />
                    <span>Include Optional Smart Vision Add-on</span>
                  </label>
                </div>
              </CardContent>
            </Card>

            <p className="text-xs text-muted-foreground">{t("pricingNote")}</p>

            <div className="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3">
              {catalog.plans.map((plan) => {
                const isCurrent = summary?.subscription.plan_code === plan.plan_code;
                return (
                  <Card
                    key={plan.plan_code}
                    className={isCurrent ? "border-primary/60 bg-primary/5" : undefined}
                  >
                    <CardHeader>
                      <div className="flex items-center justify-between gap-2">
                        <CardTitle className="text-lg">{plan.name}</CardTitle>
                        {isCurrent ? <Badge variant="sage">Current</Badge> : null}
                      </div>
                      <p className="flex flex-wrap items-baseline gap-x-2">
                        <span className="font-editorial text-2xl font-semibold">
                          {plan.monthly_price_mad === null
                            ? t("priceOnRequest")
                            : formatPrice(plan.monthly_price_mad)}
                        </span>
                        {plan.monthly_price_mad === null ? null : (
                          <span className="text-xs text-muted-foreground">
                            {plan.plan_code === "trial" ? t("trialPeriod") : t("perMonthExclTax")}
                          </span>
                        )}
                      </p>
                      <CardDescription>{plan.description}</CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-4">
                      <ul className="space-y-1.5 text-xs text-muted-foreground">
                        <li className="flex items-center gap-2">
                          <CheckCircle2 className="h-3.5 w-3.5 text-sage" aria-hidden="true" />
                          <span>Up to {plan.entitlements.max_branches} branch(es)</span>
                        </li>
                        <li className="flex items-center gap-2">
                          <CheckCircle2 className="h-3.5 w-3.5 text-sage" aria-hidden="true" />
                          <span>Up to {plan.entitlements.max_employees} employees</span>
                        </li>
                        <li className="flex items-center gap-2">
                          <CheckCircle2 className="h-3.5 w-3.5 text-sage" aria-hidden="true" />
                          <span>{plan.entitlements.monthly_ai_requests} AI requests / mo</span>
                        </li>
                        <li className="flex items-center gap-2">
                          <CheckCircle2 className="h-3.5 w-3.5 text-sage" aria-hidden="true" />
                          <span>
                            Optional Vision:{" "}
                            {plan.entitlements.smart_vision_enabled
                              ? `Up to ${plan.entitlements.max_camera_channels} cameras`
                              : "Add-on / Zero-camera core"}
                          </span>
                        </li>
                      </ul>

                      {canManageBilling ? (
                        <div className="flex flex-wrap gap-2 pt-2">
                          <Button
                            size="sm"
                            variant={isCurrent ? "secondary" : "primary"}
                            onClick={() => void handleChangePlan(plan.plan_code)}
                          >
                            {t("switchPlan")}
                          </Button>
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() => void handleCheckout(plan.plan_code)}
                          >
                            {t("startCheckout")}
                          </Button>
                        </div>
                      ) : null}
                    </CardContent>
                  </Card>
                );
              })}
            </div>
          </section>
        ) : null}

        {!loading && tab === "events" ? (
          <Card>
            <CardHeader>
              <CardTitle>Protected Billing & Payment History</CardTitle>
              <CardDescription>
                Every plan change and payment confirmation is permanently archived with duplicate protection.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-2.5">
              {!canManageBilling ? (
                <p className="text-sm text-muted-foreground">
                  `billing.manage` permission (Owner) is required to inspect organization billing
                  events.
                </p>
              ) : events.length === 0 ? (
                <p className="text-sm text-muted-foreground">No billing events recorded yet.</p>
              ) : (
                events.map((ev) => (
                  <div
                    key={ev.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-background px-4 py-3 text-xs"
                  >
                    <div className="space-y-0.5">
                      <div className="flex items-center gap-2">
                        <Badge variant="brass">{ev.event_type}</Badge>
                        <Badge variant={ev.status === "processed" ? "sage" : "outline"}>
                          {ev.status}
                        </Badge>
                        <span className="font-mono text-muted-foreground">{ev.provider}</span>
                      </div>
                      <p className="font-mono text-[11px] text-muted-foreground">
                        Key: {ev.idempotency_key}
                      </p>
                    </div>
                    <div className="text-end font-mono">
                      {ev.amount ? (
                        <p className="font-semibold">
                          {ev.amount} {ev.currency}
                        </p>
                      ) : null}
                      <p className="text-[11px] text-muted-foreground">
                        {new Date(ev.created_at).toLocaleString()}
                      </p>
                    </div>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        ) : null}
      </main>
    </div>
  );
}
