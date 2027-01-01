"use client";

import { useTranslations } from "next-intl";
import { useMemo, useState } from "react";
import {
  AlertTriangle,
  Coffee,
  QrCode,
  Sparkles,
  UserCheck,
  Users,
  Clock,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import type { TableStatus } from "@/lib/api";

export interface FloorplanTableNode {
  id: string;
  tableNumber: string;
  zone: string;
  capacity: number;
  status: TableStatus | string;
  posX: number;
  posY: number;
  qrCode?: string | null;
  activeOrderNumber?: string | null;
  activeOrderStatus?: string | null;
  waitMinutes?: number | null;
  deliveryDelayed?: boolean;
  assignedServerName?: string | null;
  assignedServerPhone?: string | null;
  nextReservationName?: string | null;
  nextReservationAt?: string | null;
}

interface CafeFloorplanMapProps {
  tables: FloorplanTableNode[];
  counterPolygon?: number[][] | null;
  counterOrdersCount?: number;
  drinksOnCounterCount?: number;
  layoutSummary?: string | null;
  onStatusChange?: (tableId: string, nextStatus: TableStatus) => void;
  onOpenQr?: (table: FloorplanTableNode) => void;
  onAlertDelay?: (table: FloorplanTableNode) => void;
}

const DEFAULT_STATUS_STYLE = {
  bg: "bg-emerald-500/15 hover:bg-emerald-500/25 text-emerald-900 dark:text-emerald-200",
  border: "border-emerald-500/55",
  dot: "bg-emerald-500",
  label: "free",
};

const STATUS_STYLE: Record<
  string,
  {
    bg: string;
    border: string;
    dot: string;
    label: string;
  }
> = {
  available: DEFAULT_STATUS_STYLE,
  occupied: {
    bg: "bg-amber-500/20 hover:bg-amber-500/30 text-amber-950 dark:text-amber-100",
    border: "border-amber-500/65",
    dot: "bg-amber-500",
    label: "occupied",
  },
  reserved: {
    bg: "bg-sky-500/18 hover:bg-sky-500/28 text-sky-950 dark:text-sky-100",
    border: "border-sky-500/60",
    dot: "bg-sky-500",
    label: "reserved",
  },
  needs_cleaning: {
    bg: "bg-orange-500/20 hover:bg-orange-500/30 text-orange-950 dark:text-orange-100",
    border: "border-orange-500/65",
    dot: "bg-orange-500",
    label: "toClear",
  },
  out_of_service: {
    bg: "bg-muted/70 text-muted-foreground",
    border: "border-border",
    dot: "bg-muted-foreground",
    label: "outOfService",
  },
};

export function CafeFloorplanMap({
  tables,
  counterPolygon,
  counterOrdersCount = 0,
  drinksOnCounterCount = 0,
  layoutSummary,
  onStatusChange,
  onOpenQr,
  onAlertDelay,
}: CafeFloorplanMapProps) {
  const tx = useTranslations("ui");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const placedTables = useMemo(() => {
    const cols = Math.max(2, Math.min(5, Math.ceil(Math.sqrt(Math.max(1, tables.length)))));
    const rows = Math.max(1, Math.ceil(tables.length / cols));
    return tables.map((t, idx) => {
      const hasCoords = t.posX > 10 || t.posY > 10;
      const col = idx % cols;
      const row = Math.floor(idx / cols);
      // Reserve top-right area for counter when auto-placing
      const autoX = 12 + ((col + 0.5) / cols) * 62;
      const autoY = 18 + ((row + 0.5) / rows) * 68;
      const leftPct = hasCoords ? Math.max(7, Math.min(92, t.posX / 10)) : autoX;
      const topPct = hasCoords ? Math.max(12, Math.min(88, t.posY / 10)) : autoY;
      return { ...t, leftPct, topPct };
    });
  }, [tables]);

  const counterRect = useMemo(() => {
    if (counterPolygon && counterPolygon.length >= 4) {
      const xs = counterPolygon.map((p) => p[0] ?? 0.65);
      const ys = counterPolygon.map((p) => p[1] ?? 0.12);
      const x1 = Math.max(2, Math.min(78, Math.min(...xs) * 100));
      const y1 = Math.max(4, Math.min(74, Math.min(...ys) * 100));
      const w = Math.max(18, Math.min(42, (Math.max(...xs) - Math.min(...xs)) * 100));
      const h = Math.max(14, Math.min(34, (Math.max(...ys) - Math.min(...ys)) * 100));
      return { left: `${x1}%`, top: `${y1}%`, width: `${w}%`, height: `${h}%` };
    }
    return { left: "73%", top: "6%", width: "24%", height: "24%" };
  }, [counterPolygon]);

  const selected = useMemo(
    () => placedTables.find((t) => t.id === selectedId) ?? placedTables[0] ?? null,
    [placedTables, selectedId]
  );

  const counts = useMemo(() => {
    let available = 0;
    let occupied = 0;
    let reserved = 0;
    let cleanup = 0;
    let delayed = 0;
    for (const t of tables) {
      if (t.deliveryDelayed) delayed += 1;
      if (t.status === "available") available += 1;
      else if (t.status === "occupied") occupied += 1;
      else if (t.status === "reserved") reserved += 1;
      else if (t.status === "needs_cleaning") cleanup += 1;
    }
    return { available, occupied, reserved, cleanup, delayed };
  }, [tables]);

  return (
    <div className="space-y-3">
      {/* Legend & Live Counters */}
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/35 bg-emerald-500/10 px-2.5 py-1 font-medium text-emerald-700 dark:text-emerald-300">
            <span className="h-2 w-2 rounded-full bg-emerald-500" />
            {tx("free2")} {counts.available}
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/35 bg-amber-500/10 px-2.5 py-1 font-medium text-amber-800 dark:text-amber-300">
            <span className="h-2 w-2 rounded-full bg-amber-500" />
            {tx("occupied2")} {counts.occupied}
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-sky-500/35 bg-sky-500/10 px-2.5 py-1 font-medium text-sky-800 dark:text-sky-300">
            <span className="h-2 w-2 rounded-full bg-sky-500" />
            {tx("reserved2")} {counts.reserved}
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-orange-500/35 bg-orange-500/10 px-2.5 py-1 font-medium text-orange-800 dark:text-orange-300">
            <span className="h-2 w-2 rounded-full bg-orange-500" />
            {tx("toClear2")} {counts.cleanup}
          </span>
          {counts.delayed > 0 && (
            <span className="inline-flex items-center gap-1.5 rounded-full border border-red-500/50 bg-red-500/15 px-2.5 py-1 font-semibold text-red-700 dark:text-red-300 animate-pulse">
              <AlertTriangle className="h-3 w-3" />
              {tx("late")} {counts.delayed}
            </span>
          )}
        </div>
        {layoutSummary && (
          <span className="inline-flex items-center gap-1.5 text-[11px] text-muted-foreground">
            <Sparkles className="h-3.5 w-3.5 text-brass" />
            {layoutSummary}
          </span>
        )}
      </div>

      {/* 2D Architectural Café Map */}
      <div
        className="relative w-full min-h-[340px] sm:min-h-[390px] overflow-hidden rounded-2xl border border-border/80 bg-gradient-to-br from-background via-muted/30 to-background shadow-inner"
        style={{
          backgroundImage:
            "radial-gradient(circle at 1px 1px, color-mix(in srgb, var(--color-foreground) 12%, transparent) 1px, transparent 0)",
          backgroundSize: "24px 24px",
        }}
      >
        {/* Subtle Architectural Entrance Marker */}
        <div className="pointer-events-none absolute bottom-2 left-4 inline-flex items-center gap-1.5 rounded-full border border-border/70 bg-background/85 px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-widest text-muted-foreground backdrop-blur">
          {tx("cafeEntrance")}
        </div>

        {/* Counter / Bar / POS Zone */}
        <div
          style={counterRect}
          className="absolute flex flex-col items-center justify-center rounded-xl border-2 border-dashed border-brass/70 bg-gradient-to-br from-brass/20 via-amber-500/10 to-brass/5 px-2 py-1.5 text-center shadow-sm backdrop-blur-sm"
        >
          <div className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-foreground">
            <Coffee className="h-3.5 w-3.5 text-brass" />
            <span>{tx("counterPos")}</span>
          </div>
          <div className="mt-1 flex flex-wrap items-center justify-center gap-1.5 text-[10px] text-muted-foreground">
            {counterOrdersCount > 0 && (
              <span className="rounded-full bg-brass/20 px-2 py-0.5 font-semibold text-foreground">
                {counterOrdersCount} {tx("ordersInProgress")}
              </span>
            )}
            {drinksOnCounterCount > 0 && (
              <span className="rounded-full bg-emerald-500/20 px-2 py-0.5 font-semibold text-emerald-700 dark:text-emerald-300">
                {drinksOnCounterCount} {tx("drinksReady")}
              </span>
            )}
            {counterOrdersCount === 0 && drinksOnCounterCount === 0 && (
              <span>{tx("espressoBarOrderPickUp")}</span>
            )}
          </div>
        </div>

        {/* Tables */}
        {placedTables.length === 0 ? (
          <div className="flex h-[340px] flex-col items-center justify-center px-6 text-center text-sm text-muted-foreground">
            <p className="font-medium text-foreground">
              {tx("noTablePlacedOnThe2d")}
            </p>
            <p className="mt-1 text-xs">
              {tx("useGenerateTheCafePlanWith")}
            </p>
          </div>
        ) : (
          placedTables.map((t) => {
            const st = STATUS_STYLE[t.status] ?? DEFAULT_STATUS_STYLE;
            const isSelected = selected?.id === t.id;
            const shapeClass =
              t.capacity <= 2
                ? "rounded-full w-[76px] h-[76px]"
                : t.capacity >= 6
                  ? "rounded-2xl w-[116px] h-[72px]"
                  : "rounded-2xl w-[88px] h-[74px]";

            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setSelectedId(t.id)}
                style={{
                  left: `${t.leftPct}%`,
                  top: `${t.topPct}%`,
                  transform: "translate(-50%, -50%)",
                }}
                className={`absolute flex flex-col items-center justify-center border-2 p-1.5 shadow-sm transition-all cursor-pointer ${shapeClass} ${st.bg} ${
                  t.deliveryDelayed
                    ? "border-red-500 ring-4 ring-red-500/30 animate-pulse"
                    : isSelected
                      ? "border-brass ring-4 ring-brass/30 scale-105 z-20"
                      : `${st.border} z-10 hover:scale-105`
                }`}
              >
                <div className="flex items-center gap-1 text-xs font-bold leading-none">
                  <span className={`h-2 w-2 rounded-full ${st.dot}`} />
                  <span>{t.tableNumber}</span>
                </div>
                <div className="mt-1 flex items-center gap-1 text-[10px] opacity-85">
                  <Users className="h-2.5 w-2.5" />
                  <span>{t.capacity}p</span>
                  {t.qrCode && <QrCode className="h-2.5 w-2.5 text-brass" />}
                </div>
                {t.activeOrderNumber && (
                  <span className="mt-0.5 max-w-full truncate rounded bg-background/80 px-1 py-0.2 text-[9px] font-mono font-semibold text-foreground">
                    {t.waitMinutes != null ? `${t.waitMinutes}m` : "CMD"}
                  </span>
                )}
              </button>
            );
          })
        )}
      </div>

      {/* Selected Table Quick Inspector */}
      {selected && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border/80 bg-card/80 p-3 text-xs">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-bold text-foreground">
                {tx("table")} {selected.tableNumber}
              </span>
              <span className="rounded-full bg-muted px-2 py-0.5 text-[11px] font-medium text-muted-foreground">
                {selected.zone} · {selected.capacity} {tx("seats")}
              </span>
              <span className="rounded-full border border-border px-2 py-0.5 text-[11px] font-semibold">
                {tx((STATUS_STYLE[selected.status] ?? DEFAULT_STATUS_STYLE).label)}
              </span>
              {selected.activeOrderNumber && (
                <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/15 px-2 py-0.5 font-mono text-[11px] font-semibold text-amber-700 dark:text-amber-300">
                  <Clock className="h-3 w-3" />
                  {selected.activeOrderNumber}
                  {selected.waitMinutes != null ? ` ${tx("min3", { v0: selected.waitMinutes })}` : ""}
                </span>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-3 text-[11px] text-muted-foreground">
              {selected.assignedServerName && (
                <span className="inline-flex items-center gap-1">
                  <UserCheck className="h-3 w-3 text-brass" />
                  {tx("waiter2")} <strong className="text-foreground">{selected.assignedServerName}</strong>
                </span>
              )}
              {selected.nextReservationName && (
                <span>
                  {tx("booking")}{" "}
                  <strong className="text-foreground">{selected.nextReservationName}</strong>
                  {selected.nextReservationAt
                    ? ` (${new Date(selected.nextReservationAt).toLocaleTimeString([], {
                        hour: "2-digit",
                        minute: "2-digit",
                      })})`
                    : ""}
                </span>
              )}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            {onStatusChange && (
              <>
                <Button
                  type="button"
                  size="sm"
                  variant={selected.status === "available" ? "primary" : "secondary"}
                  onClick={() => onStatusChange(selected.id, "available")}
                >
                  {tx("free")}
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant={selected.status === "occupied" ? "primary" : "secondary"}
                  onClick={() => onStatusChange(selected.id, "occupied")}
                >
                  {tx("occupied")}
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant={selected.status === "needs_cleaning" ? "primary" : "secondary"}
                  onClick={() => onStatusChange(selected.id, "needs_cleaning")}
                >
                  {tx("toClear")}
                </Button>
              </>
            )}
            {onOpenQr && (
              <Button
                type="button"
                size="sm"
                variant="secondary"
                onClick={() => onOpenQr(selected)}
              >
                <QrCode className="mr-1 h-3.5 w-3.5" />
                {tx("tableQr")}
              </Button>
            )}
            {selected.deliveryDelayed && onAlertDelay && (
              <Button
                type="button"
                size="sm"
                variant="destructive"
                onClick={() => onAlertDelay(selected)}
              >
                <AlertTriangle className="mr-1 h-3.5 w-3.5" />
                {tx("alertLate")}
              </Button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
