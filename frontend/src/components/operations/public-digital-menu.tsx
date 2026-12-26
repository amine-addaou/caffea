"use client";

import * as React from "react";
import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import {
  CalendarPlus,
  CheckCircle2,
  Coffee,
  Minus,
  Plus,
  ShoppingBag,
  Sparkles,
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
  placePublicQrOrder,
  trackPublicOrder,
  type ProductData,
  type PublicMenuData,
  type PublicOrderTrackingData,
} from "@/lib/api";
import { cn } from "@/lib/utils";

interface CartLine {
  product: ProductData;
  quantity: number;
}

export function PublicDigitalMenu({ slug }: { slug: string }) {
  const t = useTranslations("operations.publicMenu");
  const searchParams = useSearchParams();
  const qrCode = searchParams.get("qr");

  const [menu, setMenu] = React.useState<PublicMenuData | null>(null);
  const [selectedCat, setSelectedCat] = React.useState<string>("all");
  const [cart, setCart] = React.useState<Record<string, CartLine>>({});
  const [cartOpen, setCartOpen] = React.useState(false);
  const [customerName, setCustomerName] = React.useState("");
  const [customerNotes, setCustomerNotes] = React.useState("");

  const [trackingToken, setTrackingToken] = React.useState<string | null>(null);
  const [trackedOrder, setTrackedOrder] = React.useState<PublicOrderTrackingData | null>(null);

  const [bookOpen, setBookOpen] = React.useState(false);
  const [bookName, setBookName] = React.useState("");
  const [bookPhone, setBookPhone] = React.useState("");
  const [bookParty, setBookParty] = React.useState("2");
  const [bookConfirmation, setBookConfirmation] = React.useState<string | null>(null);

  const [error, setError] = React.useState<string | null>(null);
  const [submitting, setSubmitting] = React.useState(false);

  React.useEffect(() => {
    let active = true;
    const controller = new AbortController();
    fetchPublicMenu(slug, qrCode, controller.signal)
      .then((data) => {
        if (active) setMenu(data);
      })
      .catch((e) => {
        if (active) setError(e instanceof ApiClientError ? e.detail : "Menu unavailable.");
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [slug, qrCode]);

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
    const timer = window.setInterval(poll, 8000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [trackingToken]);

  const adjustCart = (product: ProductData, delta: number) => {
    setCart((prev) => {
      const current = prev[product.id];
      const nextQty = (current?.quantity ?? 0) + delta;
      if (nextQty <= 0) {
        const copy = { ...prev };
        delete copy[product.id];
        return copy;
      }
      return { ...prev, [product.id]: { product, quantity: nextQty } };
    });
  };

  const cartLines = Object.values(cart);
  const cartCount = cartLines.reduce((acc, l) => acc + l.quantity, 0);
  const estimatedSubtotal = cartLines.reduce(
    (acc, l) => acc + Number(l.product.promotion_price ?? l.product.price) * l.quantity,
    0
  );

  const visibleProducts = (menu?.products ?? []).filter((p) =>
    selectedCat === "all" ? true : p.category_id === selectedCat
  );

  const handleSubmitOrder = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!qrCode || cartLines.length === 0) return;
    setError(null);
    setSubmitting(true);
    try {
      const created = await placePublicQrOrder({
        qr_code: qrCode,
        payment_method: "pay_at_counter",
        customer_name: customerName.trim() || undefined,
        customer_notes: customerNotes.trim() || undefined,
        items: cartLines.map((l) => ({
          product_id: l.product.id,
          quantity: l.quantity,
        })),
      });
      setTrackingToken(created.tracking_token);
      setCart({});
      setCartOpen(false);
    } catch (e) {
      setError(e instanceof ApiClientError ? e.detail : "Order submission failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const handlePublicBooking = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const res = await createPublicReservation(slug, {
        customer_name: bookName,
        customer_phone: bookPhone || undefined,
        party_size: Number(bookParty) || 2,
        reserved_for: new Date(Date.now() + 7200_000).toISOString(),
      });
      setBookConfirmation(res.confirmation_code);
    } catch (e) {
      setError(e instanceof ApiClientError ? e.detail : "Unable to submit reservation.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-background text-foreground pb-24">
      <header className="sticky top-0 z-30 border-b border-border bg-cream/90 dark:bg-obsidian/90 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-4xl items-center justify-between gap-3 px-4">
          <div className="flex items-center gap-2.5 min-w-0">
            <span className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-espresso text-brass-soft">
              <Coffee className="h-4 w-4" aria-hidden="true" />
            </span>
            <div className="truncate">
              <p className="font-editorial text-xl font-semibold truncate">
                {menu?.cafe.name ?? slug}
              </p>
              {menu?.cafe.table_number ? (
                <p className="font-mono text-[11px] text-primary">
                  Table {menu.cafe.table_number} · {menu.cafe.order_mode}
                </p>
              ) : null}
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
        {error ? (
          <div
            role="alert"
            className="rounded-xl border border-terracotta/40 bg-terracotta/10 px-4 py-3 text-sm text-terracotta"
          >
            {error}
          </div>
        ) : null}

        {/* Live Order Tracker Card */}
        {trackedOrder ? (
          <Card className="border-sage/45 bg-sage/8 p-5 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <CheckCircle2 className="h-5 w-5 text-sage" aria-hidden="true" />
                <div>
                  <p className="text-xs font-mono uppercase text-sage">{t("trackingTitle")}</p>
                  <p className="font-mono text-sm font-semibold">{trackedOrder.order_number}</p>
                </div>
              </div>
              <Badge variant="brass">{trackedOrder.status}</Badge>
            </div>
            <div className="flex items-center justify-between text-xs font-mono border-t border-border pt-2">
              <span>Total</span>
              <span>
                {trackedOrder.total_amount} {trackedOrder.currency}
              </span>
            </div>
          </Card>
        ) : null}

        {/* Category Filter Rail */}
        {menu ? (
          <>
            <div className="flex gap-2 overflow-x-auto pb-1">
              <button
                type="button"
                onClick={() => setSelectedCat("all")}
                className={cn(
                  "shrink-0 rounded-full px-4 py-1.5 text-xs font-semibold transition-colors cursor-pointer",
                  selectedCat === "all"
                    ? "bg-primary text-primary-foreground"
                    : "border border-border bg-card text-muted-foreground"
                )}
              >
                {t("allCategories")}
              </button>
              {menu.categories.map((cat) => (
                <button
                  key={cat.id}
                  type="button"
                  onClick={() => setSelectedCat(cat.id)}
                  className={cn(
                    "shrink-0 rounded-full px-4 py-1.5 text-xs font-semibold transition-colors cursor-pointer",
                    selectedCat === cat.id
                      ? "bg-primary text-primary-foreground"
                      : "border border-border bg-card text-muted-foreground"
                  )}
                >
                  {cat.name}
                </button>
              ))}
            </div>

            {/* Product Grid */}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              {visibleProducts.map((prod) => {
                const qty = cart[prod.id]?.quantity ?? 0;
                const activePrice = prod.promotion_price ?? prod.price;
                return (
                  <Card key={prod.id} className="p-5 flex flex-col justify-between gap-4">
                    <div className="space-y-2">
                      <div className="flex items-start justify-between gap-2">
                        <h2 className="font-editorial text-2xl font-semibold leading-tight">
                          {prod.name}
                        </h2>
                        <span className="font-mono text-sm font-semibold text-primary shrink-0">
                          {activePrice} {prod.currency}
                        </span>
                      </div>
                      {prod.description ? (
                        <p className="text-xs leading-relaxed text-muted-foreground">
                          {prod.description}
                        </p>
                      ) : null}
                      {prod.allergens.length > 0 ? (
                        <div className="flex flex-wrap gap-1">
                          {prod.allergens.map((a) => (
                            <Badge key={a} variant="default">
                              {a}
                            </Badge>
                          ))}
                        </div>
                      ) : null}
                    </div>

                    {qrCode ? (
                      <div className="flex items-center justify-end gap-2 pt-2 border-t border-border">
                        {qty > 0 ? (
                          <>
                            <Button
                              size="icon"
                              variant="secondary"
                              onClick={() => adjustCart(prod, -1)}
                              aria-label="Decrease quantity"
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
                              aria-label="Increase quantity"
                            >
                              <Plus className="h-4 w-4" aria-hidden="true" />
                            </Button>
                          </>
                        ) : (
                          <Button
                            size="sm"
                            variant="primary"
                            onClick={() => adjustCart(prod, 1)}
                          >
                            <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                            <span>{t("addToOrder")}</span>
                          </Button>
                        )}
                      </div>
                    ) : null}
                  </Card>
                );
              })}
            </div>
          </>
        ) : null}
      </main>

      {/* Sticky Bottom Cart Bar when QR ordering active */}
      {qrCode && cartCount > 0 ? (
        <div className="fixed inset-x-0 bottom-4 z-40 mx-auto max-w-md px-4">
          <Button
            variant="gold"
            size="lg"
            className="w-full justify-between shadow-xl"
            onClick={() => setCartOpen(true)}
          >
            <span className="flex items-center gap-2">
              <ShoppingBag className="h-4 w-4" aria-hidden="true" />
              <span>
                {t("cartTitle")} ({cartCount})
              </span>
            </span>
            <span className="font-mono">
              {estimatedSubtotal.toFixed(2)} {menu?.cafe.currency ?? "MAD"}
            </span>
          </Button>
        </div>
      ) : null}

      {/* Cart Checkout Sheet */}
      {cartOpen ? (
        <div
          className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-obsidian/60 p-4 backdrop-blur-xs"
          role="dialog"
          aria-modal="true"
        >
          <Card className="w-full max-w-md p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="font-editorial text-2xl font-semibold">{t("cartTitle")}</h3>
              <Button variant="ghost" size="icon" onClick={() => setCartOpen(false)}>
                <X className="h-4 w-4" aria-hidden="true" />
              </Button>
            </div>

            <form onSubmit={handleSubmitOrder} className="space-y-4">
              <div className="space-y-2 text-sm">
                {cartLines.map((l) => (
                  <div key={l.product.id} className="flex justify-between">
                    <span>
                      {l.quantity}× {l.product.name}
                    </span>
                    <span className="font-mono">
                      {(Number(l.product.promotion_price ?? l.product.price) * l.quantity).toFixed(2)}
                    </span>
                  </div>
                ))}
              </div>
              <Input
                label="Your name (optional)"
                value={customerName}
                onChange={(e) => setCustomerName(e.target.value)}
              />
              <Input
                label="Preparation notes (optional)"
                value={customerNotes}
                onChange={(e) => setCustomerNotes(e.target.value)}
                placeholder="No sugar / extra hot"
              />
              <Badge variant="default">{t("payAtCounter")}</Badge>
              <Button type="submit" variant="gold" size="lg" disabled={submitting} className="w-full">
                <Sparkles className="h-4 w-4" aria-hidden="true" />
                <span>{t("submitOrder")}</span>
              </Button>
            </form>
          </Card>
        </div>
      ) : null}

      {/* Public Table Reservation Sheet */}
      {bookOpen ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-obsidian/60 p-4 backdrop-blur-xs"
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
              <div className="rounded-xl border border-sage/40 bg-sage/10 p-4 text-sm text-sage space-y-1">
                <p className="font-semibold">Reservation received!</p>
                <p className="font-mono">Confirmation: {bookConfirmation}</p>
              </div>
            ) : (
              <form onSubmit={handlePublicBooking} className="space-y-3">
                <Input
                  label="Full name"
                  required
                  value={bookName}
                  onChange={(e) => setBookName(e.target.value)}
                />
                <Input
                  label="Phone"
                  value={bookPhone}
                  onChange={(e) => setBookPhone(e.target.value)}
                />
                <Input
                  label="Party size"
                  type="number"
                  min={1}
                  max={20}
                  value={bookParty}
                  onChange={(e) => setBookParty(e.target.value)}
                />
                <Button type="submit" variant="primary" disabled={submitting} className="w-full">
                  {t("bookTable")}
                </Button>
              </form>
            )}
          </Card>
        </div>
      ) : null}
    </div>
  );
}
