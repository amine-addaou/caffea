"use client";

import * as React from "react";
import {
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  FileText,
  FileUp,
  Loader2,
  Plus,
  SlidersHorizontal,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  ApiClientError,
  aiImportMenuDocument,
  applyAiMenuImport,
  type AiMenuCategoryDraft,
  type AiMenuImportExtractData,
  type AiMenuProductDraft,
} from "@/lib/api";
import { cn } from "@/lib/utils";

interface AiMenuImporterCardProps {
  currency: string;
  onSuccess: (message: string) => void;
  onError: (message: string) => void;
}

const ACCEPTED_MENU_TYPES =
  ".pdf,.jpg,.jpeg,.png,.webp,.gif,.heic,.docx,.doc,.xlsx,.xls,.odt,.ods,.csv,.tsv,.txt,.md,.html,.rtf";

const ENRICHED_FIELD_LABELS_FR: Record<string, string> = {
  category_name: "catégorie",
  description: "description",
  preparation_notes: "note bar/cuisine",
};

function formatEnrichedTooltip(fields: string[]): string {
  const translated = fields
    .map((f) => ENRICHED_FIELD_LABELS_FR[f] ?? f)
    .filter(Boolean);
  if (translated.length === 0) return "";
  return `Champs pré-remplis automatiquement : ${translated.join(", ")} (modifiables).`;
}

// What the document did not say. The owner fills it in; the AI never guesses it.
function reviewLabels(item: AiMenuProductDraft): string[] {
  return [
    Number(item.price) > 0 ? "" : "prix",
    item.ingredients.length > 0 ? "" : "composition",
    item.allergens.length > 0 ? "" : "allergènes",
  ].filter(Boolean);
}

export function AiMenuImporterCard({
  currency,
  onSuccess,
  onError,
}: AiMenuImporterCardProps) {
  const [selectedFile, setSelectedFile] = React.useState<File | null>(null);
  const [isDragging, setIsDragging] = React.useState(false);
  const [showTextBox, setShowTextBox] = React.useState(false);
  const [showOptions, setShowOptions] = React.useState(false);
  const [rawText, setRawText] = React.useState("");
  const [overwriteExisting, setOverwriteExisting] = React.useState(true);
  const [autoLinkStock, setAutoLinkStock] = React.useState(true);
  const [analyzing, setAnalyzing] = React.useState(false);
  const [analyzingMode, setAnalyzingMode] = React.useState<"preview" | "direct">("preview");
  const [applying, setApplying] = React.useState(false);

  // Review modal state
  const [extractResult, setExtractResult] = React.useState<AiMenuImportExtractData | null>(null);
  const [draftCategories, setDraftCategories] = React.useState<AiMenuCategoryDraft[]>([]);
  const [draftProducts, setDraftProducts] = React.useState<AiMenuProductDraft[]>([]);
  const [activeCategoryFilter, setActiveCategoryFilter] = React.useState<string>("__all__");
  const [expandedRows, setExpandedRows] = React.useState<Record<number, boolean>>({});

  const fileInputRef = React.useRef<HTMLInputElement | null>(null);

  const handleDrop = (e: React.DragEvent<HTMLLabelElement>) => {
    e.preventDefault();
    setIsDragging(false);
    const dropped = e.dataTransfer.files?.[0];
    if (dropped) setSelectedFile(dropped);
  };

  const handleAnalyze = async (autoApply: boolean) => {
    if (!selectedFile && !rawText.trim()) {
      onError(
        "Choisissez un fichier de votre carte (photo, PDF, Word, Excel, CSV) ou collez votre texte."
      );
      return;
    }
    setAnalyzing(true);
    setAnalyzingMode(autoApply ? "direct" : "preview");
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
          `Carte publiée avec succès : ${res.categories_created} catégorie(s) et ${res.products_created} article(s) ajouté(s)` +
            (res.products_updated > 0 ? `, ${res.products_updated} mis à jour` : "") +
            (res.stock_links_created > 0
              ? `, ${res.stock_links_created} lien(s) stock synchronisé(s).`
              : ".")
        );
      } else {
        setExtractResult(res);
        setDraftCategories(res.categories);
        setDraftProducts(res.products);
        setActiveCategoryFilter("__all__");
        setExpandedRows({});
      }
    } catch (e) {
      onError(
        e instanceof ApiClientError
          ? e.detail
          : "Impossible de lire ce document. Essayez une photo nette, un PDF, un fichier Word ou Excel."
      );
    } finally {
      setAnalyzing(false);
    }
  };

  const handleConfirmApply = async () => {
    if (draftProducts.length === 0) {
      onError("Conservez ou ajoutez au moins un article avant de publier la carte.");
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
        e instanceof ApiClientError ? e.detail : "Échec de la publication de votre carte."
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
    setExpandedRows({});
  };

  const addBlankDraftProduct = () => {
    const defaultCat =
      activeCategoryFilter !== "__all__"
        ? activeCategoryFilter
        : (draftCategories[0]?.name ?? "Boissons Chaudes");
    const newIndex = draftProducts.length;
    setDraftProducts((prev) => [
      ...prev,
      {
        name: "Nouvel article",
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
    setExpandedRows((prev) => ({ ...prev, [newIndex]: true }));
  };

  const uniqueCategoryNames = React.useMemo(
    () => Array.from(new Set(draftProducts.map((p) => p.category_name).filter(Boolean))),
    [draftProducts]
  );

  const allExpanded =
    draftProducts.length > 0 &&
    draftProducts.every((_, idx) => Boolean(expandedRows[idx]));

  const toggleExpandAll = () => {
    if (allExpanded) {
      setExpandedRows({});
    } else {
      const next: Record<number, boolean> = {};
      draftProducts.forEach((_, idx) => {
        next[idx] = true;
      });
      setExpandedRows(next);
    }
  };

  const hasSource = Boolean(selectedFile || rawText.trim());

  return (
    <>
      <Card className="overflow-hidden border-border/90 bg-card/95 shadow-sm">
        <CardContent className="p-5 sm:p-6">
          {/* Clean Editorial Top Row */}
          <div className="flex flex-wrap items-start justify-between gap-3 pb-4">
            <div className="space-y-1">
              <div className="flex items-center gap-2.5">
                <span className="inline-flex h-8 w-8 items-center justify-center rounded-xl bg-brass/15 text-brass">
                  <FileUp className="h-4 w-4" aria-hidden="true" />
                </span>
                <h2 className="font-editorial text-xl font-semibold tracking-tight text-foreground">
                  Importer votre carte
                </h2>
              </div>
              <p className="text-sm text-muted-foreground">
                Déposez une photo, un PDF, un fichier Word ou Excel — vos catégories et tarifs
                sont prêts en quelques secondes, et ce qui manque est signalé.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setShowTextBox((v) => !v)}
                className="inline-flex items-center gap-1.5 rounded-full border border-border bg-background/80 px-3 py-1.5 text-xs font-medium text-muted-foreground transition-colors hover:border-brass/50 hover:text-foreground cursor-pointer"
              >
                <FileText className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{showTextBox ? "Fermer le texte" : "Coller un texte"}</span>
              </button>
              <button
                type="button"
                onClick={() => setShowOptions((v) => !v)}
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer",
                  showOptions
                    ? "border-brass/60 bg-brass/10 text-foreground"
                    : "border-border bg-background/80 text-muted-foreground hover:border-brass/50 hover:text-foreground"
                )}
              >
                <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Options</span>
              </button>
            </div>
          </div>

          {/* Main 2-Column Tactile Dropzone + Clean CTA Stack */}
          <div className="grid grid-cols-1 items-stretch gap-4 lg:grid-cols-12">
            <label
              onDragOver={(e) => {
                e.preventDefault();
                setIsDragging(true);
              }}
              onDragLeave={() => setIsDragging(false)}
              onDrop={handleDrop}
              className={cn(
                "lg:col-span-8 flex cursor-pointer items-center justify-between gap-4 rounded-2xl border border-dashed px-5 py-4 transition-all",
                isDragging
                  ? "border-brass bg-brass/10 ring-2 ring-brass/25"
                  : selectedFile
                    ? "border-sage/55 bg-sage/6"
                    : "border-border bg-background/70 hover:border-brass/60 hover:bg-brass/5"
              )}
            >
              <div className="flex items-center gap-3.5 min-w-0">
                <div
                  className={cn(
                    "flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl",
                    selectedFile
                      ? "bg-sage/15 text-sage"
                      : "bg-brass/12 text-brass"
                  )}
                >
                  {selectedFile ? (
                    <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
                  ) : (
                    <Upload className="h-5 w-5" aria-hidden="true" />
                  )}
                </div>
                <div className="min-w-0 space-y-0.5">
                  {selectedFile ? (
                    <>
                      <p className="truncate text-sm font-semibold text-foreground">
                        {selectedFile.name}
                      </p>
                      <p className="text-xs text-muted-foreground">
                        {(selectedFile.size / 1024).toFixed(0)} Ko · Prêt pour l&apos;import
                      </p>
                    </>
                  ) : (
                    <>
                      <p className="text-sm font-medium text-foreground">
                        Glissez votre carte ici ou{" "}
                        <span className="text-brass underline underline-offset-4">parcourir</span>
                      </p>
                      <p className="text-xs text-muted-foreground">
                        Photo, PDF, Word, Excel ou CSV · jusqu&apos;à 10 Mo
                      </p>
                    </>
                  )}
                </div>
              </div>

              {selectedFile ? (
                <button
                  type="button"
                  aria-label="Retirer le fichier"
                  onClick={(e) => {
                    e.preventDefault();
                    e.stopPropagation();
                    setSelectedFile(null);
                    if (fileInputRef.current) fileInputRef.current.value = "";
                  }}
                  className="shrink-0 rounded-full p-1.5 text-muted-foreground hover:bg-muted hover:text-foreground cursor-pointer"
                >
                  <X className="h-4 w-4" aria-hidden="true" />
                </button>
              ) : null}

              <input
                ref={fileInputRef}
                type="file"
                accept={ACCEPTED_MENU_TYPES}
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0] ?? null;
                  setSelectedFile(file);
                }}
              />
            </label>

            <div className="lg:col-span-4 flex flex-col justify-center gap-2">
              <Button
                type="button"
                variant="gold"
                className="w-full justify-center"
                disabled={analyzing || !hasSource}
                onClick={() => void handleAnalyze(false)}
              >
                {analyzing && analyzingMode === "preview" ? (
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                ) : (
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                )}
                <span>
                  {analyzing && analyzingMode === "preview"
                    ? "Lecture de votre carte..."
                    : "Importer et vérifier"}
                </span>
              </Button>
              <Button
                type="button"
                variant="secondary"
                size="sm"
                className="w-full justify-center text-xs"
                disabled={analyzing || !hasSource}
                onClick={() => void handleAnalyze(true)}
              >
                {analyzing && analyzingMode === "direct" ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                ) : null}
                <span>
                  {analyzing && analyzingMode === "direct"
                    ? "Publication en cours..."
                    : "Publier directement sans aperçu"}
                </span>
              </Button>
            </div>
          </div>

          {/* Quiet Collapsible Options */}
          {showOptions ? (
            <div className="mt-3.5 flex flex-wrap items-center gap-x-6 gap-y-2 rounded-xl border border-border/80 bg-muted/25 px-4 py-2.5 text-xs text-muted-foreground">
              <label className="flex cursor-pointer items-center gap-2 text-foreground">
                <input
                  type="checkbox"
                  checked={overwriteExisting}
                  onChange={(e) => setOverwriteExisting(e.target.checked)}
                />
                <span>Mettre à jour les articles déjà présents dans la carte</span>
              </label>
              <label className="flex cursor-pointer items-center gap-2 text-foreground">
                <input
                  type="checkbox"
                  checked={autoLinkStock}
                  onChange={(e) => setAutoLinkStock(e.target.checked)}
                />
                <span>Synchroniser automatiquement avec votre stock</span>
              </label>
            </div>
          ) : null}

          {/* Quiet Collapsible Text Paste Box */}
          {showTextBox ? (
            <div className="mt-3.5">
              <textarea
                rows={4}
                value={rawText}
                onChange={(e) => setRawText(e.target.value)}
                placeholder={
                  "Collez votre menu ici, par exemple :\nBoissons chaudes\nEspresso - 18 MAD\nSpanish Latte - 32 MAD\nViennoiseries\nCroissant pur beurre - 16 MAD"
                }
                className="w-full rounded-xl border border-border bg-background/90 p-3.5 text-sm leading-relaxed focus:outline-none focus:ring-2 focus:ring-brass/40"
              />
            </div>
          ) : null}
        </CardContent>
      </Card>

      {/* Refined Editorial Review & Publication Modal */}
      {extractResult ? (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Vérifier votre carte"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-3 sm:p-5 backdrop-blur-md"
        >
          <div className="flex max-h-[90vh] w-full max-w-4xl flex-col overflow-hidden rounded-3xl border border-border bg-card shadow-2xl">
            {/* Subtle Gold Hairline */}
            <div className="h-1 w-full bg-gradient-to-r from-brass/40 via-brass to-brass/40" />

            {/* Clean Editorial Header */}
            <div className="flex items-start justify-between gap-4 border-b border-border px-6 py-5">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2.5">
                  <h3 className="font-editorial text-2xl font-semibold tracking-tight text-foreground">
                    Vérifier votre carte
                  </h3>
                  <Badge variant="brass">
                    {draftProducts.length} article{draftProducts.length > 1 ? "s" : ""} ·{" "}
                    {uniqueCategoryNames.length} catégorie
                    {uniqueCategoryNames.length > 1 ? "s" : ""}
                  </Badge>
                </div>
                <p className="text-sm text-muted-foreground">
                  Vérifiez les noms et tarifs ci-dessous, puis cliquez sur un article pour ajuster
                  sa description ou sa composition.
                </p>
              </div>
              <button
                type="button"
                aria-label="Fermer"
                onClick={() => setExtractResult(null)}
                className="rounded-full p-2 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground cursor-pointer"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>

            {/* Category Filter Strip + Clean Controls */}
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border/70 bg-muted/20 px-6 py-3">
              <div className="flex flex-wrap items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => setActiveCategoryFilter("__all__")}
                  className={cn(
                    "rounded-full px-3 py-1 text-xs font-medium transition-colors cursor-pointer",
                    activeCategoryFilter === "__all__"
                      ? "bg-primary text-primary-foreground"
                      : "border border-border bg-background text-muted-foreground hover:text-foreground"
                  )}
                >
                  Tout ({draftProducts.length})
                </button>
                {uniqueCategoryNames.map((cat) => {
                  const count = draftProducts.filter((p) => p.category_name === cat).length;
                  return (
                    <button
                      key={cat}
                      type="button"
                      onClick={() => setActiveCategoryFilter(cat)}
                      className={cn(
                        "rounded-full px-3 py-1 text-xs font-medium transition-colors cursor-pointer",
                        activeCategoryFilter === cat
                          ? "bg-primary text-primary-foreground"
                          : "border border-border bg-background text-muted-foreground hover:text-foreground"
                      )}
                    >
                      {cat} ({count})
                    </button>
                  );
                })}
              </div>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={toggleExpandAll}
                  className="text-xs font-medium text-muted-foreground hover:text-foreground cursor-pointer"
                >
                  {allExpanded ? "Tout réduire" : "Tout déplier"}
                </button>
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  onClick={addBlankDraftProduct}
                >
                  <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Ajouter</span>
                </Button>
              </div>
            </div>

            {/* Scannable Editorial Product List */}
            <datalist id="caffea-import-categories">
              {uniqueCategoryNames.map((cat) => (
                <option key={cat} value={cat} />
              ))}
            </datalist>

            <div className="flex-1 divide-y divide-border/70 overflow-y-auto px-6 py-2">
              {draftProducts.map((item, idx) => {
                if (
                  activeCategoryFilter !== "__all__" &&
                  item.category_name !== activeCategoryFilter
                ) {
                  return null;
                }
                const isExpanded = Boolean(expandedRows[idx]);
                const hasEnriched = item.ai_enriched_fields.length > 0;
                return (
                  <div key={`row-${idx}`} className="py-3">
                    <div className="grid grid-cols-1 items-center gap-2.5 sm:grid-cols-12">
                      {/* Index + Product Name */}
                      <div className="sm:col-span-5 flex items-center gap-2.5">
                        <span className="w-6 shrink-0 text-right font-mono text-[11px] text-muted-foreground">
                          {idx + 1}.
                        </span>
                        <input
                          type="text"
                          aria-label="Nom du produit"
                          value={item.name}
                          onChange={(e) => updateDraftProduct(idx, { name: e.target.value })}
                          className="h-9 w-full rounded-xl border border-transparent bg-transparent px-2.5 text-sm font-semibold text-foreground transition-colors hover:border-border focus:border-brass/60 focus:bg-background focus:outline-none"
                        />
                      </div>

                      {/* Category */}
                      <div className="sm:col-span-3">
                        <input
                          type="text"
                          list="caffea-import-categories"
                          aria-label="Catégorie"
                          value={item.category_name}
                          onChange={(e) =>
                            updateDraftProduct(idx, { category_name: e.target.value })
                          }
                          className="h-9 w-full rounded-xl border border-border/70 bg-background/60 px-2.5 text-xs text-muted-foreground focus:border-brass/60 focus:text-foreground focus:outline-none"
                        />
                      </div>

                      {/* Price */}
                      <div className="sm:col-span-2">
                        <div className="relative flex items-center">
                          <input
                            type="number"
                            step="0.50"
                            min="0"
                            aria-label={`Prix en ${currency}`}
                            value={String(item.price)}
                            onChange={(e) => updateDraftProduct(idx, { price: e.target.value })}
                            className="h-9 w-full rounded-xl border border-border/70 bg-background/60 pl-2.5 pr-11 text-right font-mono text-sm font-semibold text-foreground focus:border-brass/60 focus:outline-none"
                          />
                          <span className="pointer-events-none absolute right-2.5 font-mono text-[10px] font-medium text-muted-foreground">
                            {currency}
                          </span>
                        </div>
                      </div>

                      {/* Compact Actions (Details + Delete) */}
                      <div className="sm:col-span-2 flex items-center justify-end gap-1">
                        <button
                          type="button"
                          title={
                            hasEnriched
                              ? formatEnrichedTooltip(item.ai_enriched_fields)
                              : "Afficher la description et la composition"
                          }
                          onClick={() =>
                            setExpandedRows((prev) => ({ ...prev, [idx]: !prev[idx] }))
                          }
                          className={cn(
                            "inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-medium transition-colors cursor-pointer",
                            isExpanded
                              ? "bg-brass/15 text-foreground"
                              : "text-muted-foreground hover:bg-muted hover:text-foreground"
                          )}
                        >
                          {hasEnriched ? (
                            <span
                              className="h-1.5 w-1.5 rounded-full bg-sage"
                              aria-hidden="true"
                            />
                          ) : null}
                          <span>Détails</span>
                          {isExpanded ? (
                            <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
                          ) : (
                            <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
                          )}
                        </button>
                        <button
                          type="button"
                          aria-label={`Retirer ${item.name}`}
                          onClick={() => removeDraftProduct(idx)}
                          className="rounded-lg p-1.5 text-muted-foreground transition-colors hover:bg-terracotta/12 hover:text-terracotta cursor-pointer"
                        >
                          <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                        </button>
                      </div>
                    </div>

                    {reviewLabels(item).length > 0 ? (
                      <p className="mt-1 pl-9 pr-4 text-xs font-medium text-brass">
                        À vérifier : {reviewLabels(item).join(", ")}
                      </p>
                    ) : null}

                    {/* Subtle inline preview of description when collapsed */}
                    {!isExpanded && item.description ? (
                      <p className="mt-1 pl-9 pr-4 truncate text-xs text-muted-foreground">
                        {item.description}
                        {item.allergens.length > 0
                          ? ` · Allergènes : ${item.allergens.join(", ")}`
                          : ""}
                      </p>
                    ) : null}

                    {/* Clean Recessed Expandable Details Panel */}
                    {isExpanded ? (
                      <div className="mt-3 ml-0 sm:ml-8 grid grid-cols-1 gap-3 rounded-2xl border border-border/80 bg-muted/25 p-4 sm:grid-cols-2">
                        <div className="sm:col-span-2">
                          <Input
                            label="Description affichée sur la carte"
                            value={item.description ?? ""}
                            onChange={(e) =>
                              updateDraftProduct(idx, { description: e.target.value })
                            }
                          />
                        </div>
                        <Input
                          label="Composition / Ingrédients"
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
                        <Input
                          label="Allergènes"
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
                    ) : null}
                  </div>
                );
              })}
            </div>

            {/* Clean Sticky Footer */}
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border bg-card px-6 py-4">
              <p className="text-xs text-muted-foreground">
                Les articles avec un prix seront visibles sur votre carte digitale. Ceux sans prix
                restent masqués jusqu&apos;à ce que vous en indiquiez un.
              </p>
              <div className="flex items-center gap-2.5">
                <Button
                  type="button"
                  variant="ghost"
                  onClick={() => setExtractResult(null)}
                  disabled={applying}
                >
                  Annuler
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
                      ? "Publication en cours..."
                      : `Publier la carte (${draftProducts.length})`}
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
