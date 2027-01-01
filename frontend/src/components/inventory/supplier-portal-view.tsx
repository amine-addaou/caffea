"use client";

import * as React from "react";
import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import {
  AlertTriangle,
  CheckCircle2,
  FileText,
  Lock,
  MessageSquare,
  Package,
  Send,
  Truck,
  Upload,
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
import { Input } from "@/components/ui/input";
import { LocaleSwitcher } from "@/components/ui/locale-switcher";
import { ThemeToggle } from "@/components/ui/theme-provider";
import {
  acceptSupplierPortalInvite,
  confirmPortalPurchaseOrder,
  createPortalCatalogueItem,
  fetchPortalCatalogue,
  fetchPortalInvoices,
  fetchPortalMessages,
  fetchPortalPurchaseOrders,
  fetchSupplierPortalRelationships,
  sendPortalMessage,
  submitPortalInvoice,
  updatePortalDelivery,
  uploadPortalInvoiceFile,
  type PurchaseOrderData,
  type SupplierCatalogueItemData,
  type SupplierInvoiceData,
  type SupplierMessageData,
  type SupplierPortalRelationshipData,
} from "@/lib/api";
import { apiErrorText } from "@/lib/ui-text";

export function SupplierPortalView() {
  const tx = useTranslations("ui");
  const t = useTranslations("inventory.portal");
  const searchParams = useSearchParams();
  const initialToken = searchParams.get("token") ?? "";

  const [inviteToken, setInviteToken] = React.useState(initialToken);
  const [relationships, setRelationships] = React.useState<SupplierPortalRelationshipData[]>([]);
  const [activeSupplierId, setActiveSupplierId] = React.useState("");
  const [orders, setOrders] = React.useState<PurchaseOrderData[]>([]);
  const [catalogue, setCatalogue] = React.useState<SupplierCatalogueItemData[]>([]);
  const [invoices, setInvoices] = React.useState<SupplierInvoiceData[]>([]);
  const [messages, setMessages] = React.useState<SupplierMessageData[]>([]);

  const [banner, setBanner] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [refreshTick, setRefreshTick] = React.useState(0);
  const refresh = React.useCallback(() => setRefreshTick((n) => n + 1), []);

  // Forms
  const [catSku, setCatSku] = React.useState("");
  const [catName, setCatName] = React.useState("");
  const [catPrice, setCatPrice] = React.useState("180.00");
  const [catUnit, setCatUnit] = React.useState("kg");

  const [invNumber, setInvNumber] = React.useState("");
  const [invAmount, setInvAmount] = React.useState("");
  const [invPoId, setInvPoId] = React.useState("");
  const [msgBody, setMsgBody] = React.useState("");

  React.useEffect(() => {
    let active = true;
    const controller = new AbortController();
    async function loadRels() {
      try {
        const rels = await fetchSupplierPortalRelationships(controller.signal);
        if (!active) return;
        setRelationships(rels);
        const firstRel = rels[0];
        if (firstRel) {
          setActiveSupplierId((prev) => prev || firstRel.supplier_id);
        }
      } catch {
        if (!active) return;
        setRelationships([]);
      }
    }
    void loadRels();
    return () => {
      active = false;
      controller.abort();
    };
  }, [refreshTick]);

  React.useEffect(() => {
    if (!activeSupplierId) return;
    let active = true;
    const controller = new AbortController();
    async function loadPortalData() {
      try {
        const [poList, catList, invList, msgList] = await Promise.all([
          fetchPortalPurchaseOrders(activeSupplierId, controller.signal),
          fetchPortalCatalogue(activeSupplierId, controller.signal),
          fetchPortalInvoices(activeSupplierId, controller.signal),
          fetchPortalMessages(activeSupplierId, controller.signal),
        ]);
        if (!active) return;
        setOrders(poList);
        setCatalogue(catList);
        setInvoices(invList);
        setMessages(msgList);
      } catch (err) {
        if (!active) return;
        setError(
          apiErrorText(err, tx, tx("unableToLoadRestrictedSupplierWorkspace"))
        );
      }
    }
    void loadPortalData();
    return () => {
      active = false;
      controller.abort();
    };
  }, [activeSupplierId, refreshTick, tx]);

  const handleAcceptInvite = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBanner(null);
    try {
      const rel = await acceptSupplierPortalInvite(inviteToken.trim());
      setInviteToken("");
      setActiveSupplierId(rel.supplier_id);
      setBanner(tx("connectedToAs", { v0: rel.cafe_display_name, v1: rel.company_name }));
      refresh();
    } catch (err) {
      setError(
        apiErrorText(err, tx, tx("signInWithYourInvitedSupplier"))
      );
    }
  };

  const handleConfirmPo = async (poId: string) => {
    setError(null);
    try {
      const po = await confirmPortalPurchaseOrder(activeSupplierId, poId);
      setBanner(tx("orderConfirmed", { v0: po.po_number }));
      refresh();
    } catch (err) {
      setError(apiErrorText(err, tx, tx("failedToConfirmPo")));
    }
  };

  const handleDispatchPo = async (poId: string) => {
    setError(null);
    try {
      await updatePortalDelivery(activeSupplierId, poId, {
        status: "in_transit",
        carrier_name: "Supplier Direct Fleet",
        delivery_notes: "Dispatched from warehouse",
      });
      setBanner(tx("deliveryStatusUpdatedToInTransit"));
      refresh();
    } catch (err) {
      setError(apiErrorText(err, tx, tx("failedToUpdateDelivery")));
    }
  };

  const handleAddCat = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await createPortalCatalogueItem(activeSupplierId, {
        supplier_sku: catSku.trim(),
        item_name: catName.trim(),
        unit: catUnit,
        unit_price: catPrice,
      });
      setCatSku("");
      setCatName("");
      setBanner(tx("catalogueItemPublished"));
      refresh();
    } catch (err) {
      setError(apiErrorText(err, tx, tx("failedToAddCatalogueItem")));
    }
  };

  const handleSubmitInvoice = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await submitPortalInvoice(activeSupplierId, {
        purchase_order_id: invPoId || null,
        invoice_number: invNumber.trim(),
        issue_date: new Date().toISOString().slice(0, 10),
        amount: invAmount,
      });
      setInvNumber("");
      setInvAmount("");
      setBanner(tx("invoiceSubmittedToCafe"));
      refresh();
    } catch (err) {
      setError(apiErrorText(err, tx, tx("failedToSubmitInvoice")));
    }
  };

  const handleUploadInvoiceFile = async (invoiceId: string, file: File | null) => {
    if (!file) return;
    setError(null);
    try {
      await uploadPortalInvoiceFile(activeSupplierId, invoiceId, file);
      setBanner(tx("verifiedInvoicePdfImageAttachedSecurely"));
      refresh();
    } catch (err) {
      setError(apiErrorText(err, tx, tx("invoiceFileUploadFailed")));
    }
  };

  const handleSendMessage = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await sendPortalMessage(activeSupplierId, { body: msgBody.trim() });
      setMsgBody("");
      refresh();
    } catch (err) {
      setError(apiErrorText(err, tx, tx("messageFailed")));
    }
  };

  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="border-b border-border bg-card/80 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-4 sm:px-6">
          <div className="flex items-center gap-3">
            <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-olive text-cream">
              <Lock className="h-5 w-5" aria-hidden="true" />
            </span>
            <div>
              <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-brass">
                {t("eyebrow")}
              </p>
              <h1 className="font-serif text-xl font-semibold sm:text-2xl">{t("title")}</h1>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Link href="/login" className={buttonVariants({ variant: "secondary", size: "sm" })}>
              {tx("signIn")}
            </Link>
            <LocaleSwitcher />
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-6 px-4 py-8 sm:px-6">
        <p className="max-w-3xl text-sm text-muted-foreground">{t("subtitle")}</p>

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

        {/* Invitation acceptance card */}
        <Card>
          <CardHeader>
            <CardTitle>{t("acceptInvite")}</CardTitle>
            <CardDescription>
              {tx("signInWithTheInvitedSupplier")}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleAcceptInvite} className="flex flex-wrap gap-2">
              <Input
                placeholder={tx("pasteSupplierInvitationToken")}
                value={inviteToken}
                onChange={(e) => setInviteToken(e.target.value)}
                className="flex-1"
                required
              />
              <Button type="submit">{t("acceptInvite")}</Button>
            </form>
          </CardContent>
        </Card>

        {relationships.length > 0 && (
          <>
            <div className="flex flex-wrap items-center gap-2">
              {relationships.map((rel) => (
                <button
                  key={rel.supplier_id}
                  type="button"
                  onClick={() => setActiveSupplierId(rel.supplier_id)}
                  className={buttonVariants({
                    variant: activeSupplierId === rel.supplier_id ? "primary" : "secondary",
                    size: "sm",
                  })}
                >
                  {rel.cafe_display_name} · {rel.company_name}
                </button>
              ))}
            </div>

            <div className="grid gap-6 lg:grid-cols-2">
              {/* Approved Purchase Orders & Delivery */}
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <Truck className="h-4 w-4 text-brass" aria-hidden="true" />
                    {tx("purchaseOrders")}{orders.length})
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-3">
                  {orders.map((po) => (
                    <div key={po.id} className="space-y-2 rounded-xl border border-border p-3.5">
                      <div className="flex items-center justify-between">
                        <span className="font-mono text-sm font-semibold">{po.po_number}</span>
                        <Badge variant="outline">{po.status}</Badge>
                      </div>
                      <p className="text-xs text-muted-foreground">
                        {tx("total")} {po.total_amount} {po.currency} · {po.items.length} {tx("itemS")}
                      </p>
                      <div className="flex flex-wrap gap-2">
                        {po.status === "sent_to_supplier" && (
                          <Button size="sm" onClick={() => handleConfirmPo(po.id)}>
                            {t("confirmPo")}
                          </Button>
                        )}
                        {["sent_to_supplier", "supplier_confirmed"].includes(po.status) && (
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() => handleDispatchPo(po.id)}
                          >
                            {tx("markInTransit")}
                          </Button>
                        )}
                      </div>
                    </div>
                  ))}
                </CardContent>
              </Card>

              {/* Supplier Catalogue */}
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <Package className="h-4 w-4 text-brass" aria-hidden="true" />
                    {tx("myCatalogue")}{catalogue.length})
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-3">
                  {catalogue.map((c) => (
                    <div
                      key={c.id}
                      className="flex items-center justify-between rounded-xl border border-border p-3 text-sm"
                    >
                      <span>
                        {c.item_name}{" "}
                        <span className="font-mono text-xs text-muted-foreground">
                          ({c.supplier_sku})
                        </span>
                      </span>
                      <span className="font-mono font-semibold">
                        {c.unit_price} {c.currency}/{c.unit}
                      </span>
                    </div>
                  ))}
                  <form onSubmit={handleAddCat} className="grid grid-cols-2 gap-2 pt-2">
                    <Input
                      placeholder={tx("sku")}
                      value={catSku}
                      onChange={(e) => setCatSku(e.target.value)}
                      required
                    />
                    <Input
                      placeholder={tx("itemName")}
                      value={catName}
                      onChange={(e) => setCatName(e.target.value)}
                      required
                    />
                    <Input
                      placeholder={tx("price")}
                      value={catPrice}
                      onChange={(e) => setCatPrice(e.target.value)}
                      required
                    />
                    <div className="flex gap-2">
                      <select
                        aria-label={tx("unit")}
                        value={catUnit}
                        onChange={(e) => setCatUnit(e.target.value)}
                        className="h-10 rounded-xl border border-input bg-background px-2 text-sm"
                      >
                        <option value="kg">kg</option>
                        <option value="L">L</option>
                        <option value="unit">{tx("unit2")}</option>
                        <option value="box">{tx("box")}</option>
                      </select>
                      <Button type="submit" size="sm" className="flex-1">
                        {tx("add")}
                      </Button>
                    </div>
                  </form>
                </CardContent>
              </Card>

              {/* Invoices & Private Attachment */}
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <FileText className="h-4 w-4 text-brass" aria-hidden="true" />
                    {t("submitInvoice")} ({invoices.length})
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-3">
                  {invoices.map((inv) => (
                    <div
                      key={inv.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border p-3 text-sm"
                    >
                      <div>
                        <p className="font-mono font-semibold">{inv.invoice_number}</p>
                        <p className="text-xs text-muted-foreground">
                          {inv.amount} {inv.currency} · {inv.status}
                        </p>
                      </div>
                      <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-border px-2.5 py-1.5 text-xs hover:bg-muted">
                        <Upload className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>{inv.file_id ? tx("replacePdf") : tx("attachPdf")}</span>
                        <input
                          type="file"
                          accept=".pdf,image/png,image/jpeg,image/webp"
                          className="sr-only"
                          onChange={(e) =>
                            handleUploadInvoiceFile(inv.id, e.target.files?.[0] ?? null)
                          }
                        />
                      </label>
                    </div>
                  ))}
                  <form onSubmit={handleSubmitInvoice} className="space-y-2 pt-2">
                    <select
                      aria-label={tx("relatedPo")}
                      value={invPoId}
                      onChange={(e) => setInvPoId(e.target.value)}
                      className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm"
                    >
                      <option value="">{tx("optionalLinkPurchaseOrder")}</option>
                      {orders.map((po) => (
                        <option key={po.id} value={po.id}>
                          {po.po_number} ({po.total_amount} {po.currency})
                        </option>
                      ))}
                    </select>
                    <div className="grid grid-cols-2 gap-2">
                      <Input
                        placeholder={tx("invoiceInv202601")}
                        value={invNumber}
                        onChange={(e) => setInvNumber(e.target.value)}
                        required
                      />
                      <Input
                        placeholder={tx("amountMad")}
                        value={invAmount}
                        onChange={(e) => setInvAmount(e.target.value)}
                        required
                      />
                    </div>
                    <Button type="submit" size="sm" className="w-full">
                      {t("submitInvoice")}
                    </Button>
                  </form>
                </CardContent>
              </Card>

              {/* Direct Cafe <-> Supplier Messages */}
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <MessageSquare className="h-4 w-4 text-brass" aria-hidden="true" />
                    {tx("cafeCommunication")}
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-3">
                  <div className="max-h-56 space-y-2 overflow-y-auto">
                    {messages.map((m) => (
                      <div key={m.id} className="rounded-xl bg-muted/60 p-3 text-sm">
                        <p className="text-xs font-semibold text-brass">
                          {m.sender_name} ({m.sender_type})
                        </p>
                        <p className="mt-1">{m.body}</p>
                      </div>
                    ))}
                  </div>
                  <form onSubmit={handleSendMessage} className="flex gap-2">
                    <Input
                      placeholder={tx("writeAMessageToTheCafe")}
                      value={msgBody}
                      onChange={(e) => setMsgBody(e.target.value)}
                      required
                    />
                    <Button type="submit" size="sm">
                      <Send className="h-4 w-4" aria-hidden="true" />
                    </Button>
                  </form>
                </CardContent>
              </Card>
            </div>
          </>
        )}
      </main>
    </div>
  );
}
