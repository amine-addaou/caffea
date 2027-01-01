import { fireEvent, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import * as React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AiMenuImporterCard } from "@/components/operations/ai-menu-importer";
import { aiImportMenuDocument, applyAiMenuImport } from "@/lib/api";
import ar from "../messages/ar.json";
import ary from "../messages/ary.json";
import en from "../messages/en.json";
import fr from "../messages/fr.json";

vi.mock("@/lib/api", async (original) => ({
  ...(await original<typeof import("@/lib/api")>()),
  aiImportMenuDocument: vi.fn(),
  applyAiMenuImport: vi.fn(),
}));

const counts = {
  categories_created: 1,
  categories_updated: 0,
  products_created: 2,
  products_updated: 0,
  stock_links_created: 0,
  summary_fr: "Carte prête",
};

const row = { category_name: "Cafés", preparation_notes: "", ai_enriched_fields: [] };

beforeEach(() => {
  vi.mocked(applyAiMenuImport).mockResolvedValue(counts);
  vi.mocked(aiImportMenuDocument).mockResolvedValue({
    ...counts,
    source_format: "text",
    source_filename: "menu.txt",
    provider_used: "local",
    model_used: "test",
    detected_language: "fr",
    categories: [],
    products: [
      { ...row, name: "Espresso", price: "18.00", ingredients: ["café"], allergens: ["aucun"] },
      { ...row, name: "Latte", price: "0.00", ingredients: [], allergens: [] },
    ],
    ai_enriched_count: 0,
    applied: false,
  });
});

describe("Menu importer", () => {
  it.each([
    ["fr", fr],
    ["en", en],
    ["ar", ar],
    ["ary", ary],
  ])("flags what the document did not say and never invents it (%s)", async (locale, messages) => {
    const ui = messages.ui as Record<string, string>;
    const text = (key: string) => ui[key] ?? `missing:${key}`;
    const onSuccess = vi.fn();
    render(
      <NextIntlClientProvider locale={locale} messages={messages}>
        <AiMenuImporterCard currency="MAD" onSuccess={onSuccess} onError={vi.fn()} />
      </NextIntlClientProvider>
    );

    fireEvent.click(screen.getByText(text("importerPasteText")));
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "Espresso 18\nLatte" } });
    fireEvent.click(screen.getByText(text("importerImportCheck")));

    await screen.findByRole("dialog");
    const missing = ["price2", "ingredients", "allergens"].map(text).join(", ");
    expect(screen.getAllByText(`${text("toCheck")} ${missing}`)).toHaveLength(1);

    fireEvent.click(screen.getByText(text("importerAdd")));
    fireEvent.click(screen.getByText(text("importerPublish").replace("{v0}", "3")));
    await vi.waitFor(() => expect(onSuccess).toHaveBeenCalled());
    const sent = vi.mocked(applyAiMenuImport).mock.lastCall?.[0].products ?? [];
    expect(sent.map((p) => p.price)).toEqual([18, 0, 0]);
  });
});
