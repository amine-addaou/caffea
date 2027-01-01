"use client";

import * as React from "react";
import { useTranslations } from "next-intl";
import {
  AlertTriangle,
  ArrowLeftRight,
  ArrowRight,
  Boxes,
  Building2,
  Camera,
  CheckCircle2,
  ClipboardCheck,
  ExternalLink,
  FileText,
  PackageCheck,
  PlugZap,
  Plus,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
  Truck,
  XCircle,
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
import { InvoiceReceiptDraft } from "@/components/inventory/invoice-receipt-draft";
import {
  ApiClientError,
  confirmPurchaseOrderManually,
  createInventoryItem,
  createPurchaseOrder,
  createSupplier,
  createSupplierCatalogueItem,
  decidePurchaseOrder,
  deleteInventoryItem,
  fetchAuthMe,
  fetchBranches,
  fetchDeliveries,
  fetchInventoryAlerts,
  fetchInventoryItems,
  fetchProducts,
  fetchPurchaseOrders,
  fetchStockMovements,
  fetchSupplierCatalogue,
  fetchSupplierInvoices,
  fetchSuppliers,
  fetchVisionLiveOperations,
  getCafeInvoiceFileUrl,
  inviteSupplierPortal,
  receivePurchaseOrderGoods,
  reconcileVisionAiCalibration,
  recordStockMovement,
  transferStockBetweenBranches,
  updateSupplierInvoiceStatus,
  type AuthMeResponse,
  type BranchData,
  type DeliveryData,
  type InventoryAlertsData,
  type InventoryItemData,
  type ProductData,
  type PurchaseOrderData,
  type StockMovementData,
  type SupplierCatalogueItemData,
  type SupplierData,
  type SupplierInvoiceData,
  type VisionLiveOperationsData,
} from "@/lib/api";
import { cn } from "@/lib/utils";

type TabKey = "stock" | "movements" | "suppliers" | "procurement";

export function InventoryWorkspace() {
  const t = useTranslations("inventory");
  const tBrand = useTranslations("brand");

  const [tab, setTab] = React.useState<TabKey>("stock");
  const [authMe, setAuthMe] = React.useState<AuthMeResponse | null>(null);
  const [branches, setBranches] = React.useState<BranchData[]>([]);
  const [items, setItems] = React.useState<InventoryItemData[]>([]);
  const [movements, setMovements] = React.useState<StockMovementData[]>([]);
  const [alerts, setAlerts] = React.useState<InventoryAlertsData | null>(null);
  const [suppliers, setSuppliers] = React.useState<SupplierData[]>([]);
  const [selectedSupplierId, setSelectedSupplierId] = React.useState<string>("");
  const [catalogue, setCatalogue] = React.useState<SupplierCatalogueItemData[]>([]);
  const [purchaseOrders, setPurchaseOrders] = React.useState<PurchaseOrderData[]>([]);
  const [deliveries, setDeliveries] = React.useState<DeliveryData[]>([]);
  const [invoices, setInvoices] = React.useState<SupplierInvoiceData[]>([]);
  const [menuProducts, setMenuProducts] = React.useState<ProductData[]>([]);
  const [visionOps, setVisionOps] = React.useState<VisionLiveOperationsData | null>(null);
  const [reconcilingAi, setReconcilingAi] = React.useState(false);

  const [loading, setLoading] = React.useState(true);
  const [banner, setBanner] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [refreshTick, setRefreshTick] = React.useState(0);
  const refresh = React.useCallback(() => setRefreshTick((n) => n + 1), []);

  // Silently keep Vision ↔ Stock ↔ POS calibration live every 8s when tab is visible
  React.useEffect(() => {
    if (!authMe?.active_organization_id) return;
    let active = true;
    const timer = window.setInterval(() => {
      if (typeof document !== "undefined" && document.visibilityState !== "visible") return;
      void fetchVisionLiveOperations(undefined)
        .then((vis) => {
          if (active) setVisionOps(vis);
        })
        .catch(() => undefined);
    }, 8000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [authMe?.active_organization_id]);

  // Form: Add Inventory Item
  const [invBranchId, setInvBranchId] = React.useState("");
  const [invSku, setInvSku] = React.useState("");
  const [invName, setInvName] = React.useState("");
  const [invCategory, setInvCategory] = React.useState("coffee_beans");
  const [invUnit, setInvUnit] = React.useState("kg");
  const [invQty, setInvQty] = React.useState("10.000");
  const [invMin, setInvMin] = React.useState("4.000");
  const [invCost, setInvCost] = React.useState("160.00");
  const [invReorderPacks, setInvReorderPacks] = React.useState("5.000");
  const [invStorageLocation, setInvStorageLocation] = React.useState("");
  const [invLinkedProductId, setInvLinkedProductId] = React.useState("");
  const [invExpiry, setInvExpiry] = React.useState("");

  // Form: Stock Movement (waste / adjustment)
  const [movItemId, setMovItemId] = React.useState("");
  const [movType, setMovType] = React.useState<"waste" | "adjustment" | "sale_consumption">(
    "waste"
  );
  const [movDelta, setMovDelta] = React.useState("1.000");
  const [movReason, setMovReason] = React.useState("");

  // Form: Branch Transfer
  const [trItemId, setTrItemId] = React.useState("");
  const [trDestBranchId, setTrDestBranchId] = React.useState("");
  const [trQty, setTrQty] = React.useState("2.000");
  const [trReason, setTrReason] = React.useState("Inter-branch rebalancing");

  // Form: Create Supplier & Portal Invite
  const [supCode, setSupCode] = React.useState("");
  const [supName, setSupName] = React.useState("");
  const [supEmail, setSupEmail] = React.useState("");
  const [supCity, setSupCity] = React.useState("Casablanca");
  const [supPortalEnabled, setSupPortalEnabled] = React.useState(true);
  const [inviteEmail, setInviteEmail] = React.useState("");
  const [inviteTokenPreview, setInviteTokenPreview] = React.useState<string | null>(null);

  // Form: Add Supplier Catalogue Item
  const [catSku, setCatSku] = React.useState("");
  const [catName, setCatName] = React.useState("");
  const [catUnit, setCatUnit] = React.useState("kg");
  const [catPrice, setCatPrice] = React.useState("170.00");

  // Form: Draft Purchase Order
  const [poBranchId, setPoBranchId] = React.useState("");
  const [poSupplierId, setPoSupplierId] = React.useState("");
  const [poInvItemId, setPoInvItemId] = React.useState("");
  const [poItemName, setPoItemName] = React.useState("");
  const [poUnit, setPoUnit] = React.useState("kg");
  const [poQty, setPoQty] = React.useState("10.000");
  const [poPrice, setPoPrice] = React.useState("175.00");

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
        const [
          brList,
          itList,
          movList,
          alertData,
          supList,
          poList,
          delList,
          invList,
          visOpsData,
          prodList,
        ] = await Promise.all([
          fetchBranches(controller.signal),
          fetchInventoryItems(undefined, controller.signal),
          fetchStockMovements(40, controller.signal),
          fetchInventoryAlerts(controller.signal),
          fetchSuppliers(controller.signal),
          fetchPurchaseOrders(controller.signal),
          fetchDeliveries(controller.signal),
          fetchSupplierInvoices(controller.signal),
          fetchVisionLiveOperations(undefined, controller.signal).catch(() => null),
          fetchProducts(controller.signal).catch(() => [] as ProductData[]),
        ]);
        if (!active) return;
        setBranches(brList);
        setItems(itList);
        setMovements(movList);
        setAlerts(alertData);
        setSuppliers(supList);
        setPurchaseOrders(poList);
        setDeliveries(delList);
        setInvoices(invList);
        setVisionOps(visOpsData);
        setMenuProducts(prodList);

        const firstBranch = brList[0];
        const secondBranch = brList[1];
        if (firstBranch) {
          setInvBranchId((prev) => prev || firstBranch.id);
          setPoBranchId((prev) => prev || firstBranch.id);
          if (secondBranch) {
            setTrDestBranchId((prev) => prev || secondBranch.id);
          }
        }
        const firstItem = itList[0];
        if (firstItem) {
          setMovItemId((prev) => prev || firstItem.id);
          setTrItemId((prev) => prev || firstItem.id);
        }
        const firstSup = supList[0];
        if (firstSup) {
          setSelectedSupplierId((prev) => prev || firstSup.id);
          setPoSupplierId((prev) => prev || firstSup.id);
        }
      } catch (err) {
        if (!active) return;
        setError(
          err instanceof ApiClientError
            ? err.detail
            : "Sign in to your café workspace to manage inventory and procurement."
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

  React.useEffect(() => {
    if (!selectedSupplierId) return;
    let active = true;
    const controller = new AbortController();
    async function loadCat() {
      try {
        const list = await fetchSupplierCatalogue(selectedSupplierId, controller.signal);
        if (active) setCatalogue(list);
      } catch {
        if (active) setCatalogue([]);
      }
    }
    void loadCat();
    return () => {
      active = false;
      controller.abort();
    };
  }, [selectedSupplierId, refreshTick]);

  const canApprovePo = authMe?.permissions.includes("po.approve") ?? false;
  const canManageSuppliers = authMe?.permissions.includes("suppliers.manage") ?? false;
  const canUpdateInventory = authMe?.permissions.includes("inventory.update") ?? false;
  const canCreatePo = authMe?.permissions.includes("po.create") ?? false;

  const handleCreateItem = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBanner(null);
    try {
      await createInventoryItem({
        branch_id: invBranchId,
        sku: invSku.trim(),
        name: invName.trim(),
        category: invCategory,
        unit: invUnit,
        initial_quantity: invQty,
        min_stock_level: invMin,
        reorder_quantity: invReorderPacks || "0.000",
        unit_cost: invCost,
        storage_location: invStorageLocation.trim() || null,
        linked_product_id: invLinkedProductId || null,
        expiration_date: invExpiry || null,
      });
      setInvSku("");
      setInvName("");
      setInvStorageLocation("");
      setInvLinkedProductId("");
      setInvExpiry("");
      setBanner("Inventory item created with initial stock ledger entry.");
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Failed to create inventory item.");
    }
  };

  const handleRecordMovement = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBanner(null);
    try {
      const mv = await recordStockMovement({
        inventory_item_id: movItemId,
        movement_type: movType,
        quantity_delta: movDelta,
        reason: movReason.trim(),
      });
      setMovReason("");
      setBanner(
        mv.unusual_change_flag
          ? "Stock movement logged (flagged as unusual stock change for review)."
          : "Stock movement recorded in append-only ledger."
      );
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Failed to log stock movement.");
    }
  };

  const handleBranchTransfer = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBanner(null);
    try {
      await transferStockBetweenBranches({
        source_inventory_item_id: trItemId,
        destination_branch_id: trDestBranchId,
        quantity: trQty,
        reason: trReason.trim(),
      });
      setBanner("Atomic inter-branch stock transfer completed.");
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Branch transfer failed.");
    }
  };

  const handleCreateSupplier = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBanner(null);
    try {
      const sup = await createSupplier({
        supplier_code: supCode.trim(),
        company_name: supName.trim(),
        email: supEmail.trim() || undefined,
        city: supCity.trim() || undefined,
        portal_enabled: supPortalEnabled,
      });
      setSupCode("");
      setSupName("");
      setSupEmail("");
      setSelectedSupplierId(sup.id);
      setBanner(`Supplier ${sup.company_name} added.`);
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Failed to add supplier.");
    }
  };

  const handleInviteSupplier = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedSupplierId) return;
    setError(null);
    setBanner(null);
    try {
      const res = await inviteSupplierPortal(selectedSupplierId, {
        contact_email: inviteEmail.trim(),
      });
      setInviteEmail("");
      setInviteTokenPreview(res.dev_invitation_token);
      setBanner(
        `Restricted Supplier Portal invitation created for ${res.contact_email}.`
      );
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Failed to invite supplier.");
    }
  };

  const handleAddCatalogue = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedSupplierId) return;
    setError(null);
    setBanner(null);
    try {
      await createSupplierCatalogueItem(selectedSupplierId, {
        supplier_sku: catSku.trim(),
        item_name: catName.trim(),
        unit: catUnit,
        unit_price: catPrice,
      });
      setCatSku("");
      setCatName("");
      setBanner("Supplier catalogue item added.");
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Failed to add catalogue item.");
    }
  };

  const handleCreatePo = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBanner(null);
    const linked = items.find((i) => i.id === poInvItemId);
    try {
      const po = await createPurchaseOrder({
        branch_id: poBranchId,
        supplier_id: poSupplierId,
        submit_for_approval: true,
        items: [
          {
            inventory_item_id: poInvItemId || null,
            item_name: poItemName.trim() || linked?.name || "Supply Item",
            unit: linked?.unit || poUnit,
            quantity_ordered: poQty,
            unit_price: poPrice,
          },
        ],
      });
      setPoItemName("");
      setBanner(`Purchase order ${po.po_number} submitted for owner approval.`);
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Failed to draft purchase order.");
    }
  };

  const handlePoDecision = async (poId: string, decision: "approve" | "reject") => {
    setError(null);
    try {
      const res = await decidePurchaseOrder(poId, { decision });
      setBanner(`Purchase order ${res.po_number} updated to ${res.status}.`);
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Unable to decide purchase order.");
    }
  };

  const handleManualConfirm = async (poId: string) => {
    setError(null);
    try {
      const res = await confirmPurchaseOrderManually(poId);
      setBanner(`Purchase order ${res.po_number} marked confirmed.`);
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Unable to confirm purchase order.");
    }
  };

  const handleReceiveFull = async (po: PurchaseOrderData) => {
    setError(null);
    const pendingLines = po.items
      .map((it) => {
        const rem = Math.max(0, Number(it.quantity_ordered) - Number(it.quantity_received));
        return { purchase_order_item_id: it.id, quantity_received_now: rem.toFixed(3) };
      })
      .filter((l) => Number(l.quantity_received_now) > 0);
    if (pendingLines.length === 0) return;
    try {
      const res = await receivePurchaseOrderGoods(po.id, {
        notes: "Full goods receipt verified",
        items: pendingLines,
      });
      setBanner(
        `Goods received for ${res.po_number}; linked branch inventory automatically updated.`
      );
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Goods receipt failed.");
    }
  };

  const handleVerifyInvoice = async (invoiceId: string, nextStatus: "verified" | "paid") => {
    setError(null);
    try {
      await updateSupplierInvoiceStatus(invoiceId, { status: nextStatus });
      setBanner(`Invoice marked ${nextStatus}.`);
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Unable to update invoice status.");
    }
  };

  const branchName = (id: string) => branches.find((b) => b.id === id)?.name ?? id.slice(0, 8);
  const supplierName = (id: string) =>
    suppliers.find((s) => s.id === id)?.company_name ?? id.slice(0, 8);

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
              <Boxes className="h-5 w-5" aria-hidden="true" />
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
              href="/supplier-portal"
              className={buttonVariants({ variant: "secondary", size: "sm" })}
            >
              <ShieldCheck className="h-4 w-4 text-brass" aria-hidden="true" />
              <span>{t("openSupplierPortal")}</span>
            </Link>
            <Link
              href="/dashboard"
              className={buttonVariants({ variant: "ghost", size: "sm" })}
            >
              {t("dashboardLink")}
            </Link>
            <LocaleSwitcher />
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6">
        <p className="max-w-3xl text-sm text-muted-foreground">{t("subtitle")}</p>

        {banner && (
          <div className="flex items-center gap-2 rounded-xl border border-sage/40 bg-sage/10 px-4 py-3 text-sm text-foreground">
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

        {/* Alert summary strip */}
        {alerts && (
          <div className="grid gap-4 sm:grid-cols-3">
            <Card>
              <CardContent className="flex items-center justify-between pt-5">
                <div>
                  <p className="text-xs uppercase tracking-wider text-muted-foreground">
                    {t("lowStockBadge")}
                  </p>
                  <p className="font-serif text-3xl font-semibold">{alerts.low_stock_count}</p>
                </div>
                <AlertTriangle
                  className={cn(
                    "h-7 w-7",
                    alerts.low_stock_count > 0 ? "text-amber-600" : "text-muted-foreground/40"
                  )}
                  aria-hidden="true"
                />
              </CardContent>
            </Card>
            <Card>
              <CardContent className="flex items-center justify-between pt-5">
                <div>
                  <p className="text-xs uppercase tracking-wider text-muted-foreground">
                    {t("expiringBadge")}
                  </p>
                  <p className="font-serif text-3xl font-semibold">
                    {alerts.expiring_soon_count}
                  </p>
                </div>
                <Boxes className="h-7 w-7 text-brass" aria-hidden="true" />
              </CardContent>
            </Card>
            <Card>
              <CardContent className="flex items-center justify-between pt-5">
                <div>
                  <p className="text-xs uppercase tracking-wider text-muted-foreground">
                    {t("unusualChanges")}
                  </p>
                  <p className="font-serif text-3xl font-semibold">
                    {alerts.unusual_change_count}
                  </p>
                </div>
                <ClipboardCheck className="h-7 w-7 text-sage" aria-hidden="true" />
              </CardContent>
            </Card>
          </div>
        )}

        {/* Navigation tabs */}
        <div className="flex flex-wrap gap-2 border-b border-border pb-3">
          {(
            [
              ["stock", Boxes],
              ["movements", ArrowLeftRight],
              ["suppliers", Building2],
              ["procurement", Truck],
            ] as const
          ).map(([key, Icon]) => (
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
              <span>{t(`tabs.${key}`)}</span>
            </button>
          ))}
        </div>

        {loading ? (
          <div className="h-48 animate-pulse rounded-2xl bg-muted/60" />
        ) : (
          <>
            {/* TAB 1: STOCK & ALERTS */}
            {tab === "stock" && (
              <div className="space-y-6">
                {visionOps?.ai_calibration &&
                visionOps.ai_calibration.calibration_status === "drift_detected" ? (
                  <Card className="border-brass/45 bg-card/90">
                    <CardContent className="flex flex-wrap items-center justify-between gap-4 pt-5 text-xs">
                      <div className="space-y-1.5 max-w-2xl">
                        <div className="flex flex-wrap items-center gap-2">
                          <Badge variant="brass">
                            {t("syncBadge")} · {visionOps.ai_calibration.camera_vs_pos_accuracy_pct} %
                          </Badge>
                          <Badge variant="outline">
                            {t("ordersToday")} : {visionOps.orders_served_today} ·{" "}
                            {t("camPassages")} :{" "}
                            {visionOps.ai_calibration.camera_detections_today}
                          </Badge>
                        </div>
                        <p className="text-foreground">
                          {visionOps.ai_calibration.recommendation_fr}
                        </p>
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <Button
                          size="sm"
                          variant="gold"
                          type="button"
                          disabled={reconcilingAi}
                          onClick={() => {
                            setReconcilingAi(true);
                            setError(null);
                            void reconcileVisionAiCalibration()
                              .then((res) => {
                                setBanner(
                                  `Suivi de salle réajusté avec votre stock & POS (facteur x${res.calibration_factor}, précision ${res.camera_vs_pos_accuracy_pct} %).`
                                );
                                refresh();
                              })
                              .catch((err) => {
                                setError(
                                  err instanceof ApiClientError
                                    ? err.detail
                                    : "Impossible de recalibrer le suivi de salle."
                                );
                              })
                              .finally(() => setReconcilingAi(false));
                          }}
                        >
                          <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>
                            {reconcilingAi ? t("reconcilingAi") : t("reconcileAi")}
                          </span>
                        </Button>
                        <Link
                          href="/operations?tab=pos"
                          className={buttonVariants({ variant: "secondary", size: "sm" })}
                        >
                          <PlugZap className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>{t("posConnector")}</span>
                        </Link>
                      </div>
                    </CardContent>
                  </Card>
                ) : visionOps ? (
                  <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-border/80 bg-card/70 px-4 py-2.5 text-xs">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="h-2 w-2 rounded-full bg-sage" aria-hidden="true" />
                      <span className="font-medium text-foreground">
                        Synchro Stock &amp; Caisse active
                      </span>
                      <span className="text-muted-foreground">
                        · {visionOps.orders_served_today} commande(s) traitée(s) aujourd&apos;hui
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      <Link
                        href="/operations?tab=pos"
                        className={buttonVariants({ variant: "ghost", size: "sm" })}
                      >
                        <PlugZap className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>{t("posConnector")}</span>
                      </Link>
                      <Link
                        href="/vision"
                        className={buttonVariants({ variant: "ghost", size: "sm" })}
                      >
                        <Camera className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>{t("camerasAi")}</span>
                      </Link>
                    </div>
                  </div>
                ) : null}

              <div className="grid gap-6 lg:grid-cols-3">
                <Card className="lg:col-span-2">
                  <CardHeader>
                    <CardTitle>
                      {t("branchInventory")} ({items.length})
                    </CardTitle>
                    <CardDescription>
                      Live tenant-isolated ingredient and supply levels across your branches.
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    {items.length === 0 ? (
                      <p className="text-sm text-muted-foreground">
                        No inventory items yet. Add your first coffee beans, dairy, or cup stock.
                      </p>
                    ) : (
                      items.map((it) => (
                        <div
                          key={it.id}
                          className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border p-3.5"
                        >
                          <div className="space-y-1">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-mono text-xs text-muted-foreground">
                                {it.sku}
                              </span>
                              <span className="font-medium">{it.name}</span>
                              <Badge variant="outline">{branchName(it.branch_id)}</Badge>
                              {it.is_low_stock && (
                                <Badge variant="brass">{t("lowStockBadge")}</Badge>
                              )}
                              {(it.is_expiring_soon || it.is_expired) && (
                                <Badge variant="terracotta">{t("expiringBadge")}</Badge>
                              )}
                            </div>
                            <p className="text-xs text-muted-foreground">
                              Min: {it.min_stock_level} {it.unit} · Unit Cost: {it.unit_cost}{" "}
                              {it.currency}
                              {it.expiration_date ? ` · Exp: ${it.expiration_date}` : ""}
                            </p>
                          </div>
                          <div className="flex items-center gap-3 text-end">
                            <p className="font-mono text-lg font-semibold">
                              {it.current_quantity} {it.unit}
                            </p>
                            {canUpdateInventory && (
                              <Button
                                size="sm"
                                variant="ghost"
                                type="button"
                                aria-label={`Supprimer ${it.name}`}
                                onClick={() => {
                                  if (
                                    !window.confirm(
                                      `Supprimer ou archiver « ${it.name} » du stock ?`
                                    )
                                  ) {
                                    return;
                                  }
                                  setError(null);
                                  void deleteInventoryItem(it.id)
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
                                <Trash2 className="h-4 w-4 text-terracotta" aria-hidden="true" />
                              </Button>
                            )}
                          </div>
                        </div>
                      ))
                    )}
                  </CardContent>
                </Card>

                {canUpdateInventory && (
                  <Card>
                    <CardHeader>
                      <CardTitle className="flex items-center gap-2">
                        <Plus className="h-4 w-4 text-brass" aria-hidden="true" />
                        Add Stock Item
                      </CardTitle>
                    </CardHeader>
                    <CardContent>
                      <form onSubmit={handleCreateItem} className="space-y-3">
                        <select
                          aria-label="Branch"
                          value={invBranchId}
                          onChange={(e) => setInvBranchId(e.target.value)}
                          className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm"
                          required
                        >
                          {branches.map((b) => (
                            <option key={b.id} value={b.id}>
                              {b.name}
                            </option>
                          ))}
                        </select>
                        <Input
                          placeholder="SKU (e.g. BEAN-ETH-01)"
                          value={invSku}
                          onChange={(e) => setInvSku(e.target.value)}
                          required
                        />
                        <Input
                          placeholder="Item Name (e.g. Arabica Beans)"
                          value={invName}
                          onChange={(e) => setInvName(e.target.value)}
                          required
                        />
                        <div className="grid grid-cols-2 gap-2">
                          <select
                            aria-label="Category"
                            value={invCategory}
                            onChange={(e) => setInvCategory(e.target.value)}
                            className="h-10 rounded-xl border border-input bg-background px-3 text-sm"
                          >
                            <option value="coffee_beans">Coffee Beans</option>
                            <option value="dairy">Dairy</option>
                            <option value="syrups">Syrups</option>
                            <option value="pastries">Pastries</option>
                            <option value="packaging">Packaging</option>
                            <option value="other">Other</option>
                          </select>
                          <select
                            aria-label="Unit"
                            value={invUnit}
                            onChange={(e) => setInvUnit(e.target.value)}
                            className="h-10 rounded-xl border border-input bg-background px-3 text-sm"
                          >
                            <option value="kg">kg</option>
                            <option value="g">g</option>
                            <option value="L">L</option>
                            <option value="mL">mL</option>
                            <option value="unit">unit</option>
                            <option value="box">box</option>
                            <option value="pack">pack</option>
                          </select>
                        </div>
                        <div className="grid grid-cols-3 gap-2">
                          <Input
                            placeholder="Qty"
                            value={invQty}
                            onChange={(e) => setInvQty(e.target.value)}
                            required
                          />
                          <Input
                            placeholder="Min"
                            value={invMin}
                            onChange={(e) => setInvMin(e.target.value)}
                            required
                          />
                          <Input
                            placeholder="Cost MAD"
                            value={invCost}
                            onChange={(e) => setInvCost(e.target.value)}
                            required
                          />
                        </div>
                        <Input
                          placeholder={t("storagePlaceholder")}
                          value={invStorageLocation}
                          onChange={(e) => setInvStorageLocation(e.target.value)}
                        />
                        <div className="grid grid-cols-2 gap-2">
                          <Input
                            placeholder={t("packsPlaceholder")}
                            value={invReorderPacks}
                            onChange={(e) => setInvReorderPacks(e.target.value)}
                          />
                          <Input
                            type="date"
                            aria-label="Expiration date"
                            value={invExpiry}
                            onChange={(e) => setInvExpiry(e.target.value)}
                          />
                        </div>
                        <select
                          aria-label={t("linkedProductLabel")}
                          value={invLinkedProductId}
                          onChange={(e) => setInvLinkedProductId(e.target.value)}
                          className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm"
                        >
                          <option value="">{t("noLinkedProduct")}</option>
                          {menuProducts.map((p) => (
                            <option key={p.id} value={p.id}>
                              {p.name} ({p.price} {p.currency})
                            </option>
                          ))}
                        </select>
                        <Button type="submit" className="w-full">
                          {t("addItemBtn")}
                        </Button>
                      </form>
                    </CardContent>
                  </Card>
                )}
              </div>
              </div>
            )}

            {/* TAB 2: MOVEMENTS & TRANSFERS */}
            {tab === "movements" && (
              <div className="grid gap-6 lg:grid-cols-3">
                <div className="space-y-6">
                  {canUpdateInventory && (
                    <>
                      <Card>
                        <CardHeader>
                          <CardTitle>Log Waste / Adjustment</CardTitle>
                        </CardHeader>
                        <CardContent>
                          <form onSubmit={handleRecordMovement} className="space-y-3">
                            <select
                              aria-label="Inventory item"
                              value={movItemId}
                              onChange={(e) => setMovItemId(e.target.value)}
                              className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm"
                              required
                            >
                              {items.map((it) => (
                                <option key={it.id} value={it.id}>
                                  {it.name} ({branchName(it.branch_id)} · {it.current_quantity}{" "}
                                  {it.unit})
                                </option>
                              ))}
                            </select>
                            <select
                              aria-label="Movement type"
                              value={movType}
                              onChange={(e) =>
                                setMovType(
                                  e.target.value as "waste" | "adjustment" | "sale_consumption"
                                )
                              }
                              className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm"
                            >
                              <option value="waste">Waste / Spoilage</option>
                              <option value="adjustment">Manual Adjustment (+/-)</option>
                              <option value="sale_consumption">Consumption</option>
                            </select>
                            <Input
                              placeholder="Quantity delta (e.g. 2.500)"
                              value={movDelta}
                              onChange={(e) => setMovDelta(e.target.value)}
                              required
                            />
                            <Input
                              placeholder="Reason (required)"
                              value={movReason}
                              onChange={(e) => setMovReason(e.target.value)}
                              required
                            />
                            <Button type="submit" className="w-full">
                              Record Movement
                            </Button>
                          </form>
                        </CardContent>
                      </Card>

                      {branches.length > 1 && (
                        <Card>
                          <CardHeader>
                            <CardTitle>Inter-Branch Transfer</CardTitle>
                          </CardHeader>
                          <CardContent>
                            <form onSubmit={handleBranchTransfer} className="space-y-3">
                              <select
                                aria-label="Source item"
                                value={trItemId}
                                onChange={(e) => setTrItemId(e.target.value)}
                                className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm"
                                required
                              >
                                {items.map((it) => (
                                  <option key={it.id} value={it.id}>
                                    {it.name} ({branchName(it.branch_id)})
                                  </option>
                                ))}
                              </select>
                              <select
                                aria-label="Destination branch"
                                value={trDestBranchId}
                                onChange={(e) => setTrDestBranchId(e.target.value)}
                                className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm"
                                required
                              >
                                {branches.map((b) => (
                                  <option key={b.id} value={b.id}>
                                    To: {b.name}
                                  </option>
                                ))}
                              </select>
                              <Input
                                placeholder="Quantity"
                                value={trQty}
                                onChange={(e) => setTrQty(e.target.value)}
                                required
                              />
                              <Input
                                placeholder="Transfer reason"
                                value={trReason}
                                onChange={(e) => setTrReason(e.target.value)}
                                required
                              />
                              <Button type="submit" variant="secondary" className="w-full">
                                Transfer Stock
                              </Button>
                            </form>
                          </CardContent>
                        </Card>
                      )}
                    </>
                  )}
                </div>

                <Card className="lg:col-span-2">
                  <CardHeader>
                    <CardTitle>Stock Movement History ({movements.length})</CardTitle>
                    <CardDescription>
                      Protected inventory history — every stock entry, transfer, and adjustment is
                      permanently preserved.
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-2.5">
                    {movements.map((mv) => (
                      <div
                        key={mv.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border p-3 text-sm"
                      >
                        <div>
                          <div className="flex items-center gap-2">
                            <Badge variant="outline">{mv.movement_type}</Badge>
                            {mv.unusual_change_flag && (
                              <Badge variant="terracotta">Unusual Change</Badge>
                            )}
                            <span className="text-xs text-muted-foreground">
                              {branchName(mv.branch_id)}
                            </span>
                          </div>
                          <p className="mt-1 text-xs text-muted-foreground">
                            {mv.reason || "System entry"} · {mv.quantity_before} →{" "}
                            {mv.quantity_after}
                          </p>
                        </div>
                        <span
                          className={cn(
                            "font-mono font-semibold",
                            Number(mv.quantity_delta) < 0 ? "text-destructive" : "text-sage"
                          )}
                        >
                          {Number(mv.quantity_delta) > 0 ? `+${mv.quantity_delta}` : mv.quantity_delta}
                        </span>
                      </div>
                    ))}
                  </CardContent>
                </Card>
              </div>
            )}

            {/* TAB 3: SUPPLIERS & RESTRICTED PORTAL */}
            {tab === "suppliers" && (
              <div className="grid gap-6 lg:grid-cols-3">
                <Card>
                  <CardHeader>
                    <CardTitle>Suppliers ({suppliers.length})</CardTitle>
                    <CardDescription>
                      Supports manual suppliers and invite-only restricted portal accounts.
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div className="space-y-2">
                      {suppliers.map((s) => (
                        <button
                          key={s.id}
                          type="button"
                          onClick={() => setSelectedSupplierId(s.id)}
                          className={cn(
                            "w-full cursor-pointer rounded-xl border p-3 text-start transition-colors",
                            selectedSupplierId === s.id
                              ? "border-primary bg-primary/5"
                              : "border-border hover:bg-muted/50"
                          )}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-medium">{s.company_name}</span>
                            <Badge variant={s.portal_enabled ? "sage" : "outline"}>
                              {s.portal_enabled ? "Portal" : "Manual"}
                            </Badge>
                          </div>
                          <p className="mt-1 font-mono text-xs text-muted-foreground">
                            {s.supplier_code} · {s.payment_terms}
                          </p>
                        </button>
                      ))}
                    </div>

                    {canManageSuppliers && (
                      <form
                        onSubmit={handleCreateSupplier}
                        className="space-y-2.5 border-t border-border pt-4"
                      >
                        <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                          New Supplier
                        </p>
                        <Input
                          placeholder="Code (e.g. SUP-ROAST-01)"
                          value={supCode}
                          onChange={(e) => setSupCode(e.target.value)}
                          required
                        />
                        <Input
                          placeholder="Company Name"
                          value={supName}
                          onChange={(e) => setSupName(e.target.value)}
                          required
                        />
                        <Input
                          type="email"
                          placeholder="Contact Email"
                          value={supEmail}
                          onChange={(e) => setSupEmail(e.target.value)}
                        />
                        <Input
                          placeholder="City"
                          value={supCity}
                          onChange={(e) => setSupCity(e.target.value)}
                        />
                        <label className="flex items-center gap-2 text-xs text-muted-foreground">
                          <input
                            type="checkbox"
                            checked={supPortalEnabled}
                            onChange={(e) => setSupPortalEnabled(e.target.checked)}
                          />
                          Enable Restricted Supplier Portal
                        </label>
                        <Button type="submit" size="sm" className="w-full">
                          Add Supplier
                        </Button>
                      </form>
                    )}
                  </CardContent>
                </Card>

                <div className="space-y-6 lg:col-span-2">
                  {selectedSupplierId && canManageSuppliers && (
                    <Card>
                      <CardHeader>
                        <CardTitle className="flex items-center gap-2">
                          <Send className="h-4 w-4 text-brass" aria-hidden="true" />
                          Invite Contact to Restricted Supplier Portal
                        </CardTitle>
                        <CardDescription>
                          Invited supplier accounts can only view their own catalogue, approved
                          POs, deliveries, and invoices — never internal café sales or staff.
                        </CardDescription>
                      </CardHeader>
                      <CardContent className="space-y-3">
                        <form onSubmit={handleInviteSupplier} className="flex flex-wrap gap-2">
                          <Input
                            type="email"
                            placeholder="supplier.rep@company.ma"
                            value={inviteEmail}
                            onChange={(e) => setInviteEmail(e.target.value)}
                            className="flex-1"
                            required
                          />
                          <Button type="submit">Send Portal Invite</Button>
                        </form>
                        {inviteTokenPreview && (
                          <div className="rounded-xl border border-brass/40 bg-brass/10 p-3 text-xs">
                            <p className="font-semibold">
                              Development Invitation Token (single-use):
                            </p>
                            <code className="mt-1 block break-all font-mono">
                              {inviteTokenPreview}
                            </code>
                            <Link
                              href={`/supplier-portal?token=${encodeURIComponent(inviteTokenPreview)}`}
                              className="mt-2 inline-flex items-center gap-1 font-medium text-primary underline"
                            >
                              Open Restricted Supplier Portal
                              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                            </Link>
                          </div>
                        )}
                      </CardContent>
                    </Card>
                  )}

                  <Card>
                    <CardHeader>
                      <CardTitle>Supplier Catalogue ({catalogue.length})</CardTitle>
                    </CardHeader>
                    <CardContent className="space-y-4">
                      {catalogue.map((c) => (
                        <div
                          key={c.id}
                          className="flex items-center justify-between rounded-xl border border-border p-3 text-sm"
                        >
                          <div>
                            <p className="font-medium">
                              {c.item_name}{" "}
                              <span className="font-mono text-xs text-muted-foreground">
                                ({c.supplier_sku})
                              </span>
                            </p>
                            <p className="text-xs text-muted-foreground">
                              Min order: {c.min_order_quantity} {c.unit} · Lead time:{" "}
                              {c.lead_time_days}d
                            </p>
                          </div>
                          <div className="text-end">
                            <p className="font-mono font-semibold">
                              {c.unit_price} {c.currency}/{c.unit}
                            </p>
                            <Badge variant={c.is_available ? "sage" : "outline"}>
                              {c.is_available ? "Available" : "Unavailable"}
                            </Badge>
                          </div>
                        </div>
                      ))}

                      {selectedSupplierId && canManageSuppliers && (
                        <form
                          onSubmit={handleAddCatalogue}
                          className="grid gap-2 border-t border-border pt-4 sm:grid-cols-4"
                        >
                          <Input
                            placeholder="Supplier SKU"
                            value={catSku}
                            onChange={(e) => setCatSku(e.target.value)}
                            required
                          />
                          <Input
                            placeholder="Item Name"
                            value={catName}
                            onChange={(e) => setCatName(e.target.value)}
                            required
                          />
                          <Input
                            placeholder="Price MAD"
                            value={catPrice}
                            onChange={(e) => setCatPrice(e.target.value)}
                            required
                          />
                          <div className="flex gap-2">
                            <select
                              aria-label="Catalogue unit"
                              value={catUnit}
                              onChange={(e) => setCatUnit(e.target.value)}
                              className="h-10 rounded-xl border border-input bg-background px-2 text-sm"
                            >
                              <option value="kg">kg</option>
                              <option value="L">L</option>
                              <option value="unit">unit</option>
                              <option value="box">box</option>
                            </select>
                            <Button type="submit" size="sm" className="flex-1">
                              Add
                            </Button>
                          </div>
                        </form>
                      )}
                    </CardContent>
                  </Card>
                </div>
              </div>
            )}

            {/* TAB 4: PURCHASE ORDERS, DELIVERIES & INVOICES */}
            {tab === "procurement" && (
              <div className="grid gap-6 lg:grid-cols-3">
                <div className="space-y-6 lg:col-span-2">
                  <Card>
                    <CardHeader>
                      <CardTitle>Purchase Orders ({purchaseOrders.length})</CardTitle>
                      <CardDescription>
                        Financial purchase orders require explicit Owner approval (
                        <code>po.approve</code>) before reaching suppliers.
                      </CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-4">
                      {purchaseOrders.length === 0 ? (
                        <p className="text-sm text-muted-foreground">
                          No purchase orders created yet.
                        </p>
                      ) : (
                        purchaseOrders.map((po) => {
                          const deliv = deliveries.find((d) => d.purchase_order_id === po.id);
                          const canDraftReceipt = canUpdateInventory && [
                            "approved", "sent_to_supplier", "supplier_confirmed", "in_transit", "partially_received",
                          ].includes(po.status);
                          return (
                            <div
                              key={po.id}
                              className="space-y-3 rounded-xl border border-border p-4"
                            >
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <div>
                                  <span className="font-mono text-sm font-semibold">
                                    {po.po_number}
                                  </span>
                                  <span className="ms-2 text-sm text-muted-foreground">
                                    {supplierName(po.supplier_id)} · {branchName(po.branch_id)}
                                  </span>
                                </div>
                                <div className="flex items-center gap-2">
                                  <Badge
                                    variant={
                                      po.status === "received"
                                        ? "sage"
                                        : po.status === "rejected"
                                          ? "terracotta"
                                          : "brass"
                                    }
                                  >
                                    {po.status}
                                  </Badge>
                                  <span className="font-mono text-sm font-semibold">
                                    {po.total_amount} {po.currency}
                                  </span>
                                </div>
                              </div>

                              <ul className="space-y-1 text-xs text-muted-foreground">
                                {po.items.map((it) => (
                                  <li key={it.id}>
                                    {it.item_name}: {it.quantity_ordered} {it.unit} @{" "}
                                    {it.unit_price} {po.currency} (received:{" "}
                                    {it.quantity_received})
                                  </li>
                                ))}
                              </ul>

                              {deliv && (
                                <p className="flex items-center gap-1.5 text-xs text-brass">
                                  <Truck className="h-3.5 w-3.5" aria-hidden="true" />
                                  Delivery: {deliv.status}
                                  {deliv.tracking_reference
                                    ? ` · Ref ${deliv.tracking_reference}`
                                    : ""}
                                </p>
                              )}

                              <div className="flex flex-wrap gap-2">
                                {po.status === "pending_approval" && canApprovePo && (
                                  <>
                                    <Button
                                      size="sm"
                                      onClick={() => handlePoDecision(po.id, "approve")}
                                    >
                                      <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                                      {t("approvePo")}
                                    </Button>
                                    <Button
                                      size="sm"
                                      variant="destructive"
                                      onClick={() => handlePoDecision(po.id, "reject")}
                                    >
                                      <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                                      {t("rejectPo")}
                                    </Button>
                                  </>
                                )}
                                {po.status === "sent_to_supplier" && canManageSuppliers && (
                                  <Button
                                    size="sm"
                                    variant="secondary"
                                    onClick={() => handleManualConfirm(po.id)}
                                  >
                                    Manual Confirm
                                  </Button>
                                )}
                                {[
                                  "sent_to_supplier",
                                  "supplier_confirmed",
                                  "in_transit",
                                  "partially_received",
                                ].includes(po.status) &&
                                  canUpdateInventory && (
                                    <Button
                                      size="sm"
                                      variant="secondary"
                                      onClick={() => handleReceiveFull(po)}
                                    >
                                      <PackageCheck className="h-3.5 w-3.5" aria-hidden="true" />
                                      {t("receiveGoods")}
                                    </Button>
                                  )}
                              </div>
                              {canDraftReceipt && (
                                <InvoiceReceiptDraft order={po} onReceived={(receipt) => {
                                  setBanner(t("invoiceOcr.receiptSaved", { order: receipt.po_number }));
                                  refresh();
                                }} />
                              )}
                            </div>
                          );
                        })
                      )}
                    </CardContent>
                  </Card>

                  <Card>
                    <CardHeader>
                      <CardTitle className="flex items-center gap-2">
                        <FileText className="h-4 w-4 text-brass" aria-hidden="true" />
                        Supplier Invoices ({invoices.length})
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
                              {supplierName(inv.supplier_id)} · {inv.issue_date} ·{" "}
                              {inv.amount} {inv.currency}
                            </p>
                          </div>
                          <div className="flex flex-wrap items-center gap-2">
                            <Badge variant={inv.status === "paid" ? "sage" : "outline"}>
                              {inv.status}
                            </Badge>
                            {inv.file_id && (
                              <a
                                href={getCafeInvoiceFileUrl(inv.id)}
                                target="_blank"
                                rel="noreferrer"
                                className={buttonVariants({ variant: "ghost", size: "sm" })}
                              >
                                <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                                PDF
                              </a>
                            )}
                            {canApprovePo && inv.status === "submitted" && (
                              <Button
                                size="sm"
                                variant="secondary"
                                onClick={() => handleVerifyInvoice(inv.id, "verified")}
                              >
                                Verify
                              </Button>
                            )}
                            {canApprovePo && inv.status === "verified" && (
                              <Button
                                size="sm"
                                onClick={() => handleVerifyInvoice(inv.id, "paid")}
                              >
                                Mark Paid
                              </Button>
                            )}
                          </div>
                        </div>
                      ))}
                    </CardContent>
                  </Card>
                </div>

                {canCreatePo && (
                  <Card>
                    <CardHeader>
                      <CardTitle>Draft Purchase Request</CardTitle>
                    </CardHeader>
                    <CardContent>
                      <form onSubmit={handleCreatePo} className="space-y-3">
                        <select
                          aria-label="Branch"
                          value={poBranchId}
                          onChange={(e) => setPoBranchId(e.target.value)}
                          className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm"
                          required
                        >
                          {branches.map((b) => (
                            <option key={b.id} value={b.id}>
                              {b.name}
                            </option>
                          ))}
                        </select>
                        <select
                          aria-label="Supplier"
                          value={poSupplierId}
                          onChange={(e) => setPoSupplierId(e.target.value)}
                          className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm"
                          required
                        >
                          <option value="">Select supplier...</option>
                          {suppliers.map((s) => (
                            <option key={s.id} value={s.id}>
                              {s.company_name}
                            </option>
                          ))}
                        </select>
                        <select
                          aria-label="Link inventory item (auto-credits stock on receipt)"
                          value={poInvItemId}
                          onChange={(e) => {
                            setPoInvItemId(e.target.value);
                            const found = items.find((i) => i.id === e.target.value);
                            if (found) {
                              setPoItemName(found.name);
                              setPoUnit(found.unit);
                            }
                          }}
                          className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm"
                        >
                          <option value="">Optional: Link to Inventory Item</option>
                          {items.map((it) => (
                            <option key={it.id} value={it.id}>
                              {it.name} ({branchName(it.branch_id)})
                            </option>
                          ))}
                        </select>
                        <Input
                          placeholder="Item Name"
                          value={poItemName}
                          onChange={(e) => setPoItemName(e.target.value)}
                          required
                        />
                        <div className="grid grid-cols-2 gap-2">
                          <Input
                            placeholder="Qty"
                            value={poQty}
                            onChange={(e) => setPoQty(e.target.value)}
                            required
                          />
                          <Input
                            placeholder="Unit Price MAD"
                            value={poPrice}
                            onChange={(e) => setPoPrice(e.target.value)}
                            required
                          />
                        </div>
                        <Button type="submit" className="w-full">
                          Submit for Owner Approval
                        </Button>
                      </form>
                    </CardContent>
                  </Card>
                )}
              </div>
            )}
          </>
        )}
      </main>
    </div>
  );
}
