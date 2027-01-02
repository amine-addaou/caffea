"use client";

import * as React from "react";
import { useLocale, useTranslations } from "next-intl";
import {
  AlertTriangle,
  ArrowLeft,
  BellRing,
  BookOpen,
  CalendarClock,
  Camera,
  Check,
  CheckCircle2,
  ClipboardList,
  Clock,
  Coffee,
  Copy,
  Edit3,
  ExternalLink,
  LayoutGrid,
  MessageCircle,
  PlugZap,
  Plus,
  Printer,
  QrCode,
  Sparkles,
  Trash2,
  Upload,
  UtensilsCrossed,
  Wand2,
  X,
} from "lucide-react";
import { AiMenuImporterCard } from "@/components/operations/ai-menu-importer";
import {
  BatchQrPrintSheetModal,
  TableQrPrintModal,
  type BatchQrSheetItem,
} from "@/components/vision/vision-edge-tools";
import {
  CafeFloorplanMap,
  type FloorplanTableNode,
} from "@/components/operations/cafe-floorplan-map";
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
import { WorkspacePhotoBanner } from "@/components/ui/workspace-hero";
import {
  alertLateReservation,
  batchGenerateQrCodes,
  configurePosConnector,
  createCategory,
  createProduct,
  createQrCode,
  createReservation,
  createTable,
  deleteCategory,
  deleteProduct,
  deleteQrCode,
  deleteReservation,
  deleteTable,
  dispatchVisionDelayAlert,
  fetchAuthMe,
  fetchBranches,
  fetchCategories,
  fetchCurrentOrganization,
  fetchEmployees,
  fetchOrders,
  fetchPosConnectorStatus,
  fetchProducts,
  fetchQrCodes,
  fetchReservations,
  fetchTables,
  fetchVisionCameras,
  fetchVisionLiveOperations,
  generateAiCafeFloorplan,
  importPosOrdersCsv,
  importProductsCsv,
  sendTestPosTicket,
  toggleProductAvailability,
  toggleQrCodeActive,
  updateCategory,
  updateOrderStatus,
  updateProduct,
  updateReservationStatus,
  updateTable,
  updateTableStatus,
  type AuthMeResponse,
  type BranchData,
  type CameraAiFloorplanData,
  type CameraDeviceData,
  type CategoryData,
  type CsvImportReport,
  type EmployeeData,
  type OrderData,
  type OrganizationData,
  type PosConnectorStatusData,
  type PosProviderKey,
  type ProductData,
  type QRCodeData,
  type ReservationData,
  type TableData,
  type TableStatus,
  type VisionLiveOperationsData,
} from "@/lib/api";
import { apiErrorText, labelText, presetText } from "@/lib/ui-text";
import { formatPriceModifiers, parsePriceModifiers } from "@/lib/product-choices";
import { cn } from "@/lib/utils";

type OpsTab = "catalogue" | "orders" | "tablesQr" | "reservations" | "pos";

const POS_PROVIDERS: ReadonlyArray<{
  key: PosProviderKey;
  label: string;
  hint: string;
  mode: "webhook" | "file" | "both";
  stepKeys: readonly [string, string, string];
}> = [
  {
    key: "loyverse",
    label: "Loyverse POS",
    hint: "builtInWebhookCsvExport",
    mode: "both",
    stepKeys: ["posStepActivateUrl", "posStepLoyverse", "posStepTest"],
  },
  {
    key: "square",
    label: "Square POS",
    hint: "liveWebhook",
    mode: "webhook",
    stepKeys: ["posStepActivateUrl", "posStepSquare", "posStepTest"],
  },
  {
    key: "sumup",
    label: "SumUp Caisse",
    hint: "Webhook / Zapier / CSV",
    mode: "both",
    stepKeys: ["posStepActivateUrl", "posStepSumup", "posStepTest"],
  },
  {
    key: "lightspeed",
    label: "Lightspeed",
    hint: "Webhook REST",
    mode: "webhook",
    stepKeys: ["posStepActivateUrl", "posStepLightspeed", "posStepTest"],
  },
  {
    key: "zelty",
    label: "Zelty / Tiller",
    hint: "liveWebhook",
    mode: "webhook",
    stepKeys: ["posStepActivateUrl", "posStepZelty", "posStepTest"],
  },
  {
    key: "odoo_pos",
    label: "Odoo POS",
    hint: "Webhook JSON / CSV",
    mode: "both",
    stepKeys: ["posStepActivateUrl", "posStepOdoo", "posStepTest"],
  },
  {
    key: "caisse_maroc",
    label: "Caisse Maroc (Ciel/EBP/Sage)",
    hint: "n1ClickZReportCsvImport",
    mode: "file",
    stepKeys: ["posStepMaroc1", "posStepMaroc2", "posStepMaroc3"],
  },
  {
    key: "generic_webhook",
    label: "otherPosSoftware",
    hint: "universalJsonWebhook",
    mode: "both",
    stepKeys: ["posStepActivateUrl", "posStepGeneric", "posStepTest"],
  },
];

const TABLE_ZONE_PRESETS = [
  "Salle Principale",
  "Terrasse",
  "Comptoir",
  "Salon VIP",
  "Étage",
] as const;

const TABLE_STATUS_LABELS: Record<TableStatus, string> = {
  available: "free",
  occupied: "occupied",
  reserved: "reserved",
  needs_cleaning: "toClear",
  out_of_service: "outOfService",
};

const ORDER_STATUS_LABELS: Record<string, string> = {
  pending: "pending",
  confirmed: "confirmed",
  preparing: "preparing",
  ready: "ready",
  served: "served",
  completed: "completed",
  cancelled: "cancelled",
};

const RESERVATION_STATUS_LABELS: Record<string, string> = {
  pending: "pending",
  confirmed: "confirmed",
  seated: "seated",
  completed: "completed",
  cancelled: "cancelled",
  no_show: "noShow",
  waitlist: "waitingList",
};

function defaultDateTimeLocalPlusOneHour(): string {
  const dt = new Date(Date.now() + 60 * 60 * 1000);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${dt.getFullYear()}-${pad(dt.getMonth() + 1)}-${pad(dt.getDate())}T${pad(dt.getHours())}:${pad(dt.getMinutes())}`;
}

async function compressImageFileToJpegB64(file: File, unreadable: string): Promise<string> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    const objectUrl = URL.createObjectURL(file);
    img.onload = () => {
      try {
        const maxW = 1280;
        const scale = img.width > maxW ? maxW / img.width : 1;
        const w = Math.max(320, Math.round(img.width * scale));
        const h = Math.max(240, Math.round(img.height * scale));
        const canvas = document.createElement("canvas");
        canvas.width = w;
        canvas.height = h;
        const ctx = canvas.getContext("2d");
        if (!ctx) {
          URL.revokeObjectURL(objectUrl);
          reject(new Error("Canvas unavailable"));
          return;
        }
        ctx.drawImage(img, 0, 0, w, h);
        const b64 = canvas.toDataURL("image/jpeg", 0.84);
        URL.revokeObjectURL(objectUrl);
        resolve(b64);
      } catch (err) {
        URL.revokeObjectURL(objectUrl);
        reject(err);
      }
    };
    img.onerror = () => {
      URL.revokeObjectURL(objectUrl);
      reject(new Error(unreadable));
    };
    img.src = objectUrl;
  });
}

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
  const tx = useTranslations("ui");
  const t = useTranslations("operations");
  const tBrand = useTranslations("brand");
  const locale = useLocale();

  const [tab, setTab] = React.useState<OpsTab>("catalogue");
  const [refreshTick, setRefreshTick] = React.useState(0);
  const triggerRefresh = React.useCallback(() => setRefreshTick((n) => n + 1), []);

  // Keep tables, orders and POS sync fresh automatically every 10s when tab is visible
  React.useEffect(() => {
    const timer = window.setInterval(() => {
      if (typeof document !== "undefined" && document.visibilityState === "visible") {
        setRefreshTick((n) => n + 1);
      }
    }, 10000);
    return () => window.clearInterval(timer);
  }, []);

  React.useEffect(() => {
    const param = new URLSearchParams(window.location.search).get("tab");
    if (
      param === "catalogue" ||
      param === "orders" ||
      param === "tablesQr" ||
      param === "reservations" ||
      param === "pos"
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
  const [employees, setEmployees] = React.useState<EmployeeData[]>([]);
  const [reservations, setReservations] = React.useState<ReservationData[]>([]);
  const [busyOrderId, setBusyOrderId] = React.useState<string | null>(null);
  const [confirmCancelOrderId, setConfirmCancelOrderId] = React.useState<string | null>(null);
  const [orderServerPick, setOrderServerPick] = React.useState<Record<string, string>>({});
  const [cameras, setCameras] = React.useState<CameraDeviceData[]>([]);
  const [visionLive, setVisionLive] = React.useState<VisionLiveOperationsData | null>(null);
  const [floorplanResult, setFloorplanResult] = React.useState<CameraAiFloorplanData | null>(null);
  const [floorplanCamId, setFloorplanCamId] = React.useState<string>("");
  const [floorplanRunning, setFloorplanRunning] = React.useState(false);
  const [posStatus, setPosStatus] = React.useState<PosConnectorStatusData | null>(null);
  const [posProvider, setPosProvider] = React.useState<PosProviderKey>("loyverse");
  const [posAutoDeduct, setPosAutoDeduct] = React.useState(true);
  const [posSecretOnce, setPosSecretOnce] = React.useState<string | null>(null);
  const [copiedPosField, setCopiedPosField] = React.useState<string | null>(null);
  const [tableQrPrint, setTableQrPrint] = React.useState<{
    tableNumber: string;
    zone: string;
    menuPath: string;
  } | null>(null);
  const [batchQrPrintOpen, setBatchQrPrintOpen] = React.useState(false);
  const [lastTelegramUrl, setLastTelegramUrl] = React.useState<string | null>(null);
  const [nowTickMs, setNowTickMs] = React.useState<number>(() => Date.now());

  const [msg, setMsg] = React.useState<string | null>(null);
  const [err, setErr] = React.useState<string | null>(null);
  const [csvReport, setCsvReport] = React.useState<CsvImportReport | null>(null);

  // Pro Menu Builder & Editor state
  const [menuViewMode, setMenuViewMode] = React.useState<"manage" | "preview">("manage");
  const [editingCatId, setEditingCatId] = React.useState<string | null>(null);
  const [catName, setCatName] = React.useState("");
  const [catDesc, setCatDesc] = React.useState("");

  const [editingProdId, setEditingProdId] = React.useState<string | null>(null);
  const [quickPriceId, setQuickPriceId] = React.useState<string | null>(null);
  const [quickPriceVal, setQuickPriceVal] = React.useState("");
  const [prodSku, setProdSku] = React.useState("");
  const [prodName, setProdName] = React.useState("");
  const [prodPrice, setProdPrice] = React.useState("28.00");
  const [prodPromoPrice, setProdPromoPrice] = React.useState("");
  const [prodPromoLabel, setProdPromoLabel] = React.useState("");
  const [prodCatId, setProdCatId] = React.useState("");
  const [prodDescription, setProdDescription] = React.useState("");
  const [prodIngredients, setProdIngredients] = React.useState("");
  const [prodAllergens, setProdAllergens] = React.useState("");
  const [prodPrepNotes, setProdPrepNotes] = React.useState("");
  const [prodVariants, setProdVariants] = React.useState("");
  const [prodOptions, setProdOptions] = React.useState("");

  const [orderFilter, setOrderFilter] = React.useState<"all" | "active" | "qr" | "delayed">("all");

  const [editingTableId, setEditingTableId] = React.useState<string | null>(null);
  const [tableNum, setTableNum] = React.useState("");
  const [tableCap, setTableCap] = React.useState("4");
  const [tableZone, setTableZone] = React.useState("Salle Principale");
  const [tablePosX, setTablePosX] = React.useState<number>(280);
  const [tablePosY, setTablePosY] = React.useState<number>(420);
  const [tableNotes, setTableNotes] = React.useState("");

  const [qrLabel, setQrLabel] = React.useState("");
  const [qrTableId, setQrTableId] = React.useState("");
  const [qrMode, setQrMode] = React.useState<"dine_in" | "takeaway" | "delivery">("dine_in");

  const [editingResId, setEditingResId] = React.useState<string | null>(null);
  const [resName, setResName] = React.useState("");
  const [resPhone, setResPhone] = React.useState("");
  const [resParty, setResParty] = React.useState("2");
  const [resTableId, setResTableId] = React.useState("");
  const [resSlot, setResSlot] = React.useState<string>(defaultDateTimeLocalPlusOneHour);
  const [resNotes, setResNotes] = React.useState("");
  const [resWaitlist, setResWaitlist] = React.useState(false);

  React.useEffect(() => {
    const id = window.setInterval(() => setNowTickMs(Date.now()), 30000);
    return () => window.clearInterval(id);
  }, []);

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
        const [
          orgData,
          brList,
          catList,
          prodList,
          tblList,
          qrList,
          ordList,
          resList,
          posRes,
          visOps,
          camList,
          empList,
        ] = await Promise.all([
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
          perms.has("branches.manage")
            ? fetchPosConnectorStatus(controller.signal).catch(() => null)
            : Promise.resolve(null),
          perms.has("vision.manage")
            ? fetchVisionLiveOperations(undefined, controller.signal).catch(() => null)
            : Promise.resolve(null),
          perms.has("vision.manage")
            ? fetchVisionCameras(controller.signal).catch(() => [])
            : Promise.resolve([]),
          perms.has("employees.read")
            ? fetchEmployees(controller.signal).catch(() => [])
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
        setCameras(camList);
        setEmployees(empList);
        const firstCam = camList[0];
        if (firstCam) {
          setFloorplanCamId((prev) => prev || firstCam.id);
        }
        if (visOps) setVisionLive(visOps);
        if (posRes) {
          setPosStatus(posRes);
          setPosProvider(posRes.provider);
          setPosAutoDeduct(posRes.auto_deduct_stock);
        }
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

  // Silent real-time camera fusion sync every 8s so Tables & Orders stay live
  React.useEffect(() => {
    if (!authMe?.permissions.includes("vision.manage")) return;
    let cancelled = false;
    const timer = window.setInterval(() => {
      if (typeof document !== "undefined" && document.visibilityState !== "visible") return;
      void fetchVisionLiveOperations()
        .then((v) => {
          if (!cancelled) setVisionLive(v);
        })
        .catch(() => undefined);
    }, 8000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [authMe]);

  const primaryBranchId = branches[0]?.id ?? "";
  const canImportPosSales = authMe?.permissions.includes("orders.create")
    && authMe.permissions.includes("orders.update");

  const runAction = async (fn: () => Promise<void>, successMessage?: string) => {
    setErr(null);
    setMsg(null);
    setLastTelegramUrl(null);
    try {
      await fn();
      if (successMessage) setMsg(successMessage);
      triggerRefresh();
    } catch (e) {
      setErr(apiErrorText(e, tx, tx("thisActionFailed")));
    }
  };

  const resetProductForm = () => {
    setEditingProdId(null);
    setProdSku("");
    setProdName("");
    setProdPrice("28.00");
    setProdPromoPrice("");
    setProdPromoLabel("");
    setProdCatId("");
    setProdDescription("");
    setProdIngredients("");
    setProdAllergens("");
    setProdPrepNotes("");
    setProdVariants("");
    setProdOptions("");
  };

  const startEditProduct = (p: ProductData) => {
    setEditingProdId(p.id);
    setProdSku(p.sku);
    setProdName(p.name);
    setProdPrice(String(p.price));
    setProdPromoPrice(p.promotion_price ? String(p.promotion_price) : "");
    setProdPromoLabel(p.promotion_label ?? "");
    setProdCatId(p.category_id ?? "");
    setProdDescription(p.description ?? "");
    setProdIngredients((p.ingredients ?? []).join(", "));
    setProdAllergens((p.allergens ?? []).join(", "));
    setProdPrepNotes(p.preparation_notes ?? "");
    setProdVariants(formatPriceModifiers(p.variants ?? []));
    setProdOptions(formatPriceModifiers(p.options ?? []));
    setMenuViewMode("manage");
  };

  const categoryNameMap = React.useMemo(
    () => new Map(categories.map((c) => [c.id, c.name])),
    [categories]
  );

  const activeEmployees = React.useMemo(
    () => employees.filter((e) => e.employment_status === "active"),
    [employees]
  );

  const getEmployeeZone = React.useCallback((emp: EmployeeData): string => {
    const sched = (emp.schedule ?? {}) as Record<string, unknown>;
    if (typeof sched.assigned_zone === "string" && sched.assigned_zone.trim()) {
      return sched.assigned_zone.trim();
    }
    return (emp.department ?? "Salle Principale").trim();
  }, []);

  const resolveOrderServer = React.useCallback(
    (
      ord: OrderData,
      matchedLive?: { assigned_server_name: string | null; assigned_server_phone: string | null }
    ): {
      empId: string | null;
      name: string | null;
      phone: string | null;
      zoneLabel: string;
      autoMatched: boolean;
    } => {
      const pickedId = orderServerPick[ord.id];
      if (pickedId) {
        const chosen = activeEmployees.find((e) => e.id === pickedId);
        if (chosen) {
          return {
            empId: chosen.id,
            name: chosen.full_name,
            phone: chosen.phone_number,
            zoneLabel: getEmployeeZone(chosen),
            autoMatched: false,
          };
        }
      }

      if (ord.table_number) {
        const tbl = tables.find(
          (tItem) => tItem.table_number.toLowerCase() === ord.table_number?.toLowerCase()
        );
        const zone = tbl?.zone ?? "Salle Principale";
        if (matchedLive?.assigned_server_name) {
          const byName = activeEmployees.find(
            (e) => e.full_name.toLowerCase() === matchedLive.assigned_server_name?.toLowerCase()
          );
          return {
            empId: byName?.id ?? null,
            name: matchedLive.assigned_server_name,
            phone: matchedLive.assigned_server_phone ?? byName?.phone_number ?? null,
            zoneLabel: zone,
            autoMatched: true,
          };
        }
        const byZone = activeEmployees.find(
          (e) => getEmployeeZone(e).toLowerCase() === zone.toLowerCase()
        );
        if (byZone) {
          return {
            empId: byZone.id,
            name: byZone.full_name,
            phone: byZone.phone_number,
            zoneLabel: zone,
            autoMatched: true,
          };
        }
        const fallback = activeEmployees[0];
        return {
          empId: fallback?.id ?? null,
          name: fallback?.full_name ?? null,
          phone: fallback?.phone_number ?? null,
          zoneLabel: zone,
          autoMatched: Boolean(fallback),
        };
      }

      // Comptoir / Carte QR globale : privilégier un employé Comptoir/Barista actif
      const counterEmp =
        activeEmployees.find((e) => {
          const z = getEmployeeZone(e).toLowerCase();
          const role = e.job_title.toLowerCase();
          return z.includes("comptoir") || role.includes("barista") || role.includes("caiss");
        }) ?? activeEmployees[0];

      return {
        empId: counterEmp?.id ?? null,
        name: counterEmp?.full_name ?? null,
        phone: counterEmp?.phone_number ?? null,
        zoneLabel: counterEmp ? getEmployeeZone(counterEmp) : "Comptoir",
        autoMatched: Boolean(counterEmp),
      };
    },
    [activeEmployees, getEmployeeZone, orderServerPick, tables]
  );

  const floorplanNodes: FloorplanTableNode[] = React.useMemo(() => {
    const liveByTable = new Map(
      (visionLive?.tables_live ?? []).map((lt) => [lt.table_id, lt])
    );
    const qrByTable = new Map(
      qrCodes.filter((q) => q.table_id && q.is_active).map((q) => [q.table_id as string, q])
    );
    return tables.map((tb) => {
      const live = liveByTable.get(tb.id);
      const qr = qrByTable.get(tb.id);
      const zoneServer = activeEmployees.find(
        (e) => getEmployeeZone(e).toLowerCase() === tb.zone.toLowerCase()
      );
      return {
        id: tb.id,
        tableNumber: tb.table_number,
        zone: tb.zone,
        capacity: tb.capacity,
        status: live?.status ?? tb.status,
        posX: tb.pos_x,
        posY: tb.pos_y,
        notes: tb.notes,
        qrCode: qr?.public_code ?? live?.qr_public_code ?? null,
        activeOrderNumber: live?.active_order_number ?? null,
        activeOrderStatus: live?.active_order_status ?? null,
        waitMinutes: live?.order_wait_minutes ?? null,
        deliveryDelayed: live?.delivery_delayed ?? false,
        assignedServerName: live?.assigned_server_name ?? zoneServer?.full_name ?? null,
        assignedServerPhone: live?.assigned_server_phone ?? zoneServer?.phone_number ?? null,
        nextReservationName: live?.next_reservation_name ?? null,
        nextReservationAt: live?.next_reservation_at ?? null,
      };
    });
  }, [tables, visionLive, qrCodes, activeEmployees, getEmployeeZone]);

  const counterPolygonFromCam = React.useMemo(() => {
    if (floorplanResult?.counter_zone_polygon?.length) {
      return floorplanResult.counter_zone_polygon;
    }
    for (const cam of cameras) {
      for (const z of cam.zones ?? []) {
        if (
          z &&
          typeof z === "object" &&
          (z as Record<string, unknown>).zone_type === "counter_pickup" &&
          Array.isArray((z as Record<string, unknown>).polygon)
        ) {
          return (z as Record<string, unknown>).polygon as number[][];
        }
      }
    }
    return null;
  }, [floorplanResult, cameras]);

  const openTableQrModal = (tableId: string, tableNumber: string, zone: string) => {
    if (!org) return;
    const linkedQr = qrCodes.find((q) => q.table_id === tableId && q.is_active);
    const path = linkedQr
      ? `/${locale}/menu/${org.slug}?qr=${encodeURIComponent(linkedQr.public_code)}&table=${encodeURIComponent(tableNumber)}`
      : `/${locale}/menu/${org.slug}?table=${encodeURIComponent(tableNumber)}`;
    setTableQrPrint({ tableNumber, zone, menuPath: path });
  };

  const handleAiFloorplanPhoto = async (file: File) => {
    const targetCamId = floorplanCamId || cameras[0]?.id;
    if (!targetCamId) {
      setErr(tx("firstSaveACameraInVision"));
      return;
    }
    setFloorplanRunning(true);
    setErr(null);
    setMsg(null);
    try {
      const b64 = await compressImageFileToJpegB64(file, tx("thisImageCouldNotBeRead"));
      const res = await generateAiCafeFloorplan(targetCamId, {
        masked_frame_jpeg_b64: b64,
        apply_to_cafe: true,
        auto_create_qr: true,
      });
      setFloorplanResult(res);
      setMsg(
        tx("aiPlanReadyTablesFoundCreated", { v0: res.detected_tables.length, v1: res.tables_created, v2: res.tables_updated, v3: res.qr_codes_created, v4: res.layout_summary_fr })
      );
      triggerRefresh();
    } catch (e) {
      setErr(apiErrorText(e, tx, tx("theAiFloorPlanFailed")));
    } finally {
      setFloorplanRunning(false);
    }
  };

  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="sticky top-0 z-30 border-b border-border bg-card/85 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-2 px-3 sm:gap-4 sm:px-8">
          <div className="flex min-w-0 items-center gap-1 sm:gap-3">
            <Link
              href="/dashboard"
              className={cn(buttonVariants({ variant: "ghost", size: "sm" }), "min-w-0 px-2 sm:px-4")}
            >
              <ArrowLeft className="h-4 w-4 shrink-0 rtl:rotate-180" aria-hidden="true" />
              <span className="truncate">{org?.name ?? tBrand("name")}</span>
            </Link>
            {org ? (
              <Link
                href={`/menu/${org.slug}`}
                aria-label={t("openPublicMenu")}
                className={cn(
                  buttonVariants({ variant: "secondary", size: "sm" }),
                  "shrink-0 px-2.5 sm:px-4"
                )}
              >
                <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                <span className="hidden sm:inline">{t("openPublicMenu")}</span>
              </Link>
            ) : null}
          </div>
          <div className="flex shrink-0 items-center gap-1.5 sm:gap-2.5">
            <LocaleSwitcher />
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 px-5 py-8 sm:px-8">
        <WorkspacePhotoBanner
          imageSrc="/images/hero/chapter-1-cream.jpg"
          eyebrow={<span>{t("eyebrow")}</span>}
          title={t("title")}
          subtitle={t("subtitle")}
        />

        {!authMe ? (
          <Card className="p-8 text-center space-y-4">
            <Coffee className="mx-auto h-8 w-8 text-brass" aria-hidden="true" />
            <p className="text-sm text-muted-foreground">
              {tx("signInToManageMenuProducts")}
            </p>
            <Link href="/login" className={cn(buttonVariants({ variant: "primary" }))}>
              {tx("signIn")}
            </Link>
          </Card>
        ) : (
          <>
            {msg ? (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-sage/40 bg-sage/10 px-4 py-3 text-sm text-sage">
                <span>{msg}</span>
                {lastTelegramUrl ? (
                  <a
                    href={lastTelegramUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className={cn(buttonVariants({ variant: "primary", size: "sm" }))}
                  >
                    <MessageCircle className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{tx("sendOnWhatsapp")}</span>
                  </a>
                ) : null}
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
              <Button
                size="sm"
                variant={tab === "pos" ? "primary" : "ghost"}
                onClick={() => setTab("pos")}
              >
                <PlugZap className="h-4 w-4" aria-hidden="true" />
                <span>
                  {t("tabPos")} {posStatus?.connected ? `· ${t("tabPosActive")}` : ""}
                </span>
              </Button>
              <Link
                href="/vision"
                className={cn(buttonVariants({ variant: "secondary", size: "sm" }))}
              >
                <Camera className="h-4 w-4" aria-hidden="true" />
                <span>{t("liveCamerasLink")}</span>
              </Link>
            </div>

            {/* TAB 1: PRO CAFÉ MENU STUDIO, AI MAGIC IMPORTER & CSV */}
            {tab === "catalogue" ? (
              <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
                <div className="lg:col-span-12">
                  <AiMenuImporterCard
                    currency={org?.currency ?? "MAD"}
                    onSuccess={(m) => {
                      setErr(null);
                      setMsg(m);
                      triggerRefresh();
                    }}
                    onError={(e) => {
                      setMsg(null);
                      setErr(e);
                    }}
                  />
                </div>
                <div className="lg:col-span-5 space-y-4">
                  <Card>
                    <CardHeader>
                      <CardTitle className="flex items-center justify-between gap-2 text-base">
                        <span>
                          {editingCatId ? tx("editCategory") : t("addCategory")}
                        </span>
                        {editingCatId ? (
                          <Button
                            size="sm"
                            variant="ghost"
                            type="button"
                            onClick={() => {
                              setEditingCatId(null);
                              setCatName("");
                              setCatDesc("");
                            }}
                          >
                            {tx("cancel")}
                          </Button>
                        ) : null}
                      </CardTitle>
                    </CardHeader>
                    <CardContent className="space-y-3">
                      <form
                        className="space-y-2.5"
                        onSubmit={(e) => {
                          e.preventDefault();
                          void runAction(async () => {
                            if (editingCatId) {
                              await updateCategory(editingCatId, {
                                name: catName,
                                description: catDesc.trim() || null,
                              });
                              setEditingCatId(null);
                            } else {
                              await createCategory({
                                name: catName,
                                description: catDesc.trim() || undefined,
                              });
                            }
                            setCatName("");
                            setCatDesc("");
                          }, editingCatId ? tx("categoryUpdated") : tx("categoryAddedToTheMenu"));
                        }}
                      >
                        <div className="flex gap-2">
                          <Input
                            required
                            placeholder={tx("hotDrinksPastriesBrunch")}
                            value={catName}
                            onChange={(e) => setCatName(e.target.value)}
                            className="flex-1"
                          />
                          <Button type="submit" variant="primary" size="md">
                            <Plus className="h-4 w-4" aria-hidden="true" />
                          </Button>
                        </div>
                        <Input
                          placeholder={tx("sectionSubtitleEGHouseRoast")}
                          value={catDesc}
                          onChange={(e) => setCatDesc(e.target.value)}
                        />
                      </form>
                      {categories.length > 0 ? (
                        <div className="flex flex-wrap gap-1.5 pt-1">
                          {categories.map((c) => (
                            <div
                              key={c.id}
                              className={cn(
                                "inline-flex items-center gap-1 rounded-full border pl-2.5 pr-1 py-0.5 text-[11px] font-medium transition-colors",
                                editingCatId === c.id
                                  ? "border-primary bg-primary/15 text-foreground"
                                  : "border-border bg-background text-muted-foreground hover:border-brass/60 hover:text-foreground"
                              )}
                            >
                              <button
                                type="button"
                                onClick={() => {
                                  setEditingCatId(c.id);
                                  setCatName(c.name);
                                  setCatDesc(c.description ?? "");
                                }}
                                className="inline-flex items-center gap-1 cursor-pointer"
                              >
                                <span>{c.name}</span>
                                <Edit3 className="h-2.5 w-2.5 opacity-70" />
                              </button>
                              <button
                                type="button"
                                aria-label={tx("deleteCategory", { v0: c.name })}
                                onClick={() => {
                                  if (
                                    !window.confirm(
                                      tx("deleteTheCategoryItsProductsWill", { v0: c.name })
                                    )
                                  ) {
                                    return;
                                  }
                                  void runAction(async () => {
                                    const res = await deleteCategory(c.id);
                                    if (editingCatId === c.id) {
                                      setEditingCatId(null);
                                      setCatName("");
                                      setCatDesc("");
                                    }
                                    setMsg(res.message);
                                  });
                                }}
                                className="rounded-full p-0.5 text-terracotta/80 hover:bg-terracotta/15 hover:text-terracotta cursor-pointer"
                              >
                                <X className="h-3 w-3" />
                              </button>
                            </div>
                          ))}
                        </div>
                      ) : null}
                    </CardContent>
                  </Card>

                  <Card>
                    <CardHeader>
                      <CardTitle className="flex items-center justify-between gap-2 text-base">
                        <span>
                          {editingProdId ? tx("editTheMenuProduct") : t("addProduct")}
                        </span>
                        {editingProdId ? (
                          <Button
                            size="sm"
                            variant="ghost"
                            type="button"
                            onClick={resetProductForm}
                          >
                            {tx("cancel")}
                          </Button>
                        ) : null}
                      </CardTitle>
                      <CardDescription>
                        {tx("ingredientsPricesPromotionsAndAllergensUpdate")}
                      </CardDescription>
                    </CardHeader>
                    <CardContent>
                      <form
                        className="space-y-3"
                        onSubmit={(e) => {
                          e.preventDefault();
                          const cleanIngredients = prodIngredients
                            .split(",")
                            .map((s) => s.trim())
                            .filter(Boolean);
                          const cleanAllergens = prodAllergens
                            .split(",")
                            .map((s) => s.trim())
                            .filter(Boolean);
                          const promoNum = prodPromoPrice.trim()
                            ? Number(prodPromoPrice)
                            : null;
                          void runAction(async () => {
                            if (editingProdId) {
                              await updateProduct(editingProdId, {
                                name: prodName,
                                price: Number(prodPrice),
                                category_id: prodCatId || null,
                                description: prodDescription.trim() || null,
                                ingredients: cleanIngredients,
                                allergens: cleanAllergens,
                                preparation_notes: prodPrepNotes.trim() || null,
                                promotion_label: prodPromoLabel.trim() || null,
                                promotion_price: promoNum,
                                variants: parsePriceModifiers(prodVariants),
                                options: parsePriceModifiers(prodOptions),
                              });
                            } else {
                              const autoSku =
                                prodSku.trim() ||
                                `${prodName
                                  .replace(/[^A-Za-z0-9]/g, "")
                                  .slice(0, 4)
                                  .toUpperCase() || "PRD"}-${Math.floor(100 + Math.random() * 900)}`;
                              await createProduct({
                                sku: autoSku,
                                name: prodName,
                                price: Number(prodPrice),
                                category_id: prodCatId || null,
                                currency: org?.currency ?? "MAD",
                                description: prodDescription.trim() || undefined,
                                ingredients: cleanIngredients,
                                allergens: cleanAllergens,
                                preparation_notes: prodPrepNotes.trim() || null,
                                promotion_label: prodPromoLabel.trim() || null,
                                promotion_price: promoNum,
                                variants: parsePriceModifiers(prodVariants),
                                options: parsePriceModifiers(prodOptions),
                              });
                            }
                            resetProductForm();
                          }, editingProdId ? tx("productUpdated") : tx("productAddedToTheMenu2"));
                        }}
                      >
                        <div className="grid grid-cols-2 gap-2.5">
                          <Input
                            label={tx("productName")}
                            required
                            placeholder="Spanish Latte Signature"
                            value={prodName}
                            onChange={(e) => setProdName(e.target.value)}
                          />
                          <Input
                            label={tx("skuCodeAutomaticIfEmpty")}
                            disabled={Boolean(editingProdId)}
                            placeholder="LAT-01"
                            value={prodSku}
                            onChange={(e) => setProdSku(e.target.value.toUpperCase())}
                          />
                        </div>
                        <div className="grid grid-cols-2 gap-2.5">
                          <Input
                            label={tx("price3", { v0: org?.currency ?? "MAD" })}
                            type="number"
                            step="0.50"
                            required
                            value={prodPrice}
                            onChange={(e) => setProdPrice(e.target.value)}
                          />
                          <select
                            value={prodCatId}
                            onChange={(e) => setProdCatId(e.target.value)}
                            className="mt-6 h-11 w-full rounded-xl border border-border bg-background px-3 text-sm"
                          >
                            <option value="">{tx("noCategory")}</option>
                            {categories.map((c) => (
                              <option key={c.id} value={c.id}>
                                {c.name}
                              </option>
                            ))}
                          </select>
                        </div>
                        <Input
                          label={tx("descriptionShownToCustomers")}
                          placeholder={tx("balancedDoubleEspressoSilkyMilkAnd")}
                          value={prodDescription}
                          onChange={(e) => setProdDescription(e.target.value)}
                        />
                        <Input
                          label={tx("ingredientsSeparatedByCommas")}
                          placeholder={tx("espresso100ArabicaFreshMilkCondensed")}
                          value={prodIngredients}
                          onChange={(e) => setProdIngredients(e.target.value)}
                        />
                        <div className="grid grid-cols-2 gap-2.5">
                          <Input
                            label={tx("allergensComma")}
                            placeholder={tx("milkGlutenNuts")}
                            value={prodAllergens}
                            onChange={(e) => setProdAllergens(e.target.value)}
                          />
                          <Input
                            label={tx("preparationNoteBarKitchen")}
                            placeholder={tx("serveAt65C3Min")}
                            value={prodPrepNotes}
                            onChange={(e) => setProdPrepNotes(e.target.value)}
                          />
                        </div>
                        <Input
                          label={t("sizesLabel")}
                          placeholder={t("sizesPlaceholder")}
                          value={prodVariants}
                          onChange={(e) => setProdVariants(e.target.value)}
                        />
                        <Input
                          label={t("extrasLabel")}
                          placeholder={t("extrasPlaceholder")}
                          value={prodOptions}
                          onChange={(e) => setProdOptions(e.target.value)}
                        />
                        <div className="grid grid-cols-2 gap-2.5">
                          <Input
                            label={tx("promoPriceOptional")}
                            type="number"
                            step="0.50"
                            placeholder="24.00"
                            value={prodPromoPrice}
                            onChange={(e) => setProdPromoPrice(e.target.value)}
                          />
                          <Input
                            label={tx("promoLabelOptional")}
                            placeholder={tx("morningOfferBestSeller")}
                            value={prodPromoLabel}
                            onChange={(e) => setProdPromoLabel(e.target.value)}
                          />
                        </div>
                        <Button type="submit" variant="gold" className="w-full">
                          <Sparkles className="h-4 w-4" aria-hidden="true" />
                          <span>
                            {editingProdId
                              ? tx("updateThisProduct")
                              : tx("addToTheMenu")}
                          </span>
                        </Button>
                      </form>
                    </CardContent>
                  </Card>

                  <Card>
                    <CardHeader>
                      <CardTitle className="text-base">{t("importCsv")}</CardTitle>
                      <CardDescription>
                        {tx("columnsSkuNamePriceCategoryIngredients")}
                      </CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-3">
                      <label className={cn(buttonVariants({ variant: "secondary" }), "w-full cursor-pointer")}>
                        <Upload className="h-4 w-4" aria-hidden="true" />
                        <span>{tx("importACsvCatalogueUtf8")}</span>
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
                            }, tx("csvImportDone"));
                          }}
                        />
                      </label>
                      {csvReport ? (
                        <div className="rounded-xl border border-border bg-muted/40 p-3 text-xs space-y-1">
                          <p className="font-mono">
                            {tx("created")} {csvReport.created_count} {tx("updated")} {csvReport.updated_count} {tx("errors")} {csvReport.error_count}
                          </p>
                          {csvReport.errors.map((eRow) => (
                            <p key={eRow.row_number} className="text-terracotta">
                              {tx("line")} {eRow.row_number} : {eRow.error}
                            </p>
                          ))}
                        </div>
                      ) : null}
                    </CardContent>
                  </Card>
                </div>

                <div className="lg:col-span-7 space-y-4">
                  {/* View Mode Switcher + Global Menu QR Action */}
                  <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-border bg-card/80 p-3">
                    <div className="flex items-center gap-1.5">
                      <Button
                        size="sm"
                        type="button"
                        variant={menuViewMode === "manage" ? "primary" : "ghost"}
                        onClick={() => setMenuViewMode("manage")}
                      >
                        <LayoutGrid className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>{tx("manageProducts")}{products.length})</span>
                      </Button>
                      <Button
                        size="sm"
                        type="button"
                        variant={menuViewMode === "preview" ? "gold" : "ghost"}
                        onClick={() => setMenuViewMode("preview")}
                      >
                        <BookOpen className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>{tx("menuPreview")}</span>
                      </Button>
                    </div>
                    {org ? (
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Button
                          size="sm"
                          type="button"
                          variant="secondary"
                          onClick={() =>
                            setTableQrPrint({
                              tableNumber: tx("generalMenu"),
                              zone: tx("digitalMenuOrdering"),
                              menuPath: `/${locale}/menu/${org.slug}`,
                            })
                          }
                        >
                          <QrCode className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>{tx("globalMenuQr")}</span>
                        </Button>
                        <Link
                          href={`/menu/${org.slug}`}
                          className={cn(buttonVariants({ variant: "editorial", size: "sm" }))}
                        >
                          <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>{tx("seeAsACustomer")}</span>
                        </Link>
                      </div>
                    ) : null}
                  </div>

                  {menuViewMode === "preview" ? (
                    <Card className="overflow-hidden border-brass/40 bg-gradient-to-b from-card via-card to-muted/20 shadow-lg">
                      <div className="border-b border-brass/30 bg-gradient-to-r from-espresso via-espresso/95 to-espresso/90 px-6 py-6 text-center text-cream">
                        {org?.logo_data_url ? (
                          /* eslint-disable-next-line @next/next/no-img-element */
                          <img
                            src={org.logo_data_url}
                            alt={org.name}
                            className="mx-auto mb-3 h-16 w-16 rounded-2xl border-2 border-brass/60 bg-white/95 object-cover shadow-md"
                          />
                        ) : null}
                        <p className="font-mono text-[10px] uppercase tracking-[0.28em] text-brass-soft">
                          {tx("theOfficialMenu")}
                        </p>
                        <h3 className="mt-1 font-editorial text-3xl font-semibold tracking-tight">
                          {org?.name ?? tx("yourCafe")}
                        </h3>
                        {org?.description ? (
                          <p className="mx-auto mt-1.5 max-w-md text-xs text-cream/75">
                            {org.description}
                          </p>
                        ) : null}
                      </div>
                      <CardContent className="space-y-6 p-6">
                        {(categories.length > 0
                          ? [
                              ...categories.map((c) => ({
                                id: c.id,
                                name: c.name,
                                description: c.description,
                                items: products.filter(
                                  (p) => p.category_id === c.id && p.is_available
                                ),
                              })),
                              {
                                id: "uncat",
                                name: tx("houseSelection"),
                                description: null,
                                items: products.filter((p) => !p.category_id && p.is_available),
                              },
                            ]
                          : [
                              {
                                id: "all",
                                name: tx("ourMenu"),
                                description: null,
                                items: products.filter((p) => p.is_available),
                              },
                            ]
                        )
                          .filter((sec) => sec.items.length > 0)
                          .map((sec) => (
                            <section key={sec.id} className="space-y-3">
                              <div className="border-b border-brass/30 pb-1.5">
                                <h4 className="font-editorial text-xl font-semibold text-foreground">
                                  {sec.name}
                                </h4>
                                {sec.description ? (
                                  <p className="text-xs italic text-muted-foreground">
                                    {sec.description}
                                  </p>
                                ) : null}
                              </div>
                              <div className="space-y-3">
                                {sec.items.map((p) => (
                                  <div key={p.id} className="space-y-1">
                                    <div className="flex items-baseline gap-2">
                                      <span className="font-semibold text-sm text-foreground">
                                        {p.name}
                                      </span>
                                      {p.promotion_label ? (
                                        <Badge variant="brass">{p.promotion_label}</Badge>
                                      ) : null}
                                      <span className="flex-1 border-b border-dotted border-border/80" />
                                      <span className="font-mono text-sm font-bold text-primary">
                                        {p.promotion_price ? (
                                          <>
                                            <span className="mr-1.5 text-xs font-normal text-muted-foreground line-through">
                                              {p.price}
                                            </span>
                                            {p.promotion_price} {p.currency}
                                          </>
                                        ) : (
                                          `${p.price} ${p.currency}`
                                        )}
                                      </span>
                                      <button
                                        type="button"
                                        title={tx("edit", { v0: p.name })}
                                        onClick={() => startEditProduct(p)}
                                        className="ml-1 rounded-md p-1 text-muted-foreground hover:bg-muted hover:text-foreground cursor-pointer"
                                      >
                                        <Edit3 className="h-3 w-3" />
                                      </button>
                                    </div>
                                    {p.description ? (
                                      <p className="text-xs text-muted-foreground">
                                        {p.description}
                                      </p>
                                    ) : null}
                                    {p.ingredients && p.ingredients.length > 0 ? (
                                      <p className="text-[11px] text-foreground/80">
                                        <span className="font-semibold text-brass">
                                          {tx("ingredients2")}
                                        </span>{" "}
                                        {p.ingredients.join(" · ")}
                                      </p>
                                    ) : null}
                                    {p.allergens.length > 0 ? (
                                      <p className="text-[10px] uppercase tracking-wider text-muted-foreground">
                                        {tx("allergens3")} {p.allergens.join(", ")}
                                      </p>
                                    ) : null}
                                  </div>
                                ))}
                              </div>
                            </section>
                          ))}
                        {products.filter((p) => p.is_available).length === 0 ? (
                          <p className="py-8 text-center text-sm text-muted-foreground">
                            {tx("addYourFirstProductsOnThe")}
                          </p>
                        ) : null}
                      </CardContent>
                    </Card>
                  ) : (
                    <div className="space-y-3">
                      {products.map((p) => (
                        <Card
                          key={p.id}
                          className={cn(
                            "p-4 flex flex-wrap items-start justify-between gap-3 transition-colors",
                            editingProdId === p.id && "border-primary ring-1 ring-primary/40"
                          )}
                        >
                          <div className="space-y-1.5 flex-1 min-w-[220px]">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-semibold text-foreground">{p.name}</span>
                              <span className="font-mono text-[11px] text-muted-foreground">
                                {p.sku}
                              </span>
                              {p.category_id && categoryNameMap.get(p.category_id) ? (
                                <Badge variant="outline">
                                  {categoryNameMap.get(p.category_id)}
                                </Badge>
                              ) : null}
                              {p.promotion_label ? (
                                <Badge variant="brass">{p.promotion_label}</Badge>
                              ) : null}
                            </div>
                            {p.description ? (
                              <p className="text-xs text-muted-foreground">{p.description}</p>
                            ) : null}
                            {p.ingredients && p.ingredients.length > 0 ? (
                              <p className="text-xs text-foreground/85">
                                <span className="font-semibold text-brass">{tx("ingredients2")}</span>{" "}
                                {p.ingredients.join(", ")}
                              </p>
                            ) : null}
                            <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                              {quickPriceId === p.id ? (
                                <form
                                  className="inline-flex items-center gap-1"
                                  onSubmit={(e) => {
                                    e.preventDefault();
                                    const num = Number(quickPriceVal);
                                    if (!Number.isFinite(num) || num < 0) return;
                                    void runAction(async () => {
                                      await updateProduct(p.id, { price: num });
                                      setQuickPriceId(null);
                                    }, tx("priceOfUpdated", { v0: p.name, v1: num.toFixed(2), v2: p.currency }));
                                  }}
                                >
                                  <input
                                    type="number"
                                    step="0.50"
                                    min="0"
                                    autoFocus
                                    value={quickPriceVal}
                                    onChange={(e) => setQuickPriceVal(e.target.value)}
                                    className="h-7 w-24 rounded-lg border border-primary bg-background px-2 font-mono text-xs"
                                  />
                                  <Button size="sm" type="submit" variant="primary" className="h-7 px-2">
                                    <Check className="h-3.5 w-3.5" />
                                  </Button>
                                  <Button
                                    size="sm"
                                    type="button"
                                    variant="ghost"
                                    className="h-7 px-1.5"
                                    onClick={() => setQuickPriceId(null)}
                                  >
                                    <X className="h-3.5 w-3.5" />
                                  </Button>
                                </form>
                              ) : (
                                <button
                                  type="button"
                                  title={tx("clickToChangeThePriceQuickly")}
                                  onClick={() => {
                                    setQuickPriceId(p.id);
                                    setQuickPriceVal(String(p.price));
                                  }}
                                  className="cursor-pointer"
                                >
                                  <Badge variant="brass" className="hover:opacity-85">
                                    {p.promotion_price
                                      ? tx("insteadOf", { v0: p.promotion_price, v1: p.currency, v2: p.price })
                                      : `${p.price} ${p.currency}`}{" "}
                                    ✎
                                  </Badge>
                                </button>
                              )}
                              {p.allergens.map((a) => (
                                <Badge key={a} variant="default">
                                  {a}
                                </Badge>
                              ))}
                            </div>
                          </div>
                          <div className="flex flex-wrap items-center gap-1.5">
                            <Button
                              size="sm"
                              type="button"
                              variant="secondary"
                              onClick={() => startEditProduct(p)}
                            >
                              <Edit3 className="h-3.5 w-3.5" aria-hidden="true" />
                              <span>{tx("edit2")}</span>
                            </Button>
                            <Button
                              size="sm"
                              type="button"
                              variant={p.is_available ? "secondary" : "primary"}
                              onClick={() =>
                                void runAction(
                                  () =>
                                    toggleProductAvailability(p.id, !p.is_available).then(
                                      () => {}
                                    ),
                                  tx("availabilityUpdated")
                                )
                              }
                            >
                              {p.is_available ? tx("available") : tx("unavailable")}
                            </Button>
                            <Button
                              size="sm"
                              type="button"
                              variant="ghost"
                              aria-label={tx("delete", { v0: p.name })}
                              onClick={() => {
                                if (
                                  !window.confirm(
                                    tx("permanentlyDeleteFromTheMenu", { v0: p.name })
                                  )
                                ) {
                                  return;
                                }
                                void runAction(async () => {
                                  const res = await deleteProduct(p.id);
                                  if (editingProdId === p.id) resetProductForm();
                                  setMsg(res.message);
                                });
                              }}
                            >
                              <Trash2 className="h-3.5 w-3.5 text-terracotta" aria-hidden="true" />
                            </Button>
                          </div>
                        </Card>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ) : null}

            {/* TAB 2: LIVE ORDERS QUEUE (QR + POS + DELAY ALERTS) */}
            {tab === "orders" ? (
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {visionLive ? (
                  <Card className="md:col-span-2 border-brass/35 bg-card/85">
                    <CardContent className="flex flex-wrap items-center justify-between gap-3 py-3.5 text-xs">
                      <div className="flex items-center gap-2 font-semibold text-foreground">
                        <Camera className="h-4 w-4 text-brass" aria-hidden="true" />
                        <span>{tx("aiCameraTrackingLiveCounterOrders")}</span>
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge variant="brass">
                          {tx("counter2")} {visionLive.live_camera_fusion.clients_at_counter_now} {tx("customerS")}
                        </Badge>
                        <Badge variant="sage">
                          {tx("ordersReady")} {visionLive.live_camera_fusion.drinks_on_counter_now}
                        </Badge>
                        <Badge variant="outline">
                          {tx("drinksInTheRoom")} {visionLive.live_camera_fusion.drinks_in_room_now}
                        </Badge>
                        <Badge variant="outline">
                          {tx("staffOnPost")} {visionLive.live_camera_fusion.staff_at_counter_now}
                        </Badge>
                      </div>
                    </CardContent>
                  </Card>
                ) : null}
                {canImportPosSales ? (
                  <div className="md:col-span-2">
                    <PosSalesImport branches={branches} onImported={triggerRefresh} />
                  </div>
                ) : null}
                <div className="md:col-span-2 flex flex-wrap items-center gap-2">
                  {(
                    [
                      ["all", tx("all", { v0: orders.length })],
                      [
                        "active",
                        tx("inProgress", { v0: orders.filter((o) => !["completed", "cancelled"].includes(o.status)).length }),
                      ],
                      [
                        "qr",
                        tx("qrOrders2", { v0: orders.filter((o) => o.source === "qr_menu").length }),
                      ],
                      [
                        "delayed",
                        tx("late12Min", { v0: orders.filter((o) => !["served", "completed", "cancelled"].includes(o.status) && Math.floor((nowTickMs - new Date(o.created_at).getTime()) / 60000) >= 12).length }),
                      ],
                    ] as const
                  ).map(([key, label]) => (
                    <Button
                      key={key}
                      size="sm"
                      type="button"
                      variant={orderFilter === key ? "primary" : "secondary"}
                      onClick={() => setOrderFilter(key)}
                    >
                      {label}
                    </Button>
                  ))}
                </div>
                {orders
                  .filter((ord) => {
                    const wMin = Math.max(
                      0,
                      Math.floor((nowTickMs - new Date(ord.created_at).getTime()) / 60000)
                    );
                    const isActive = !["completed", "cancelled"].includes(ord.status);
                    const isDelayed =
                      !["served", "completed", "cancelled"].includes(ord.status) && wMin >= 12;
                    if (orderFilter === "active") return isActive;
                    if (orderFilter === "qr") return ord.source === "qr_menu";
                    if (orderFilter === "delayed") return isDelayed;
                    return true;
                  })
                  .map((ord) => {
                    const nextStatus = NEXT_ORDER_STATUS[ord.status] ?? null;
                    const waitMin = Math.max(
                      0,
                      Math.floor((nowTickMs - new Date(ord.created_at).getTime()) / 60000)
                    );
                    const isDelayed =
                      !["served", "completed", "cancelled"].includes(ord.status) && waitMin >= 12;
                    const matchedLive = visionLive?.counter_orders_live.find(
                      (c) => c.order_id === ord.id
                    );
                    const targetServer = resolveOrderServer(ord, matchedLive);
                    const isBusy = busyOrderId === ord.id;
                    const hasLoyaltyTag =
                      (ord.customer_notes ?? "").includes("[Fidélité") ||
                      (ord.customer_notes ?? "").includes(tx("loyalty"));
                    return (
                      <Card
                        key={ord.id}
                        className={cn(
                          isDelayed && "border-terracotta/70 ring-1 ring-terracotta/40"
                        )}
                      >
                        <CardHeader className="pb-2">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex flex-wrap items-center gap-2">
                              <CardTitle className="font-mono text-sm">
                                {ord.order_number}
                              </CardTitle>
                              {ord.table_number ? (
                                <Badge variant="brass">{tx("table")} {ord.table_number}</Badge>
                              ) : (
                                <Badge variant="outline">{tx("counter3")}</Badge>
                              )}
                              {ord.source === "qr_menu" ? (
                                <Badge variant="sage">{tx("customerQr")}</Badge>
                              ) : null}
                              {hasLoyaltyTag ? (
                                <Badge variant="brass">{tx("loyaltyMember")}</Badge>
                              ) : null}
                            </div>
                            <div className="flex flex-wrap items-center gap-1.5">
                              {isDelayed ? (
                                <Badge variant="terracotta" className="animate-pulse">
                                  <AlertTriangle className="mr-1 h-3 w-3" />
                                  {tx("late2")} {waitMin} {tx("min4")}
                                </Badge>
                              ) : !["completed", "cancelled"].includes(ord.status) ? (
                                <Badge variant="outline">
                                  <Clock className="mr-1 h-3 w-3" />
                                  {waitMin} {tx("min4")}
                                </Badge>
                              ) : null}
                              <Badge variant="brass">
                                {labelText(tx, ORDER_STATUS_LABELS[ord.status] ?? ord.status)}
                              </Badge>
                              <Badge variant={ord.payment_status === "paid" ? "sage" : "default"}>
                                {ord.payment_status === "paid"
                                  ? tx("paid")
                                  : ord.payment_status === "refunded"
                                    ? tx("refunded")
                                    : tx("toCollect")}
                              </Badge>
                            </div>
                          </div>
                          <CardDescription>
                            {ord.source === "qr_menu"
                              ? ord.table_number
                                ? `${tx("tableQrOrder")} · ${ord.table_number} (${targetServer.zoneLabel})`
                                : `${tx("tableQrOrder")} · ${tx("counter3")}`
                              : ord.source === "pos_import"
                                ? tx("posImport")
                                : tx("counterPos2")}
                            {ord.customer_name ? ` · ${ord.customer_name}` : ""}
                          </CardDescription>
                        </CardHeader>
                        <CardContent className="space-y-3 text-xs">
                          <ul className="space-y-1">
                            {ord.items.map((it) => (
                              <li key={it.id} className="flex justify-between">
                                <span>
                                  {it.quantity}× {it.product_name_snapshot}
                                  {[it.selected_variant, ...(it.selected_options ?? [])]
                                    .filter(Boolean)
                                    .map((choice) => ` · ${choice}`)}
                                </span>
                                <span className="font-mono">
                                  {it.line_total} {ord.currency}
                                </span>
                              </li>
                            ))}
                          </ul>
                          {ord.customer_notes ? (
                            <p className="rounded-lg border border-border/70 bg-muted/40 px-2.5 py-1.5 text-[11px] text-muted-foreground">
                              {tx("note")} {ord.customer_notes}
                            </p>
                          ) : null}
                          <div className="flex items-center justify-between border-t border-border pt-2 font-mono text-sm font-semibold">
                            <span>{tx("totalInclTax")}</span>
                            <span>
                              {ord.total_amount} {ord.currency}
                            </span>
                          </div>

                          {/* Smart Server Routing Strip */}
                          {!["served", "completed", "cancelled"].includes(ord.status) ? (
                            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border/80 bg-muted/25 px-3 py-2 text-[11px]">
                              <div className="flex flex-wrap items-center gap-1.5 text-muted-foreground">
                                <BellRing className="h-3.5 w-3.5 text-brass shrink-0" />
                                {ord.table_number ? (
                                  <span>
                                    {tx("autoRouteZone")}{" "}
                                    <strong className="text-foreground">
                                      {presetText(tx, targetServer.zoneLabel)}
                                    </strong>{" "}
                                    :{" "}
                                    <strong className="text-foreground">
                                      {targetServer.name ?? tx("managerFallback")}
                                    </strong>
                                  </span>
                                ) : (
                                  <span>{tx("waiterToAlert")}</span>
                                )}
                              </div>
                              {activeEmployees.length > 0 ? (
                                <select
                                  aria-label={tx("chooseWaiterAria")}
                                  value={orderServerPick[ord.id] ?? targetServer.empId ?? ""}
                                  onChange={(e) =>
                                    setOrderServerPick((prev) => ({
                                      ...prev,
                                      [ord.id]: e.target.value,
                                    }))
                                  }
                                  className="h-7 rounded-lg border border-border bg-background px-2 text-[11px] text-foreground"
                                >
                                  {activeEmployees.map((emp) => {
                                    const s = (emp.schedule ?? {}) as Record<string, unknown>;
                                    const hasTg = Boolean(
                                      s.telegram_chat_id || s.telegram_username || emp.phone_number
                                    );
                                    return (
                                      <option key={emp.id} value={emp.id}>
                                        {emp.full_name} · {presetText(tx, getEmployeeZone(emp))}
                                        {hasTg ? " (Telegram)" : ""}
                                      </option>
                                    );
                                  })}
                                </select>
                              ) : (
                                <Link
                                  href="/employees"
                                  className="text-primary underline-offset-2 hover:underline"
                                >
                                  {tx("addYourWaiters")}
                                </Link>
                              )}
                            </div>
                          ) : null}

                          <div className="flex flex-wrap items-center gap-2">
                            {nextStatus ? (
                              <Button
                                size="sm"
                                type="button"
                                variant="primary"
                                disabled={isBusy}
                                onClick={async () => {
                                  setBusyOrderId(ord.id);
                                  try {
                                    await runAction(async () => {
                                      const updated = await updateOrderStatus(ord.id, nextStatus);
                                      setOrders((prev) =>
                                        prev.map((o) => (o.id === ord.id ? updated : o))
                                      );
                                    }, tx("orderMovedTo", { v0: labelText(tx, ORDER_STATUS_LABELS[nextStatus] ?? nextStatus) }));
                                  } finally {
                                    setBusyOrderId(null);
                                  }
                                }}
                              >
                                {isBusy
                                  ? "..."
                                  : `${tx("moveTo")} ${labelText(tx, ORDER_STATUS_LABELS[nextStatus] ?? nextStatus)}`}
                              </Button>
                            ) : null}
                            {ord.payment_status === "unpaid" && ord.status !== "cancelled" ? (
                              <Button
                                size="sm"
                                type="button"
                                variant="secondary"
                                disabled={isBusy}
                                onClick={async () => {
                                  setBusyOrderId(ord.id);
                                  try {
                                    await runAction(async () => {
                                      const updated = await updateOrderStatus(
                                        ord.id,
                                        ord.status,
                                        "paid"
                                      );
                                      setOrders((prev) =>
                                        prev.map((o) => (o.id === ord.id ? updated : o))
                                      );
                                    }, tx("orderMarkedAsPaid"));
                                  } finally {
                                    setBusyOrderId(null);
                                  }
                                }}
                              >
                                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                                <span>{tx("takePayment")}</span>
                              </Button>
                            ) : null}
                            {!["served", "completed", "cancelled"].includes(ord.status) ? (
                              <>
                                <Button
                                  size="sm"
                                  type="button"
                                  variant={isDelayed ? "destructive" : "secondary"}
                                  disabled={isBusy}
                                  onClick={async () => {
                                    setBusyOrderId(ord.id);
                                    try {
                                      await runAction(async () => {
                                        const empRec = activeEmployees.find(
                                          (e) => e.id === targetServer.empId
                                        );
                                        const empSched = (empRec?.schedule ?? {}) as Record<
                                          string,
                                          unknown
                                        >;
                                        const res = await dispatchVisionDelayAlert({
                                          table_number: ord.table_number ?? null,
                                          order_number: ord.order_number,
                                          wait_minutes: waitMin,
                                          server_name: targetServer.name,
                                          server_phone: targetServer.phone,
                                          server_telegram_username:
                                            typeof empSched.telegram_username === "string"
                                              ? empSched.telegram_username
                                              : null,
                                          server_telegram_chat_id:
                                            typeof empSched.telegram_chat_id === "string" ||
                                            typeof empSched.telegram_chat_id === "number"
                                              ? String(empSched.telegram_chat_id)
                                              : null,
                                        });
                                        setLastTelegramUrl(res.telegram_url ?? null);
                                        setMsg(
                                          res.telegram_api_sent
                                            ? `${tx("telegramBotPushConfirmed")} ${res.alert_message_fr}`
                                            : res.alert_message_fr
                                        );
                                      });
                                    } finally {
                                      setBusyOrderId(null);
                                    }
                                  }}
                                >
                                  <BellRing className="h-3.5 w-3.5" aria-hidden="true" />
                                  <span>
                                    {targetServer.name
                                      ? `${tx("alertWaiter")} (${targetServer.name.split(" ")[0]})`
                                      : tx("alertWaiter")}
                                  </span>
                                </Button>
                                {confirmCancelOrderId === ord.id ? (
                                  <div className="inline-flex items-center gap-1 rounded-xl border border-terracotta/50 bg-terracotta/10 px-2 py-1">
                                    <Button
                                      size="sm"
                                      type="button"
                                      variant="destructive"
                                      disabled={isBusy}
                                      onClick={async () => {
                                        setBusyOrderId(ord.id);
                                        setConfirmCancelOrderId(null);
                                        try {
                                          await runAction(async () => {
                                            const updated = await updateOrderStatus(
                                              ord.id,
                                              "cancelled"
                                            );
                                            setOrders((prev) =>
                                              prev.map((o) => (o.id === ord.id ? updated : o))
                                            );
                                          }, tx("orderCancelled", { v0: ord.order_number }));
                                        } finally {
                                          setBusyOrderId(null);
                                        }
                                      }}
                                    >
                                      {tx("confirmCancel")}
                                    </Button>
                                    <Button
                                      size="sm"
                                      type="button"
                                      variant="ghost"
                                      onClick={() => setConfirmCancelOrderId(null)}
                                    >
                                      {tx("noBtn")}
                                    </Button>
                                  </div>
                                ) : (
                                  <Button
                                    size="sm"
                                    type="button"
                                    variant="ghost"
                                    disabled={isBusy}
                                    onClick={() => setConfirmCancelOrderId(ord.id)}
                                  >
                                    <X className="h-3.5 w-3.5 text-terracotta" aria-hidden="true" />
                                    <span className="text-terracotta">{tx("cancel")}</span>
                                  </Button>
                                )}
                              </>
                            ) : null}
                          </div>
                        </CardContent>
                      </Card>
                    );
                  })}
              </div>
            ) : null}

            {/* TAB 3: INTERACTIVE AI 2D FLOOR PLAN, TABLES & QR CODES */}
            {tab === "tablesQr" ? (
              <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
                {/* Automated AI Floorplan Generator Banner */}
                <Card className="lg:col-span-12 border-brass/45 bg-gradient-to-br from-card via-card to-brass/5">
                  <CardHeader className="pb-3">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <CardTitle className="flex items-center gap-2 text-base">
                          <Wand2 className="h-4 w-4 text-brass" aria-hidden="true" />
                          <span>{tx("n2dPlanMadeByAiCounter")}</span>
                        </CardTitle>
                        <CardDescription>
                          {tx("importAPhotoOfYourRoom")}
                        </CardDescription>
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        {cameras.length > 0 ? (
                          <>
                            <select
                              value={floorplanCamId || cameras[0]?.id || ""}
                              onChange={(e) => setFloorplanCamId(e.target.value)}
                              className="h-9 rounded-xl border border-border bg-background px-3 text-xs"
                            >
                              {cameras.map((cam) => (
                                <option key={cam.id} value={cam.id}>
                                  {tx("camera2")} {cam.name}
                                </option>
                              ))}
                            </select>
                            <label
                              className={cn(
                                buttonVariants({ variant: "gold", size: "sm" }),
                                "cursor-pointer",
                                floorplanRunning && "pointer-events-none opacity-60"
                              )}
                            >
                              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                              <span>
                                {floorplanRunning
                                  ? tx("aiMappingInProgress")
                                  : tx("mapFromAPhotoWithAi")}
                              </span>
                              <input
                                type="file"
                                accept="image/*"
                                className="hidden"
                                onChange={(e) => {
                                  const f = e.target.files?.[0];
                                  if (f) void handleAiFloorplanPhoto(f);
                                  e.target.value = "";
                                }}
                              />
                            </label>
                          </>
                        ) : (
                          <Link
                            href="/vision"
                            className={cn(buttonVariants({ variant: "gold", size: "sm" }))}
                          >
                            <Camera className="h-3.5 w-3.5" aria-hidden="true" />
                            <span>{tx("turnOnAnAiCamera")}</span>
                          </Link>
                        )}
                      </div>
                    </div>
                  </CardHeader>
                  <CardContent>
                    <CafeFloorplanMap
                      tables={floorplanNodes}
                      counterPolygon={counterPolygonFromCam}
                      counterOrdersCount={visionLive?.active_counter_orders_count ?? 0}
                      drinksOnCounterCount={
                        visionLive?.live_camera_fusion.drinks_on_counter_now ?? 0
                      }
                      layoutSummary={floorplanResult?.layout_summary_fr ?? null}
                      onStatusChange={(tableId, nextSt) =>
                        void runAction(
                          () => updateTableStatus(tableId, nextSt).then(() => {}),
                          tx("tableStatusUpdated", { v0: tx(TABLE_STATUS_LABELS[nextSt]) })
                        )
                      }
                      onMoveTable={(tableId, posX, posY) => {
                        setTables((prev) =>
                          prev.map((tItem) =>
                            tItem.id === tableId ? { ...tItem, pos_x: posX, pos_y: posY } : tItem
                          )
                        );
                        void runAction(
                          () => updateTable(tableId, { pos_x: posX, pos_y: posY }).then(() => {}),
                          tx("tablePositionSaved")
                        );
                      }}
                      onOpenQr={(node) => openTableQrModal(node.id, node.tableNumber, node.zone)}
                      onAlertDelay={(node) =>
                        void runAction(async () => {
                          const res = await dispatchVisionDelayAlert({
                            table_number: node.tableNumber,
                            order_number: node.activeOrderNumber ?? null,
                            wait_minutes: node.waitMinutes ?? 12,
                            server_name: node.assignedServerName ?? null,
                            server_phone: node.assignedServerPhone ?? null,
                          });
                          setLastTelegramUrl(res.telegram_url ?? null);
                          setMsg(
                            res.telegram_api_sent
                              ? `${tx("telegramBotPushConfirmed")} ${res.alert_message_fr}`
                              : res.alert_message_fr
                          );
                        })
                      }
                    />
                  </CardContent>
                </Card>

                <div className="lg:col-span-5 space-y-4">
                  <Card>
                    <CardHeader>
                      <CardTitle className="flex items-center justify-between gap-2 text-base">
                        <span>
                          {editingTableId ? tx("editTable") : tx("addATableManually")}
                        </span>
                        {editingTableId ? (
                          <Button
                            size="sm"
                            variant="ghost"
                            type="button"
                            onClick={() => {
                              setEditingTableId(null);
                              setTableNum("");
                              setTableCap("4");
                              setTableZone("Salle Principale");
                              setTablePosX(280);
                              setTablePosY(420);
                              setTableNotes("");
                            }}
                          >
                            {tx("cancel")}
                          </Button>
                        ) : null}
                      </CardTitle>
                      <CardDescription>
                        {tx("aPrintableQrCodeIsCreated")}
                      </CardDescription>
                    </CardHeader>
                    <CardContent>
                      <form
                        className="space-y-3.5"
                        onSubmit={(e) => {
                          e.preventDefault();
                          if (!primaryBranchId) return;
                          void runAction(async () => {
                            if (editingTableId) {
                              await updateTable(editingTableId, {
                                table_number: tableNum.trim(),
                                capacity: Number(tableCap) || 2,
                                zone: tableZone.trim() || "Salle Principale",
                                pos_x: tablePosX,
                                pos_y: tablePosY,
                                notes: tableNotes.trim() || null,
                              });
                              setEditingTableId(null);
                            } else {
                              await createTable({
                                branch_id: primaryBranchId,
                                table_number: tableNum.trim(),
                                capacity: Number(tableCap) || 2,
                                zone: tableZone.trim() || "Salle Principale",
                                pos_x: tablePosX,
                                pos_y: tablePosY,
                                notes: tableNotes.trim() || null,
                              });
                            }
                            setTableNum("");
                            setTableNotes("");
                            const nextIdx = tables.length + 1;
                            setTablePosX(180 + ((nextIdx % 4) * 210));
                            setTablePosY(300 + (Math.floor(nextIdx / 4) % 3) * 200);
                          }, editingTableId ? tx("tableUpdated") : tx("tableAddedToThePlanWith"));
                        }}
                      >
                        <div className="grid grid-cols-2 gap-2.5">
                          <Input
                            label={tx("tableNo")}
                            required
                            placeholder="T-01"
                            value={tableNum}
                            onChange={(e) => setTableNum(e.target.value)}
                          />
                          <Input
                            label={tx("seats2")}
                            type="number"
                            min={1}
                            max={24}
                            value={tableCap}
                            onChange={(e) => setTableCap(e.target.value)}
                          />
                        </div>

                        <div className="space-y-1.5">
                          <Input
                            label={tx("serviceAreaLinked")}
                            value={tableZone}
                            onChange={(e) => setTableZone(e.target.value)}
                            placeholder={presetText(tx, "Salle Principale")}
                          />
                          <div className="flex flex-wrap gap-1.5">
                            {TABLE_ZONE_PRESETS.map((z) => (
                              <button
                                key={z}
                                type="button"
                                onClick={() => setTableZone(z)}
                                className={cn(
                                  "rounded-full border px-2.5 py-0.5 text-[11px] font-medium cursor-pointer transition-colors",
                                  tableZone === z
                                    ? "border-primary bg-primary/15 text-foreground"
                                    : "border-border text-muted-foreground hover:border-brass/60 hover:text-foreground"
                                )}
                              >
                                {presetText(tx, z)}
                              </button>
                            ))}
                          </div>
                        </div>

                        {/* Interactive Mini Floorplan Position Picker */}
                        <div className="space-y-1.5">
                          <div className="flex items-center justify-between text-xs">
                            <span className="font-medium text-foreground">
                              {tx("cafePlacementClick")}
                            </span>
                            <span className="font-mono text-[11px] text-muted-foreground">
                              X {Math.round(tablePosX / 10)}% · Y {Math.round(tablePosY / 10)}%
                            </span>
                          </div>
                          <div
                            role="button"
                            tabIndex={0}
                            aria-label={tx("cafePlacementClick")}
                            onClick={(e) => {
                              const rect = e.currentTarget.getBoundingClientRect();
                              const rx = Math.max(
                                80,
                                Math.min(920, Math.round(((e.clientX - rect.left) / rect.width) * 1000))
                              );
                              const ry = Math.max(
                                200,
                                Math.min(900, Math.round(((e.clientY - rect.top) / rect.height) * 1000))
                              );
                              setTablePosX(rx);
                              setTablePosY(ry);
                            }}
                            onKeyDown={(e) => {
                              if (e.key === "Enter" || e.key === " ") {
                                e.preventDefault();
                                setTablePosX(500);
                                setTablePosY(520);
                              }
                            }}
                            className="relative h-36 w-full cursor-crosshair overflow-hidden rounded-xl border border-border bg-gradient-to-b from-muted/30 to-background"
                            style={{
                              backgroundImage:
                                "radial-gradient(circle, rgba(197,155,88,0.16) 1px, transparent 1px)",
                              backgroundSize: "16px 16px",
                            }}
                          >
                            <div className="pointer-events-none absolute inset-x-3 top-2 flex items-center justify-center rounded-lg border border-dashed border-brass/50 bg-brass/10 py-1 text-[10px] font-mono font-semibold uppercase tracking-widest text-brass">
                              {tx("barCounterLabel")}
                            </div>
                            {tables
                              .filter((tb) => tb.id !== editingTableId)
                              .map((tb) => (
                                <span
                                  key={tb.id}
                                  style={{
                                    left: `${Math.max(8, Math.min(92, tb.pos_x / 10))}%`,
                                    top: `${Math.max(24, Math.min(88, tb.pos_y / 10))}%`,
                                  }}
                                  className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 rounded border border-border/80 bg-card/80 px-1.5 py-0.5 font-mono text-[9px] text-muted-foreground"
                                >
                                  {tb.table_number}
                                </span>
                              ))}
                            <span
                              style={{
                                left: `${Math.max(8, Math.min(92, tablePosX / 10))}%`,
                                top: `${Math.max(24, Math.min(88, tablePosY / 10))}%`,
                              }}
                              className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 rounded-lg border-2 border-primary bg-primary px-2 py-0.5 font-mono text-[10px] font-bold text-primary-foreground shadow-md"
                            >
                              {tableNum.trim() || tx("newTableShort")}
                            </span>
                            <span className="pointer-events-none absolute bottom-1.5 left-2.5 text-[9px] font-mono uppercase tracking-wider text-muted-foreground">
                              {tx("entrance")}
                            </span>
                          </div>
                        </div>

                        <Input
                          label={tx("cameraLandmarkNotes")}
                          placeholder={tx("cameraLandmarkPh")}
                          value={tableNotes}
                          onChange={(e) => setTableNotes(e.target.value)}
                        />

                        <Button type="submit" variant="primary" className="w-full">
                          {editingTableId ? tx("saveTable") : tx("createTableAutomaticQr")}
                        </Button>
                      </form>
                    </CardContent>
                  </Card>

                  <Card>
                    <CardHeader>
                      <CardTitle className="flex items-center gap-2 text-base">
                        <QrCode className="h-4 w-4 text-brass" aria-hidden="true" />
                        <span>{tx("allSignedQrCodesA4Sheet")}</span>
                      </CardTitle>
                      <CardDescription>
                        {tx("createEverySignedQrCodeFor")}
                      </CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-2.5">
                      <Button
                        type="button"
                        variant="gold"
                        className="w-full"
                        disabled={!primaryBranchId}
                        onClick={() => {
                          if (!primaryBranchId) return;
                          void runAction(async () => {
                            const res = await batchGenerateQrCodes({
                              branch_id: primaryBranchId,
                              include_takeaway: true,
                              regenerate_existing: false,
                            });
                            setMsg(
                              tx("qrCodesReadyCreatedAlreadyThere", { v0: res.created_count, v1: res.skipped_count })
                            );
                          });
                        }}
                      >
                        <Sparkles className="h-4 w-4" aria-hidden="true" />
                        <span>{tx("createAllQrCodes")}{tables.length} {tx("tables")}</span>
                      </Button>
                      <Button
                        type="button"
                        variant="secondary"
                        className="w-full"
                        disabled={qrCodes.filter((q) => q.is_active).length === 0 && tables.length === 0}
                        onClick={() => setBatchQrPrintOpen(true)}
                      >
                        <Printer className="h-4 w-4" aria-hidden="true" />
                        <span>
                          {tx("printA4QrSheet")}{qrCodes.filter((q) => q.is_active).length || tables.length})
                        </span>
                      </Button>
                    </CardContent>
                  </Card>

                  <Card>
                    <CardHeader>
                      <CardTitle className="text-base">{tx("createAnExtraQrCode")}</CardTitle>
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
                          }, tx("signedQrCodeCreated"));
                        }}
                      >
                        <Input
                          label={tx("qrLabel")}
                          required
                          placeholder={tx("terraceTable1TakeawayCounter")}
                          value={qrLabel}
                          onChange={(e) => setQrLabel(e.target.value)}
                        />
                        <div className="grid grid-cols-2 gap-2.5">
                          <select
                            value={qrTableId}
                            onChange={(e) => setQrTableId(e.target.value)}
                            className="h-11 rounded-xl border border-border bg-background px-3 text-sm"
                          >
                            <option value="">{tx("generalMenuNoTable")}</option>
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
                            <option value="dine_in">{tx("eatIn")}</option>
                            <option value="takeaway">{tx("takeaway")}</option>
                            <option value="delivery">{tx("delivery2")}</option>
                          </select>
                        </div>
                        <Button type="submit" variant="gold" className="w-full">
                          {tx("createQrCode")}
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
                              {tx("table")} {tb.table_number} · {tb.capacity} {tx("seats")}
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
                            {tx(TABLE_STATUS_LABELS[tb.status])}
                          </Badge>
                        </div>
                        <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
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
                                {tx(TABLE_STATUS_LABELS[st])}
                              </button>
                            ))}
                          </div>
                          <div className="flex items-center gap-1">
                            <Button
                              size="sm"
                              variant="ghost"
                              type="button"
                              aria-label={tx("editTable2", { v0: tb.table_number })}
                              onClick={() => {
                                setEditingTableId(tb.id);
                                setTableNum(tb.table_number);
                                setTableCap(String(tb.capacity));
                                setTableZone(tb.zone);
                                setTablePosX(tb.pos_x);
                                setTablePosY(tb.pos_y);
                                setTableNotes(tb.notes ?? "");
                              }}
                            >
                              <Edit3 className="h-3.5 w-3.5" aria-hidden="true" />
                            </Button>
                            {org ? (
                              <Button
                                size="sm"
                                variant="secondary"
                                type="button"
                                onClick={() => openTableQrModal(tb.id, tb.table_number, tb.zone)}
                              >
                                <Printer className="h-3.5 w-3.5" aria-hidden="true" />
                                <span>{t("printQr")}</span>
                              </Button>
                            ) : null}
                            <Button
                              size="sm"
                              variant="ghost"
                              type="button"
                              aria-label={tx("deleteTable", { v0: tb.table_number })}
                              onClick={() => {
                                if (
                                  !window.confirm(
                                    tx("deleteTableAndItsQrCodes", { v0: tb.table_number })
                                  )
                                ) {
                                  return;
                                }
                                void runAction(async () => {
                                  const res = await deleteTable(tb.id);
                                  if (editingTableId === tb.id) {
                                    setEditingTableId(null);
                                    setTableNum("");
                                  }
                                  setMsg(res.message);
                                });
                              }}
                            >
                              <Trash2 className="h-3.5 w-3.5 text-terracotta" aria-hidden="true" />
                            </Button>
                          </div>
                        </div>
                      </Card>
                    ))}
                  </div>

                  {qrCodes.length > 0 && org ? (
                    <Card>
                      <CardHeader>
                        <CardTitle className="text-base">{tx("activeQrLinksScanStatistics")}</CardTitle>
                      </CardHeader>
                      <CardContent className="space-y-2.5">
                        {qrCodes.map((qr) => (
                          <div
                            key={qr.id}
                            className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-background p-3 text-xs"
                          >
                            <div className="space-y-0.5">
                              <p className="font-semibold">
                                {qr.label} ({qr.order_mode}{tx("scans")} {qr.scan_count}
                              </p>
                              <a
                                href={`/${locale}/menu/${org.slug}?qr=${encodeURIComponent(qr.public_code)}`}
                                className="font-mono text-primary hover:underline"
                              >
                                /{locale}/menu/{org.slug}?qr={qr.public_code.slice(0, 12)}…
                              </a>
                            </div>
                            <div className="flex items-center gap-1.5">
                              <Button
                                size="sm"
                                type="button"
                                variant={qr.is_active ? "secondary" : "primary"}
                                onClick={() =>
                                  void runAction(() =>
                                    toggleQrCodeActive(qr.id, !qr.is_active).then(() => {})
                                  )
                                }
                              >
                                {qr.is_active ? tx("active") : tx("off")}
                              </Button>
                              <Button
                                size="sm"
                                type="button"
                                variant="ghost"
                                aria-label={tx("deleteQr", { v0: qr.label })}
                                onClick={() => {
                                  if (
                                    !window.confirm(tx("deleteTheQrCode", { v0: qr.label }))
                                  ) {
                                    return;
                                  }
                                  void runAction(async () => {
                                    const res = await deleteQrCode(qr.id);
                                    setMsg(res.message);
                                  });
                                }}
                              >
                                <Trash2 className="h-3.5 w-3.5 text-terracotta" aria-hidden="true" />
                              </Button>
                            </div>
                          </div>
                        ))}
                      </CardContent>
                    </Card>
                  ) : null}
                </div>
              </div>
            ) : null}

            {/* TAB 4: PRO RESERVATIONS, TABLE ASSIGNMENT, WAITLIST & LATE ALERTS */}
            {tab === "reservations" ? (
              <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
                <Card className="lg:col-span-5">
                  <CardHeader>
                    <CardTitle className="flex items-center justify-between gap-2 text-base">
                      <span>
                        {editingResId
                          ? tx("editBooking")
                          : tx("newBookingWaitingList")}
                      </span>
                      {editingResId ? (
                        <Button
                          size="sm"
                          variant="ghost"
                          type="button"
                          onClick={() => {
                            setEditingResId(null);
                            setResName("");
                            setResPhone("");
                            setResParty("2");
                            setResTableId("");
                            setResNotes("");
                            setResWaitlist(false);
                          }}
                        >
                          {tx("cancel")}
                        </Button>
                      ) : null}
                    </CardTitle>
                    <CardDescription>
                      {tx("chooseTheTimeTheTableAnd")}
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <form
                      className="space-y-3"
                      onSubmit={(e) => {
                        e.preventDefault();
                        if (!primaryBranchId) return;
                        const isoSlot = resSlot
                          ? new Date(resSlot).toISOString()
                          : new Date(Date.now() + 3600_000).toISOString();
                        void runAction(async () => {
                          if (editingResId) {
                            await updateReservationStatus(editingResId, {
                              customer_name: resName,
                              customer_phone: resPhone.trim() || null,
                              party_size: Number(resParty) || 2,
                              reserved_for: isoSlot,
                              table_id: resTableId || null,
                              is_waitlist: resWaitlist,
                              special_requests: resNotes.trim() || null,
                            });
                            setEditingResId(null);
                          } else {
                            await createReservation({
                              branch_id: primaryBranchId,
                              table_id: resTableId || null,
                              customer_name: resName,
                              customer_phone: resPhone || undefined,
                              party_size: Number(resParty) || 2,
                              reserved_for: isoSlot,
                              is_waitlist: resWaitlist,
                              special_requests: resNotes.trim() || undefined,
                            });
                          }
                          setResName("");
                          setResPhone("");
                          setResNotes("");
                          setResTableId("");
                        }, editingResId ? tx("bookingUpdated") : resWaitlist ? tx("customerAddedToTheWaitingList") : tx("bookingConfirmed"));
                      }}
                    >
                      <Input
                        label={tx("customerName")}
                        required
                        placeholder="Salma Benali"
                        value={resName}
                        onChange={(e) => setResName(e.target.value)}
                      />
                      <div className="grid grid-cols-2 gap-2.5">
                        <Input
                          label={tx("phoneWhatsapp")}
                          placeholder="06..."
                          value={resPhone}
                          onChange={(e) => setResPhone(e.target.value)}
                        />
                        <Input
                          label={tx("guests")}
                          type="number"
                          min={1}
                          max={30}
                          value={resParty}
                          onChange={(e) => setResParty(e.target.value)}
                        />
                      </div>
                      <div className="grid grid-cols-2 gap-2.5">
                        <Input
                          label={tx("dateTime")}
                          type="datetime-local"
                          required
                          value={resSlot}
                          onChange={(e) => setResSlot(e.target.value)}
                        />
                        <div>
                          <label className="mb-1.5 block text-xs font-medium text-muted-foreground">
                            {tx("assignedTable")}
                          </label>
                          <select
                            value={resTableId}
                            onChange={(e) => setResTableId(e.target.value)}
                            className="h-11 w-full rounded-xl border border-border bg-background px-3 text-sm"
                          >
                            <option value="">{tx("anyTable")}</option>
                            {tables.map((tb) => (
                              <option key={tb.id} value={tb.id}>
                                {tx("table")} {tb.table_number} ({tb.capacity}p · {tb.zone})
                              </option>
                            ))}
                          </select>
                        </div>
                      </div>
                      <Input
                        label={tx("specialRequestsOptional")}
                        placeholder={tx("quietTerraceHighChairBirthday")}
                        value={resNotes}
                        onChange={(e) => setResNotes(e.target.value)}
                      />
                      <label className="flex cursor-pointer items-center gap-2 text-xs">
                        <input
                          type="checkbox"
                          checked={resWaitlist}
                          onChange={(e) => setResWaitlist(e.target.checked)}
                        />
                        <span>{tx("putOnTheWaitingListIf")}</span>
                      </label>
                      <Button type="submit" variant="gold" className="w-full">
                        {editingResId
                          ? tx("updateBooking")
                          : tx("saveBooking")}
                      </Button>
                    </form>
                  </CardContent>
                </Card>

                <div className="lg:col-span-7 space-y-3">
                  {reservations.length === 0 ? (
                    <Card className="p-8 text-center text-sm text-muted-foreground">
                      {tx("noBookingsYetBookingsMadeFrom")}
                    </Card>
                  ) : null}
                  {reservations.map((r) => {
                    const slotMs = new Date(r.reserved_for).getTime();
                    const lateMin = Math.floor((nowTickMs - slotMs) / 60000);
                    const isLate =
                      (r.status === "pending" || r.status === "confirmed") && lateMin >= 10;
                    return (
                      <Card
                        key={r.id}
                        className={cn(
                          "p-4 space-y-3",
                          isLate && "border-terracotta/70 ring-1 ring-terracotta/40"
                        )}
                      >
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div className="space-y-1 text-sm">
                            <div className="flex flex-wrap items-center gap-2">
                              <p className="font-semibold text-foreground">
                                {r.customer_name} · {r.party_size} {tx("guests2")}
                              </p>
                              <span className="font-mono text-xs text-muted-foreground">
                                ({r.confirmation_code})
                              </span>
                              {r.table_number ? (
                                <Badge variant="brass">{tx("table")} {r.table_number}</Badge>
                              ) : null}
                              {isLate ? (
                                <Badge variant="terracotta" className="animate-pulse">
                                  <AlertTriangle className="mr-1 h-3 w-3" />
                                  {tx("late3")}{lateMin} {tx("min4")}
                                </Badge>
                              ) : null}
                            </div>
                            <p className="text-xs text-muted-foreground">
                              {new Date(r.reserved_for).toLocaleString()}
                              {r.customer_phone ? ` ${tx("tel", { v0: r.customer_phone })}` : ""}
                            </p>
                            {r.special_requests ? (
                              <p className="text-xs italic text-foreground/80">
                                {tx("note")} {r.special_requests}
                              </p>
                            ) : null}
                          </div>

                          <div className="flex flex-wrap items-center gap-2">
                            <Badge variant={r.is_waitlist ? "brass" : "sage"}>
                              {labelText(tx, RESERVATION_STATUS_LABELS[r.status] ?? r.status)}
                            </Badge>
                            {!["completed", "cancelled", "no_show"].includes(r.status) ? (
                              <select
                                aria-label={tx("assignATable")}
                                value={r.table_id ?? ""}
                                onChange={(e) =>
                                  void runAction(
                                    () =>
                                      updateReservationStatus(r.id, {
                                        table_id: e.target.value || null,
                                      }).then(() => {}),
                                    tx("tableAssignedToTheBooking")
                                  )
                                }
                                className="h-8 rounded-lg border border-border bg-background px-2 text-xs"
                              >
                                <option value="">{tx("table2")}</option>
                                {tables.map((tb) => (
                                  <option key={tb.id} value={tb.id}>
                                    {tb.table_number} ({tb.capacity}p)
                                  </option>
                                ))}
                              </select>
                            ) : null}
                          </div>
                        </div>

                        <div className="flex flex-wrap items-center gap-1.5 border-t border-border/70 pt-2.5">
                          {r.is_waitlist || r.status === "waitlist" ? (
                            <Button
                              size="sm"
                              type="button"
                              variant="gold"
                              onClick={() =>
                                void runAction(
                                  () =>
                                    updateReservationStatus(r.id, {
                                      status: "confirmed",
                                      is_waitlist: false,
                                    }).then(() => {}),
                                  tx("customerMovedUpFromTheWaiting")
                                )
                              }
                            >
                              {tx("moveUpConfirm")}
                            </Button>
                          ) : null}
                          {r.status === "pending" ? (
                            <Button
                              size="sm"
                              type="button"
                              variant="primary"
                              onClick={() =>
                                void runAction(
                                  () =>
                                    updateReservationStatus(r.id, { status: "confirmed" }).then(
                                      () => {}
                                    ),
                                  tx("bookingConfirmed2")
                                )
                              }
                            >
                              {tx("confirm")}
                            </Button>
                          ) : null}
                          {["pending", "confirmed", "waitlist"].includes(r.status) ? (
                            <Button
                              size="sm"
                              type="button"
                              variant="secondary"
                              onClick={() =>
                                void runAction(
                                  () =>
                                    updateReservationStatus(r.id, {
                                      status: "seated",
                                      is_waitlist: false,
                                    }).then(() => {}),
                                  tx("customerSeated")
                                )
                              }
                            >
                              {tx("seat")}
                            </Button>
                          ) : null}
                          {r.status === "seated" ? (
                            <Button
                              size="sm"
                              type="button"
                              variant="primary"
                              onClick={() =>
                                void runAction(
                                  () =>
                                    updateReservationStatus(r.id, { status: "completed" }).then(
                                      () => {}
                                    ),
                                  tx("bookingCompleted")
                                )
                              }
                            >
                              {tx("finish")}
                            </Button>
                          ) : null}
                          {isLate ? (
                            <Button
                              size="sm"
                              type="button"
                              variant="destructive"
                              onClick={() =>
                                void runAction(async () => {
                                  const res = await alertLateReservation(r.id);
                                  setLastTelegramUrl(res.telegram_url ?? null);
                                  setMsg(
                                    res.telegram_api_sent
                                      ? `${tx("telegramBotPushConfirmed")} ${res.alert_message_fr}`
                                      : res.alert_message_fr
                                  );
                                })
                              }
                            >
                              <BellRing className="h-3.5 w-3.5" aria-hidden="true" />
                              <span>{tx("alertLateWhatsapp")}</span>
                            </Button>
                          ) : null}
                          {!["completed", "cancelled", "no_show"].includes(r.status) ? (
                            <>
                              <Button
                                size="sm"
                                type="button"
                                variant="ghost"
                                onClick={() =>
                                  void runAction(
                                    () =>
                                      updateReservationStatus(r.id, { status: "no_show" }).then(
                                        () => {}
                                      ),
                                    tx("markedAsNoShow")
                                  )
                                }
                              >
                                {tx("noShow")}
                              </Button>
                              <Button
                                size="sm"
                                type="button"
                                variant="ghost"
                                onClick={() =>
                                  void runAction(
                                    () =>
                                      updateReservationStatus(r.id, { status: "cancelled" }).then(
                                        () => {}
                                      ),
                                    tx("bookingCancelled")
                                  )
                                }
                              >
                                {tx("cancel")}
                              </Button>
                            </>
                          ) : null}
                          <Button
                            size="sm"
                            type="button"
                            variant="ghost"
                            onClick={() => {
                              setEditingResId(r.id);
                              setResName(r.customer_name);
                              setResPhone(r.customer_phone ?? "");
                              setResParty(String(r.party_size));
                              setResTableId(r.table_id ?? "");
                              setResNotes(r.special_requests ?? "");
                              setResWaitlist(r.is_waitlist);
                              const dt = new Date(r.reserved_for);
                              if (!Number.isNaN(dt.getTime())) {
                                const pad = (n: number) => String(n).padStart(2, "0");
                                setResSlot(
                                  `${dt.getFullYear()}-${pad(dt.getMonth() + 1)}-${pad(dt.getDate())}T${pad(dt.getHours())}:${pad(dt.getMinutes())}`
                                );
                              }
                            }}
                          >
                            <Edit3 className="h-3.5 w-3.5" aria-hidden="true" />
                            <span>{tx("edit2")}</span>
                          </Button>
                          <Button
                            size="sm"
                            type="button"
                            variant="ghost"
                            aria-label={tx("deleteBooking", { v0: r.customer_name })}
                            onClick={() => {
                              if (
                                !window.confirm(
                                  tx("deleteTheBookingOf", { v0: r.customer_name, v1: r.confirmation_code })
                                )
                              ) {
                                return;
                              }
                              void runAction(async () => {
                                const res = await deleteReservation(r.id);
                                if (editingResId === r.id) {
                                  setEditingResId(null);
                                  setResName("");
                                }
                                setMsg(res.message);
                              });
                            }}
                          >
                            <Trash2 className="h-3.5 w-3.5 text-terracotta" aria-hidden="true" />
                          </Button>
                        </div>
                      </Card>
                    );
                  })}
                </div>
              </div>
            ) : null}
            {/* TAB 5: UNIVERSAL POS CONNECTOR */}
            {tab === "pos" ? (() => {
              const selectedPosInfo =
                POS_PROVIDERS.find((p) => p.key === posProvider) ?? POS_PROVIDERS[0];
              const fullUrlWithSecret =
                posStatus && posSecretOnce
                  ? `${posStatus.webhook_url}?secret=${encodeURIComponent(posSecretOnce)}`
                  : null;
              return (
              <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
                {/* Automated End-to-End Flow Banner */}
                <Card className="lg:col-span-12 border-brass/35 bg-gradient-to-r from-card via-card to-brass/5">
                  <CardContent className="grid grid-cols-2 gap-3 py-4 text-xs sm:grid-cols-4">
                    {(
                      [
                        ["posFlow1Title", "posFlow1Sub"],
                        ["posFlow2Title", "posFlow2Sub"],
                        ["posFlow3Title", "posFlow3Sub"],
                        ["posFlow4Title", "posFlow4Sub"],
                      ] as const
                    ).map(([titleKey, subKey]) => (
                      <div key={titleKey} className="rounded-xl border border-border/70 bg-background/70 p-3">
                        <p className="font-semibold text-foreground">{tx(titleKey)}</p>
                        <p className="mt-0.5 text-[11px] text-muted-foreground">{tx(subKey)}</p>
                      </div>
                    ))}
                  </CardContent>
                </Card>

                <Card className="lg:col-span-7">
                  <CardHeader>
                    <CardTitle className="flex items-center gap-2">
                      <PlugZap className="h-5 w-5 text-primary" aria-hidden="true" />
                      <span>{t("posTitle")}</span>
                    </CardTitle>
                    <CardDescription>{t("posSubtitle")}</CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-5">
                    <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                      {POS_PROVIDERS.map((p) => (
                        <button
                          key={p.key}
                          type="button"
                          onClick={() => setPosProvider(p.key)}
                          className={cn(
                            "rounded-xl border p-3 text-start text-xs transition-all cursor-pointer",
                            posProvider === p.key
                              ? "border-primary bg-primary/10 font-semibold text-foreground ring-1 ring-primary/40"
                              : "border-border bg-background text-muted-foreground hover:border-brass/60"
                          )}
                        >
                          <p className="font-semibold text-foreground">{labelText(tx, p.label)}</p>
                          <p className="mt-0.5 text-[10px] text-muted-foreground">{labelText(tx, p.hint)}</p>
                        </button>
                      ))}
                    </div>

                    {/* Tailored 3-step setup guide for the chosen POS */}
                    {selectedPosInfo ? (
                      <div className="rounded-2xl border border-brass/35 bg-brass/6 p-4 space-y-2.5 text-xs">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <p className="font-semibold text-foreground">
                            {tx("quickGuideFor", { v0: labelText(tx, selectedPosInfo.label) })}
                          </p>
                          <Badge variant={selectedPosInfo.mode === "file" ? "sage" : "brass"}>
                            {selectedPosInfo.mode === "file"
                              ? tx("posModeFile")
                              : selectedPosInfo.mode === "webhook"
                                ? tx("posModeWebhook")
                                : tx("posModeBoth")}
                          </Badge>
                        </div>
                        <ol className="space-y-1.5 text-muted-foreground">
                          {selectedPosInfo.stepKeys.map((stepKey, idx) => (
                            <li key={idx} className="flex items-start gap-2">
                              <span className="mt-0.5 inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-primary/20 font-mono text-[10px] font-bold text-primary">
                                {idx + 1}
                              </span>
                              <span className="text-foreground/90">{tx(stepKey)}</span>
                            </li>
                          ))}
                        </ol>
                      </div>
                    ) : null}

                    <label className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-sage/35 bg-sage/8 p-3 text-xs">
                      <input
                        type="checkbox"
                        checked={posAutoDeduct}
                        onChange={(e) => setPosAutoDeduct(e.target.checked)}
                        className="mt-0.5 rounded border-border"
                      />
                      <span>
                        <strong className="text-foreground">{t("posAutoDeduct")}</strong>{" "}
                        {tx("eachPosTicketReceivedUpdatesYour")}
                      </span>
                    </label>

                    <div className="flex flex-wrap items-center gap-2.5">
                      <Button
                        variant="gold"
                        type="button"
                        onClick={() => {
                          if (!primaryBranchId) return;
                          void runAction(async () => {
                            const res = await configurePosConnector({
                              provider: posProvider,
                              branch_id: primaryBranchId,
                              auto_deduct_stock: posAutoDeduct,
                              rotate_secret: !posStatus?.connected,
                            });
                            setPosStatus(res);
                            if (res.webhook_secret_once) {
                              setPosSecretOnce(res.webhook_secret_once);
                            }
                          }, tx("posConnectorSetUp"));
                        }}
                      >
                        <PlugZap className="h-4 w-4" aria-hidden="true" />
                        <span>
                          {posStatus?.connected ? t("posSave") : t("posActivate")}
                        </span>
                      </Button>

                      {posStatus?.connected ? (
                        <Button
                          variant="secondary"
                          type="button"
                          onClick={() => {
                            if (!primaryBranchId) return;
                            void runAction(async () => {
                              const res = await configurePosConnector({
                                provider: posProvider,
                                branch_id: primaryBranchId,
                                auto_deduct_stock: posAutoDeduct,
                                rotate_secret: true,
                              });
                              setPosStatus(res);
                              if (res.webhook_secret_once) {
                                setPosSecretOnce(res.webhook_secret_once);
                              }
                            }, tx("newPosWebhookKeyCreated"));
                          }}
                        >
                          {t("posRotate")}
                        </Button>
                      ) : null}
                    </div>

                    {posStatus ? (
                      <div className="space-y-3 rounded-2xl border border-border bg-muted/25 p-4 text-xs">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-semibold text-foreground">
                            {t("posWebhookLabel")}
                          </span>
                          <Badge variant={posStatus.connected ? "sage" : "brass"}>
                            {posStatus.connected
                              ? tx("activeTicketsSynced", { v0: posStatus.synced_orders_count })
                              : tx("notActive")}
                          </Badge>
                        </div>
                        <div className="flex items-center gap-2">
                          <code className="min-w-0 flex-1 overflow-x-auto rounded-lg border border-border bg-background px-3 py-2 font-mono text-[11px]">
                            {posStatus.webhook_url}
                          </code>
                          <Button
                            size="sm"
                            variant="secondary"
                            type="button"
                            onClick={() => {
                              void navigator.clipboard.writeText(posStatus.webhook_url);
                              setCopiedPosField("url");
                              window.setTimeout(() => setCopiedPosField(null), 2000);
                            }}
                          >
                            {copiedPosField === "url" ? (
                              <Check className="h-3.5 w-3.5 text-sage" />
                            ) : (
                              <Copy className="h-3.5 w-3.5" />
                            )}
                          </Button>
                        </div>

                        {posSecretOnce ? (
                          <div className="space-y-2.5 rounded-xl border border-sage/50 bg-sage/10 p-3">
                            {fullUrlWithSecret ? (
                              <div className="space-y-1">
                                <p className="font-semibold text-sage">
                                  {tx("posFullUrlLabel")}
                                </p>
                                <div className="flex items-center gap-2">
                                  <code className="min-w-0 flex-1 overflow-x-auto rounded-lg border border-border bg-background px-3 py-2 font-mono text-[11px] select-all">
                                    {fullUrlWithSecret}
                                  </code>
                                  <Button
                                    size="sm"
                                    variant="primary"
                                    type="button"
                                    onClick={() => {
                                      void navigator.clipboard.writeText(fullUrlWithSecret);
                                      setCopiedPosField("full");
                                      window.setTimeout(() => setCopiedPosField(null), 2000);
                                    }}
                                  >
                                    {copiedPosField === "full" ? (
                                      <Check className="h-3.5 w-3.5" />
                                    ) : (
                                      <Copy className="h-3.5 w-3.5" />
                                    )}
                                  </Button>
                                </div>
                              </div>
                            ) : null}
                            <div className="space-y-1">
                              <p className="font-medium text-foreground">
                                {tx("posSecretKeyHeader")} <code>X-POS-Webhook-Secret</code>{" "}
                                {tx("shownOnlyOnce")}
                              </p>
                              <div className="flex items-center gap-2">
                                <code className="min-w-0 flex-1 overflow-x-auto rounded-lg border border-border bg-background px-3 py-2 font-mono text-[11px] select-all">
                                  {posSecretOnce}
                                </code>
                                <Button
                                  size="sm"
                                  variant="secondary"
                                  type="button"
                                  onClick={() => {
                                    void navigator.clipboard.writeText(posSecretOnce);
                                    setCopiedPosField("secret");
                                    window.setTimeout(() => setCopiedPosField(null), 2000);
                                  }}
                                >
                                  {copiedPosField === "secret" ? (
                                    <Check className="h-3.5 w-3.5 text-sage" />
                                  ) : (
                                    <Copy className="h-3.5 w-3.5" />
                                  )}
                                </Button>
                              </div>
                            </div>
                          </div>
                        ) : posStatus.webhook_secret_prefix ? (
                          <p className="text-[11px] text-muted-foreground">
                            {tx("activeKey")}{" "}
                            <code className="font-mono">{posStatus.webhook_secret_prefix}…</code>
                          </p>
                        ) : null}
                      </div>
                    ) : null}
                  </CardContent>
                </Card>

                <div className="lg:col-span-5 space-y-5">
                  <Card>
                    <CardHeader>
                      <CardTitle className="text-base">{t("posCsvTitle")}</CardTitle>
                      <CardDescription>
                        {tx("yourPosHasNoWebhookExport")}<code className="break-all">order_number,table_number,item_name,quantity,unit_price</code>{tx("andImportThemHereIn1")} (<strong>.xlsx</strong> / <strong>.csv</strong>)
                      </CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-3">
                      <label className="flex cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-brass/55 bg-background/80 p-5 text-center text-xs hover:bg-muted/30">
                        <Upload className="h-5 w-5 text-primary" aria-hidden="true" />
                        <span className="font-medium text-foreground">
                          {tx("posImportZBtn")}
                        </span>
                        <span className="text-[11px] text-muted-foreground">
                          {tx("posImportDelimHint")}
                        </span>
                        <input
                          type="file"
                          accept=".csv,.xlsx,.tsv,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                          className="hidden"
                          onChange={(e) => {
                            const f = e.target.files?.[0];
                            if (!f) return;
                            void runAction(async () => {
                              const r = await importPosOrdersCsv(f);
                              setMsg(
                                [
                                  tx("posImportDoneTicketsItemsStock", { v0: r.orders_imported, v1: r.items_imported, v2: r.stock_items_updated }),
                                  r.orders_already_imported > 0
                                    ? tx("posImportAlreadyImported", { v0: r.orders_already_imported })
                                    : "",
                                  r.skipped_rows > 0 ? tx("posImportSkippedRows", { v0: r.skipped_rows }) : "",
                                ]
                                  .filter(Boolean)
                                  .join(" ")
                              );
                            });
                            e.target.value = "";
                          }}
                        />
                      </label>
                    </CardContent>
                  </Card>

                  <Card>
                    <CardHeader>
                      <CardTitle className="flex items-center gap-2 text-base">
                        <Sparkles className="h-4 w-4 text-primary" aria-hidden="true" />
                        <span>{t("posTestTitle")}</span>
                      </CardTitle>
                      <CardDescription>
                        {tx("sendARealisticTestTicketTo")}
                      </CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-3">
                      <Button
                        variant="primary"
                        type="button"
                        className="w-full"
                        onClick={() =>
                          void runAction(async () => {
                            const firstTbl = tables[0]?.table_number ?? null;
                            const firstProd = products[0];
                            const res = await sendTestPosTicket({
                              table_number: firstTbl,
                              customer_name: "Client Comptoir (Test POS)",
                              status: "preparing",
                              currency: org?.currency ?? "MAD",
                              items: [
                                {
                                  name: firstProd?.name ?? "Espresso Spécialité",
                                  quantity: 2,
                                  unit_price: firstProd ? String(firstProd.price) : "22.00",
                                },
                              ],
                            });
                            setMsg(
                              tx("posTicketSyncedStockUpdated", { v0: res.order_number, v1: res.total_amount, v2: res.currency, v3: res.stock_items_updated })
                            );
                          })
                        }
                      >
                        <PlugZap className="h-4 w-4" aria-hidden="true" />
                        <span>{t("posTestBtn")}</span>
                      </Button>

                      <div className="flex flex-wrap gap-2 pt-1">
                        <Link
                          href="/inventory"
                          className={cn(buttonVariants({ variant: "secondary", size: "sm" }))}
                        >
                          {t("posViewStock")}
                        </Link>
                        <Link
                          href="/vision"
                          className={cn(buttonVariants({ variant: "secondary", size: "sm" }))}
                        >
                          {t("posViewVision")}
                        </Link>
                      </div>
                    </CardContent>
                  </Card>
                </div>
              </div>
              );
            })() : null}
          </>
        )}
      </main>

      {/* Fixed Bottom-Right Live Toast Notification so actions always give instant feedback */}
      {msg || err ? (
        <div
          role={err ? "alert" : "status"}
          className={cn(
            "fixed bottom-5 right-5 z-50 max-w-md rounded-2xl border px-4 py-3 shadow-2xl backdrop-blur-md",
            err
              ? "border-terracotta/60 bg-background/95 text-terracotta"
              : "border-sage/60 bg-background/95 text-foreground"
          )}
        >
          <div className="flex items-start gap-3 text-xs">
            {err ? (
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-terracotta" />
            ) : (
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-sage" />
            )}
            <div className="flex-1 space-y-2">
              <p className="font-medium leading-relaxed">{err ?? msg}</p>
              {lastTelegramUrl && !err ? (
                <a
                  href={lastTelegramUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className={cn(buttonVariants({ variant: "primary", size: "sm" }))}
                >
                  <MessageCircle className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{tx("sendOnWhatsapp")}</span>
                </a>
              ) : null}
            </div>
            <button
              type="button"
              aria-label={tx("close")}
              onClick={() => {
                setMsg(null);
                setErr(null);
                setLastTelegramUrl(null);
              }}
              className="rounded-lg p-1 text-muted-foreground hover:bg-muted hover:text-foreground cursor-pointer"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      ) : null}

      <TableQrPrintModal
        open={Boolean(tableQrPrint)}
        onClose={() => setTableQrPrint(null)}
        cafeName={org?.name ?? tx("yourCaffeaCafe")}
        cafeLogoUrl={org?.logo_data_url ?? null}
        tableNumber={tableQrPrint?.tableNumber ?? ""}
        zone={tableQrPrint?.zone ?? ""}
        menuPath={tableQrPrint?.menuPath ?? ""}
      />
      <BatchQrPrintSheetModal
        open={batchQrPrintOpen}
        onClose={() => setBatchQrPrintOpen(false)}
        cafeName={org?.name ?? tx("yourCaffeaCafe")}
        cafeLogoUrl={org?.logo_data_url ?? null}
        items={(() => {
          if (!org) return [] as BatchQrSheetItem[];
          const activeQrs = qrCodes.filter((q) => q.is_active);
          if (activeQrs.length > 0) {
            return activeQrs.map((qr) => {
              const tbl = tables.find((tb) => tb.id === qr.table_id);
              return {
                id: qr.id,
                label: tbl ? tx("table3", { v0: tbl.table_number }) : qr.label,
                subtitle: tbl
                  ? tx("seats3", { v0: tbl.zone, v1: tbl.capacity })
                  : qr.order_mode === "takeaway"
                    ? tx("counterTakeaway")
                    : tx("digitalMenu"),
                menuPath: `/${locale}/menu/${org.slug}?qr=${encodeURIComponent(qr.public_code)}`,
              };
            });
          }
          return tables.map((tb) => ({
            id: tb.id,
            label: tx("table3", { v0: tb.table_number }),
            subtitle: tx("seats3", { v0: tb.zone, v1: tb.capacity }),
            menuPath: `/${locale}/menu/${org.slug}?table=${encodeURIComponent(tb.table_number)}`,
          }));
        })()}
      />
    </div>
  );
}
