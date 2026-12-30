"use client";

import * as React from "react";
import { useLocale, useTranslations } from "next-intl";
import {
  AlertTriangle,
  Award,
  CheckCircle2,
  Heart,
  Megaphone,
  MessageSquareHeart,
  Plus,
  Sparkles,
  Star,
  XCircle,
} from "lucide-react";
import { Link } from "@/i18n/navigation";
import { type AppLocale } from "@/i18n/routing";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { LocaleSwitcher } from "@/components/ui/locale-switcher";
import { ThemeToggle } from "@/components/ui/theme-provider";
import { WorkspacePhotoBanner } from "@/components/ui/workspace-hero";
import {
  ApiClientError,
  adjustCustomerLoyalty,
  createCustomer,
  createMarketingCampaign,
  decideMarketingCampaign,
  draftCampaignCopy,
  fetchAuthMe,
  fetchCustomers,
  fetchFeedbackList,
  fetchFeedbackSummary,
  fetchMarketingCampaigns,
  resolveFeedbackItem,
  type AuthMeResponse,
  type CustomerData,
  type CustomerFeedbackData,
  type FeedbackSummaryData,
  type MarketingCampaignData,
} from "@/lib/api";
import { cn } from "@/lib/utils";

type TabKey = "loyalty" | "feedback" | "campaigns";

export function CustomersWorkspace() {
  const t = useTranslations("customers");
  const tBrand = useTranslations("brand");
  const uiLocale = useLocale() as AppLocale;

  const [tab, setTab] = React.useState<TabKey>("loyalty");
  const [authMe, setAuthMe] = React.useState<AuthMeResponse | null>(null);
  const [customers, setCustomers] = React.useState<CustomerData[]>([]);
  const [feedback, setFeedback] = React.useState<CustomerFeedbackData[]>([]);
  const [fbSummary, setFbSummary] = React.useState<FeedbackSummaryData | null>(null);
  const [campaigns, setCampaigns] = React.useState<MarketingCampaignData[]>([]);

  const [loading, setLoading] = React.useState(true);
  const [banner, setBanner] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [refreshTick, setRefreshTick] = React.useState(0);
  const refresh = React.useCallback(() => setRefreshTick((n) => n + 1), []);

  // Customer form
  const [custName, setCustName] = React.useState("");
  const [custEmail, setCustEmail] = React.useState("");
  const [custPhone, setCustPhone] = React.useState("");
  const [custOptIn, setCustOptIn] = React.useState(true);

  // Campaign form
  const [campName, setCampName] = React.useState("");
  const [campLocale, setCampLocale] = React.useState<AppLocale>(uiLocale);
  const [campSegment, setCampSegment] = React.useState("all_opted_in");
  const [campProduct, setCampProduct] = React.useState("Spanish Latte");
  const [campDiscount, setCampDiscount] = React.useState("15");
  const [campHeadline, setCampHeadline] = React.useState("");
  const [campBody, setCampBody] = React.useState("");
  const [campPromo, setCampPromo] = React.useState("");

  React.useEffect(() => {
    let active = true;
    const controller = new AbortController();
    async function load() {
      setLoading(true);
      try {
        const me = await fetchAuthMe(controller.signal);
        if (!active) return;
        setAuthMe(me);
        if (!me.active_organization_id) {
          setLoading(false);
          return;
        }
        const canOps = me.permissions.includes("reports.operational.read");
        const [custList, fbList, fbSum, campList] = await Promise.all([
          fetchCustomers(controller.signal),
          canOps ? fetchFeedbackList(controller.signal) : Promise.resolve([]),
          canOps ? fetchFeedbackSummary(controller.signal) : Promise.resolve(null),
          canOps ? fetchMarketingCampaigns(controller.signal) : Promise.resolve([]),
        ]);
        if (!active) return;
        setCustomers(custList);
        setFeedback(fbList);
        setFbSummary(fbSum);
        setCampaigns(campList);
      } catch (err) {
        if (!active) return;
        setError(
          err instanceof ApiClientError
            ? err.detail
            : "Sign in to manage customer loyalty, feedback, and marketing."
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

  const canCreateCustomer = authMe?.permissions.includes("orders.create") ?? false;
  const canDraftCampaign = authMe?.permissions.includes("products.manage") ?? false;
  const canApproveCampaign = authMe?.permissions.includes("org.settings.manage") ?? false;

  const handleAddCustomer = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await createCustomer({
        full_name: custName.trim(),
        email: custEmail.trim() || undefined,
        phone_number: custPhone.trim() || undefined,
        preferred_locale: uiLocale,
        marketing_opt_in: custOptIn,
      });
      setCustName("");
      setCustEmail("");
      setCustPhone("");
      setBanner("Customer added to loyalty directory.");
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Failed to add customer.");
    }
  };

  const handleAwardPoints = async (customerId: string, points: number) => {
    setError(null);
    try {
      await adjustCustomerLoyalty(customerId, {
        transaction_type: "earn",
        points,
        reason: "Café visit loyalty reward",
      });
      setBanner(`Awarded +${points} loyalty points.`);
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Failed to update points.");
    }
  };

  const handleResolveFeedback = async (id: string) => {
    setError(null);
    try {
      await resolveFeedbackItem(id, {
        status: "resolved",
        staff_response: "Reviewed and addressed by café management.",
      });
      setBanner("Feedback marked resolved.");
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Failed to resolve feedback.");
    }
  };

  const handleDraftCopy = async () => {
    setError(null);
    try {
      const draft = await draftCampaignCopy({
        locale: campLocale,
        product_name: campProduct.trim() || undefined,
        discount_percent: campDiscount || undefined,
      });
      setCampHeadline(draft.headline);
      setCampBody(draft.message_body);
      setCampPromo(draft.suggested_promo_code);
      setBanner(`Multilingual draft generated in ${draft.locale.toUpperCase()}.`);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Unable to draft copy.");
    }
  };

  const handleCreateCampaign = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const created = await createMarketingCampaign({
        name: campName.trim(),
        campaign_type: "promotion",
        target_segment: campSegment,
        locale: campLocale,
        headline: campHeadline.trim(),
        message_body: campBody.trim(),
        promo_code: campPromo.trim() || undefined,
        discount_percent: campDiscount || undefined,
      });
      setCampName("");
      setCampHeadline("");
      setCampBody("");
      setBanner(
        `Campaign '${created.name}' queued for Owner approval (${created.consented_audience_count} opted-in customer(s)).`
      );
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Failed to create campaign.");
    }
  };

  const handleDecideCampaign = async (
    id: string,
    decision: "approve_and_activate" | "reject"
  ) => {
    setError(null);
    try {
      const res = await decideMarketingCampaign(id, decision);
      setBanner(`Campaign status updated to ${res.status}.`);
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Campaign decision failed.");
    }
  };

  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="sticky top-0 z-20 border-b border-border bg-background/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-4 sm:px-6">
          <div className="flex items-center gap-3">
            <Link
              href="/dashboard"
              className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-espresso text-brass-soft"
              aria-label={tBrand("name")}
            >
              <Heart className="h-5 w-5" aria-hidden="true" />
            </Link>
            <div>
              <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-brass">
                {t("eyebrow")}
              </p>
              <h1 className="font-serif text-xl font-semibold tracking-tight sm:text-2xl">
                {t("title")}
              </h1>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Link
              href="/dashboard"
              className={buttonVariants({ variant: "secondary", size: "sm" })}
            >
              Tableau de bord
            </Link>
            <LocaleSwitcher />
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6">
        <WorkspacePhotoBanner
          imageSrc="/images/hero/chapter-2-espresso.jpg"
          eyebrow={<span>{t("eyebrow")}</span>}
          title={t("title")}
          subtitle={t("subtitle")}
        />

        {banner && (
          <div className="flex items-center gap-2 rounded-xl border border-sage/40 bg-sage/10 px-4 py-3 text-sm">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-sage" aria-hidden="true" />
            <span>{banner}</span>
          </div>
        )}
        {error && (
          <div className="flex items-center gap-2 rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
            <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        {fbSummary && (
          <div className="grid gap-4 sm:grid-cols-4">
            <Card>
              <CardContent className="pt-5">
                <p className="text-xs uppercase tracking-wider text-muted-foreground">
                  Membres fidélité
                </p>
                <p className="font-serif text-3xl font-semibold">{customers.length}</p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-5">
                <p className="text-xs uppercase tracking-wider text-muted-foreground">
                  Note moyenne
                </p>
                <p className="font-serif text-3xl font-semibold">
                  {fbSummary.average_rating ?? "—"} / 5
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-5">
                <p className="text-xs uppercase tracking-wider text-muted-foreground">
                  Open Complaints
                </p>
                <p className="font-serif text-3xl font-semibold">
                  {fbSummary.open_complaints_count}
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-5">
                <p className="text-xs uppercase tracking-wider text-muted-foreground">
                  Active Campaigns
                </p>
                <p className="font-serif text-3xl font-semibold">
                  {campaigns.filter((c) => c.status === "active").length}
                </p>
              </CardContent>
            </Card>
          </div>
        )}

        <div className="flex flex-wrap gap-2 border-b border-border pb-3">
          {(
            [
              ["loyalty", Award],
              ["feedback", MessageSquareHeart],
              ["campaigns", Megaphone],
            ] as const
          ).map(([key, Icon]) => (
            <button
              key={key}
              type="button"
              onClick={() => setTab(key)}
              className={cn(
                "inline-flex cursor-pointer items-center gap-2 rounded-xl px-4 py-2 text-sm font-medium transition-colors",
                tab === key
                  ? "bg-primary text-primary-foreground"
                  : "bg-card text-muted-foreground hover:bg-muted hover:text-foreground"
              )}
            >
              <Icon className="h-4 w-4" aria-hidden="true" />
              <span>{t(`tabs.${key}`)}</span>
            </button>
          ))}
        </div>

        {loading ? (
          <div className="h-48 animate-pulse rounded-2xl bg-muted/60" />
        ) : (
          <>
            {tab === "loyalty" && (
              <div className="grid gap-6 lg:grid-cols-3">
                <Card className="lg:col-span-2">
                  <CardHeader>
                    <CardTitle>Customer Loyalty Directory ({customers.length})</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-2.5">
                    {customers.map((c) => (
                      <div
                        key={c.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border p-3 text-sm"
                      >
                        <div>
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-medium">{c.full_name}</span>
                            <Badge variant="brass">{c.loyalty_tier.toUpperCase()}</Badge>
                            <Badge variant={c.marketing_opt_in ? "sage" : "outline"}>
                              {c.marketing_opt_in ? "Opted-in" : "No Marketing"}
                            </Badge>
                          </div>
                          <p className="mt-1 font-mono text-xs text-muted-foreground">
                            {c.loyalty_points} pts · {c.visits_count} visit(s) · {c.total_spent} MAD
                          </p>
                        </div>
                        {canCreateCustomer && (
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() => void handleAwardPoints(c.id, 50)}
                          >
                            +50 pts
                          </Button>
                        )}
                      </div>
                    ))}
                  </CardContent>
                </Card>

                {canCreateCustomer && (
                  <Card>
                    <CardHeader>
                      <CardTitle className="flex items-center gap-2">
                        <Plus className="h-4 w-4 text-brass" aria-hidden="true" />
                        Add Customer
                      </CardTitle>
                    </CardHeader>
                    <CardContent>
                      <form onSubmit={handleAddCustomer} className="space-y-3">
                        <Input
                          placeholder="Full Name"
                          value={custName}
                          onChange={(e) => setCustName(e.target.value)}
                          required
                        />
                        <Input
                          type="email"
                          placeholder="Email (optional)"
                          value={custEmail}
                          onChange={(e) => setCustEmail(e.target.value)}
                        />
                        <Input
                          placeholder="Phone (optional)"
                          value={custPhone}
                          onChange={(e) => setCustPhone(e.target.value)}
                        />
                        <label className="flex items-center gap-2 text-xs text-muted-foreground">
                          <input
                            type="checkbox"
                            checked={custOptIn}
                            onChange={(e) => setCustOptIn(e.target.checked)}
                          />
                          Explicit marketing opt-in consent recorded
                        </label>
                        <Button type="submit" className="w-full">
                          Add Customer
                        </Button>
                      </form>
                    </CardContent>
                  </Card>
                )}
              </div>
            )}

            {tab === "feedback" && (
              <Card>
                <CardHeader>
                  <CardTitle>Guest Feedback & Complaint Triage ({feedback.length})</CardTitle>
                </CardHeader>
                <CardContent className="space-y-3">
                  {feedback.map((fb) => (
                    <div
                      key={fb.id}
                      className="flex flex-wrap items-start justify-between gap-2 rounded-xl border border-border p-3.5 text-sm"
                    >
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="inline-flex items-center gap-1 font-mono font-semibold text-brass">
                            <Star className="h-3.5 w-3.5 fill-current" aria-hidden="true" />
                            {fb.rating}/5
                          </span>
                          <Badge
                            variant={
                              fb.sentiment === "positive"
                                ? "sage"
                                : fb.sentiment === "negative"
                                  ? "terracotta"
                                  : "outline"
                            }
                          >
                            {fb.sentiment}
                          </Badge>
                          <Badge variant="outline">{fb.category}</Badge>
                          <Badge variant={fb.status === "resolved" ? "sage" : "brass"}>
                            {fb.status}
                          </Badge>
                        </div>
                        {fb.comment && <p>{fb.comment}</p>}
                        {fb.staff_response && (
                          <p className="text-xs text-muted-foreground">
                            Response: {fb.staff_response}
                          </p>
                        )}
                      </div>
                      {fb.status !== "resolved" && (
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => void handleResolveFeedback(fb.id)}
                        >
                          Resolve
                        </Button>
                      )}
                    </div>
                  ))}
                </CardContent>
              </Card>
            )}

            {tab === "campaigns" && (
              <div className="grid gap-6 lg:grid-cols-3">
                <Card className="lg:col-span-2">
                  <CardHeader>
                    <CardTitle>Approval-Gated Campaigns ({campaigns.length})</CardTitle>
                    <CardDescription>
                      Strictly targets opted-in customers only and requires Owner approval before
                      activation.
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    {campaigns.map((c) => (
                      <div
                        key={c.id}
                        className="space-y-2 rounded-xl border border-border p-4 text-sm"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-semibold">{c.name}</span>
                          <div className="flex items-center gap-1.5">
                            <Badge variant="outline">{c.locale.toUpperCase()}</Badge>
                            <Badge
                              variant={
                                c.status === "active"
                                  ? "sage"
                                  : c.status === "rejected"
                                    ? "terracotta"
                                    : "brass"
                              }
                            >
                              {c.status}
                            </Badge>
                          </div>
                        </div>
                        <p className="font-medium text-foreground">{c.headline}</p>
                        <p className="text-xs text-muted-foreground">{c.message_body}</p>
                        <p className="font-mono text-xs text-muted-foreground">
                          Consented audience: {c.consented_audience_count} · Segment:{" "}
                          {c.target_segment}
                          {c.promo_code ? ` · Code: ${c.promo_code}` : ""}
                        </p>
                        {c.status === "pending_approval" && canApproveCampaign && (
                          <div className="flex gap-2 pt-1">
                            <Button
                              size="sm"
                              onClick={() => void handleDecideCampaign(c.id, "approve_and_activate")}
                            >
                              <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                              {t("approveCampaign")}
                            </Button>
                            <Button
                              size="sm"
                              variant="destructive"
                              onClick={() => void handleDecideCampaign(c.id, "reject")}
                            >
                              <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                              Reject
                            </Button>
                          </div>
                        )}
                      </div>
                    ))}
                  </CardContent>
                </Card>

                {canDraftCampaign && (
                  <Card>
                    <CardHeader>
                      <CardTitle>New Promotion Campaign</CardTitle>
                    </CardHeader>
                    <CardContent>
                      <form onSubmit={handleCreateCampaign} className="space-y-3">
                        <Input
                          placeholder="Campaign Name"
                          value={campName}
                          onChange={(e) => setCampName(e.target.value)}
                          required
                        />
                        <div className="grid grid-cols-2 gap-2">
                          <select
                            aria-label="Campaign language"
                            value={campLocale}
                            onChange={(e) => setCampLocale(e.target.value as AppLocale)}
                            className="h-10 rounded-xl border border-input bg-background px-2 text-sm"
                          >
                            <option value="fr">Français</option>
                            <option value="en">English</option>
                            <option value="ar">العربية</option>
                            <option value="ary">الدارجة المغربية</option>
                          </select>
                          <select
                            aria-label="Target segment"
                            value={campSegment}
                            onChange={(e) => setCampSegment(e.target.value)}
                            className="h-10 rounded-xl border border-input bg-background px-2 text-sm"
                          >
                            <option value="all_opted_in">All Opted-In</option>
                            <option value="vip_gold">Gold & VIP</option>
                            <option value="new_customers">New Customers</option>
                          </select>
                        </div>
                        <div className="grid grid-cols-2 gap-2">
                          <Input
                            placeholder="Featured product"
                            value={campProduct}
                            onChange={(e) => setCampProduct(e.target.value)}
                          />
                          <Input
                            placeholder="Discount %"
                            value={campDiscount}
                            onChange={(e) => setCampDiscount(e.target.value)}
                          />
                        </div>
                        <Button
                          type="button"
                          variant="secondary"
                          size="sm"
                          className="w-full"
                          onClick={() => void handleDraftCopy()}
                        >
                          <Sparkles className="h-3.5 w-3.5 text-brass" aria-hidden="true" />
                          {t("draftCopy")}
                        </Button>
                        <Input
                          placeholder="Headline"
                          value={campHeadline}
                          onChange={(e) => setCampHeadline(e.target.value)}
                          required
                        />
                        <Input
                          placeholder="Message Body"
                          value={campBody}
                          onChange={(e) => setCampBody(e.target.value)}
                          required
                        />
                        <Input
                          placeholder="Promo Code (optional)"
                          value={campPromo}
                          onChange={(e) => setCampPromo(e.target.value)}
                        />
                        <Button type="submit" className="w-full">
                          Submit for Owner Approval
                        </Button>
                      </form>
                    </CardContent>
                  </Card>
                )}
              </div>
            )}
          </>
        )}
      </main>
    </div>
  );
}
