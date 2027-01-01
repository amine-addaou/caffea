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
  Target,
  Trash2,
  TrendingUp,
  Wand2,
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
  adjustCustomerLoyalty,
  createCustomer,
  createMarketingCampaign,
  decideMarketingCampaign,
  deleteCustomer,
  draftCampaignCopy,
  draftFeedbackReply,
  fetchAuthMe,
  fetchCustomers,
  fetchFeedbackList,
  fetchFeedbackSummary,
  fetchMarketingCampaigns,
  fetchRfmInsights,
  resolveFeedbackItem,
  type AuthMeResponse,
  type CustomerData,
  type CustomerFeedbackData,
  type FeedbackSummaryData,
  type MarketingCampaignData,
  type RfmInsightsData,
} from "@/lib/api";
import { serverText, apiErrorText, labelText } from "@/lib/ui-text";
import { cn } from "@/lib/utils";

type TabKey = "loyalty" | "feedback" | "campaigns";

const RFM_LABELS: Record<string, string> = {
  champions: "rfmChampions",
  loyal_regulars: "rfmLoyalRegulars",
  new_customers: "rfmNewCustomers",
  at_risk: "rfmAtRisk",
  hibernating: "rfmInactive",
};

export function CustomersWorkspace() {
  const tx = useTranslations("ui");
  const t = useTranslations("customers");
  const tBrand = useTranslations("brand");
  const uiLocale = useLocale() as AppLocale;

  const [tab, setTab] = React.useState<TabKey>("loyalty");
  const [authMe, setAuthMe] = React.useState<AuthMeResponse | null>(null);
  const [customers, setCustomers] = React.useState<CustomerData[]>([]);
  const [feedback, setFeedback] = React.useState<CustomerFeedbackData[]>([]);
  const [fbSummary, setFbSummary] = React.useState<FeedbackSummaryData | null>(null);
  const [campaigns, setCampaigns] = React.useState<MarketingCampaignData[]>([]);
  const [rfmInsights, setRfmInsights] = React.useState<RfmInsightsData | null>(null);

  // Per-feedback multilingual AI reply drafts (strictly human-approved before saving)
  const [replyLocaleById, setReplyLocaleById] = React.useState<Record<string, AppLocale>>({});
  const [replyDraftById, setReplyDraftById] = React.useState<Record<string, string>>({});
  const [draftingFbId, setDraftingFbId] = React.useState<string | null>(null);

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
        const [custList, fbList, fbSum, campList, rfmData] = await Promise.all([
          fetchCustomers(controller.signal),
          canOps ? fetchFeedbackList(controller.signal) : Promise.resolve([]),
          canOps ? fetchFeedbackSummary(controller.signal) : Promise.resolve(null),
          canOps ? fetchMarketingCampaigns(controller.signal) : Promise.resolve([]),
          canOps
            ? fetchRfmInsights(controller.signal).catch(() => null)
            : Promise.resolve(null),
        ]);
        if (!active) return;
        setCustomers(custList);
        setFeedback(fbList);
        setFbSummary(fbSum);
        setCampaigns(campList);
        setRfmInsights(rfmData);
      } catch (err) {
        if (!active) return;
        setError(
          apiErrorText(err, tx, tx("signInToManageCustomerLoyalty"))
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
  }, [refreshTick, tx]);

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
      setBanner(tx("customerAddedToLoyaltyDirectory"));
      refresh();
    } catch (err) {
      setError(apiErrorText(err, tx, tx("failedToAddCustomer")));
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
      setBanner(tx("awardedLoyaltyPoints", { v0: points }));
      refresh();
    } catch (err) {
      setError(apiErrorText(err, tx, tx("failedToUpdatePoints")));
    }
  };

  const handleDraftFeedbackReply = async (id: string) => {
    setError(null);
    setDraftingFbId(id);
    const chosenLocale = replyLocaleById[id] ?? uiLocale;
    try {
      const res = await draftFeedbackReply(id, chosenLocale);
      setReplyDraftById((prev) => ({ ...prev, [id]: res.draft_reply }));
      setBanner(
        tx("aiDraftWrittenInReadIt", { v0: res.locale.toUpperCase() })
      );
    } catch (err) {
      setError(apiErrorText(err, tx, tx("theAiReplyCouldNotBe")));
    } finally {
      setDraftingFbId(null);
    }
  };

  const handleResolveFeedback = async (id: string) => {
    setError(null);
    const customReply = (replyDraftById[id] ?? "").trim();
    try {
      await resolveFeedbackItem(id, {
        status: "resolved",
        staff_response:
          customReply || tx("thankYouForYourFeedbackThe"),
      });
      setBanner(tx("feedbackResolvedAndReplySaved"));
      refresh();
    } catch (err) {
      setError(apiErrorText(err, tx, tx("theFeedbackCouldNotBeResolved")));
    }
  };

  const handleLaunchRfmCampaign = (segmentKey: string, labelFr: string) => {
    setCampSegment(segmentKey);
    setCampName(tx("campaign", { v0: labelFr }));
    setTab("campaigns");
    setBanner(tx("rfmSegmentSelectedInTheCampaign", { v0: labelFr }));
  };

  const handleLaunchSlowMoverPromo = (item: {
    product_name: string;
    suggested_discount_pct: number;
    suggested_headline_fr: string;
  }) => {
    setCampName(tx("followUp", { v0: item.product_name }));
    setCampProduct(item.product_name);
    setCampDiscount(String(item.suggested_discount_pct));
    setCampHeadline(serverText(tx, item.suggested_headline_fr));
    setCampBody(
      tx("enjoyOnOurThisWeekOnly", { v0: item.suggested_discount_pct, v1: item.product_name })
    );
    setCampSegment("all_opted_in");
    setTab("campaigns");
    setBanner(tx("aiPromotionPreparedForSubmitIt", { v0: item.product_name }));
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
      setBanner(tx("multilingualDraftGeneratedIn", { v0: draft.locale.toUpperCase() }));
    } catch (err) {
      setError(apiErrorText(err, tx, tx("unableToDraftCopy")));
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
        tx("campaignQueuedForOwnerApprovalOpted", { v0: created.name, v1: created.consented_audience_count })
      );
      refresh();
    } catch (err) {
      setError(apiErrorText(err, tx, tx("failedToCreateCampaign")));
    }
  };

  const handleDecideCampaign = async (
    id: string,
    decision: "approve_and_activate" | "reject"
  ) => {
    setError(null);
    try {
      const res = await decideMarketingCampaign(id, decision);
      setBanner(tx("campaignStatusUpdatedTo", { v0: res.status }));
      refresh();
    } catch (err) {
      setError(apiErrorText(err, tx, tx("campaignDecisionFailed")));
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
              {tx("dashboard")}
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
                  {tx("loyaltyMembers")}
                </p>
                <p className="font-serif text-3xl font-semibold">{customers.length}</p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-5">
                <p className="text-xs uppercase tracking-wider text-muted-foreground">
                  {tx("averageRating")}
                </p>
                <p className="font-serif text-3xl font-semibold">
                  {fbSummary.average_rating ?? "—"} / 5
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-5">
                <p className="text-xs uppercase tracking-wider text-muted-foreground">
                  {tx("openComplaints")}
                </p>
                <p className="font-serif text-3xl font-semibold">
                  {fbSummary.open_complaints_count}
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-5">
                <p className="text-xs uppercase tracking-wider text-muted-foreground">
                  {tx("activeCampaigns")}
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
              <div className="space-y-6">
                {/* Real RFM Segmentation + Slow-Mover AI Promo Insights */}
                {rfmInsights ? (
                  <div className="space-y-4">
                    <Card className="border-brass/35">
                      <CardHeader className="pb-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div>
                            <CardTitle className="flex items-center gap-2 text-base">
                              <Target className="h-4 w-4 text-brass" aria-hidden="true" />
                              <span>{tx("aiRfmSegments")}{rfmInsights.total_customers} {tx("customers")}</span>
                            </CardTitle>
                            <CardDescription>
                              {tx("recencyFrequencyAndAmountFromYour")}{" "}
                              {rfmInsights.opted_in_total} {tx("customerSAgreedToMarketing")}
                            </CardDescription>
                          </div>
                          <Badge variant="sage">{tx("law0908CompliantStrictOpt")}</Badge>
                        </div>
                      </CardHeader>
                      <CardContent className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
                        {rfmInsights.segments.map((seg) => (
                          <div
                            key={seg.segment_key}
                            className="flex flex-col justify-between rounded-2xl border border-border bg-background/80 p-3.5 text-xs space-y-2"
                          >
                            <div className="space-y-1">
                              <div className="flex items-center justify-between gap-1">
                                <span className="font-semibold text-foreground">{labelText(tx, RFM_LABELS[seg.segment_key] ?? seg.label_fr)}</span>
                                <Badge
                                  variant={
                                    seg.segment_key === "champions"
                                      ? "sage"
                                      : seg.segment_key === "at_risk"
                                        ? "terracotta"
                                        : "brass"
                                  }
                                >
                                  {seg.customer_count}
                                </Badge>
                              </div>
                              <p className="text-[11px] text-muted-foreground">{serverText(tx, seg.description_fr)}</p>
                              <p className="font-mono text-[11px] text-primary">
                                {tx("sales")} {seg.total_revenue} MAD · {seg.opted_in_count} {tx("optIn")}
                              </p>
                              <p className="text-[11px] text-foreground/85 pt-1">
                                {serverText(tx, seg.recommended_action_fr)}
                              </p>
                            </div>
                            {canDraftCampaign && (
                              <Button
                                type="button"
                                size="sm"
                                variant="secondary"
                                className="w-full"
                                onClick={() =>
                                  handleLaunchRfmCampaign(seg.segment_key, labelText(tx, RFM_LABELS[seg.segment_key] ?? seg.label_fr))
                                }
                              >
                                {tx("targetInACampaign")}
                              </Button>
                            )}
                          </div>
                        ))}
                      </CardContent>
                    </Card>

                    {rfmInsights.slow_mover_suggestions.length > 0 ? (
                      <Card className="border-brass/30 bg-card/85">
                        <CardHeader className="pb-3">
                          <CardTitle className="flex items-center gap-2 text-base">
                            <TrendingUp className="h-4 w-4 text-brass" aria-hidden="true" />
                            <span>{tx("slowProductsToBoostLast30")}</span>
                          </CardTitle>
                          <CardDescription>
                            {tx("automaticPromotionIdeasForMenuItems")}
                          </CardDescription>
                        </CardHeader>
                        <CardContent className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                          {rfmInsights.slow_mover_suggestions.map((item) => (
                            <div
                              key={item.product_id}
                              className="flex flex-col justify-between gap-2.5 rounded-xl border border-border bg-background p-3.5 text-xs"
                            >
                              <div className="space-y-1">
                                <div className="flex items-center justify-between gap-2">
                                  <span className="font-semibold text-foreground">
                                    {item.product_name}
                                  </span>
                                  <Badge variant="brass">-{item.suggested_discount_pct}%</Badge>
                                </div>
                                <p className="font-mono text-[11px] text-muted-foreground">
                                  {item.price} {item.currency} · {item.units_sold_30d} {tx("saleS30d")}
                                </p>
                                <p className="text-foreground/85">{serverText(tx, item.suggested_headline_fr)}</p>
                              </div>
                              {canDraftCampaign && (
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="gold"
                                  className="w-full"
                                  onClick={() => handleLaunchSlowMoverPromo(item)}
                                >
                                  <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                                  <span>{tx("createThisAiPromo")}</span>
                                </Button>
                              )}
                            </div>
                          ))}
                        </CardContent>
                      </Card>
                    ) : null}
                  </div>
                ) : null}

              <div className="grid gap-6 lg:grid-cols-3">
                <Card className="lg:col-span-2">
                  <CardHeader>
                    <CardTitle>{tx("loyaltyDirectory")}{customers.length})</CardTitle>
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
                              {c.marketing_opt_in ? tx("optedIn") : tx("noMarketing")}
                            </Badge>
                          </div>
                          <p className="mt-1 font-mono text-xs text-muted-foreground">
                            {c.loyalty_points} {tx("pts")} {c.visits_count} {tx("visitS")} {c.total_spent} MAD
                          </p>
                        </div>
                        {canCreateCustomer && (
                          <div className="flex items-center gap-1.5">
                            <Button
                              size="sm"
                              variant="secondary"
                              onClick={() => void handleAwardPoints(c.id, 50)}
                            >
                              +50 pts
                            </Button>
                            <Button
                              size="sm"
                              variant="ghost"
                              type="button"
                              aria-label={tx("delete", { v0: c.full_name })}
                              onClick={() => {
                                if (
                                  !window.confirm(
                                    tx("deleteOrArchiveTheCustomer", { v0: c.full_name })
                                  )
                                ) {
                                  return;
                                }
                                setError(null);
                                void deleteCustomer(c.id)
                                  .then((res) => {
                                    setBanner(res.message);
                                    refresh();
                                  })
                                  .catch((err) =>
                                    setError(
                                      apiErrorText(err, tx, tx("couldNotDelete"))
                                    )
                                  );
                              }}
                            >
                              <Trash2 className="h-4 w-4 text-terracotta" aria-hidden="true" />
                            </Button>
                          </div>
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
                        {tx("addCustomer")}
                      </CardTitle>
                    </CardHeader>
                    <CardContent>
                      <form onSubmit={handleAddCustomer} className="space-y-3">
                        <Input
                          placeholder={tx("fullName")}
                          value={custName}
                          onChange={(e) => setCustName(e.target.value)}
                          required
                        />
                        <Input
                          type="email"
                          placeholder={tx("emailOptional")}
                          value={custEmail}
                          onChange={(e) => setCustEmail(e.target.value)}
                        />
                        <Input
                          placeholder={tx("phoneOptional")}
                          value={custPhone}
                          onChange={(e) => setCustPhone(e.target.value)}
                        />
                        <label className="flex items-center gap-2 text-xs text-muted-foreground">
                          <input
                            type="checkbox"
                            checked={custOptIn}
                            onChange={(e) => setCustOptIn(e.target.checked)}
                          />
                          {tx("explicitMarketingOptInConsentRecorded")}
                        </label>
                        <Button type="submit" className="w-full">
                          {tx("addCustomer2")}
                        </Button>
                      </form>
                    </CardContent>
                  </Card>
                )}
              </div>
              </div>
            )}

            {tab === "feedback" && (
              <Card>
                <CardHeader>
                  <CardTitle>
                    {tx("aiCustomerExperienceReviewsComplaints")}{feedback.length})
                  </CardTitle>
                  <CardDescription>
                    {tx("automaticAnalysisOfMoodAndCategory")}
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-3">
                  {feedback.length === 0 ? (
                    <p className="py-6 text-center text-sm text-muted-foreground">
                      {tx("noCustomerReviewsYetCustomersCan")}
                    </p>
                  ) : null}
                  {feedback.map((fb) => {
                    const draftLocale = replyLocaleById[fb.id] ?? uiLocale;
                    const draftText = replyDraftById[fb.id] ?? "";
                    return (
                      <div
                        key={fb.id}
                        className="space-y-3 rounded-xl border border-border p-4 text-sm"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-2">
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
                                {fb.sentiment === "positive"
                                  ? tx("positive")
                                  : fb.sentiment === "negative"
                                    ? tx("complaintNegative")
                                    : tx("neutral")}
                              </Badge>
                              <Badge variant="outline">{fb.category}</Badge>
                              <Badge variant={fb.status === "resolved" ? "sage" : "brass"}>
                                {fb.status === "resolved" ? tx("resolved") : tx("toHandle")}
                              </Badge>
                              {fb.customer_name ? (
                                <span className="text-xs font-medium text-muted-foreground">
                                  · {fb.customer_name}
                                </span>
                              ) : null}
                              {fb.order_number ? (
                                <span className="font-mono text-[11px] text-muted-foreground">
                                  ({fb.order_number})
                                </span>
                              ) : null}
                            </div>
                            {fb.comment && <p className="text-foreground">{fb.comment}</p>}
                            {fb.staff_response && (
                              <p className="rounded-lg border border-sage/35 bg-sage/8 px-3 py-1.5 text-xs text-foreground">
                                <strong>{tx("approvedReply")}</strong> {fb.staff_response}
                              </p>
                            )}
                          </div>
                        </div>

                        {fb.status !== "resolved" && (
                          <div className="space-y-2 rounded-xl border border-border/80 bg-muted/25 p-3">
                            <div className="flex flex-wrap items-center gap-2">
                              <select
                                aria-label={tx("languageOfTheAiReply")}
                                value={draftLocale}
                                onChange={(e) =>
                                  setReplyLocaleById((prev) => ({
                                    ...prev,
                                    [fb.id]: e.target.value as AppLocale,
                                  }))
                                }
                                className="h-9 rounded-xl border border-input bg-background px-2.5 text-xs"
                              >
                                <option value="fr">Français</option>
                                <option value="en">English</option>
                                <option value="ar">العربية</option>
                                <option value="ary">الدارجة المغربية</option>
                              </select>
                              <Button
                                size="sm"
                                type="button"
                                variant="secondary"
                                disabled={draftingFbId === fb.id}
                                onClick={() => void handleDraftFeedbackReply(fb.id)}
                              >
                                <Wand2 className="h-3.5 w-3.5 text-brass" aria-hidden="true" />
                                <span>
                                  {draftingFbId === fb.id
                                    ? tx("aiIsWriting")
                                    : tx("writeAiReply")}
                                </span>
                              </Button>
                              <Button
                                size="sm"
                                type="button"
                                variant="gold"
                                onClick={() => void handleResolveFeedback(fb.id)}
                              >
                                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                                <span>{tx("approveAndResolve")}</span>
                              </Button>
                            </div>
                            <textarea
                              rows={2}
                              value={draftText}
                              onChange={(e) =>
                                setReplyDraftById((prev) => ({
                                  ...prev,
                                  [fb.id]: e.target.value,
                                }))
                              }
                              placeholder={tx("clickWriteAiReplyOrType")}
                              className="w-full rounded-xl border border-input bg-background p-2.5 text-xs outline-none focus:border-brass"
                            />
                          </div>
                        )}
                      </div>
                    );
                  })}
                </CardContent>
              </Card>
            )}

            {tab === "campaigns" && (
              <div className="grid gap-6 lg:grid-cols-3">
                <Card className="lg:col-span-2">
                  <CardHeader>
                    <CardTitle>{tx("approvalGatedCampaigns")}{campaigns.length})</CardTitle>
                    <CardDescription>
                      {tx("strictlyTargetsOptedInCustomersOnly")}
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
                          {tx("consentedAudience")} {c.consented_audience_count} {tx("segment")}{" "}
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
                              {tx("reject")}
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
                      <CardTitle>{tx("newPromotionCampaign")}</CardTitle>
                    </CardHeader>
                    <CardContent>
                      <form onSubmit={handleCreateCampaign} className="space-y-3">
                        <Input
                          placeholder={tx("campaignName")}
                          value={campName}
                          onChange={(e) => setCampName(e.target.value)}
                          required
                        />
                        <div className="grid grid-cols-2 gap-2">
                          <select
                            aria-label={tx("campaignLanguage")}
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
                            aria-label={tx("targetSegment")}
                            value={campSegment}
                            onChange={(e) => setCampSegment(e.target.value)}
                            className="h-10 rounded-xl border border-input bg-background px-2 text-sm"
                          >
                            <option value="all_opted_in">{tx("allOptedInCustomers")}</option>
                            <option value="champions">{tx("rfmChampions")}</option>
                            <option value="loyal_regulars">{tx("rfmLoyalRegulars")}</option>
                            <option value="new_customers">{tx("rfmNewCustomers")}</option>
                            <option value="at_risk">{tx("rfmAtRisk")}</option>
                            <option value="hibernating">{tx("rfmInactive")}</option>
                            <option value="vip_gold">{tx("goldVip")}</option>
                          </select>
                        </div>
                        <div className="grid grid-cols-2 gap-2">
                          <Input
                            placeholder={tx("featuredProduct")}
                            value={campProduct}
                            onChange={(e) => setCampProduct(e.target.value)}
                          />
                          <Input
                            placeholder={tx("discount")}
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
                          placeholder={tx("headline")}
                          value={campHeadline}
                          onChange={(e) => setCampHeadline(e.target.value)}
                          required
                        />
                        <Input
                          placeholder={tx("messageBody")}
                          value={campBody}
                          onChange={(e) => setCampBody(e.target.value)}
                          required
                        />
                        <Input
                          placeholder={tx("promoCodeOptional")}
                          value={campPromo}
                          onChange={(e) => setCampPromo(e.target.value)}
                        />
                        <Button type="submit" className="w-full">
                          {tx("submitForOwnerApproval")}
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
