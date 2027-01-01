"use client";

import * as React from "react";
import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  extractSupplierInvoice,
  receivePurchaseOrderGoods,
  type PurchaseOrderData,
  type SupplierInvoiceExtractionData,
} from "@/lib/api";
import { apiErrorText } from "@/lib/ui-text";

const MAX_INVOICE_BYTES = 5 * 1024 * 1024;

export function InvoiceReceiptDraft({
  order,
  onReceived,
}: {
  order: PurchaseOrderData;
  onReceived: (order: PurchaseOrderData) => void;
}) {
  const t = useTranslations("inventory.invoiceOcr");
  const tx = useTranslations("ui");
  const [file, setFile] = React.useState<File | null>(null);
  const [extraction, setExtraction] = React.useState<SupplierInvoiceExtractionData | null>(null);
  const [quantities, setQuantities] = React.useState<Record<string, string>>({});
  const [reviewedBalances, setReviewedBalances] = React.useState<Record<string, string>>({});
  const [reviewed, setReviewed] = React.useState(false);
  const [busy, setBusy] = React.useState<"extract" | "confirm" | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const pending = React.useRef<AbortController | null>(null);

  React.useEffect(() => () => pending.current?.abort(), []);

  const lines = order.items.map((item) => ({
    ...item,
    remaining: (Math.round(Number(item.quantity_ordered) * 1000) -
      Math.round(Number(item.quantity_received) * 1000)) / 1000,
    input: quantities[item.id] ?? "",
  })).filter((item) => item.remaining > 0);
  const quantitiesValid = lines.every((item) =>
    !item.input || (/^\d+(\.\d{1,3})?$/.test(item.input) && Number(item.input) <= item.remaining)
  );
  const receiptItems = lines.filter((item) => Number(item.input) > 0).map((item) => ({
    purchase_order_item_id: item.id,
    quantity_received_now: item.input,
    quantity_received_before: reviewedBalances[item.id] ?? item.quantity_received,
  }));
  const canConfirm = Boolean(
    extraction?.supplier_matches_purchase_order && reviewed && quantitiesValid && receiptItems.length
  );

  async function handleExtract() {
    if (!file || pending.current || busy) return;
    if (file.size > MAX_INVOICE_BYTES) {
      setError(t("tooLarge"));
      return;
    }
    const controller = new AbortController();
    pending.current = controller;
    setBusy("extract");
    setError(null);
    setExtraction(null);
    setReviewed(false);
    setQuantities({});
    try {
      const result = await extractSupplierInvoice(file, order.id, controller.signal);
      setExtraction(result);
      setQuantities(Object.fromEntries(result.receipt_draft.map((line) => [
        line.purchase_order_item_id, line.quantity_received_now,
      ])));
      const balances = Object.fromEntries(order.items.map((item) => [item.id, item.quantity_received]));
      for (const line of result.receipt_draft) {
        if (line.quantity_received_before != null) {
          balances[line.purchase_order_item_id] = line.quantity_received_before;
        }
      }
      setReviewedBalances(balances);
    } catch (err) {
      if (!controller.signal.aborted) {
        setError(apiErrorText(err, tx, t("extractFailed")));
      }
    } finally {
      pending.current = null;
      if (!controller.signal.aborted) setBusy(null);
    }
  }

  async function handleConfirm(event: React.FormEvent) {
    event.preventDefault();
    if (!canConfirm || busy) return;
    setBusy("confirm");
    setError(null);
    try {
      const receipt = await receivePurchaseOrderGoods(order.id, {
        invoice_reviewed: true,
        items: receiptItems,
      });
      setExtraction(null);
      setReviewed(false);
      setQuantities({});
      onReceived(receipt);
    } catch (err) {
      setReviewed(false);
      setError(apiErrorText(err, tx, t("confirmFailed")));
    } finally {
      setBusy(null);
    }
  }

  return (
    <details className="rounded-lg border border-border px-3 py-2 text-sm">
      <summary className="cursor-pointer font-medium">{t("title")}</summary>
      <div className="mt-3 space-y-3">
        <p className="text-xs text-muted-foreground">{t("uploadHelp")}</p>
        <div className="flex flex-wrap items-center gap-2">
          <Input
            aria-label={t("file")}
            type="file"
            accept="application/pdf,image/jpeg,image/png,image/webp"
            disabled={busy !== null}
            onChange={(event) => {
              setFile(event.target.files?.[0] ?? null);
              setError(null);
              setExtraction(null);
              setQuantities({});
              setReviewed(false);
            }}
            className="max-w-xs"
          />
          <Button type="button" variant="secondary" size="sm" disabled={!file || busy !== null}
            onClick={() => void handleExtract()}>
            {busy === "extract" ? t("extracting") : t("extract")}
          </Button>
        </div>
        {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
        {extraction && (
          <form onSubmit={handleConfirm} className="space-y-3 border-t border-border pt-3">
            <dl className="grid gap-2 text-xs sm:grid-cols-3">
              <div><dt>{t("supplier")}</dt><dd dir="auto">{extraction.supplier_name ?? t("unknown")}</dd></div>
              <div><dt>{t("number")}</dt><dd dir="auto">{extraction.invoice_number ?? t("unknown")}</dd></div>
              <div><dt>{t("date")}</dt><dd>{extraction.date ?? t("unknown")}</dd></div>
            </dl>
            {extraction.items.length > 0 && (
              <ul aria-label={t("extractedItems")} className="space-y-1 text-xs text-muted-foreground">
                {extraction.items.map((item, index) => (
                  <li key={index} dir="auto">
                    {[item.name ?? t("unknown"), item.quantity, item.unit].filter(Boolean).join(" · ")}
                  </li>
                ))}
              </ul>
            )}
            {extraction.supplier_matches_purchase_order ? (
              <fieldset disabled={busy !== null} className="space-y-3">
                <legend className="mb-2 text-xs text-muted-foreground">{t("reviewHelp")}</legend>
                {lines.map((item) => (
                  <label key={item.id} className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span>{item.item_name} · {t("remaining", { quantity: item.remaining, unit: item.unit })}</span>
                    <Input
                      inputMode="decimal"
                      value={item.input}
                      placeholder="0"
                      className="w-24"
                      onChange={(event) => {
                        const value = event.target.value.replace(",", ".");
                        setQuantities((previous) => ({ ...previous, [item.id]: value }));
                        setReviewed(false);
                      }}
                    />
                  </label>
                ))}
                {!quantitiesValid && <p role="alert" className="text-xs text-destructive">{t("invalidQuantity")}</p>}
                <label className="flex items-start gap-2 text-xs">
                  <input type="checkbox" checked={reviewed} onChange={(event) => setReviewed(event.target.checked)} />
                  {t("reviewed")}
                </label>
                <Button type="submit" size="sm" disabled={!canConfirm || busy !== null}>
                  {t("confirm")}
                </Button>
              </fieldset>
            ) : (
              <p role="alert" className="text-xs text-destructive">{t("supplierMismatch")}</p>
            )}
          </form>
        )}
      </div>
    </details>
  );
}
