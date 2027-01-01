"use client";

import { useTranslations } from "next-intl";
import * as React from "react";
import {
  CheckCircle2,
  FileSpreadsheet,
  FileText,
  Image as ImageIcon,
  Loader2,
  Plus,
  Sparkles,
  Trash2,
  Upload,
  Wand2,
  X,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  aiImportMenuDocument,
  applyAiMenuImport,
  type AiMenuCategoryDraft,
  type AiMenuImportExtractData,
  type AiMenuProductDraft,
} from "@/lib/api";
import { apiErrorText } from "@/lib/ui-text";

interface AiMenuImporterCardProps {
  currency: string;
  onSuccess: (message: string) => void;
  onError: (message: string) => void;
}

const ACCEPTED_MENU_TYPES =
  ".pdf,.jpg,.jpeg,.png,.webp,.gif,.heic,.docx,.doc,.xlsx,.xls,.odt,.ods,.csv,.tsv,.txt,.md,.html,.rtf";

// What the document did not say. The owner fills it in; the AI never guesses it.
function reviewLabels(item: AiMenuProductDraft): string[] {
  return [
    Number(item.price) > 0 ? "" : "price2",
    item.ingredients.length > 0 ? "" : "ingredients",
    item.allergens.length > 0 ? "" : "allergens",
  ].filter(Boolean);
}

export function AiMenuImporterCard({
  currency,
  onSuccess,
  onError,
}: AiMenuImporterCardProps) {
  const tx = useTranslations("ui");
  const [selectedFile, setSelectedFile] = React.useState<File | null>(null);
  const [showTextBox, setShowTextBox] = React.useState(false);
  const [rawText, setRawText] = React.useState("");
  const [overwriteExisting, setOverwriteExisting] = React.useState(true);
  const [autoLinkStock, setAutoLinkStock] = React.useState(true);
  const [analyzing, setAnalyzing] = React.useState(false);
  const [applying, setApplying] = React.useState(false);

  // Editable AI review draft state
  const [extractResult, setExtractResult] = React.useState<AiMenuImportExtractData | null>(null);
  const [draftCategories, setDraftCategories] = React.useState<AiMenuCategoryDraft[]>([]);
  const [draftProducts, setDraftProducts] = React.useState<AiMenuProductDraft[]>([]);

  const handleAnalyze = async (autoApply: boolean) => {
    if (!selectedFile && !rawText.trim()) {
      onError(
        tx("chooseAMenuFilePdfPhoto")
      );
      return;
    }
    setAnalyzing(true);
    try {
      const res = await aiImportMenuDocument({
        file: selectedFile,
        rawText: rawText.trim() || undefined,
        autoApply,
        overwriteExisting,
      });
      if (autoApply) {
        setSelectedFile(null);
        setRawText("");
        setExtractResult(null);
        onSuccess(
          tx("menuCreatedByAiCategoriesCreated", { v0: res.source_format, v1: res.categories_created, v2: res.products_created, v3: res.products_updated, v4: res.ai_enriched_count }) +
            (res.stock_links_created > 0
              ? ` ${tx("andStockItemsLinked", { v0: res.stock_links_created })}`
              : " !")
        );
      } else {
        setExtractResult(res);
        setDraftCategories(res.categories);
        setDraftProducts(res.products);
      }
    } catch (e) {
      onError(
        apiErrorText(e, tx, tx("thisMenuFileCouldNotBe"))
      );
    } finally {
      setAnalyzing(false);
    }
  };

  const handleConfirmApply = async () => {
    if (draftProducts.length === 0) {
      onError(tx("addOrKeepAtLeastOne"));
      return;
    }
    setApplying(true);
    try {
      const res = await applyAiMenuImport({
        categories: draftCategories,
        products: draftProducts.map((p) => ({
          ...p,
          price: Number(p.price) || 0,
        })),
        overwrite_existing: overwriteExisting,
        auto_link_stock: autoLinkStock,
      });
      setExtractResult(null);
      setSelectedFile(null);
      setRawText("");
      onSuccess(res.summary_fr);
    } catch (e) {
      onError(
        apiErrorText(e, tx, tx("theGeneratedMenuCouldNotBe"))
      );
    } finally {
      setApplying(false);
    }
  };

  const updateDraftProduct = (idx: number, patch: Partial<AiMenuProductDraft>) => {
    setDraftProducts((prev) => prev.map((row, i) => (i === idx ? { ...row, ...patch } : row)));
  };

  const removeDraftProduct = (idx: number) => {
    setDraftProducts((prev) => prev.filter((_, i) => i !== idx));
  };

  const addBlankDraftProduct = () => {
    const defaultCat = draftCategories[0]?.name ?? tx("coffeeHotDrinks");
    setDraftProducts((prev) => [
      ...prev,
      {
        name: tx("newProduct"),
        category_name: defaultCat,
        price: 0,
        currency,
        description: "",
        ingredients: [],
        allergens: [],
        preparation_notes: "",
        ai_enriched_fields: [],
        confidence: 1,
      },
    ]);
  };

  return (
    <>
      <Card className="border-brass/45 bg-gradient-to-br from-card via-card to-brass/8 shadow-sm">
        <CardHeader className="pb-3">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="space-y-1">
              <CardTitle className="flex items-center gap-2 text-base">
                <Wand2 className="h-4 w-4 text-brass" aria-hidden="true" />
                <span>{tx("magicAiMenuImportAllFormats")}</span>
              </CardTitle>
              <CardDescription>
                {tx("importYourExistingMenuPdfJpg")}
              </CardDescription>
            </div>
            <div className="flex flex-wrap gap-1">
              <Badge variant="brass">
                <FileText className="mr-1 h-3 w-3" />
                PDF / Word
              </Badge>
              <Badge variant="sage">
                <ImageIcon className="mr-1 h-3 w-3" />
                {tx("photos")}
              </Badge>
              <Badge variant="outline">
                <FileSpreadsheet className="mr-1 h-3 w-3" />
                Excel / CSV
              </Badge>
            </div>
          </div>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-12">
            <label className="md:col-span-7 flex cursor-pointer flex-col items-center justify-center gap-1.5 rounded-2xl border-2 border-dashed border-brass/50 bg-background/80 px-4 py-5 text-center transition-colors hover:border-brass hover:bg-brass/5">
              <Upload className="h-5 w-5 text-brass" aria-hidden="true" />
              {selectedFile ? (
                <>
                  <span className="text-sm font-semibold text-foreground">
                    {selectedFile.name}
                  </span>
                  <span className="text-[11px] text-muted-foreground">
                    {(selectedFile.size / 1024).toFixed(0)} {tx("kbClickToChangeFile")}
                  </span>
                </>
              ) : (
                <>
                  <span className="text-sm font-semibold text-foreground">
                    {tx("dropOrChooseYourMenuUp")}
                  </span>
                  <span className="text-[11px] text-muted-foreground">
                    {tx("pdfPhonePhotosJpgPngWebp")}
                  </span>
                </>
              )}
              <input
                type="file"
                accept={ACCEPTED_MENU_TYPES}
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0] ?? null;
                  setSelectedFile(file);
                }}
              />
            </label>

            <div className="md:col-span-5 flex flex-col justify-between gap-2.5 rounded-2xl border border-border bg-background/60 p-3.5 text-xs">
              <div className="space-y-2">
                <label className="flex cursor-pointer items-center gap-2">
                  <input
                    type="checkbox"
                    checked={overwriteExisting}
                    onChange={(e) => setOverwriteExisting(e.target.checked)}
                  />
                  <span>{tx("updateProductsThatAlreadyExistPrice")}</span>
                </label>
                <label className="flex cursor-pointer items-center gap-2">
                  <input
                    type="checkbox"
                    checked={autoLinkStock}
                    onChange={(e) => setAutoLinkStock(e.target.checked)}
                  />
                  <span>{tx("linkAutomaticallyToStockAiCameras")}</span>
                </label>
                <button
                  type="button"
                  onClick={() => setShowTextBox((v) => !v)}
                  className="text-left text-[11px] font-medium text-primary underline-offset-2 hover:underline cursor-pointer"
                >
                  {showTextBox
                    ? tx("hideTheTextBox")
                    : tx("orPasteATextWhatsappMenu")}
                </button>
              </div>

              <div className="flex flex-wrap gap-2 pt-1">
                <Button
                  type="button"
                  variant="gold"
                  size="sm"
                  className="flex-1"
                  disabled={analyzing || (!selectedFile && !rawText.trim())}
                  onClick={() => void handleAnalyze(false)}
                >
                  {analyzing ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  ) : (
                    <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                  )}
                  <span>{analyzing ? tx("aiAnalysis") : tx("analysePreview")}</span>
                </Button>
                <Button
                  type="button"
                  variant="primary"
                  size="sm"
                  className="flex-1"
                  disabled={analyzing || (!selectedFile && !rawText.trim())}
                  onClick={() => void handleAnalyze(true)}
                >
                  <Wand2 className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{tx("createIn1ClickAuto")}</span>
                </Button>
              </div>
            </div>
          </div>

          {showTextBox ? (
            <textarea
              rows={4}
              value={rawText}
              onChange={(e) => setRawText(e.target.value)}
              placeholder={
                "Exemple :\nBOISSONS CHAUDES\nEspresso - 18 MAD\nSpanish Latte - 32 MAD\nVIENNOISERIES\nCroissant pur beurre - 16 MAD"
              }
              className="w-full rounded-xl border border-border bg-background p-3 text-xs focus:outline-none focus:ring-2 focus:ring-primary/40"
            />
          ) : null}
        </CardContent>
      </Card>

      {/* Interactive Editable AI Preview & Confirmation Modal */}
      {extractResult ? (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/65 p-4 backdrop-blur-sm"
        >
          <div className="flex max-h-[90vh] w-full max-w-5xl flex-col overflow-hidden rounded-3xl border border-brass/50 bg-card shadow-2xl">
            <div className="flex items-start justify-between gap-3 border-b border-border bg-espresso px-6 py-4 text-cream">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <Sparkles className="h-4 w-4 text-brass-soft" aria-hidden="true" />
                  <h3 className="font-editorial text-xl font-semibold">
                    {tx("checkTheMenuPreparedByAi")}
                  </h3>
                  <Badge variant="brass">{extractResult.source_format}</Badge>
                  <Badge variant="sage">{draftProducts.length} {tx("products")}</Badge>
                  {extractResult.ai_enriched_count > 0 ? (
                    <Badge variant="outline" className="border-brass-soft/50 text-cream">
                      ✨ {extractResult.ai_enriched_count} {tx("completedByAi")}
                    </Badge>
                  ) : null}
                </div>
                <p className="text-xs text-cream/80">{extractResult.summary_fr}</p>
              </div>
              <Button
                size="sm"
                variant="ghost"
                type="button"
                className="text-cream hover:bg-white/10"
                onClick={() => setExtractResult(null)}
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </Button>
            </div>

            <div className="flex-1 space-y-4 overflow-y-auto p-5">
              {/* Detected Categories Strip */}
              <div className="flex flex-wrap items-center gap-1.5 rounded-xl border border-border bg-muted/30 p-3 text-xs">
                <span className="font-semibold text-foreground mr-1">{tx("confirmedCategories")}</span>
                {Array.from(new Set(draftProducts.map((p) => p.category_name))).map((cat) => (
                  <Badge key={cat} variant="brass">
                    {cat}
                  </Badge>
                ))}
              </div>

              {/* Editable Products List */}
              <div className="space-y-3">
                {draftProducts.map((item, idx) => (
                  <div
                    key={`${item.name}-${idx}`}
                    className="rounded-2xl border border-border bg-background/85 p-3.5 space-y-2.5 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-mono text-[11px] text-muted-foreground">
                          #{idx + 1}
                        </span>
                        {item.ai_enriched_fields.length > 0 ? (
                          <Badge variant="sage">
                            {tx("completedByAi2")} {item.ai_enriched_fields.join(", ")}
                          </Badge>
                        ) : (
                          <Badge variant="outline">{tx("readFromTheDocument")}</Badge>
                        )}
                        {reviewLabels(item).map((key) => tx(key)).map((label) => (
                          <Badge key={label} variant="brass">
                            {tx("toCheck")} {label}
                          </Badge>
                        ))}
                      </div>
                      <Button
                        size="sm"
                        type="button"
                        variant="ghost"
                        onClick={() => removeDraftProduct(idx)}
                      >
                        <Trash2 className="h-3.5 w-3.5 text-terracotta" aria-hidden="true" />
                        <span className="text-terracotta">{tx("remove")}</span>
                      </Button>
                    </div>

                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-12">
                      <div className="sm:col-span-4">
                        <Input
                          label={tx("product")}
                          value={item.name}
                          onChange={(e) => updateDraftProduct(idx, { name: e.target.value })}
                        />
                      </div>
                      <div className="sm:col-span-4">
                        <Input
                          label={tx("category")}
                          value={item.category_name}
                          onChange={(e) =>
                            updateDraftProduct(idx, { category_name: e.target.value })
                          }
                        />
                      </div>
                      <div className="sm:col-span-2">
                        <Input
                          label={tx("price3", { v0: currency })}
                          type="number"
                          step="0.50"
                          value={String(item.price)}
                          onChange={(e) => updateDraftProduct(idx, { price: e.target.value })}
                        />
                      </div>
                      <div className="sm:col-span-2">
                        <Input
                          label={tx("allergens2")}
                          value={item.allergens.join(", ")}
                          onChange={(e) =>
                            updateDraftProduct(idx, {
                              allergens: e.target.value
                                .split(",")
                                .map((s) => s.trim())
                                .filter(Boolean),
                            })
                          }
                        />
                      </div>
                    </div>

                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                      <Input
                        label={tx("customerDescription")}
                        value={item.description ?? ""}
                        onChange={(e) => updateDraftProduct(idx, { description: e.target.value })}
                      />
                      <Input
                        label={tx("ingredientsComma")}
                        value={item.ingredients.join(", ")}
                        onChange={(e) =>
                          updateDraftProduct(idx, {
                            ingredients: e.target.value
                              .split(",")
                              .map((s) => s.trim())
                              .filter(Boolean),
                          })
                        }
                      />
                    </div>
                  </div>
                ))}
              </div>

              <Button type="button" size="sm" variant="secondary" onClick={addBlankDraftProduct}>
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{tx("addAProductLine")}</span>
              </Button>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border bg-muted/30 px-6 py-4">
              <p className="text-xs text-muted-foreground">
                {tx("productsWithAPriceWillBe")}
              </p>
              <div className="flex items-center gap-2">
                <Button
                  type="button"
                  variant="ghost"
                  onClick={() => setExtractResult(null)}
                  disabled={applying}
                >
                  {tx("cancel")}
                </Button>
                <Button
                  type="button"
                  variant="gold"
                  disabled={applying || draftProducts.length === 0}
                  onClick={() => void handleConfirmApply()}
                >
                  {applying ? (
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  ) : (
                    <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                  )}
                  <span>
                    {applying
                      ? tx("creating")
                      : tx("confirmCreateProducts", { v0: draftProducts.length })}
                  </span>
                </Button>
              </div>
            </div>
          </div>
        </div>
      ) : null}
    </>
  );
}
