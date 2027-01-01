"use client";

import * as React from "react";
import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import {
  Award,
  CalendarPlus,
  CheckCircle2,
  ChefHat,
  Clock,
  Coffee,
  Gift,
  MessageSquareHeart,
  Minus,
  Plus,
  Search,
  Send,
  ShoppingBag,
  Sparkles,
  Star,
  Tag,
  UtensilsCrossed,
  X,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { LocaleSwitcher } from "@/components/ui/locale-switcher";
import { ThemeToggle } from "@/components/ui/theme-provider";
import {
  ApiClientError,
  createPublicReservation,
  fetchPublicMenu,
  lookupPublicLoyalty,
  placePublicQrOrder,
  submitPublicFeedback,
  trackPublicOrder,
  type ProductData,
  type PublicLoyaltyLookupData,
  type PublicMenuData,
  type PublicOrderCreatedData,
  type PublicOrderTrackingData,
} from "@/lib/api";
import { cartKey, hasChoices, unitPrice, type CartLine } from "@/lib/product-choices";
import { ProductChoiceSheet } from "@/components/operations/product-choice-sheet";
import { cn } from "@/lib/utils";

const ORDER_PROGRESS_STEPS = [
  { key: "pending", label: "Reçue" },
  { key: "confirmed", label: "Confirmée" },
  { key: "preparing", label: "En préparation" },
  { key: "ready", label: "Prête" },
  { key: "served", label: "Servie" },
] as const;

function defaultReservationSlot(): string {
  const dt = new Date(Date.now() + 2 * 60 * 60 * 1000);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${dt.getFullYear()}-${pad(dt.getMonth() + 1)}-${pad(dt.getDate())}T${pad(dt.getHours())}:${pad(dt.getMinutes())}`;
}

export function PublicDigitalMenu({ slug }: { slug: string }) {
  const t = useTranslations("operations.publicMenu");
  const searchParams = useSearchParams();
  const qrParam = searchParams.get("qr");
  const tableParam = searchParams.get("table");

  const [menu, setMenu] = React.useState<PublicMenuData | null>(null);
  const [selectedCat, setSelectedCat] = React.useState<string>("all");
  const [searchQuery, setSearchQuery] = React.useState("");
  const [cart, setCart] = React.useState<Record<string, CartLine>>({});
  const [cartOpen, setCartOpen] = React.useState(false);
  const [choosing, setChoosing] = React.useState<ProductData | null>(null);

  // Order placement & table selection
  const [chosenTable, setChosenTable] = React.useState<string>("");
  const [chosenMode, setChosenMode] = React.useState<"dine_in" | "takeaway">("dine_in");
  const [customerName, setCustomerName] = React.useState("");
  const [customerNotes, setCustomerNotes] = React.useState("");

  // Loyalty lookup & enrollment
  const [loyaltyBoxOpen, setLoyaltyBoxOpen] = React.useState(false);
  const [loyaltyIdentifier, setLoyaltyIdentifier] = React.useState("");
  const [loyaltyLoading, setLoyaltyLoading] = React.useState(false);
  const [loyaltyResult, setLoyaltyResult] = React.useState<PublicLoyaltyLookupData | null>(null);
  const [joinLoyalty, setJoinLoyalty] = React.useState(false);

  // Order confirmation & live tracking
  const [lastCreatedOrder, setLastCreatedOrder] =
    React.useState<PublicOrderCreatedData | null>(null);
  const [trackingToken, setTrackingToken] = React.useState<string | null>(null);
  const [trackedOrder, setTrackedOrder] = React.useState<PublicOrderTrackingData | null>(null);

  // Post-order guest feedback
  const [fbRating, setFbRating] = React.useState<number>(5);
  const [fbComment, setFbComment] = React.useState("");
  const [fbSubmitting, setFbSubmitting] = React.useState(false);
  const [fbSubmittedMsg, setFbSubmittedMsg] = React.useState<string | null>(null);

  // Public booking sheet
  const [bookOpen, setBookOpen] = React.useState(false);
  const [bookName, setBookName] = React.useState("");
  const [bookPhone, setBookPhone] = React.useState("");
  const [bookParty, setBookParty] = React.useState("2");
  const [bookSlot, setBookSlot] = React.useState<string>(defaultReservationSlot);
  const [bookNotes, setBookNotes] = React.useState("");
  const [bookConfirmation, setBookConfirmation] = React.useState<string | null>(null);

  const [error, setError] = React.useState<string | null>(null);
  const [submitting, setSubmitting] = React.useState(false);

  React.useEffect(() => {
    let active = true;
    const controller = new AbortController();
    fetchPublicMenu(slug, qrParam, controller.signal, tableParam)
      .then((data) => {
        if (!active) return;
        setMenu(data);
        if (!data.cafe.qr_code || data.cafe.order_mode === "takeaway") {
          setChosenMode("takeaway");
        } else if (data.cafe.table_number) {
          setChosenTable(data.cafe.table_number);
          setChosenMode("dine_in");
        }
      })
      .catch((e) => {
        if (active) setError(e instanceof ApiClientError ? e.detail : "Menu indisponible.");
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [slug, qrParam, tableParam]);

  React.useEffect(() => {
    if (!trackingToken) return;
    let active = true;
    const poll = () => {
      trackPublicOrder(trackingToken)
        .then((data) => {
          if (active) setTrackedOrder(data);
        })
        .catch(() => {});
    };
    poll();
    const timer = window.setInterval(poll, 5000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [trackingToken]);

  const effectiveQrCode = menu?.cafe.qr_code ?? qrParam ?? null;
  const lockedTableNumber = menu?.cafe.table_number ?? null;
  // On-site orders need the signed QR code of the café; without it only takeaway is offered.
  const canOrderOnSite = Boolean(menu?.cafe.qr_code) && menu?.cafe.order_mode !== "takeaway";

  const adjustCart = (
    product: ProductData,
    delta: number,
    variant: string | null = null,
    options: string[] = []
  ) => {
    const key = cartKey(product.id, variant, options);
    setCart((prev) => {
      const nextQty = (prev[key]?.quantity ?? 0) + delta;
      if (nextQty <= 0) {
        const copy = { ...prev };
        delete copy[key];
        return copy;
      }
      return { ...prev, [key]: { key, product, variant, options, quantity: nextQty } };
    });
  };

  const cartLines = Object.values(cart);
  const cartCount = cartLines.reduce((acc, l) => acc + l.quantity, 0);
  const estimatedSubtotal = cartLines.reduce(
    (acc, l) => acc + unitPrice(l.product, l.variant, l.options) * l.quantity,
    0
  );
  const discountPct = loyaltyResult?.found ? loyaltyResult.discount_percent : 0;
  const estimatedDiscount = (estimatedSubtotal * discountPct) / 100;
  const estimatedNetTotal = Math.max(0, estimatedSubtotal - estimatedDiscount);

  const normalizedSearch = searchQuery.trim().toLowerCase();
  const visibleProducts = (menu?.products ?? []).filter((p) => {
    const matchCat = selectedCat === "all" ? true : p.category_id === selectedCat;
    if (!matchCat) return false;
    if (!normalizedSearch) return true;
    const hay = [
      p.name,
      p.description ?? "",
      ...(p.ingredients ?? []),
      ...(p.allergens ?? []),
    ]
      .join(" ")
      .toLowerCase();
    return hay.includes(normalizedSearch);
  });

  const handleCheckLoyalty = async () => {
    const trimmed = loyaltyIdentifier.trim();
    if (trimmed.length < 3) return;
    setLoyaltyLoading(true);
    setError(null);
    try {
      const res = await lookupPublicLoyalty(slug, trimmed);
      setLoyaltyResult(res);
      if (res.found) {
        setJoinLoyalty(false);
      }
    } catch (e) {
      setError(e instanceof ApiClientError ? e.detail : "Vérification fidélité impossible.");
    } finally {
      setLoyaltyLoading(false);
    }
  };

  const handleSubmitOrder = async (e: React.FormEvent) => {
    e.preventDefault();
    if (cartLines.length === 0) return;
    setError(null);
    setSubmitting(true);
    try {
      const targetTable = !canOrderOnSite
        ? null
        : lockedTableNumber || (chosenMode === "dine_in" && chosenTable ? chosenTable : null);
      const created = await placePublicQrOrder({
        qr_code: effectiveQrCode,
        org_slug: effectiveQrCode ? undefined : slug,
        table_number: targetTable,
        order_mode: targetTable ? "dine_in" : chosenMode,
        payment_method: "pay_at_counter",
        customer_name: customerName.trim() || undefined,
        customer_notes: customerNotes.trim() || undefined,
        loyalty_identifier: loyaltyIdentifier.trim() || undefined,
        join_loyalty: joinLoyalty,
        items: cartLines.map((l) => ({
          product_id: l.product.id,
          quantity: l.quantity,
          selected_variant: l.variant ?? undefined,
          selected_options: l.options,
        })),
      });
      setLastCreatedOrder(created);
      setTrackingToken(created.tracking_token);
      setCart({});
      setCartOpen(false);
    } catch (e) {
      setError(e instanceof ApiClientError ? e.detail : "Échec de l'envoi de la commande.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleSubmitOrderFeedback = async (e: React.FormEvent) => {
    e.preventDefault();
    setFbSubmitting(true);
    setError(null);
    try {
      const orderNum = trackedOrder?.order_number ?? lastCreatedOrder?.order_number ?? undefined;
      const res = await submitPublicFeedback(slug, {
        rating: fbRating,
        comment: fbComment.trim() || undefined,
        customer_name: customerName.trim() || undefined,
        order_number: orderNum,
      });
      setFbSubmittedMsg(
        res.message || "Merci ! Votre avis a bien été transmis au responsable du café."
      );
      setFbComment("");
    } catch (e) {
      setError(e instanceof ApiClientError ? e.detail : "Impossible d'envoyer votre avis.");
    } finally {
      setFbSubmitting(false);
    }
  };

  const handlePublicBooking = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const isoSlot = bookSlot
        ? new Date(bookSlot).toISOString()
        : new Date(Date.now() + 7200_000).toISOString();
      const res = await createPublicReservation(slug, {
        customer_name: bookName,
        customer_phone: bookPhone || undefined,
        party_size: Number(bookParty) || 2,
        reserved_for: isoSlot,
        special_requests: bookNotes.trim() || undefined,
      });
      setBookConfirmation(res.confirmation_code);
    } catch (e) {
      setError(e instanceof ApiClientError ? e.detail : "Impossible d'envoyer la réservation.");
    } finally {
      setSubmitting(false);
    }
  };

  const activeStepIdx = React.useMemo(() => {
    const st = trackedOrder?.status ?? lastCreatedOrder?.status ?? "pending";
    if (st === "completed") return ORDER_PROGRESS_STEPS.length - 1;
    const idx = ORDER_PROGRESS_STEPS.findIndex((s) => s.key === st);
    return idx >= 0 ? idx : 0;
  }, [trackedOrder, lastCreatedOrder]);

  return (
    <div className="min-h-screen bg-background text-foreground pb-28">
      {/* Luxury Sticky Café Top Bar */}
      <header className="sticky top-0 z-30 border-b border-border/80 bg-cream/92 dark:bg-obsidian/92 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-4xl items-center justify-between gap-3 px-4">
          <div className="flex items-center gap-2.5 min-w-0">
            {menu?.cafe.logo_url ? (
              /* eslint-disable-next-line @next/next/no-img-element */
              <img
                src={menu.cafe.logo_url}
                alt={menu.cafe.name}
                className="h-10 w-10 shrink-0 rounded-full border border-brass/50 bg-white object-cover shadow-sm"
              />
            ) : (
              <span className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-espresso text-brass-soft shadow-sm">
                <Coffee className="h-4.5 w-4.5" aria-hidden="true" />
              </span>
            )}
            <div className="truncate">
              <p className="font-editorial text-xl font-semibold truncate">
                {menu?.cafe.name ?? slug}
              </p>
              <div className="flex items-center gap-2 text-[11px] font-mono text-primary">
                {lockedTableNumber ? (
                  <span>Table {lockedTableNumber} · Commande directe</span>
                ) : (
                  <span>{menu?.cafe.city ? `${menu.cafe.city} · ` : ""}Carte Digitale</span>
                )}
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <Button size="sm" variant="secondary" onClick={() => setBookOpen(true)}>
              <CalendarPlus className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="hidden sm:inline">{t("bookTable")}</span>
            </Button>
            <LocaleSwitcher />
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-4xl space-y-6 px-4 py-6">
        {/* Editorial Welcome Hero Card */}
        {menu ? (
          <section className="relative overflow-hidden rounded-3xl border border-brass/35 bg-gradient-to-br from-espresso via-espresso/95 to-obsidian px-6 py-7 text-cream shadow-lg">
            <div className="relative z-10 flex flex-wrap items-end justify-between gap-4">
              <div className="space-y-2 max-w-xl">
                <div className="flex flex-wrap items-center gap-2">
                  {menu.cafe.logo_url ? (
                    /* eslint-disable-next-line @next/next/no-img-element */
                    <img
                      src={menu.cafe.logo_url}
                      alt={menu.cafe.name}
                      className="h-12 w-12 rounded-2xl border border-brass/50 bg-white/95 object-cover shadow-md"
                    />
                  ) : null}
                  <span className="inline-flex items-center gap-1.5 rounded-full border border-brass/40 bg-brass/15 px-3 py-0.5 text-[10px] font-mono uppercase tracking-[0.2em] text-brass-soft">
                    <UtensilsCrossed className="h-3 w-3" />
                    La Carte du Café
                  </span>
                  {menu.cafe.status_label_fr ? (
                    <span
                      className={cn(
                        "inline-flex items-center gap-1.5 rounded-full border px-3 py-0.5 text-[11px] font-semibold",
                        menu.cafe.is_open_now !== false
                          ? "border-emerald-400/40 bg-emerald-500/20 text-emerald-200"
                          : "border-amber-400/40 bg-amber-500/20 text-amber-200"
                      )}
                    >
                      <Clock className="h-3 w-3" aria-hidden="true" />
                      <span>{menu.cafe.status_label_fr}</span>
                      {menu.cafe.today_hours_label ? (
                        <span className="opacity-80">· {menu.cafe.today_hours_label}</span>
                      ) : null}
                    </span>
                  ) : null}
                  {lockedTableNumber ? (
                    <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/20 border border-emerald-400/40 px-3 py-0.5 text-[11px] font-semibold text-emerald-200">
                      Table {lockedTableNumber} détectée
                    </span>
                  ) : null}
                </div>
                <h1 className="font-editorial text-3xl sm:text-4xl font-semibold tracking-tight">
                  {menu.cafe.name}
                </h1>
                {menu.cafe.description ? (
                  <p className="text-xs sm:text-sm leading-relaxed text-cream/80">
                    {menu.cafe.description}
                  </p>
                ) : (
                  <p className="text-xs sm:text-sm text-cream/75">
                    Découvrez nos boissons signatures, compositions maison et pâtisseries —
                    commandez directement depuis votre téléphone.
                  </p>
                )}
              </div>

              {menu.cafe.loyalty_enabled ? (
                <div className="rounded-2xl border border-brass/35 bg-white/8 px-4 py-3 text-xs backdrop-blur-sm space-y-2 max-w-xs">
                  <div className="flex items-center justify-between gap-2 font-semibold text-brass-soft">
                    <span className="inline-flex items-center gap-1.5">
                      <Award className="h-4 w-4" />
                      <span>Programme Fidélité</span>
                    </span>
                    <button
                      type="button"
                      onClick={() => setLoyaltyBoxOpen((v) => !v)}
                      className="rounded-full border border-brass/45 bg-brass/20 px-2.5 py-0.5 text-[10px] font-semibold text-cream hover:bg-brass/35 cursor-pointer"
                    >
                      {loyaltyResult?.found
                        ? `${loyaltyResult.loyalty_points} pts`
                        : "Vérifier mes avantages"}
                    </button>
                  </div>
                  <p className="text-[11px] leading-relaxed text-cream/80">
                    <strong>1 pt / 10 MAD</strong> · Silver (150 pts) : <strong>-5%</strong> · Gold
                    (400 pts) : <strong>-10%</strong> · VIP (800 pts) : <strong>-15%</strong>.
                  </p>
                </div>
              ) : null}
            </div>
          </section>
        ) : null}

        {/* Instant Pre-Order Loyalty Checker Drawer */}
        {menu?.cafe.loyalty_enabled && loyaltyBoxOpen ? (
          <Card className="border-brass/45 bg-brass/8 p-4 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <p className="inline-flex items-center gap-2 text-xs font-semibold text-foreground">
                <Award className="h-4 w-4 text-brass" />
                <span>Vérifiez votre statut fidélité &amp; votre remise immédiate</span>
              </p>
              <button
                type="button"
                onClick={() => setLoyaltyBoxOpen(false)}
                className="rounded-lg p-1 text-muted-foreground hover:text-foreground cursor-pointer"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
            <div className="flex flex-wrap gap-2">
              <Input
                placeholder="Votre numéro de téléphone (06...) ou e-mail"
                value={loyaltyIdentifier}
                onChange={(e) => {
                  setLoyaltyIdentifier(e.target.value);
                  if (loyaltyResult) setLoyaltyResult(null);
                }}
                className="flex-1 min-w-[200px]"
              />
              <Button
                type="button"
                variant="gold"
                size="sm"
                disabled={loyaltyLoading || loyaltyIdentifier.trim().length < 3}
                onClick={() => void handleCheckLoyalty()}
              >
                {loyaltyLoading ? "Vérification..." : "Voir mon avantage"}
              </Button>
            </div>
            {loyaltyResult ? (
              loyaltyResult.found ? (
                <div className="rounded-xl border border-sage/50 bg-sage/12 p-3 text-xs space-y-1">
                  <p className="font-semibold text-sage">
                    Bonjour {loyaltyResult.customer_display_name} · Statut{" "}
                    {(loyaltyResult.loyalty_tier ?? "bronze").toUpperCase()}
                  </p>
                  <p className="text-foreground">
                    Avantage actif sur cette commande :{" "}
                    <strong>{loyaltyResult.perk_label}</strong> · Solde :{" "}
                    <strong>{loyaltyResult.loyalty_points} pts</strong> (
                    {loyaltyResult.visits_count} visite(s)).
                  </p>
                </div>
              ) : (
                <p className="text-xs text-muted-foreground">
                  Pas encore membre ? Cochez « Rejoindre le programme fidélité » lors de la
                  validation de votre panier pour commencer à cumuler vos points dès aujourd&apos;hui
                  (1 pt / 10 MAD).
                </p>
              )
            ) : null}
          </Card>
        ) : null}

        {/* Active Owner Offers & Promotions Strip */}
        {menu && menu.active_offers && menu.active_offers.length > 0 ? (
          <section className="space-y-2.5">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-brass">
              <Gift className="h-4 w-4" aria-hidden="true" />
              <span>Offres du moment</span>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              {menu.active_offers.map((offer) => (
                <div
                  key={offer.id}
                  className="rounded-2xl border border-brass/40 bg-gradient-to-br from-card to-brass/10 p-4 space-y-1.5 shadow-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-sm text-foreground">{offer.headline}</span>
                    <div className="flex items-center gap-1.5">
                      {offer.discount_percent ? (
                        <Badge variant="brass">-{offer.discount_percent}%</Badge>
                      ) : (
                        <Badge variant="brass">Offre</Badge>
                      )}
                      {offer.promo_code ? (
                        <Badge variant="outline" className="font-mono text-[10px]">
                          {offer.promo_code}
                        </Badge>
                      ) : null}
                    </div>
                  </div>
                  <p className="text-xs text-muted-foreground">{offer.message_body}</p>
                  <div className="flex flex-wrap items-center gap-2 pt-0.5 text-[11px] text-muted-foreground">
                    {offer.conditions_note ? <span>{offer.conditions_note}</span> : null}
                    {offer.ends_at ? (
                      <span className="font-mono text-brass">
                        · Valable jusqu&apos;au{" "}
                        {new Date(offer.ends_at).toLocaleDateString("fr-FR", {
                          day: "2-digit",
                          month: "short",
                        })}
                      </span>
                    ) : null}
                  </div>
                </div>
              ))}
            </div>
          </section>
        ) : null}

        {error ? (
          <div
            role="alert"
            className="rounded-xl border border-terracotta/40 bg-terracotta/10 px-4 py-3 text-sm text-terracotta"
          >
            {error}
          </div>
        ) : null}

        {/* Live 5s Order Tracking Progress Card */}
        {trackedOrder || lastCreatedOrder ? (
          <Card className="border-sage/50 bg-sage/8 p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <span className="inline-flex h-10 w-10 items-center justify-center rounded-full bg-sage text-white shadow-xs">
                  <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
                </span>
                <div>
                  <p className="text-[11px] font-mono uppercase tracking-wider text-sage">
                    {t("trackingTitle")} · Mise à jour auto
                  </p>
                  <p className="font-mono text-base font-bold text-foreground">
                    {trackedOrder?.order_number ?? lastCreatedOrder?.order_number}
                    {(trackedOrder?.table_number ?? lastCreatedOrder?.table_number)
                      ? ` · Table ${trackedOrder?.table_number ?? lastCreatedOrder?.table_number}`
                      : ""}
                  </p>
                </div>
              </div>
              <Badge variant="brass">
                {ORDER_PROGRESS_STEPS[activeStepIdx]?.label ?? trackedOrder?.status}
              </Badge>
            </div>

            {/* 5-step Visual Progress Bar */}
            <div className="grid grid-cols-5 gap-1.5">
              {ORDER_PROGRESS_STEPS.map((step, i) => {
                const done = i <= activeStepIdx;
                return (
                  <div key={step.key} className="space-y-1 text-center">
                    <div
                      className={cn(
                        "h-2 rounded-full transition-all",
                        done ? "bg-sage" : "bg-border"
                      )}
                    />
                    <p
                      className={cn(
                        "text-[10px] font-medium",
                        done ? "text-foreground" : "text-muted-foreground"
                      )}
                    >
                      {step.label}
                    </p>
                  </div>
                );
              })}
            </div>

            {lastCreatedOrder?.loyalty_applied ? (
              <div className="flex flex-wrap items-center gap-2 rounded-xl border border-brass/35 bg-brass/10 px-3 py-2 text-xs text-foreground">
                <Gift className="h-4 w-4 text-brass" />
                <span>
                  Avantage fidélité ({lastCreatedOrder.loyalty_tier?.toUpperCase()}) appliqué :{" "}
                  {Number(lastCreatedOrder.discount_amount ?? 0) > 0
                    ? `-${lastCreatedOrder.discount_amount} ${lastCreatedOrder.currency} · `
                    : ""}
                  <strong>+{lastCreatedOrder.points_earned ?? 0} points</strong>
                  {` ${t("pointsAfterPayment")}`}
                </span>
              </div>
            ) : null}

            <div className="flex items-center justify-between text-xs font-mono border-t border-border pt-2.5">
              <span>Total à régler</span>
              <span className="text-sm font-bold text-foreground">
                {trackedOrder?.total_amount ?? lastCreatedOrder?.total_amount}{" "}
                {trackedOrder?.currency ?? lastCreatedOrder?.currency}
              </span>
            </div>

            {/* Post-Order 5-Star Guest Feedback Prompt */}
            <div className="rounded-2xl border border-brass/35 bg-card/90 p-3.5 space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <p className="inline-flex items-center gap-1.5 text-xs font-semibold text-foreground">
                  <MessageSquareHeart className="h-4 w-4 text-brass" aria-hidden="true" />
                  <span>Votre avis sur cette commande</span>
                </p>
                <div className="flex items-center gap-1">
                  {[1, 2, 3, 4, 5].map((star) => (
                    <button
                      key={star}
                      type="button"
                      onClick={() => setFbRating(star)}
                      aria-label={`Noter ${star} sur 5`}
                      className="cursor-pointer p-0.5 transition-transform hover:scale-110"
                    >
                      <Star
                        className={cn(
                          "h-4 w-4",
                          star <= fbRating
                            ? "fill-brass text-brass"
                            : "text-muted-foreground/45"
                        )}
                      />
                    </button>
                  ))}
                </div>
              </div>
              {fbSubmittedMsg ? (
                <p className="rounded-xl border border-sage/40 bg-sage/10 px-3 py-2 text-xs text-sage">
                  {fbSubmittedMsg}
                </p>
              ) : (
                <form onSubmit={handleSubmitOrderFeedback} className="flex flex-wrap gap-2">
                  <input
                    type="text"
                    value={fbComment}
                    onChange={(e) => setFbComment(e.target.value)}
                    placeholder="Un mot sur le service, la rapidité ou les boissons (optionnel)..."
                    className="h-9 flex-1 min-w-[180px] rounded-xl border border-border bg-background px-3 text-xs outline-none focus:border-brass"
                  />
                  <Button
                    type="submit"
                    size="sm"
                    variant="gold"
                    disabled={fbSubmitting}
                  >
                    <Send className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{fbSubmitting ? "Envoi..." : "Envoyer mon avis"}</span>
                  </Button>
                </form>
              )}
            </div>
          </Card>
        ) : null}

        {/* Search + Category Filter Rail */}
        {menu ? (
          <>
            <div className="space-y-3">
              <div className="relative">
                <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
                <input
                  type="search"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Rechercher une boisson, un ingrédient, un dessert..."
                  className="h-11 w-full rounded-2xl border border-border bg-card pl-10 pr-4 text-sm outline-none focus:border-brass focus:ring-2 focus:ring-brass/25"
                />
              </div>

              <div className="flex gap-2 overflow-x-auto pb-1">
                <button
                  type="button"
                  onClick={() => setSelectedCat("all")}
                  className={cn(
                    "shrink-0 rounded-full px-4 py-1.5 text-xs font-semibold transition-colors cursor-pointer",
                    selectedCat === "all"
                      ? "bg-primary text-primary-foreground shadow-xs"
                      : "border border-border bg-card text-muted-foreground hover:text-foreground"
                  )}
                >
                  {t("allCategories")} ({menu.products.length})
                </button>
                {menu.categories.map((cat) => {
                  const cnt = menu.products.filter((p) => p.category_id === cat.id).length;
                  if (cnt === 0) return null;
                  return (
                    <button
                      key={cat.id}
                      type="button"
                      onClick={() => setSelectedCat(cat.id)}
                      className={cn(
                        "shrink-0 rounded-full px-4 py-1.5 text-xs font-semibold transition-colors cursor-pointer",
                        selectedCat === cat.id
                          ? "bg-primary text-primary-foreground shadow-xs"
                          : "border border-border bg-card text-muted-foreground hover:text-foreground"
                      )}
                    >
                      {cat.name} ({cnt})
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Product Editorial Grid */}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              {visibleProducts.map((prod) => {
                const qty = cartLines
                  .filter((l) => l.product.id === prod.id)
                  .reduce((sum, l) => sum + l.quantity, 0);
                const choices = hasChoices(prod);
                const activePrice = prod.promotion_price ?? prod.price;
                return (
                  <Card
                    key={prod.id}
                    className={cn(
                      "p-5 flex flex-col justify-between gap-4 transition-all hover:border-brass/50",
                      qty > 0 && "border-brass ring-1 ring-brass/35"
                    )}
                  >
                    <div className="space-y-2.5">
                      <div className="flex items-start justify-between gap-2">
                        <div className="space-y-1">
                          <h2 className="font-editorial text-2xl font-semibold leading-tight text-foreground">
                            {prod.name}
                          </h2>
                          {prod.promotion_label ? (
                            <Badge variant="brass">
                              <Tag className="h-3 w-3" />
                              {prod.promotion_label}
                            </Badge>
                          ) : null}
                        </div>
                        <div className="text-right shrink-0">
                          {prod.promotion_price ? (
                            <p className="font-mono text-xs text-muted-foreground line-through">
                              {prod.price} {prod.currency}
                            </p>
                          ) : null}
                          <p className="font-mono text-base font-bold text-primary">
                            {activePrice} {prod.currency}
                          </p>
                        </div>
                      </div>

                      {prod.description ? (
                        <p className="text-xs leading-relaxed text-muted-foreground">
                          {prod.description}
                        </p>
                      ) : null}

                      {prod.ingredients && prod.ingredients.length > 0 ? (
                        <div className="rounded-xl border border-border/70 bg-muted/35 px-3 py-2 text-[11px]">
                          <span className="font-semibold text-brass">Composition :</span>{" "}
                          <span className="text-foreground/90">
                            {prod.ingredients.join(" · ")}
                          </span>
                        </div>
                      ) : null}

                      <div className="flex flex-wrap items-center gap-1.5">
                        {prod.preparation_notes ? (
                          <span className="inline-flex items-center gap-1 rounded-full border border-border bg-background px-2.5 py-0.5 text-[10px] text-muted-foreground">
                            <ChefHat className="h-3 w-3 text-brass" />
                            {prod.preparation_notes}
                          </span>
                        ) : null}
                        {prod.allergens.map((a) => (
                          <Badge key={a} variant="default">
                            {a}
                          </Badge>
                        ))}
                      </div>
                    </div>

                    <div className="flex items-center justify-between gap-2 pt-2.5 border-t border-border/70">
                      <span className="text-[11px] text-muted-foreground">
                        {qty > 0 ? `Dans votre panier (${qty})` : "Préparé à la demande"}
                      </span>
                      <div className="flex items-center gap-2">
                        {qty > 0 && !choices ? (
                          <>
                            <Button
                              size="icon"
                              variant="secondary"
                              onClick={() => adjustCart(prod, -1)}
                              aria-label="Retirer 1"
                            >
                              <Minus className="h-4 w-4" aria-hidden="true" />
                            </Button>
                            <span className="font-mono text-sm font-semibold w-6 text-center">
                              {qty}
                            </span>
                            <Button
                              size="icon"
                              variant="primary"
                              onClick={() => adjustCart(prod, 1)}
                              aria-label="Ajouter 1"
                            >
                              <Plus className="h-4 w-4" aria-hidden="true" />
                            </Button>
                          </>
                        ) : (
                          <Button
                            size="sm"
                            variant="gold"
                            onClick={() => (choices ? setChoosing(prod) : adjustCart(prod, 1))}
                          >
                            <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                            <span>{t(choices ? "choose" : "addToOrder")}</span>
                          </Button>
                        )}
                      </div>
                    </div>
                  </Card>
                );
              })}
            </div>
            {visibleProducts.length === 0 ? (
              <Card className="p-8 text-center text-sm text-muted-foreground">
                Aucun produit ne correspond à votre recherche.
              </Card>
            ) : null}
          </>
        ) : null}
      </main>

      {choosing ? (
        <ProductChoiceSheet
          key={choosing.id}
          product={choosing}
          currency={menu?.cafe.currency ?? "MAD"}
          onClose={() => setChoosing(null)}
          onAdd={(variant, options) => {
            adjustCart(choosing, 1, variant, options);
            setChoosing(null);
          }}
        />
      ) : null}

      {/* Sticky Bottom Cart Bar */}
      {cartCount > 0 ? (
        <div className="fixed inset-x-0 bottom-4 z-40 mx-auto max-w-md px-4">
          <Button
            variant="gold"
            size="lg"
            className="w-full justify-between shadow-2xl"
            onClick={() => setCartOpen(true)}
          >
            <span className="flex items-center gap-2">
              <ShoppingBag className="h-4 w-4" aria-hidden="true" />
              <span>
                {t("cartTitle")} ({cartCount})
              </span>
            </span>
            <span className="font-mono font-bold">
              {estimatedNetTotal.toFixed(2)} {menu?.cafe.currency ?? "MAD"}
            </span>
          </Button>
        </div>
      ) : null}

      {/* Cart Checkout & Loyalty Verification Sheet */}
      {cartOpen ? (
        <div
          className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-obsidian/65 p-3 sm:p-4 backdrop-blur-xs overflow-y-auto"
          role="dialog"
          aria-modal="true"
        >
          <Card className="w-full max-w-md p-5 sm:p-6 space-y-4 max-h-[92vh] overflow-y-auto">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="font-editorial text-2xl font-semibold">{t("cartTitle")}</h3>
                {lockedTableNumber ? (
                  <p className="text-xs font-mono text-primary">
                    Service à la Table {lockedTableNumber}
                  </p>
                ) : null}
              </div>
              <Button variant="ghost" size="icon" onClick={() => setCartOpen(false)}>
                <X className="h-4 w-4" aria-hidden="true" />
              </Button>
            </div>

            <form onSubmit={handleSubmitOrder} className="space-y-4">
              {/* Items recap */}
              <div className="space-y-2 rounded-xl border border-border bg-muted/30 p-3 text-sm">
                {cartLines.map((l) => (
                  <div key={l.key} className="flex items-center justify-between gap-2">
                    <span className="min-w-0 flex-1">
                      <strong>{l.quantity}×</strong> {l.product.name}
                      {l.variant || l.options.length > 0 ? (
                        <span className="block text-xs text-muted-foreground">
                          {[l.variant, ...l.options].filter(Boolean).join(" · ")}
                        </span>
                      ) : null}
                    </span>
                    <Button
                      type="button"
                      size="icon"
                      variant="secondary"
                      onClick={() => adjustCart(l.product, -1, l.variant, l.options)}
                      aria-label={`${t("removeOne")} ${l.product.name}`}
                    >
                      <Minus className="h-4 w-4" aria-hidden="true" />
                    </Button>
                    <span className="font-mono text-xs shrink-0">
                      {(unitPrice(l.product, l.variant, l.options) * l.quantity).toFixed(2)}{" "}
                      {menu?.cafe.currency ?? "MAD"}
                    </span>
                  </div>
                ))}
                {estimatedDiscount > 0 ? (
                  <div className="flex items-center justify-between border-t border-border/70 pt-2 text-xs font-semibold text-sage">
                    <span>Remise Fidélité (-{discountPct}%)</span>
                    <span className="font-mono">
                      -{estimatedDiscount.toFixed(2)} {menu?.cafe.currency ?? "MAD"}
                    </span>
                  </div>
                ) : null}
                <div className="flex items-center justify-between border-t border-border pt-2 font-mono text-sm font-bold">
                  <span>{t("totalTaxIncluded")}</span>
                  <span>
                    {estimatedNetTotal.toFixed(2)} {menu?.cafe.currency ?? "MAD"}
                  </span>
                </div>
              </div>

              {/* Table selector when opened via global QR (no locked table) */}
              {!canOrderOnSite ? (
                <p className="rounded-xl border border-border p-3 text-xs text-muted-foreground">
                  {t("takeawayOnly")}
                </p>
              ) : null}
              {canOrderOnSite && !lockedTableNumber ? (
                <div className="space-y-2 rounded-xl border border-border p-3">
                  <div className="flex gap-2">
                    <Button
                      type="button"
                      size="sm"
                      variant={chosenMode === "dine_in" ? "primary" : "secondary"}
                      className="flex-1"
                      onClick={() => setChosenMode("dine_in")}
                    >
                      Sur place (Table)
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant={chosenMode === "takeaway" ? "primary" : "secondary"}
                      className="flex-1"
                      onClick={() => setChosenMode("takeaway")}
                    >
                      À emporter / Comptoir
                    </Button>
                  </div>
                  {chosenMode === "dine_in" && (menu?.cafe.available_tables?.length ?? 0) > 0 ? (
                    <select
                      value={chosenTable}
                      onChange={(e) => setChosenTable(e.target.value)}
                      className="h-10 w-full rounded-xl border border-border bg-background px-3 text-sm"
                    >
                      <option value="">Sélectionnez votre numéro de table...</option>
                      {(menu?.cafe.available_tables ?? []).map((tNum) => (
                        <option key={tNum} value={tNum}>
                          Table {tNum}
                        </option>
                      ))}
                    </select>
                  ) : null}
                </div>
              ) : null}

              {/* Loyalty Verification Box */}
              <div className="space-y-2.5 rounded-2xl border border-brass/40 bg-brass/8 p-3.5">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-foreground">
                  <Award className="h-4 w-4 text-brass" />
                  <span>Client Fidélité ? Vérifiez votre avantage</span>
                </div>
                <div className="flex gap-2">
                  <Input
                    placeholder="Téléphone (06...) ou Email"
                    value={loyaltyIdentifier}
                    onChange={(e) => {
                      setLoyaltyIdentifier(e.target.value);
                      if (loyaltyResult) setLoyaltyResult(null);
                    }}
                    className="flex-1"
                  />
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    disabled={loyaltyLoading || loyaltyIdentifier.trim().length < 3}
                    onClick={() => void handleCheckLoyalty()}
                  >
                    {loyaltyLoading ? "..." : "Vérifier"}
                  </Button>
                </div>

                {loyaltyResult ? (
                  loyaltyResult.found ? (
                    <div className="rounded-xl border border-sage/45 bg-sage/12 p-2.5 text-xs space-y-1">
                      <p className="font-semibold text-sage">
                        Bienvenue {loyaltyResult.customer_display_name} · Niveau{" "}
                        {(loyaltyResult.loyalty_tier ?? "bronze").toUpperCase()} !
                      </p>
                      <p className="text-foreground/85">
                        {loyaltyResult.perk_label} · Solde actuel :{" "}
                        <strong>{loyaltyResult.loyalty_points} pts</strong> ({loyaltyResult.visits_count}{" "}
                        visites)
                      </p>
                    </div>
                  ) : (
                    <div className="space-y-1.5 text-xs text-muted-foreground">
                      <p>Aucun compte fidélité trouvé pour cet identifiant.</p>
                      <label className="flex cursor-pointer items-center gap-2 font-medium text-foreground">
                        <input
                          type="checkbox"
                          checked={joinLoyalty}
                          onChange={(e) => setJoinLoyalty(e.target.checked)}
                        />
                        <span>Rejoindre le programme fidélité et cumuler mes points dès aujourd&apos;hui</span>
                      </label>
                    </div>
                  )
                ) : (
                  <label className="flex cursor-pointer items-center gap-2 text-[11px] text-muted-foreground">
                    <input
                      type="checkbox"
                      checked={joinLoyalty}
                      onChange={(e) => setJoinLoyalty(e.target.checked)}
                    />
                    <span>Pas encore membre ? Cochez pour créer votre carte fidélité</span>
                  </label>
                )}
              </div>

              <Input
                label="Votre prénom / nom (optionnel)"
                placeholder="Amine"
                value={customerName}
                onChange={(e) => setCustomerName(e.target.value)}
              />
              <Input
                label="Instructions de préparation (optionnel)"
                value={customerNotes}
                onChange={(e) => setCustomerNotes(e.target.value)}
                placeholder="Sans sucre, très chaud, lait d'avoine..."
              />

              <div className="flex items-center justify-between text-xs text-muted-foreground">
                <Badge variant="default">{t("payAtCounter")}</Badge>
                <span className="inline-flex items-center gap-1">
                  <Clock className="h-3.5 w-3.5" />
                  Envoi instantané au comptoir
                </span>
              </div>

              <Button
                type="submit"
                variant="gold"
                size="lg"
                disabled={submitting}
                className="w-full"
              >
                <Sparkles className="h-4 w-4" aria-hidden="true" />
                <span>{submitting ? "Envoi en cours..." : t("submitOrder")}</span>
              </Button>
            </form>
          </Card>
        </div>
      ) : null}

      {/* Public Table Reservation Sheet */}
      {bookOpen ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-obsidian/65 p-4 backdrop-blur-xs"
          role="dialog"
          aria-modal="true"
        >
          <Card className="w-full max-w-md p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="font-editorial text-2xl font-semibold">{t("bookTable")}</h3>
              <Button variant="ghost" size="icon" onClick={() => setBookOpen(false)}>
                <X className="h-4 w-4" aria-hidden="true" />
              </Button>
            </div>
            {bookConfirmation ? (
              <div className="rounded-xl border border-sage/40 bg-sage/10 p-4 text-sm text-sage space-y-1.5">
                <p className="font-semibold">Réservation enregistrée avec succès !</p>
                <p className="font-mono">Code de confirmation : {bookConfirmation}</p>
                <p className="text-xs text-foreground/80">
                  Présentez ce code à votre arrivée au café.
                </p>
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  onClick={() => {
                    setBookConfirmation(null);
                    setBookOpen(false);
                  }}
                >
                  Fermer
                </Button>
              </div>
            ) : (
              <form onSubmit={handlePublicBooking} className="space-y-3">
                <Input
                  label="Nom complet"
                  required
                  placeholder="Yasmine El Idrissi"
                  value={bookName}
                  onChange={(e) => setBookName(e.target.value)}
                />
                <div className="grid grid-cols-2 gap-2.5">
                  <Input
                    label="Téléphone (WhatsApp)"
                    placeholder="06..."
                    value={bookPhone}
                    onChange={(e) => setBookPhone(e.target.value)}
                  />
                  <Input
                    label="Personnes"
                    type="number"
                    min={1}
                    max={20}
                    value={bookParty}
                    onChange={(e) => setBookParty(e.target.value)}
                  />
                </div>
                <Input
                  label="Date & Heure souhaitées"
                  type="datetime-local"
                  required
                  value={bookSlot}
                  onChange={(e) => setBookSlot(e.target.value)}
                />
                <Input
                  label="Demande spéciale (optionnel)"
                  placeholder="Terrasse, table calme..."
                  value={bookNotes}
                  onChange={(e) => setBookNotes(e.target.value)}
                />
                <Button type="submit" variant="gold" disabled={submitting} className="w-full">
                  {submitting ? "Envoi..." : t("bookTable")}
                </Button>
              </form>
            )}
          </Card>
        </div>
      ) : null}
    </div>
  );
}
