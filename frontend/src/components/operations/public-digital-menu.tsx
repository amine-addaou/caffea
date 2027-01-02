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
import { apiErrorText, cafeStatusText, labelText } from "@/lib/ui-text";
import { cartKey, hasChoices, unitPrice, type CartLine } from "@/lib/product-choices";
import { ProductChoiceSheet } from "@/components/operations/product-choice-sheet";
import { cn } from "@/lib/utils";

const ORDER_PROGRESS_STEPS = [
  { key: "pending", label: "received2" },
  { key: "confirmed", label: "confirmed" },
  { key: "preparing", label: "preparing" },
  { key: "ready", label: "ready" },
  { key: "served", label: "served" },
] as const;

function defaultReservationSlot(): string {
  const dt = new Date(Date.now() + 2 * 60 * 60 * 1000);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${dt.getFullYear()}-${pad(dt.getMonth() + 1)}-${pad(dt.getDate())}T${pad(dt.getHours())}:${pad(dt.getMinutes())}`;
}

export function PublicDigitalMenu({ slug }: { slug: string }) {
  const tx = useTranslations("ui");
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
  const [promoCode, setPromoCode] = React.useState("");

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
        if (active) setError(apiErrorText(e, tx, tx("menuUnavailable")));
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [slug, qrParam, tableParam, tx]);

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
  const loyaltyPct = loyaltyResult?.found ? loyaltyResult.discount_percent : 0;
  const activeOffers = menu?.active_offers ?? [];
  const trimmedPromo = promoCode.trim().toUpperCase();
  const isOfferEligible = (seg: string, hasCode: boolean): boolean => {
    const s = (seg || "all_opted_in").toLowerCase();
    if (s === "all_opted_in" || s === "all") return true;
    if (s === "vip_gold") {
      const tier = (loyaltyResult?.loyalty_tier ?? "").toLowerCase();
      return Boolean(loyaltyResult?.found) && (tier === "gold" || tier === "vip");
    }
    if (s === "new_customers") {
      return !loyaltyResult?.found || (loyaltyResult.visits_count ?? 0) <= 1;
    }
    if (s === "inactive_30d") {
      return hasCode || (Boolean(loyaltyResult?.found) && (loyaltyResult?.visits_count ?? 0) >= 1);
    }
    return true;
  };
  let matchedOfferName: string | null = null;
  let offerDiscountPct = 0;
  if (trimmedPromo) {
    const foundOffer = activeOffers.find(
      (o) => (o.promo_code ?? "").trim().toUpperCase() === trimmedPromo
    );
    if (foundOffer && isOfferEligible(foundOffer.target_segment, true)) {
      offerDiscountPct = Math.max(
        0,
        Math.min(100, Math.round(Number(foundOffer.discount_percent ?? 0)))
      );
      matchedOfferName = foundOffer.name;
    }
  } else {
    for (const o of activeOffers) {
      if ((o.promo_code ?? "").trim()) continue;
      if (!isOfferEligible(o.target_segment, false)) continue;
      const pct = Math.max(0, Math.min(100, Math.round(Number(o.discount_percent ?? 0))));
      if (pct > offerDiscountPct) {
        offerDiscountPct = pct;
        matchedOfferName = o.name;
      }
    }
  }
  const offerWins = offerDiscountPct > loyaltyPct;
  const discountPct = offerWins ? offerDiscountPct : loyaltyPct;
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
      setError(apiErrorText(e, tx, tx("loyaltyCheckFailed")));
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
        promo_code: promoCode.trim() || undefined,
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
      setError(apiErrorText(e, tx, tx("yourOrderCouldNotBeSent")));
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
        res.message || tx("thankYouYourFeedbackHasBeen")
      );
      setFbComment("");
    } catch (e) {
      setError(apiErrorText(e, tx, tx("yourFeedbackCouldNotBeSent")));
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
      setError(apiErrorText(e, tx, tx("yourBookingCouldNotBeSent")));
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
                  <span>{tx("table")} {lockedTableNumber} {tx("directOrder")}</span>
                ) : (
                  <span>{menu?.cafe.city ? `${menu.cafe.city} · ` : ""}{tx("digitalMenu2")}</span>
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
                    {tx("theCafeMenu")}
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
                      <span>{cafeStatusText(tx, menu.cafe.status_label_fr, menu.cafe.is_open_now)}</span>
                      {menu.cafe.today_hours_label?.match(/\d{2}:\d{2} - /) ? (
                        <span className="opacity-80">· <bdi>{menu.cafe.today_hours_label.match(/\d{2}:\d{2} - \d{2}:\d{2}/)?.[0]}</bdi></span>
                      ) : null}
                    </span>
                  ) : null}
                  {lockedTableNumber ? (
                    <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/20 border border-emerald-400/40 px-3 py-0.5 text-[11px] font-semibold text-emerald-200">
                      {tx("table")} {lockedTableNumber} {tx("detected")}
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
                    {tx("discoverOurSignatureDrinksHomemadeRecipes")}
                  </p>
                )}
              </div>

              {menu.cafe.loyalty_enabled ? (
                <div className="rounded-2xl border border-brass/35 bg-white/8 px-4 py-3 text-xs backdrop-blur-sm space-y-2 max-w-xs">
                  <div className="flex items-center justify-between gap-2 font-semibold text-brass-soft">
                    <span className="inline-flex items-center gap-1.5">
                      <Award className="h-4 w-4" />
                      <span>{tx("loyaltyProgramActive")}</span>
                    </span>
                    <button
                      type="button"
                      onClick={() => setLoyaltyBoxOpen((v) => !v)}
                      className="rounded-full border border-brass/45 bg-brass/20 px-2.5 py-0.5 text-[10px] font-semibold text-cream hover:bg-brass/35 cursor-pointer"
                    >
                      {loyaltyResult?.found
                        ? `${loyaltyResult.loyalty_points} pts`
                        : tx("checkMyPerks")}
                    </button>
                  </div>
                  <p className="text-[11px] leading-relaxed text-cream/80">
                    {tx("silver5Gold10Vip15")}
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
                <span>{tx("checkLoyaltyStatusTitle")}</span>
              </p>
              <button
                type="button"
                aria-label={tx("close")}
                onClick={() => setLoyaltyBoxOpen(false)}
                className="rounded-lg p-1 text-muted-foreground hover:text-foreground cursor-pointer"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
            <div className="flex flex-wrap gap-2">
              <Input
                placeholder={tx("phone06OrEmail")}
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
                {loyaltyLoading ? tx("checkingEllipsis") : tx("seeMyBenefit")}
              </Button>
            </div>
            {loyaltyResult ? (
              loyaltyResult.found ? (
                <div className="rounded-xl border border-sage/50 bg-sage/12 p-3 text-xs space-y-1">
                  <p className="font-semibold text-sage">
                    {tx("helloLoyaltyMember", {
                      v0: loyaltyResult.customer_display_name ?? "",
                      v1: (loyaltyResult.loyalty_tier ?? "bronze").toUpperCase(),
                    })}
                  </p>
                  <p className="text-foreground">
                    {tx("activePerkOnOrder")}{" "}
                    <strong>{loyaltyResult.perk_label}</strong> {tx("balanceColon")}{" "}
                    <strong>{loyaltyResult.loyalty_points} pts</strong> (
                    {loyaltyResult.visits_count} {tx("visitS")})
                  </p>
                </div>
              ) : (
                <p className="text-xs text-muted-foreground">
                  {tx("notMemberYetCheckCart")}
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
              <span>{tx("currentOffers")}</span>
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
                        <Badge variant="brass">{tx("offerBadge")}</Badge>
                      )}
                      {offer.promo_code ? (
                        <Badge variant="outline" className="font-mono text-[10px]">
                          {offer.promo_code}
                        </Badge>
                      ) : null}
                    </div>
                  </div>
                  <p className="text-xs text-muted-foreground">{offer.message_body}</p>
                  <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5 text-[11px] text-muted-foreground">
                    <div className="flex flex-wrap items-center gap-2">
                      {offer.conditions_note ? <span>{offer.conditions_note}</span> : null}
                      {offer.ends_at ? (
                        <span className="font-mono text-brass">
                          ·{" "}
                          {tx("validUntilDate", {
                            v0: new Date(offer.ends_at).toLocaleDateString(undefined, {
                              day: "2-digit",
                              month: "short",
                            }),
                          })}
                        </span>
                      ) : null}
                    </div>
                    {offer.promo_code ? (
                      <Button
                        type="button"
                        size="sm"
                        variant={
                          trimmedPromo === offer.promo_code.trim().toUpperCase()
                            ? "primary"
                            : "secondary"
                        }
                        onClick={() => {
                          const code = offer.promo_code?.trim().toUpperCase() ?? "";
                          setPromoCode((prev) => (prev.trim().toUpperCase() === code ? "" : code));
                        }}
                      >
                        {trimmedPromo === offer.promo_code.trim().toUpperCase()
                          ? tx("promoAppliedBtn")
                          : tx("applyPromoBtn")}
                      </Button>
                    ) : Number(offer.discount_percent ?? 0) > 0 &&
                      ["all_opted_in", "all"].includes(
                        (offer.target_segment || "all_opted_in").toLowerCase()
                      ) ? (
                      <Badge variant="sage">{tx("offerAutoAppliedBadge")}</Badge>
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
                    {t("trackingTitle")} {tx("updatesAutomatically")}
                  </p>
                  <p className="font-mono text-base font-bold text-foreground">
                    {trackedOrder?.order_number ?? lastCreatedOrder?.order_number}
                    {(trackedOrder?.table_number ?? lastCreatedOrder?.table_number)
                      ? ` ${tx("table4", { v0: trackedOrder?.table_number ?? lastCreatedOrder?.table_number ?? "" })}`
                      : ""}
                  </p>
                </div>
              </div>
              <Badge variant="brass">
                {labelText(tx, ORDER_PROGRESS_STEPS[activeStepIdx]?.label ?? trackedOrder?.status ?? "")}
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
                      {tx(step.label)}
                    </p>
                  </div>
                );
              })}
            </div>

            {lastCreatedOrder?.loyalty_applied ? (
              <div className="flex flex-wrap items-center gap-2 rounded-xl border border-brass/35 bg-brass/10 px-3 py-2 text-xs text-foreground">
                <Gift className="h-4 w-4 text-brass" />
                <span>
                  {tx("loyaltyBenefit")}{lastCreatedOrder.loyalty_tier?.toUpperCase()}{tx("applied")}{" "}
                  {Number(lastCreatedOrder.discount_amount ?? 0) > 0
                    ? `-${lastCreatedOrder.discount_amount} ${lastCreatedOrder.currency} · `
                    : ""}
                  <strong>+{lastCreatedOrder.points_earned ?? 0} {tx("points")}</strong>
                  {` ${t("pointsAfterPayment")}`}
                </span>
              </div>
            ) : null}

            <div className="flex items-center justify-between text-xs font-mono border-t border-border pt-2.5">
              <span>{tx("totalToPay")}</span>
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
                  <span>{tx("yourFeedbackOnThisOrder")}</span>
                </p>
                <div className="flex items-center gap-1">
                  {[1, 2, 3, 4, 5].map((star) => (
                    <button
                      key={star}
                      type="button"
                      onClick={() => setFbRating(star)}
                      aria-label={tx("rateOutOf5", { v0: star })}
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
                    placeholder={tx("aWordAboutTheServiceSpeed")}
                    className="h-9 flex-1 min-w-[180px] rounded-xl border border-border bg-background px-3 text-xs outline-none focus:border-brass"
                  />
                  <Button
                    type="submit"
                    size="sm"
                    variant="gold"
                    disabled={fbSubmitting}
                  >
                    <Send className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{fbSubmitting ? tx("sending") : tx("sendMyFeedback")}</span>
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
                  placeholder={tx("searchForADrinkAnIngredient")}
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
                          <span className="font-semibold text-brass">{tx("ingredients2")}</span>{" "}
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
                        {qty > 0 ? tx("inYourBasket", { v0: qty }) : tx("madeToOrder")}
                      </span>
                      <div className="flex items-center gap-2">
                        {qty > 0 && !choices ? (
                          <>
                            <Button
                              size="icon"
                              variant="secondary"
                              onClick={() => adjustCart(prod, -1)}
                              aria-label={tx("remove1")}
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
                              aria-label={tx("add1")}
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
                {tx("noProductMatchesYourSearch")}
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
                    {tx("tableServiceTable")} {lockedTableNumber}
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
                    <span>
                      {offerWins && matchedOfferName
                        ? tx("offerDiscountAppliedLine", {
                            v0: matchedOfferName,
                            v1: String(discountPct),
                          })
                        : `${tx("loyaltyDiscount")}${discountPct}%)`}
                    </span>
                    <span className="font-mono">
                      -{estimatedDiscount.toFixed(2)} {menu?.cafe.currency ?? "MAD"}
                    </span>
                  </div>
                ) : null}
                {offerDiscountPct > 0 && loyaltyPct > 0 ? (
                  <p className="text-[11px] text-muted-foreground">
                    {tx("bestSingleDiscountRuleNote")}
                  </p>
                ) : null}
                <div className="flex items-center justify-between border-t border-border pt-2 font-mono text-sm font-bold">
                  <span>{t("totalTaxIncluded")}</span>
                  <span>
                    {estimatedNetTotal.toFixed(2)} {menu?.cafe.currency ?? "MAD"}
                  </span>
                </div>
              </div>

              {activeOffers.length > 0 ? (
                <div className="flex items-end gap-2 rounded-xl border border-brass/35 bg-brass/5 p-3">
                  <div className="flex-1">
                    <Input
                      label={tx("promoCodeOptionalLabel")}
                      placeholder={tx("promoCodePlaceholder")}
                      value={promoCode}
                      onChange={(e) => setPromoCode(e.target.value.toUpperCase())}
                    />
                  </div>
                  {promoCode.trim() ? (
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      onClick={() => setPromoCode("")}
                    >
                      {tx("clearBtn")}
                    </Button>
                  ) : null}
                </div>
              ) : null}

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
                      {tx("eatInTable")}
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant={chosenMode === "takeaway" ? "primary" : "secondary"}
                      className="flex-1"
                      onClick={() => setChosenMode("takeaway")}
                    >
                      {tx("takeawayCounter")}
                    </Button>
                  </div>
                  {chosenMode === "dine_in" && (menu?.cafe.available_tables?.length ?? 0) > 0 ? (
                    <select
                      value={chosenTable}
                      onChange={(e) => setChosenTable(e.target.value)}
                      className="h-10 w-full rounded-xl border border-border bg-background px-3 text-sm"
                    >
                      <option value="">{tx("selectYourTableNumber")}</option>
                      {(menu?.cafe.available_tables ?? []).map((tNum) => (
                        <option key={tNum} value={tNum}>
                          {tx("table")} {tNum}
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
                  <span>{tx("loyaltyMemberCheckYourBenefit")}</span>
                </div>
                <div className="flex gap-2">
                  <Input
                    placeholder={tx("phone06OrEmail")}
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
                    {loyaltyLoading ? "..." : tx("check")}
                  </Button>
                </div>

                {loyaltyResult ? (
                  loyaltyResult.found ? (
                    <div className="rounded-xl border border-sage/45 bg-sage/12 p-2.5 text-xs space-y-1">
                      <p className="font-semibold text-sage">
                        {tx("welcome")} {loyaltyResult.customer_display_name} {tx("level")}{" "}
                        {(loyaltyResult.loyalty_tier ?? "bronze").toUpperCase()} !
                      </p>
                      <p className="text-foreground/85">
                        {loyaltyResult.perk_label} {tx("currentBalance")}{" "}
                        <strong>{loyaltyResult.loyalty_points} {tx("pts2")}</strong> ({loyaltyResult.visits_count}{" "}
                        {tx("visits")}
                      </p>
                    </div>
                  ) : (
                    <div className="space-y-1.5 text-xs text-muted-foreground">
                      <p>{tx("noLoyaltyAccountFoundForThis")}</p>
                      <label className="flex cursor-pointer items-center gap-2 font-medium text-foreground">
                        <input
                          type="checkbox"
                          checked={joinLoyalty}
                          onChange={(e) => setJoinLoyalty(e.target.checked)}
                        />
                        <span>{tx("joinTheLoyaltyProgramAndCollect")}</span>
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
                    <span>{tx("notAMemberYetTickTo")}</span>
                  </label>
                )}
              </div>

              <Input
                label={tx("yourNameOptional")}
                placeholder="Amine"
                value={customerName}
                onChange={(e) => setCustomerName(e.target.value)}
              />
              <Input
                label={tx("preparationNotesOptional")}
                value={customerNotes}
                onChange={(e) => setCustomerNotes(e.target.value)}
                placeholder={tx("noSugarExtraHotOatMilk")}
              />

              <div className="flex items-center justify-between text-xs text-muted-foreground">
                <Badge variant="default">{t("payAtCounter")}</Badge>
                <span className="inline-flex items-center gap-1">
                  <Clock className="h-3.5 w-3.5" />
                  {tx("sentInstantlyToTheCounter")}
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
                <span>{submitting ? tx("sending2") : t("submitOrder")}</span>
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
                <p className="font-semibold">{tx("bookingSaved")}</p>
                <p className="font-mono">{tx("confirmationCode")} {bookConfirmation}</p>
                <p className="text-xs text-foreground/80">
                  {tx("showThisCodeWhenYouArrive")}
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
                  {tx("close")}
                </Button>
              </div>
            ) : (
              <form onSubmit={handlePublicBooking} className="space-y-3">
                <Input
                  label={tx("fullName2")}
                  required
                  placeholder="Yasmine El Idrissi"
                  value={bookName}
                  onChange={(e) => setBookName(e.target.value)}
                />
                <div className="grid grid-cols-2 gap-2.5">
                  <Input
                    label={tx("phoneWhatsapp")}
                    placeholder="06..."
                    value={bookPhone}
                    onChange={(e) => setBookPhone(e.target.value)}
                  />
                  <Input
                    label={tx("guests")}
                    type="number"
                    min={1}
                    max={20}
                    value={bookParty}
                    onChange={(e) => setBookParty(e.target.value)}
                  />
                </div>
                <Input
                  label={tx("dateTime2")}
                  type="datetime-local"
                  required
                  value={bookSlot}
                  onChange={(e) => setBookSlot(e.target.value)}
                />
                <Input
                  label={tx("specialRequestOptional")}
                  placeholder={tx("terraceQuietTable")}
                  value={bookNotes}
                  onChange={(e) => setBookNotes(e.target.value)}
                />
                <Button type="submit" variant="gold" disabled={submitting} className="w-full">
                  {submitting ? tx("sending") : t("bookTable")}
                </Button>
              </form>
            )}
          </Card>
        </div>
      ) : null}
    </div>
  );
}
