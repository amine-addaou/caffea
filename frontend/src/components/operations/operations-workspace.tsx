"use client";

import * as React from "react";
import { useLocale, useTranslations } from "next-intl";
import {
  ArrowLeft,
  CalendarClock,
  CheckCircle2,
  ClipboardList,
  Coffee,
  ExternalLink,
  Plus,
  QrCode,
  Upload,
  UtensilsCrossed,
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
import { PosSalesImport } from "@/components/operations/pos-sales-import";
import { ThemeToggle } from "@/components/ui/theme-provider";
import {
  ApiClientError,
  createCategory,
  createProduct,
  createQrCode,
  createReservation,
  createTable,
  fetchAuthMe,
  fetchBranches,
  fetchCategories,
  fetchCurrentOrganization,
  fetchOrders,
  fetchProducts,
  fetchQrCodes,
  fetchReservations,
  fetchTables,
  importProductsCsv,
  toggleProductAvailability,
  toggleQrCodeActive,
  updateOrderStatus,
  updateReservationStatus,
  updateTableStatus,
  type AuthMeResponse,
  type BranchData,
  type CategoryData,
  type CsvImportReport,
  type OrderData,
  type OrganizationData,
  type ProductData,
  type QRCodeData,
  type ReservationData,
  type TableData,
  type TableStatus,
} from "@/lib/api";
import { cn } from "@/lib/utils";

type OpsTab = "catalogue" | "orders" | "tablesQr" | "reservations";

const TABLE_STATUSES: TableStatus[] = [
  "available",
  "occupied",
  "reserved",
  "needs_cleaning",
  "out_of_service",
];

const NEXT_ORDER_STATUS: Record<string, string | null> = {
  pending: "confirmed",
  confirmed: "preparing",
  preparing: "ready",
  ready: "served",
  served: "completed",
  completed: null,
  cancelled: null,
};

export function OperationsWorkspace() {
  const t = useTranslations("operations");
  const tBrand = useTranslations("brand");
  const locale = useLocale();

  const [tab, setTab] = React.useState<OpsTab>("catalogue");
  const [refreshTick, setRefreshTick] = React.useState(0);
  const triggerRefresh = React.useCallback(() => setRefreshTick((n) => n + 1), []);

  React.useEffect(() => {
    const param = new URLSearchParams(window.location.search).get("tab");
    if (
      param === "catalogue" ||
      param === "orders" ||
      param === "tablesQr" ||
      param === "reservations"
    ) {
      void Promise.resolve().then(() => setTab(param));
    }
  }, []);

  const [authMe, setAuthMe] = React.useState<AuthMeResponse | null>(null);
  const [org, setOrg] = React.useState<OrganizationData | null>(null);
  const [branches, setBranches] = React.useState<BranchData[]>([]);
  const [categories, setCategories] = React.useState<CategoryData[]>([]);
  const [products, setProducts] = React.useState<ProductData[]>([]);
  const [tables, setTables] = React.useState<TableData[]>([]);
  const [qrCodes, setQrCodes] = React.useState<QRCodeData[]>([]);
  const [orders, setOrders] = React.useState<OrderData[]>([]);
  const [reservations, setReservations] = React.useState<ReservationData[]>([]);

  const [msg, setMsg] = React.useState<string | null>(null);
  const [err, setErr] = React.useState<string | null>(null);
  const [csvReport, setCsvReport] = React.useState<CsvImportReport | null>(null);

  // Quick-create state
  const [catName, setCatName] = React.useState("");
  const [prodSku, setProdSku] = React.useState("");
  const [prodName, setProdName] = React.useState("");
  const [prodPrice, setProdPrice] = React.useState("28.00");
  const [prodCatId, setProdCatId] = React.useState("");
  const [prodAllergens, setProdAllergens] = React.useState("");

  const [tableNum, setTableNum] = React.useState("");
  const [tableCap, setTableCap] = React.useState("4");
  const [tableZone, setTableZone] = React.useState("Main Hall");

  const [qrLabel, setQrLabel] = React.useState("");
  const [qrTableId, setQrTableId] = React.useState("");
  const [qrMode, setQrMode] = React.useState<"dine_in" | "takeaway" | "delivery">("dine_in");

  const [resName, setResName] = React.useState("");
  const [resPhone, setResPhone] = React.useState("");
  const [resParty, setResParty] = React.useState("2");
  const [resWaitlist, setResWaitlist] = React.useState(false);

  React.useEffect(() => {
    let active = true;
    const controller = new AbortController();

    async function load() {
      try {
        const me = await fetchAuthMe(controller.signal);
        if (!active) return;
        setAuthMe(me);
        if (!me.active_organization_id) return;

        const perms = new Set(me.permissions);
        const [orgData, brList, catList, prodList, tblList, qrList, ordList, resList] =
          await Promise.all([
            fetchCurrentOrganization(controller.signal),
            perms.has("branches.read") ? fetchBranches(controller.signal) : Promise.resolve([]),
            perms.has("products.read") ? fetchCategories(controller.signal) : Promise.resolve([]),
            perms.has("products.read") ? fetchProducts(controller.signal) : Promise.resolve([]),
            perms.has("tables.manage") ? fetchTables(controller.signal) : Promise.resolve([]),
            perms.has("menus.manage") ? fetchQrCodes(controller.signal) : Promise.resolve([]),
            perms.has("orders.read") ? fetchOrders(controller.signal) : Promise.resolve([]),
            perms.has("reservations.manage")
              ? fetchReservations(controller.signal)
              : Promise.resolve([]),
          ]);
        if (!active) return;
        setOrg(orgData);
        setBranches(brList);
        setCategories(catList);
        setProducts(prodList);
        setTables(tblList);
        setQrCodes(qrList);
        setOrders(ordList);
        setReservations(resList);
      } catch {
        if (active) setAuthMe(null);
      }
    }

    void load();
    return () => {
      active = false;
      controller.abort();
    };
  }, [refreshTick]);

  const primaryBranchId = branches[0]?.id ?? "";
  const canImportPosSales = authMe?.permissions.includes("orders.create")
    && authMe.permissions.includes("orders.update");

  const runAction = async (fn: () => Promise<void>, successMessage?: string) => {
    setErr(null);
    setMsg(null);
    try {
      await fn();
      if (successMessage) setMsg(successMessage);
      triggerRefresh();
    } catch (e) {
      setErr(e instanceof ApiClientError ? e.detail : "Operation failed.");
    }
  };

  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="sticky top-0 z-30 border-b border-border bg-card/85 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-5 sm:px-8">
          <div className="flex items-center gap-3">
            <Link
              href="/dashboard"
              className={cn(buttonVariants({ variant: "ghost", size: "sm" }))}
            >
              <ArrowLeft className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />
              <span>{org?.name ?? tBrand("name")}</span>
            </Link>
            {org ? (
              <Link
                href={`/menu/${org.slug}`}
                className={cn(buttonVariants({ variant: "secondary", size: "sm" }))}
              >
                <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{t("openPublicMenu")}</span>
              </Link>
            ) : null}
          </div>
          <div className="flex items-center gap-2.5">
            <LocaleSwitcher />
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 px-5 py-8 sm:px-8">
        <div className="space-y-2 max-w-3xl">
          <Badge variant="brass">{t("eyebrow")}</Badge>
          <h1 className="font-editorial text-4xl font-semibold tracking-tight">
            {t("title")}
          </h1>
          <p className="text-sm text-muted-foreground">{t("subtitle")}</p>
        </div>

        {!authMe ? (
          <Card className="p-8 text-center space-y-4">
            <Coffee className="mx-auto h-8 w-8 text-brass" aria-hidden="true" />
            <p className="text-sm text-muted-foreground">
              Sign in to manage menu products, QR codes, live orders, floor tables, and bookings.
            </p>
            <Link href="/login" className={cn(buttonVariants({ variant: "primary" }))}>
              Sign In
            </Link>
          </Card>
        ) : (
          <>
            {msg ? (
              <div className="rounded-xl border border-sage/40 bg-sage/10 px-4 py-3 text-sm text-sage">
                {msg}
              </div>
            ) : null}
            {err ? (
              <div
                role="alert"
                className="rounded-xl border border-terracotta/40 bg-terracotta/10 px-4 py-3 text-sm text-terracotta"
              >
                {err}
              </div>
            ) : null}

            {/* Tabs */}
            <div className="flex flex-wrap gap-2 border-b border-border pb-3">
              <Button
                size="sm"
                variant={tab === "catalogue" ? "primary" : "ghost"}
                onClick={() => setTab("catalogue")}
              >
                <UtensilsCrossed className="h-4 w-4" aria-hidden="true" />
                <span>
                  {t("tabs.catalogue")} ({products.length})
                </span>
              </Button>
              <Button
                size="sm"
                variant={tab === "orders" ? "primary" : "ghost"}
                onClick={() => setTab("orders")}
              >
                <ClipboardList className="h-4 w-4" aria-hidden="true" />
                <span>
                  {t("tabs.orders")} ({orders.length})
                </span>
              </Button>
              <Button
                size="sm"
                variant={tab === "tablesQr" ? "primary" : "ghost"}
                onClick={() => setTab("tablesQr")}
              >
                <QrCode className="h-4 w-4" aria-hidden="true" />
                <span>
                  {t("tabs.tablesQr")} ({tables.length})
                </span>
              </Button>
              <Button
                size="sm"
                variant={tab === "reservations" ? "primary" : "ghost"}
                onClick={() => setTab("reservations")}
              >
                <CalendarClock className="h-4 w-4" aria-hidden="true" />
                <span>
                  {t("tabs.reservations")} ({reservations.length})
                </span>
              </Button>
            </div>

            {/* TAB 1: CATALOGUE & CSV */}
            {tab === "catalogue" ? (
              <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
                <div className="lg:col-span-5 space-y-4">
                  <Card>
                    <CardHeader>
                      <CardTitle>Add Category</CardTitle>
                    </CardHeader>
                    <CardContent>
                      <form
                        className="flex gap-2"
                        onSubmit={(e) => {
                          e.preventDefault();
                          void runAction(async () => {
                            await createCategory({ name: catName });
                            setCatName("");
                          }, "Category added.");
                        }}
                      >
                        <Input
                          required
                          placeholder="Hot Drinks / Desserts"
                          value={catName}
                          onChange={(e) => setCatName(e.target.value)}
                          className="flex-1"
                        />
                        <Button type="submit" variant="primary" size="md">
                          <Plus className="h-4 w-4" aria-hidden="true" />
                        </Button>
                      </form>
                    </CardContent>
                  </Card>

                  <Card>
                    <CardHeader>
                      <CardTitle>Add Product</CardTitle>
                    </CardHeader>
                    <CardContent>
                      <form
                        className="space-y-3"
                        onSubmit={(e) => {
                          e.preventDefault();
                          void runAction(async () => {
                            await createProduct({
                              sku: prodSku,
                              name: prodName,
                              price: Number(prodPrice),
                              category_id: prodCatId || null,
                              currency: org?.currency ?? "MAD",
                              allergens: prodAllergens
                                .split(",")
                                .map((s) => s.trim())
                                .filter(Boolean),
                            });
                            setProdSku("");
                            setProdName("");
                            setProdAllergens("");
                          }, "Product saved to digital menu.");
                        }}
                      >
                        <div className="grid grid-cols-2 gap-2.5">
                          <Input
                            label="SKU"
                            required
                            placeholder="ESP-01"
                            value={prodSku}
                            onChange={(e) => setProdSku(e.target.value.toUpperCase())}
                          />
                          <Input
                            label={`Price (${org?.currency ?? "MAD"})`}
                            type="number"
                            step="0.01"
                            required
                            value={prodPrice}
                            onChange={(e) => setProdPrice(e.target.value)}
                          />
                        </div>
                        <Input
                          label="Product Name"
                          required
                          placeholder="Spanish Latte"
                          value={prodName}
                          onChange={(e) => setProdName(e.target.value)}
                        />
                        <select
                          value={prodCatId}
                          onChange={(e) => setProdCatId(e.target.value)}
                          className="h-11 w-full rounded-xl border border-border bg-background px-3 text-sm"
                        >
                          <option value="">Uncategorized</option>
                          {categories.map((c) => (
                            <option key={c.id} value={c.id}>
                              {c.name}
                            </option>
                          ))}
                        </select>
                        <Input
                          label="Allergens (comma separated)"
                          placeholder="milk, gluten, nuts"
                          value={prodAllergens}
                          onChange={(e) => setProdAllergens(e.target.value)}
                        />
                        <Button type="submit" variant="primary" className="w-full">
                          Save Product
                        </Button>
                      </form>
                    </CardContent>
                  </Card>

                  <Card>
                    <CardHeader>
                      <CardTitle>{t("importCsv")}</CardTitle>
                      <CardDescription>
                        Headers: sku, name, price, category, allergens, available
                      </CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-3">
                      <label className={cn(buttonVariants({ variant: "secondary" }), "w-full")}>
                        <Upload className="h-4 w-4" aria-hidden="true" />
                        <span>Upload UTF-8 CSV</span>
                        <input
                          type="file"
                          accept=".csv,text/csv"
                          className="hidden"
                          onChange={(e) => {
                            const f = e.target.files?.[0];
                            if (!f) return;
                            void runAction(async () => {
                              const rep = await importProductsCsv(f);
                              setCsvReport(rep);
                            }, "CSV import processed.");
                          }}
                        />
                      </label>
                      {csvReport ? (
                        <div className="rounded-xl border border-border bg-muted/40 p-3 text-xs space-y-1">
                          <p className="font-mono">
                            Created: {csvReport.created_count} · Updated: {csvReport.updated_count} ·
                            Errors: {csvReport.error_count}
                          </p>
                          {csvReport.errors.map((eRow) => (
                            <p key={eRow.row_number} className="text-terracotta">
                              Row {eRow.row_number}: {eRow.error}
                            </p>
                          ))}
                        </div>
                      ) : null}
                    </CardContent>
                  </Card>
                </div>

                <div className="lg:col-span-7 space-y-3">
                  {products.map((p) => (
                    <Card key={p.id} className="p-4 flex flex-wrap items-center justify-between gap-3">
                      <div className="space-y-1">
                        <div className="flex items-center gap-2">
                          <span className="font-semibold">{p.name}</span>
                          <span className="font-mono text-xs text-muted-foreground">{p.sku}</span>
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          <Badge variant="brass">
                            {p.price} {p.currency}
                          </Badge>
                          {p.allergens.map((a) => (
                            <Badge key={a} variant="default">
                              {a}
                            </Badge>
                          ))}
                        </div>
                      </div>
                      <Button
                        size="sm"
                        variant={p.is_available ? "secondary" : "primary"}
                        onClick={() =>
                          void runAction(
                            () => toggleProductAvailability(p.id, !p.is_available).then(() => {}),
                            "Availability updated."
                          )
                        }
                      >
                        {p.is_available ? "Available" : "Unavailable"}
                      </Button>
                    </Card>
                  ))}
                </div>
              </div>
            ) : null}

            {/* TAB 2: LIVE ORDERS QUEUE */}
            {tab === "orders" ? (
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {canImportPosSales ? (
                  <div className="md:col-span-2">
                    <PosSalesImport branches={branches} onImported={triggerRefresh} />
                  </div>
                ) : null}
                {orders.map((ord) => {
                  const nextStatus = NEXT_ORDER_STATUS[ord.status] ?? null;
                  return (
                    <Card key={ord.id}>
                      <CardHeader className="pb-2">
                        <div className="flex items-center justify-between gap-2">
                          <CardTitle className="font-mono text-sm">{ord.order_number}</CardTitle>
                          <div className="flex gap-1.5">
                            <Badge variant="brass">{ord.status}</Badge>
                            <Badge variant={ord.payment_status === "paid" ? "sage" : "default"}>
                              {ord.payment_status}
                            </Badge>
                          </div>
                        </div>
                        <CardDescription>
                          {ord.source} · {ord.order_mode}
                          {ord.customer_name ? ` · ${ord.customer_name}` : ""}
                        </CardDescription>
                      </CardHeader>
                      <CardContent className="space-y-3 text-xs">
                        <ul className="space-y-1">
                          {ord.items.map((it) => (
                            <li key={it.id} className="flex justify-between">
                              <span>
                                {it.quantity}× {it.product_name_snapshot}
                                {it.selected_variant ? ` (${it.selected_variant})` : ""}
                              </span>
                              <span className="font-mono">
                                {it.line_total} {ord.currency}
                              </span>
                            </li>
                          ))}
                        </ul>
                        <div className="flex items-center justify-between border-t border-border pt-2 font-mono text-sm font-semibold">
                          <span>Total (incl. tax)</span>
                          <span>
                            {ord.total_amount} {ord.currency}
                          </span>
                        </div>
                        <div className="flex flex-wrap gap-2">
                          {nextStatus ? (
                            <Button
                              size="sm"
                              variant="primary"
                              onClick={() =>
                                void runAction(
                                  () => updateOrderStatus(ord.id, nextStatus).then(() => {}),
                                  `Order moved to ${nextStatus}.`
                                )
                              }
                            >
                              Advance → {nextStatus}
                            </Button>
                          ) : null}
                          {ord.payment_status !== "paid" ? (
                            <Button
                              size="sm"
                              variant="secondary"
                              onClick={() =>
                                void runAction(
                                  () => updateOrderStatus(ord.id, ord.status, "paid").then(() => {}),
                                  "Marked as paid."
                                )
                              }
                            >
                              <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                              <span>Mark Paid</span>
                            </Button>
                          ) : null}
                        </div>
                      </CardContent>
                    </Card>
                  );
                })}
              </div>
            ) : null}

            {/* TAB 3: INTERACTIVE TABLE FLOOR PLAN & QR CODES */}
            {tab === "tablesQr" ? (
              <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
                <div className="lg:col-span-5 space-y-4">
                  <Card>
                    <CardHeader>
                      <CardTitle>Add Floor Plan Table</CardTitle>
                    </CardHeader>
                    <CardContent>
                      <form
                        className="space-y-3"
                        onSubmit={(e) => {
                          e.preventDefault();
                          if (!primaryBranchId) return;
                          void runAction(async () => {
                            await createTable({
                              branch_id: primaryBranchId,
                              table_number: tableNum,
                              capacity: Number(tableCap) || 2,
                              zone: tableZone,
                            });
                            setTableNum("");
                          }, "Table added to floor plan.");
                        }}
                      >
                        <div className="grid grid-cols-2 gap-2.5">
                          <Input
                            label="Table #"
                            required
                            placeholder="T-01"
                            value={tableNum}
                            onChange={(e) => setTableNum(e.target.value)}
                          />
                          <Input
                            label="Seats"
                            type="number"
                            value={tableCap}
                            onChange={(e) => setTableCap(e.target.value)}
                          />
                        </div>
                        <Input
                          label="Zone"
                          value={tableZone}
                          onChange={(e) => setTableZone(e.target.value)}
                        />
                        <Button type="submit" variant="primary" className="w-full">
                          Create Table
                        </Button>
                      </form>
                    </CardContent>
                  </Card>

                  <Card>
                    <CardHeader>
                      <CardTitle>Generate Signed QR Ordering Code</CardTitle>
                    </CardHeader>
                    <CardContent>
                      <form
                        className="space-y-3"
                        onSubmit={(e) => {
                          e.preventDefault();
                          if (!primaryBranchId) return;
                          void runAction(async () => {
                            await createQrCode({
                              branch_id: primaryBranchId,
                              table_id: qrTableId || null,
                              label: qrLabel,
                              order_mode: qrMode,
                            });
                            setQrLabel("");
                          }, "Signed opaque QR ordering code created.");
                        }}
                      >
                        <Input
                          label="QR Label"
                          required
                          placeholder="Terrace Table 1"
                          value={qrLabel}
                          onChange={(e) => setQrLabel(e.target.value)}
                        />
                        <div className="grid grid-cols-2 gap-2.5">
                          <select
                            value={qrTableId}
                            onChange={(e) => setQrTableId(e.target.value)}
                            className="h-11 rounded-xl border border-border bg-background px-3 text-sm"
                          >
                            <option value="">No specific table</option>
                            {tables.map((tb) => (
                              <option key={tb.id} value={tb.id}>
                                {tb.table_number} ({tb.zone})
                              </option>
                            ))}
                          </select>
                          <select
                            value={qrMode}
                            onChange={(e) =>
                              setQrMode(e.target.value as "dine_in" | "takeaway" | "delivery")
                            }
                            className="h-11 rounded-xl border border-border bg-background px-3 text-sm"
                          >
                            <option value="dine_in">Dine-in</option>
                            <option value="takeaway">Takeaway</option>
                            <option value="delivery">Delivery</option>
                          </select>
                        </div>
                        <Button type="submit" variant="gold" className="w-full">
                          Generate QR Code
                        </Button>
                      </form>
                    </CardContent>
                  </Card>
                </div>

                <div className="lg:col-span-7 space-y-5">
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    {tables.map((tb) => (
                      <Card key={tb.id} className="p-4 space-y-3">
                        <div className="flex items-center justify-between">
                          <div>
                            <p className="font-semibold">
                              {tb.table_number} · {tb.capacity} seats
                            </p>
                            <p className="text-xs text-muted-foreground">{tb.zone}</p>
                          </div>
                          <Badge
                            variant={
                              tb.status === "available"
                                ? "sage"
                                : tb.status === "occupied"
                                  ? "terracotta"
                                  : "brass"
                            }
                          >
                            {tb.status}
                          </Badge>
                        </div>
                        <div className="flex flex-wrap gap-1">
                          {TABLE_STATUSES.map((st) => (
                            <button
                              key={st}
                              type="button"
                              onClick={() =>
                                void runAction(() => updateTableStatus(tb.id, st).then(() => {}))
                              }
                              className={cn(
                                "rounded-full px-2.5 py-0.5 text-[11px] font-medium cursor-pointer",
                                tb.status === st
                                  ? "bg-primary text-primary-foreground"
                                  : "border border-border text-muted-foreground hover:text-foreground"
                              )}
                            >
                              {st}
                            </button>
                          ))}
                        </div>
                      </Card>
                    ))}
                  </div>

                  {qrCodes.length > 0 && org ? (
                    <Card>
                      <CardHeader>
                        <CardTitle>Active QR Ordering Links</CardTitle>
                      </CardHeader>
                      <CardContent className="space-y-2.5">
                        {qrCodes.map((qr) => (
                          <div
                            key={qr.id}
                            className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-background p-3 text-xs"
                          >
                            <div className="space-y-0.5">
                              <p className="font-semibold">
                                {qr.label} ({qr.order_mode}) · Scans: {qr.scan_count}
                              </p>
                              <a
                                href={`/${locale}/menu/${org.slug}?qr=${encodeURIComponent(qr.public_code)}`}
                                className="font-mono text-primary hover:underline"
                              >
                                /{locale}/menu/{org.slug}?qr={qr.public_code.slice(0, 12)}…
                              </a>
                            </div>
                            <Button
                              size="sm"
                              variant={qr.is_active ? "secondary" : "primary"}
                              onClick={() =>
                                void runAction(() =>
                                  toggleQrCodeActive(qr.id, !qr.is_active).then(() => {})
                                )
                              }
                            >
                              {qr.is_active ? "Active" : "Disabled"}
                            </Button>
                          </div>
                        ))}
                      </CardContent>
                    </Card>
                  ) : null}
                </div>
              </div>
            ) : null}

            {/* TAB 4: RESERVATIONS & WAITLIST */}
            {tab === "reservations" ? (
              <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
                <Card className="lg:col-span-5">
                  <CardHeader>
                    <CardTitle>New Reservation / Walk-In Waitlist</CardTitle>
                  </CardHeader>
                  <CardContent>
                    <form
                      className="space-y-3"
                      onSubmit={(e) => {
                        e.preventDefault();
                        if (!primaryBranchId) return;
                        void runAction(async () => {
                          await createReservation({
                            branch_id: primaryBranchId,
                            customer_name: resName,
                            customer_phone: resPhone || undefined,
                            party_size: Number(resParty) || 2,
                            reserved_for: new Date(Date.now() + 3600_000).toISOString(),
                            is_waitlist: resWaitlist,
                          });
                          setResName("");
                          setResPhone("");
                        }, "Reservation saved.");
                      }}
                    >
                      <Input
                        label="Guest Name"
                        required
                        value={resName}
                        onChange={(e) => setResName(e.target.value)}
                      />
                      <div className="grid grid-cols-2 gap-2.5">
                        <Input
                          label="Phone"
                          value={resPhone}
                          onChange={(e) => setResPhone(e.target.value)}
                        />
                        <Input
                          label="Party Size"
                          type="number"
                          value={resParty}
                          onChange={(e) => setResParty(e.target.value)}
                        />
                      </div>
                      <label className="flex items-center gap-2 text-xs">
                        <input
                          type="checkbox"
                          checked={resWaitlist}
                          onChange={(e) => setResWaitlist(e.target.checked)}
                        />
                        <span>Add as Walk-In Waitlist entry</span>
                      </label>
                      <Button type="submit" variant="primary" className="w-full">
                        Save Entry
                      </Button>
                    </form>
                  </CardContent>
                </Card>

                <div className="lg:col-span-7 space-y-3">
                  {reservations.map((r) => (
                    <Card key={r.id} className="p-4 flex flex-wrap items-center justify-between gap-3">
                      <div className="space-y-0.5 text-sm">
                        <p className="font-semibold">
                          {r.customer_name} · {r.party_size} guests{" "}
                          <span className="font-mono text-xs text-muted-foreground">
                            ({r.confirmation_code})
                          </span>
                        </p>
                        <p className="text-xs text-muted-foreground">
                          {new Date(r.reserved_for).toLocaleString()}
                        </p>
                      </div>
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Badge variant={r.is_waitlist ? "brass" : "sage"}>{r.status}</Badge>
                        {r.status !== "seated" && r.status !== "cancelled" ? (
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() =>
                              void runAction(() =>
                                updateReservationStatus(r.id, { status: "seated" }).then(() => {})
                              )
                            }
                          >
                            Seat
                          </Button>
                        ) : null}
                        {r.status !== "cancelled" ? (
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() =>
                              void runAction(() =>
                                updateReservationStatus(r.id, { status: "cancelled" }).then(
                                  () => {}
                                )
                              )
                            }
                          >
                            Cancel
                          </Button>
                        ) : null}
                      </div>
                    </Card>
                  ))}
                </div>
              </div>
            ) : null}
          </>
        )}
      </main>
    </div>
  );
}
