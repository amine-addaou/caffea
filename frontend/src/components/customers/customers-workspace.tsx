"use client";

import * as React from "react";
import { useLocale, useTranslations } from "next-intl";
import {
  AlertTriangle,
  Award,
  Calendar,
  CheckCircle2,
  Edit3,
  Gift,
  Heart,
  Megaphone,
  MessageSquareHeart,
  PauseCircle,
  PlayCircle,
  Plus,
  Search,
  Sparkles,
  Star,
  Tag,
  Target,
  Trash2,
  TrendingUp,
  Users,
  Wand2,
  X,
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
  deleteCustomer,
  deleteMarketingCampaign,
  draftCampaignCopy,
  draftFeedbackReply,
  fetchAuthMe,
  fetchCustomers,
  fetchFeedbackList,
  fetchFeedbackSummary,
  fetchMarketingCampaigns,
  fetchRfmInsights,
  resolveFeedbackItem,
  updateMarketingCampaign,
  type AuthMeResponse,
  type CustomerData,
  type CustomerFeedbackData,
  type FeedbackSummaryData,
  type MarketingCampaignData,
  type RfmInsightsData,
} from "@/lib/api";
import { cn } from "@/lib/utils";

type TabKey = "loyalty" | "offers" | "rfm" | "feedback";

const TIER_PERKS: Record<string, { label: string; perk: string; minPts: string }> = {
  bronze: { label: "Bronze", perk: "1 pt / 10 MAD", minPts: "0–149 pts" },
  silver: { label: "Silver", perk: "-5 % auto", minPts: "150+ pts" },
  gold: { label: "Gold", perk: "-10 % auto", minPts: "400+ pts" },
  vip: { label: "VIP", perk: "-15 % auto", minPts: "800+ pts" },
};

const SEGMENT_LABELS: Record<string, string> = {
  all_opted_in: "Tous les clients QR & membres",
  champions: "Champions (meilleurs clients)",
  loyal_regulars: "Fidèles réguliers",
  new_customers: "Nouveaux clients",
  at_risk: "Clients à relancer",
  hibernating: "Clients inactifs",
  vip_gold: "Membres Gold & VIP",
};

const STATUS_LABELS: Record<string, string> = {
  active: "En ligne",
  paused: "En pause",
  pending_approval: "En attente",
  draft: "Brouillon",
  rejected: "Refusée",
  completed: "Terminée",
};

function isoDateDaysFromNow(days: number): string {
  const dt = new Date(Date.now() + days * 24 * 60 * 60 * 1000);
  return dt.toISOString().slice(0, 10);
}

function toDateInputValue(iso: string | null | undefined): string {
  if (!iso) return "";
  return iso.slice(0, 10);
}

function formatShortDate(iso: string | null | undefined): string {
  if (!iso) return "";
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso.slice(0, 10);
  return dt.toLocaleDateString("fr-FR", { day: "2-digit", month: "short", year: "numeric" });
}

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
  const [rfmInsights, setRfmInsights] = React.useState<RfmInsightsData | null>(null);

  // Filters & confirmations
  const [custSearch, setCustSearch] = React.useState("");
  const [tierFilter, setTierFilter] = React.useState<string>("all");
  const [confirmDeleteCustId, setConfirmDeleteCustId] = React.useState<string | null>(null);
  const [confirmDeleteOfferId, setConfirmDeleteOfferId] = React.useState<string | null>(null);

  // Per-feedback multilingual reply drafts (strictly human-approved before saving)
  const [replyLocaleById, setReplyLocaleById] = React.useState<Record<string, AppLocale>>({});
  const [replyDraftById, setReplyDraftById] = React.useState<Record<string, string>>({});
  const [draftingFbId, setDraftingFbId] = React.useState<string | null>(null);

  const [loading, setLoading] = React.useState(true);
  const [savingOffer, setSavingOffer] = React.useState(false);
  const [nowMs] = React.useState<number>(() => Date.now());
  const [banner, setBanner] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [refreshTick, setRefreshTick] = React.useState(0);
  const refresh = React.useCallback(() => setRefreshTick((n) => n + 1), []);

  // Customer form
  const [custName, setCustName] = React.useState("");
  const [custEmail, setCustEmail] = React.useState("");
  const [custPhone, setCustPhone] = React.useState("");
  const [custOptIn, setCustOptIn] = React.useState(true);

  // Offer / Campaign studio form (create OR edit)
  const [editingOfferId, setEditingOfferId] = React.useState<string | null>(null);
  const [campName, setCampName] = React.useState("");
  const [campLocale, setCampLocale] = React.useState<AppLocale>(uiLocale);
  const [campSegment, setCampSegment] = React.useState("all_opted_in");
  const [campProduct, setCampProduct] = React.useState("");
  const [campDiscount, setCampDiscount] = React.useState("15");
  const [campHeadline, setCampHeadline] = React.useState("");
  const [campBody, setCampBody] = React.useState("");
  const [campPromo, setCampPromo] = React.useState("");
  const [campStartsAt, setCampStartsAt] = React.useState<string>(() => isoDateDaysFromNow(0));
  const [campEndsAt, setCampEndsAt] = React.useState<string>(() => isoDateDaysFromNow(14));
  const [campConditions, setCampConditions] = React.useState("");
  const [campAutoActivate, setCampAutoActivate] = React.useState(true);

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
          err instanceof ApiClientError
            ? err.detail
            : "Connectez-vous pour gérer vos clients, votre fidélité et vos offres."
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

  const resetOfferForm = () => {
    setEditingOfferId(null);
    setCampName("");
    setCampSegment("all_opted_in");
    setCampProduct("");
    setCampDiscount("15");
    setCampHeadline("");
    setCampBody("");
    setCampPromo("");
    setCampStartsAt(isoDateDaysFromNow(0));
    setCampEndsAt(isoDateDaysFromNow(14));
    setCampConditions("");
    setCampAutoActivate(true);
  };

  const startEditOffer = (c: MarketingCampaignData) => {
    setEditingOfferId(c.id);
    setCampName(c.name);
    setCampLocale((c.locale as AppLocale) || uiLocale);
    setCampSegment(c.target_segment);
    setCampDiscount(c.discount_percent ? String(c.discount_percent) : "");
    setCampHeadline(c.headline);
    setCampBody(c.message_body);
    setCampPromo(c.promo_code ?? "");
    setCampStartsAt(toDateInputValue(c.starts_at));
    setCampEndsAt(toDateInputValue(c.ends_at));
    setCampConditions(c.conditions_note ?? "");
    setTab("offers");
  };

  const handleAddCustomer = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBanner(null);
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
      setBanner("Client ajouté au programme fidélité.");
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Impossible d'ajouter ce client.");
    }
  };

  const handleAwardPoints = async (customerId: string, points: number) => {
    setError(null);
    setBanner(null);
    try {
      await adjustCustomerLoyalty(customerId, {
        transaction_type: "earn",
        points,
        reason: "Récompense fidélité au café",
      });
      setBanner(`+${points} points ajoutés au compte client.`);
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Mise à jour des points impossible.");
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
        `Suggestion rédigée en ${res.locale.toUpperCase()} — relisez-la puis validez l'enregistrement.`
      );
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Impossible de rédiger la réponse.");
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
          customReply || "Merci pour votre retour, pris en compte par la direction du café.",
      });
      setBanner("Avis client résolu et réponse enregistrée.");
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Échec de la résolution de l'avis.");
    }
  };

  const handleLaunchRfmCampaign = (segmentKey: string, labelFr: string) => {
    resetOfferForm();
    setCampSegment(segmentKey);
    setCampName(`Offre ${labelFr}`);
    setCampHeadline(`Offre réservée : ${labelFr}`);
    setTab("offers");
    setBanner(`Segment « ${labelFr} » pré-sélectionné dans le studio Offres.`);
  };

  const handleLaunchSlowMoverPromo = (item: {
    product_name: string;
    suggested_discount_pct: number;
    suggested_headline_fr: string;
  }) => {
    resetOfferForm();
    setCampName(`Offre ${item.product_name}`);
    setCampProduct(item.product_name);
    setCampDiscount(String(item.suggested_discount_pct));
    setCampHeadline(item.suggested_headline_fr);
    setCampBody(
      `Profitez de -${item.suggested_discount_pct}% sur notre ${item.product_name} cette semaine sur place ou au comptoir.`
    );
    setCampSegment("all_opted_in");
    setCampStartsAt(isoDateDaysFromNow(0));
    setCampEndsAt(isoDateDaysFromNow(7));
    setTab("offers");
    setBanner(`Offre pré-remplie pour « ${item.product_name} ». Ajustez la durée puis publiez.`);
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
      setBanner(`Texte d'offre préparé en ${draft.locale.toUpperCase()}.`);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Impossible de générer le texte.");
    }
  };

  const handleSaveOffer = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBanner(null);
    setSavingOffer(true);
    const startsIso = campStartsAt ? `${campStartsAt}T00:00:00Z` : null;
    const endsIso = campEndsAt ? `${campEndsAt}T23:59:59Z` : null;
    try {
      if (editingOfferId) {
        const updated = await updateMarketingCampaign(editingOfferId, {
          name: campName.trim(),
          target_segment: campSegment,
          locale: campLocale,
          headline: campHeadline.trim(),
          message_body: campBody.trim(),
          promo_code: campPromo.trim() || null,
          discount_percent: campDiscount.trim() || null,
          starts_at: startsIso,
          ends_at: endsIso,
          conditions_note: campConditions.trim() || null,
        });
        setCampaigns((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
        setBanner(`Offre « ${updated.name} » mise à jour.`);
        resetOfferForm();
      } else {
        const created = await createMarketingCampaign({
          name: campName.trim(),
          campaign_type: "promotion",
          target_segment: campSegment,
          locale: campLocale,
          headline: campHeadline.trim(),
          message_body: campBody.trim(),
          promo_code: campPromo.trim() || undefined,
          discount_percent: campDiscount.trim() || undefined,
          starts_at: startsIso,
          ends_at: endsIso,
          conditions_note: campConditions.trim() || null,
          auto_activate: canApproveCampaign && campAutoActivate,
        });
        setCampaigns((prev) => [created, ...prev]);
        setBanner(
          created.status === "active"
            ? `Offre « ${created.name} » publiée ! Elle est immédiatement visible sur votre carte QR.`
            : `Offre « ${created.name} » enregistrée et soumise à validation.`
        );
        resetOfferForm();
      }
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Impossible d'enregistrer l'offre.");
    } finally {
      setSavingOffer(false);
    }
  };

  const handleToggleOfferStatus = async (c: MarketingCampaignData) => {
    setError(null);
    setBanner(null);
    const nextStatus = c.status === "active" ? "paused" : "active";
    try {
      const updated = await updateMarketingCampaign(c.id, { status: nextStatus });
      setCampaigns((prev) => prev.map((item) => (item.id === c.id ? updated : item)));
      setBanner(
        nextStatus === "active"
          ? `Offre « ${c.name} » remise en ligne sur la carte QR.`
          : `Offre « ${c.name} » mise en pause.`
      );
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Changement de statut impossible.");
    }
  };

  const handleDeleteOffer = async (c: MarketingCampaignData) => {
    setError(null);
    setBanner(null);
    setConfirmDeleteOfferId(null);
    try {
      const res = await deleteMarketingCampaign(c.id);
      setCampaigns((prev) => prev.filter((item) => item.id !== c.id));
      if (editingOfferId === c.id) resetOfferForm();
      setBanner(res.message);
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Suppression impossible.");
    }
  };

  const handleDecideCampaign = async (
    id: string,
    decision: "approve_and_activate" | "reject"
  ) => {
    setError(null);
    try {
      const res = await decideMarketingCampaign(id, decision);
      setBanner(
        res.status === "active"
          ? "Offre approuvée et publiée sur la carte QR."
          : "Offre refusée."
      );
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Action impossible.");
    }
  };

  const filteredCustomers = React.useMemo(() => {
    const q = custSearch.trim().toLowerCase();
    return customers.filter((c) => {
      if (tierFilter !== "all" && c.loyalty_tier.toLowerCase() !== tierFilter) return false;
      if (!q) return true;
      return [c.full_name, c.phone_number ?? "", c.email ?? "", c.loyalty_tier]
        .join(" ")
        .toLowerCase()
        .includes(q);
    });
  }, [customers, custSearch, tierFilter]);

  const activeOffersCount = campaigns.filter((c) => c.status === "active").length;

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
          subtitle="Fidélisez vos habitués automatiquement à chaque commande QR, publiez vos propres offres avec dates de validité et suivez les avis clients en un seul endroit."
        />

        {/* Compact KPI Strip */}
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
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
                Offres en ligne (QR)
              </p>
              <p className="font-serif text-3xl font-semibold text-sage">{activeOffersCount}</p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="pt-5">
              <p className="text-xs uppercase tracking-wider text-muted-foreground">
                Note moyenne
              </p>
              <p className="font-serif text-3xl font-semibold">
                {fbSummary?.average_rating ?? "—"} / 5
              </p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="pt-5">
              <p className="text-xs uppercase tracking-wider text-muted-foreground">
                Avis à traiter
              </p>
              <p className="font-serif text-3xl font-semibold">
                {fbSummary?.open_complaints_count ?? 0}
              </p>
            </CardContent>
          </Card>
        </div>

        {/* Clean 4-Tab Navigation */}
        <div className="flex flex-wrap gap-2 border-b border-border pb-3">
          {(
            [
              ["loyalty", Award, `Clients & Fidélité (${customers.length})`],
              ["offers", Tag, `Offres & Promotions (${campaigns.length})`],
              ["rfm", Target, "Analyse RFM"],
              ["feedback", MessageSquareHeart, `Avis & Réclamations (${feedback.length})`],
            ] as const
          ).map(([key, Icon, label]) => (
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
              <span>{label}</span>
            </button>
          ))}
        </div>

        {loading ? (
          <div className="h-48 animate-pulse rounded-2xl bg-muted/60" />
        ) : (
          <>
            {/* TAB 1: CLEAN CLIENTS & LOYALTY DIRECTORY */}
            {tab === "loyalty" && (
              <div className="space-y-6">
                {/* Crystal-clear 3-Step Explainer of How Loyalty Works for Café & QR Guests */}
                <Card className="border-brass/35 bg-gradient-to-r from-card via-card to-brass/5">
                  <CardContent className="grid gap-4 py-5 md:grid-cols-3 text-xs">
                    <div className="space-y-1.5">
                      <p className="flex items-center gap-1.5 font-semibold text-foreground">
                        <Users className="h-4 w-4 text-brass" />
                        <span>1. Collecte automatique des clients</span>
                      </p>
                      <p className="leading-relaxed text-muted-foreground">
                        Quand un client scanne un QR Code et entre son téléphone ou e-mail (ou
                        lorsque vous l&apos;ajoutez ci-dessous), sa fiche fidélité est créée et
                        créditée automatiquement à chaque commande.
                      </p>
                    </div>
                    <div className="space-y-1.5">
                      <p className="flex items-center gap-1.5 font-semibold text-foreground">
                        <Gift className="h-4 w-4 text-brass" />
                        <span>2. Avantages par niveau (1 pt / 10 MAD)</span>
                      </p>
                      <div className="flex flex-wrap gap-1.5 pt-0.5">
                        <Badge variant="outline">Bronze : points</Badge>
                        <Badge variant="brass">Silver (150 pts) : -5%</Badge>
                        <Badge variant="brass">Gold (400 pts) : -10%</Badge>
                        <Badge variant="sage">VIP (800 pts) : -15%</Badge>
                      </div>
                    </div>
                    <div className="space-y-1.5">
                      <p className="flex items-center gap-1.5 font-semibold text-foreground">
                        <Sparkles className="h-4 w-4 text-brass" />
                        <span>3. Comment le client voit son avantage</span>
                      </p>
                      <p className="leading-relaxed text-muted-foreground">
                        En scannant le QR du café, le client voit vos{" "}
                        <strong>Offres du moment</strong> en haut de la carte et peut saisir son
                        numéro pour voir immédiatement son solde et sa remise appliquée au panier.
                      </p>
                    </div>
                  </CardContent>
                </Card>

                <div className="grid gap-6 lg:grid-cols-12">
                  <Card className="lg:col-span-8">
                    <CardHeader className="space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <CardTitle>Répertoire des membres ({filteredCustomers.length})</CardTitle>
                          <CardDescription>
                            Recherchez un client par nom, téléphone ou e-mail et attribuez des
                            points bonus en 1 clic.
                          </CardDescription>
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {(["all", "vip", "gold", "silver", "bronze"] as const).map((tier) => (
                            <button
                              key={tier}
                              type="button"
                              onClick={() => setTierFilter(tier)}
                              className={cn(
                                "rounded-full px-2.5 py-1 text-[11px] font-medium cursor-pointer transition-colors",
                                tierFilter === tier
                                  ? "bg-primary text-primary-foreground"
                                  : "border border-border text-muted-foreground hover:text-foreground"
                              )}
                            >
                              {tier === "all" ? "Tous" : TIER_PERKS[tier]?.label ?? tier}
                            </button>
                          ))}
                        </div>
                      </div>
                      <div className="relative">
                        <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
                        <input
                          type="search"
                          value={custSearch}
                          onChange={(e) => setCustSearch(e.target.value)}
                          placeholder="Rechercher par nom, téléphone (06...) ou e-mail..."
                          className="h-10 w-full rounded-xl border border-border bg-background pl-9 pr-3 text-sm outline-none focus:border-brass"
                        />
                      </div>
                    </CardHeader>
                    <CardContent className="space-y-2.5">
                      {filteredCustomers.length === 0 ? (
                        <p className="py-8 text-center text-sm text-muted-foreground">
                          Aucun membre fidélité trouvé. Ajoutez un premier client à droite ou
                          laissez vos clients s&apos;inscrire depuis le Menu QR.
                        </p>
                      ) : null}
                      {filteredCustomers.map((c) => {
                        const perkInfo =
                          TIER_PERKS[c.loyalty_tier.toLowerCase()] ?? TIER_PERKS.bronze;
                        return (
                          <div
                            key={c.id}
                            className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-background/60 p-3.5 text-sm"
                          >
                            <div className="space-y-1">
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="font-semibold text-foreground">{c.full_name}</span>
                                <Badge variant={c.loyalty_tier === "vip" ? "sage" : "brass"}>
                                  {perkInfo?.label ?? c.loyalty_tier.toUpperCase()} ·{" "}
                                  {perkInfo?.perk}
                                </Badge>
                                <Badge variant={c.marketing_opt_in ? "sage" : "outline"}>
                                  {c.marketing_opt_in ? "Offres acceptées" : "Sans promo"}
                                </Badge>
                              </div>
                              <p className="font-mono text-xs text-muted-foreground">
                                {c.loyalty_points} pts · {c.visits_count} visite(s) ·{" "}
                                {c.total_spent} MAD
                                {c.phone_number ? ` · ${c.phone_number}` : ""}
                                {c.email ? ` · ${c.email}` : ""}
                              </p>
                            </div>
                            {canCreateCustomer && (
                              <div className="flex items-center gap-1.5">
                                <Button
                                  size="sm"
                                  type="button"
                                  variant="secondary"
                                  onClick={() => void handleAwardPoints(c.id, 50)}
                                >
                                  +50 pts
                                </Button>
                                {confirmDeleteCustId === c.id ? (
                                  <div className="inline-flex items-center gap-1 rounded-lg border border-terracotta/50 bg-terracotta/10 px-1.5 py-0.5">
                                    <Button
                                      size="sm"
                                      type="button"
                                      variant="destructive"
                                      onClick={() => {
                                        setConfirmDeleteCustId(null);
                                        setError(null);
                                        void deleteCustomer(c.id)
                                          .then((res) => {
                                            setBanner(res.message);
                                            refresh();
                                          })
                                          .catch((err) =>
                                            setError(
                                              err instanceof ApiClientError
                                                ? err.detail
                                                : "Suppression impossible."
                                            )
                                          );
                                      }}
                                    >
                                      Confirmer
                                    </Button>
                                    <Button
                                      size="sm"
                                      type="button"
                                      variant="ghost"
                                      onClick={() => setConfirmDeleteCustId(null)}
                                    >
                                      Non
                                    </Button>
                                  </div>
                                ) : (
                                  <Button
                                    size="sm"
                                    variant="ghost"
                                    type="button"
                                    aria-label={`Supprimer ${c.full_name}`}
                                    onClick={() => setConfirmDeleteCustId(c.id)}
                                  >
                                    <Trash2 className="h-4 w-4 text-terracotta" aria-hidden="true" />
                                  </Button>
                                )}
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </CardContent>
                  </Card>

                  {canCreateCustomer && (
                    <Card className="lg:col-span-4 h-fit">
                      <CardHeader>
                        <CardTitle className="flex items-center gap-2 text-base">
                          <Plus className="h-4 w-4 text-brass" aria-hidden="true" />
                          <span>Inscrire un client fidélité</span>
                        </CardTitle>
                        <CardDescription>
                          Enregistrez un habitué au comptoir pour qu&apos;il cumule ses points dès
                          sa prochaine visite.
                        </CardDescription>
                      </CardHeader>
                      <CardContent>
                        <form onSubmit={handleAddCustomer} className="space-y-3">
                          <Input
                            label="Nom complet"
                            placeholder="Sara Bennani"
                            value={custName}
                            onChange={(e) => setCustName(e.target.value)}
                            required
                          />
                          <Input
                            label="Téléphone (utilisé sur le Menu QR)"
                            placeholder="06..."
                            value={custPhone}
                            onChange={(e) => setCustPhone(e.target.value)}
                          />
                          <Input
                            label="E-mail (optionnel)"
                            type="email"
                            placeholder="client@exemple.com"
                            value={custEmail}
                            onChange={(e) => setCustEmail(e.target.value)}
                          />
                          <label className="flex cursor-pointer items-center gap-2 text-xs text-muted-foreground">
                            <input
                              type="checkbox"
                              checked={custOptIn}
                              onChange={(e) => setCustOptIn(e.target.checked)}
                            />
                            <span>Client consentant aux offres promotionnelles (Loi 09-08)</span>
                          </label>
                          <Button type="submit" variant="gold" className="w-full">
                            Ajouter au programme fidélité
                          </Button>
                        </form>
                      </CardContent>
                    </Card>
                  )}
                </div>
              </div>
            )}

            {/* TAB 2: OWNER CUSTOM OFFERS & PROMOTIONS STUDIO */}
            {tab === "offers" && (
              <div className="grid gap-6 lg:grid-cols-12">
                <Card className="lg:col-span-7">
                  <CardHeader>
                    <CardTitle className="flex items-center gap-2">
                      <Megaphone className="h-5 w-5 text-brass" aria-hidden="true" />
                      <span>Vos offres &amp; promotions ({campaigns.length})</span>
                    </CardTitle>
                    <CardDescription>
                      Toute offre au statut « En ligne » dans sa période de validité s&apos;affiche
                      automatiquement sur votre carte QR client. Modifiez, mettez en pause ou
                      supprimez à tout moment.
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    {campaigns.length === 0 ? (
                      <div className="rounded-2xl border border-dashed border-border p-8 text-center text-sm text-muted-foreground">
                        Aucune offre créée pour le moment. Utilisez le formulaire à droite pour
                        publier votre première promotion (ex. Happy Hour Matin -15%, Formule Brunch,
                        Offre Fidélité…).
                      </div>
                    ) : null}
                    {campaigns.map((c) => {
                      const isExpired =
                        Boolean(c.ends_at) && new Date(c.ends_at as string).getTime() < nowMs;
                      return (
                        <div
                          key={c.id}
                          className={cn(
                            "space-y-2.5 rounded-2xl border p-4 text-sm transition-colors",
                            editingOfferId === c.id
                              ? "border-primary ring-1 ring-primary/40"
                              : "border-border bg-background/70"
                          )}
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-semibold text-foreground">{c.name}</span>
                              {c.discount_percent ? (
                                <Badge variant="brass">-{c.discount_percent} %</Badge>
                              ) : null}
                              {c.promo_code ? (
                                <Badge variant="outline" className="font-mono">
                                  Code : {c.promo_code}
                                </Badge>
                              ) : null}
                            </div>
                            <div className="flex items-center gap-1.5">
                              <Badge variant="outline">{c.locale.toUpperCase()}</Badge>
                              <Badge
                                variant={
                                  isExpired
                                    ? "terracotta"
                                    : c.status === "active"
                                      ? "sage"
                                      : c.status === "rejected"
                                        ? "terracotta"
                                        : "brass"
                                }
                              >
                                {isExpired ? "Expirée" : STATUS_LABELS[c.status] ?? c.status}
                              </Badge>
                            </div>
                          </div>

                          <p className="font-medium text-foreground">{c.headline}</p>
                          <p className="text-xs text-muted-foreground">{c.message_body}</p>

                          <div className="flex flex-wrap items-center gap-3 text-[11px] text-muted-foreground">
                            <span className="inline-flex items-center gap-1">
                              <Calendar className="h-3 w-3 text-brass" />
                              {c.starts_at || c.ends_at
                                ? `${c.starts_at ? `Du ${formatShortDate(c.starts_at)}` : "Dès maintenant"}${c.ends_at ? ` au ${formatShortDate(c.ends_at)}` : " · sans date de fin"}`
                                : "Durée illimitée"}
                            </span>
                            <span>·</span>
                            <span>
                              Cible : {SEGMENT_LABELS[c.target_segment] ?? c.target_segment} (
                              {c.consented_audience_count} opt-in)
                            </span>
                          </div>

                          {c.conditions_note ? (
                            <p className="rounded-lg border border-border/70 bg-muted/30 px-2.5 py-1 text-[11px] text-muted-foreground">
                              Conditions : {c.conditions_note}
                            </p>
                          ) : null}

                          <div className="flex flex-wrap items-center gap-2 border-t border-border/70 pt-2.5">
                            {c.status === "pending_approval" && canApproveCampaign && (
                              <>
                                <Button
                                  size="sm"
                                  type="button"
                                  variant="primary"
                                  onClick={() =>
                                    void handleDecideCampaign(c.id, "approve_and_activate")
                                  }
                                >
                                  <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                                  <span>Publier</span>
                                </Button>
                                <Button
                                  size="sm"
                                  type="button"
                                  variant="destructive"
                                  onClick={() => void handleDecideCampaign(c.id, "reject")}
                                >
                                  <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                                  <span>Refuser</span>
                                </Button>
                              </>
                            )}
                            {canDraftCampaign && (
                              <>
                                <Button
                                  size="sm"
                                  type="button"
                                  variant="secondary"
                                  onClick={() => startEditOffer(c)}
                                >
                                  <Edit3 className="h-3.5 w-3.5" aria-hidden="true" />
                                  <span>Modifier</span>
                                </Button>
                                {(c.status === "active" || c.status === "paused") && (
                                  <Button
                                    size="sm"
                                    type="button"
                                    variant="secondary"
                                    onClick={() => void handleToggleOfferStatus(c)}
                                  >
                                    {c.status === "active" ? (
                                      <>
                                        <PauseCircle className="h-3.5 w-3.5" />
                                        <span>Mettre en pause</span>
                                      </>
                                    ) : (
                                      <>
                                        <PlayCircle className="h-3.5 w-3.5" />
                                        <span>Réactiver</span>
                                      </>
                                    )}
                                  </Button>
                                )}
                                {confirmDeleteOfferId === c.id ? (
                                  <div className="inline-flex items-center gap-1 rounded-xl border border-terracotta/50 bg-terracotta/10 px-2 py-0.5">
                                    <Button
                                      size="sm"
                                      type="button"
                                      variant="destructive"
                                      onClick={() => void handleDeleteOffer(c)}
                                    >
                                      Confirmer suppression
                                    </Button>
                                    <Button
                                      size="sm"
                                      type="button"
                                      variant="ghost"
                                      onClick={() => setConfirmDeleteOfferId(null)}
                                    >
                                      Non
                                    </Button>
                                  </div>
                                ) : (
                                  <Button
                                    size="sm"
                                    type="button"
                                    variant="ghost"
                                    onClick={() => setConfirmDeleteOfferId(c.id)}
                                  >
                                    <Trash2 className="h-3.5 w-3.5 text-terracotta" />
                                    <span className="text-terracotta">Supprimer</span>
                                  </Button>
                                )}
                              </>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </CardContent>
                </Card>

                {canDraftCampaign && (
                  <Card className="lg:col-span-5 h-fit">
                    <CardHeader>
                      <CardTitle className="flex items-center justify-between gap-2 text-base">
                        <span>
                          {editingOfferId
                            ? "Modifier l'offre"
                            : "Créer une offre personnalisée"}
                        </span>
                        {editingOfferId ? (
                          <Button
                            size="sm"
                            type="button"
                            variant="ghost"
                            onClick={resetOfferForm}
                          >
                            Annuler
                          </Button>
                        ) : null}
                      </CardTitle>
                      <CardDescription>
                        Définissez votre offre librement (remise, code promo, conditions et dates de
                        validité).
                      </CardDescription>
                    </CardHeader>
                    <CardContent>
                      <form onSubmit={handleSaveOffer} className="space-y-3">
                        <Input
                          label="Nom interne de l'offre"
                          placeholder="Happy Hour Matin / Offre Duo Pâtisserie"
                          value={campName}
                          onChange={(e) => setCampName(e.target.value)}
                          required
                        />
                        <div className="grid grid-cols-2 gap-2.5">
                          <div>
                            <label className="mb-1 block text-xs font-medium text-muted-foreground">
                              Langue
                            </label>
                            <select
                              aria-label="Langue de l'offre"
                              value={campLocale}
                              onChange={(e) => setCampLocale(e.target.value as AppLocale)}
                              className="h-10 w-full rounded-xl border border-input bg-background px-2.5 text-sm"
                            >
                              <option value="fr">Français</option>
                              <option value="en">English</option>
                              <option value="ar">العربية</option>
                              <option value="ary">الدارجة المغربية</option>
                            </select>
                          </div>
                          <div>
                            <label className="mb-1 block text-xs font-medium text-muted-foreground">
                              Public ciblé
                            </label>
                            <select
                              aria-label="Public ciblé"
                              value={campSegment}
                              onChange={(e) => setCampSegment(e.target.value)}
                              className="h-10 w-full rounded-xl border border-input bg-background px-2.5 text-sm"
                            >
                              {Object.entries(SEGMENT_LABELS).map(([k, lbl]) => (
                                <option key={k} value={k}>
                                  {lbl}
                                </option>
                              ))}
                            </select>
                          </div>
                        </div>

                        <div className="grid grid-cols-2 gap-2.5">
                          <Input
                            label="Produit mis en avant (optionnel)"
                            placeholder="Spanish Latte, Brunch..."
                            value={campProduct}
                            onChange={(e) => setCampProduct(e.target.value)}
                          />
                          <Input
                            label="Remise % (optionnel)"
                            type="number"
                            min={0}
                            max={90}
                            placeholder="15"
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
                          <Wand2 className="h-3.5 w-3.5 text-brass" aria-hidden="true" />
                          <span>Suggérer le titre et le texte</span>
                        </Button>

                        <Input
                          label="Titre affiché aux clients"
                          placeholder="-15 % sur nos cafés glacés jusqu'à 12h"
                          value={campHeadline}
                          onChange={(e) => setCampHeadline(e.target.value)}
                          required
                        />
                        <div className="space-y-1">
                          <label className="block text-xs font-medium text-muted-foreground">
                            Détail de l&apos;offre
                          </label>
                          <textarea
                            rows={2}
                            required
                            placeholder="Décrivez simplement ce dont bénéficie le client..."
                            value={campBody}
                            onChange={(e) => setCampBody(e.target.value)}
                            className="w-full rounded-xl border border-input bg-background p-2.5 text-sm outline-none focus:border-brass"
                          />
                        </div>

                        <div className="grid grid-cols-2 gap-2.5">
                          <Input
                            label="Code promo (optionnel)"
                            placeholder="MATIN15"
                            value={campPromo}
                            onChange={(e) => setCampPromo(e.target.value.toUpperCase())}
                          />
                          <Input
                            label="Conditions (optionnel)"
                            placeholder="Sur place, dès 40 MAD..."
                            value={campConditions}
                            onChange={(e) => setCampConditions(e.target.value)}
                          />
                        </div>

                        {/* Validity Duration Picker */}
                        <div className="space-y-2 rounded-xl border border-border bg-muted/25 p-3">
                          <div className="flex flex-wrap items-center justify-between gap-1.5">
                            <span className="text-xs font-semibold text-foreground">
                              Durée de validité
                            </span>
                            <div className="flex flex-wrap gap-1">
                              {[
                                ["24h", 0, 1],
                                ["7 jours", 0, 7],
                                ["30 jours", 0, 30],
                                ["Illimitée", -1, -1],
                              ].map(([lbl, sOff, eOff]) => (
                                <button
                                  key={String(lbl)}
                                  type="button"
                                  onClick={() => {
                                    if (sOff === -1) {
                                      setCampStartsAt("");
                                      setCampEndsAt("");
                                    } else {
                                      setCampStartsAt(isoDateDaysFromNow(Number(sOff)));
                                      setCampEndsAt(isoDateDaysFromNow(Number(eOff)));
                                    }
                                  }}
                                  className="rounded-full border border-border bg-background px-2 py-0.5 text-[10px] font-medium text-muted-foreground hover:border-brass hover:text-foreground cursor-pointer"
                                >
                                  {lbl}
                                </button>
                              ))}
                            </div>
                          </div>
                          <div className="grid grid-cols-2 gap-2">
                            <Input
                              label="Début"
                              type="date"
                              value={campStartsAt}
                              onChange={(e) => setCampStartsAt(e.target.value)}
                            />
                            <Input
                              label="Fin"
                              type="date"
                              value={campEndsAt}
                              onChange={(e) => setCampEndsAt(e.target.value)}
                            />
                          </div>
                        </div>

                        {!editingOfferId && canApproveCampaign && (
                          <label className="flex cursor-pointer items-center gap-2 rounded-xl border border-sage/35 bg-sage/8 p-2.5 text-xs">
                            <input
                              type="checkbox"
                              checked={campAutoActivate}
                              onChange={(e) => setCampAutoActivate(e.target.checked)}
                            />
                            <span>Publier immédiatement sur la carte QR du café</span>
                          </label>
                        )}

                        {/* Live QR Menu Preview */}
                        {campHeadline.trim() ? (
                          <div className="rounded-xl border border-brass/45 bg-brass/10 p-3 text-xs space-y-1">
                            <p className="font-mono text-[10px] uppercase tracking-wider text-brass">
                              Aperçu sur votre carte QR
                            </p>
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-semibold text-foreground">{campHeadline}</span>
                              {campDiscount ? <Badge variant="brass">-{campDiscount}%</Badge> : null}
                            </div>
                            {campBody ? (
                              <p className="text-muted-foreground">{campBody}</p>
                            ) : null}
                            <p className="text-[10px] text-muted-foreground">
                              {campPromo ? `Code : ${campPromo} · ` : ""}
                              {campEndsAt
                                ? `Valable jusqu'au ${formatShortDate(campEndsAt)}`
                                : "Offre en cours"}
                            </p>
                          </div>
                        ) : null}

                        <Button
                          type="submit"
                          variant="gold"
                          disabled={savingOffer}
                          className="w-full"
                        >
                          {savingOffer
                            ? "Enregistrement..."
                            : editingOfferId
                              ? "Enregistrer les modifications"
                              : canApproveCampaign && campAutoActivate
                                ? "Publier l'offre maintenant"
                                : "Soumettre l'offre pour validation"}
                        </Button>
                      </form>
                    </CardContent>
                  </Card>
                )}
              </div>
            )}

            {/* TAB 3: DEDICATED RFM & SLOW-MOVER INSIGHTS */}
            {tab === "rfm" && (
              <div className="space-y-6">
                {rfmInsights ? (
                  <>
                    <Card className="border-brass/35">
                      <CardHeader className="pb-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div>
                            <CardTitle className="flex items-center gap-2 text-base">
                              <Target className="h-4 w-4 text-brass" aria-hidden="true" />
                              <span>Segmentation clients RFM ({rfmInsights.total_customers})</span>
                            </CardTitle>
                            <CardDescription>
                              Récence, Fréquence et Montant calculés sur vos commandes réelles ·{" "}
                              {rfmInsights.opted_in_total} client(s) consentant(s) aux offres.
                            </CardDescription>
                          </div>
                          <Badge variant="sage">Conformité Loi 09-08 · Opt-in strict</Badge>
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
                                <span className="font-semibold text-foreground">{seg.label_fr}</span>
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
                              <p className="text-[11px] text-muted-foreground">{seg.description_fr}</p>
                              <p className="font-mono text-[11px] text-primary">
                                CA : {seg.total_revenue} MAD · {seg.opted_in_count} opt-in
                              </p>
                              <p className="text-[11px] text-foreground/85 pt-1">
                                {seg.recommended_action_fr}
                              </p>
                            </div>
                            {canDraftCampaign && (
                              <Button
                                type="button"
                                size="sm"
                                variant="secondary"
                                className="w-full"
                                onClick={() =>
                                  handleLaunchRfmCampaign(seg.segment_key, seg.label_fr)
                                }
                              >
                                Créer une offre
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
                            <span>Produits à booster (30 derniers jours)</span>
                          </CardTitle>
                          <CardDescription>
                            Produits peu commandés récemment : préparez une offre ciblée en 1 clic.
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
                                  {item.price} {item.currency} · {item.units_sold_30d} vente(s) / 30j
                                </p>
                                <p className="text-foreground/85">{item.suggested_headline_fr}</p>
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
                                  <span>Préparer cette offre</span>
                                </Button>
                              )}
                            </div>
                          ))}
                        </CardContent>
                      </Card>
                    ) : null}
                  </>
                ) : (
                  <Card className="p-8 text-center text-sm text-muted-foreground">
                    L&apos;analyse RFM se remplit automatiquement dès que vos clients passent leurs
                    premières commandes.
                  </Card>
                )}
              </div>
            )}

            {/* TAB 4: FEEDBACK & COMPLAINTS */}
            {tab === "feedback" && (
              <Card>
                <CardHeader>
                  <CardTitle>
                    Avis clients &amp; Réclamations ({feedback.length})
                  </CardTitle>
                  <CardDescription>
                    Analyse du ressenti et du motif. Préparez une réponse soignée en FR, EN, AR ou
                    Darija — toujours soumise à votre validation.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-3">
                  {feedback.length === 0 ? (
                    <p className="py-6 text-center text-sm text-muted-foreground">
                      Aucun avis client enregistré pour le moment. Les clients peuvent noter leur
                      commande directement depuis la carte QR.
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
                                  ? "Positif"
                                  : fb.sentiment === "negative"
                                    ? "Plainte / Négatif"
                                    : "Neutre"}
                              </Badge>
                              <Badge variant="outline">{fb.category}</Badge>
                              <Badge variant={fb.status === "resolved" ? "sage" : "brass"}>
                                {fb.status === "resolved" ? "Résolu" : "À traiter"}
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
                                <strong>Réponse validée :</strong> {fb.staff_response}
                              </p>
                            )}
                          </div>
                        </div>

                        {fb.status !== "resolved" && (
                          <div className="space-y-2 rounded-xl border border-border/80 bg-muted/25 p-3">
                            <div className="flex flex-wrap items-center gap-2">
                              <select
                                aria-label="Langue de la réponse"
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
                                    ? "Rédaction..."
                                    : "Suggérer une réponse"}
                                </span>
                              </Button>
                              <Button
                                size="sm"
                                type="button"
                                variant="gold"
                                onClick={() => void handleResolveFeedback(fb.id)}
                              >
                                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                                <span>Valider et résoudre</span>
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
                              placeholder="Cliquez sur « Suggérer une réponse » ou rédigez votre message avant de valider..."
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
          </>
        )}
      </main>

      {/* Fixed Bottom-Right Toast */}
      {banner || error ? (
        <div
          role={error ? "alert" : "status"}
          className={cn(
            "fixed bottom-5 right-5 z-50 max-w-md rounded-2xl border px-4 py-3 shadow-2xl backdrop-blur-md",
            error
              ? "border-terracotta/60 bg-background/95 text-terracotta"
              : "border-sage/60 bg-background/95 text-foreground"
          )}
        >
          <div className="flex items-start gap-3 text-xs">
            {error ? (
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-terracotta" />
            ) : (
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-sage" />
            )}
            <p className="flex-1 font-medium leading-relaxed">{error ?? banner}</p>
            <button
              type="button"
              aria-label="Fermer"
              onClick={() => {
                setBanner(null);
                setError(null);
              }}
              className="rounded-lg p-1 text-muted-foreground hover:bg-muted hover:text-foreground cursor-pointer"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
