import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { InvoiceReceiptDraft } from "@/components/inventory/invoice-receipt-draft";
import { extractSupplierInvoice, receivePurchaseOrderGoods, type PurchaseOrderData } from "@/lib/api";

vi.mock("next-intl", () => ({ useTranslations: () => (key: string) => key }));
vi.mock("@/lib/api", () => ({
  ApiClientError: Error,
  extractSupplierInvoice: vi.fn(),
  receivePurchaseOrderGoods: vi.fn(),
}));

it("prefills an editable draft and requires a fresh human confirmation", async () => {
  const order = {
    id: "purchase-order-1",
    items: [{ id: "line-1", item_name: "Coffee beans", unit: "kg", quantity_ordered: "5.000", quantity_received: "0.000" }],
  } as PurchaseOrderData;
  const received = { ...order, status: "partially_received" };
  vi.mocked(extractSupplierInvoice).mockResolvedValue({
    supplier_name: "Atlas Roaster",
    invoice_number: "INV-1",
    date: "2026-12-23",
    items: [{ name: "Coffee beans", quantity: "2.5", unit: "kg", unit_price: "150.00" }],
    confidence: 0.92,
    requires_human_review: true,
    purchase_order_id: order.id,
    supplier_matches_purchase_order: true,
    receipt_draft: [{
      purchase_order_item_id: "line-1", quantity_received_now: "2.5", quantity_received_before: "0.000",
    }],
  });
  vi.mocked(receivePurchaseOrderGoods).mockResolvedValue(received);
  const onReceived = vi.fn();

  render(<InvoiceReceiptDraft order={order} onReceived={onReceived} />);
  fireEvent.click(screen.getByText("title"));
  fireEvent.change(screen.getByLabelText("file"), {
    target: { files: [new File(["invoice"], "invoice.pdf", { type: "application/pdf" })] },
  });
  fireEvent.click(screen.getByRole("button", { name: "extract" }));
  const confirm = await screen.findByRole("button", { name: "confirm" });
  expect(confirm).toBeDisabled();
  expect(receivePurchaseOrderGoods).not.toHaveBeenCalled();
  const quantity = screen.getByRole("textbox", { name: /Coffee beans/ });
  expect(quantity).toHaveValue("2.5");

  const review = screen.getByRole("checkbox", { name: "reviewed" });
  fireEvent.click(review);
  expect(confirm).toBeEnabled();
  fireEvent.change(quantity, { target: { value: "1.750" } });
  expect(confirm).toBeDisabled();
  fireEvent.click(review);
  fireEvent.click(confirm);

  await waitFor(() => expect(onReceived).toHaveBeenCalledWith(received));
  expect(receivePurchaseOrderGoods).toHaveBeenCalledExactlyOnceWith(order.id, {
    invoice_reviewed: true,
    items: [{
      purchase_order_item_id: "line-1", quantity_received_now: "1.750", quantity_received_before: "0.000",
    }],
  });
});
