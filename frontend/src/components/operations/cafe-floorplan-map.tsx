"use client";

import * as React from "react";
import { useTranslations } from "next-intl";
import {
  AlertTriangle,
  Clock,
  Coffee,
  Move,
  QrCode,
  Sparkles,
  UserCheck,
  Users,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import type { TableStatus } from "@/lib/api";
import { cn } from "@/lib/utils";

export interface FloorplanTableNode {
  id: string;
  tableNumber: string;
  zone: string;
  capacity: number;
  status: TableStatus | string;
  posX: number;
  posY: number;
  notes?: string | null;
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
  onMoveTable?: (tableId: string, posX: number, posY: number) => void;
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
  { bg: string; border: string; dot: string; label: string }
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
  counterOrdersCount = 0,
  drinksOnCounterCount = 0,
  layoutSummary,
  onStatusChange,
  onMoveTable,
  onOpenQr,
  onAlertDelay,
}: CafeFloorplanMapProps) {
  const tx = useTranslations("ui");
  const [selectedId, setSelectedId] = React.useState<string | null>(null);
  const [zoneFilter, setZoneFilter] = React.useState<string>("__all__");
  const [dragging, setDragging] = React.useState<{
    id: string;
    leftPct: number;
    topPct: number;
  } | null>(null);
  const canvasRef = React.useRef<HTMLDivElement | null>(null);
  const dragMovedRef = React.useRef(false);

  const zones = React.useMemo(
    () => Array.from(new Set(tables.map((t) => t.zone).filter(Boolean))),
    [tables]
  );

  const visibleTables = React.useMemo(
    () =>
      zoneFilter === "__all__"
        ? tables
        : tables.filter((t) => t.zone === zoneFilter),
    [tables, zoneFilter]
  );

  const placedTables = React.useMemo(() => {
    const cols = Math.max(
      2,
      Math.min(5, Math.ceil(Math.sqrt(Math.max(1, visibleTables.length))))
    );
    const rows = Math.max(1, Math.ceil(visibleTables.length / cols));
    return visibleTables.map((t, idx) => {
      const hasCoords = t.posX > 10 || t.posY > 10;
      const col = idx % cols;
      const row = Math.floor(idx / cols);
      const autoX = 14 + ((col + 0.5) / cols) * 72;
      const autoY = 26 + ((row + 0.5) / rows) * 60;
      const baseLeft = hasCoords ? Math.max(8, Math.min(92, t.posX / 10)) : autoX;
      const baseTop = hasCoords ? Math.max(22, Math.min(86, t.posY / 10)) : autoY;
      const isDragged = dragging?.id === t.id;
      return {
        ...t,
        leftPct: isDragged ? dragging.leftPct : baseLeft,
        topPct: isDragged ? dragging.topPct : baseTop,
      };
    });
  }, [visibleTables, dragging]);

  const selected = React.useMemo(
    () => placedTables.find((t) => t.id === selectedId) ?? placedTables[0] ?? null,
    [placedTables, selectedId]
  );

  const counts = React.useMemo(() => {
    let available = 0;
    let occupied = 0;
    let reserved = 0;
    let cleanup = 0;
    let delayed = 0;
    for (const t of visibleTables) {
      if (t.deliveryDelayed) delayed += 1;
      if (t.status === "available") available += 1;
      else if (t.status === "occupied") occupied += 1;
      else if (t.status === "reserved") reserved += 1;
      else if (t.status === "needs_cleaning") cleanup += 1;
    }
    return { available, occupied, reserved, cleanup, delayed };
  }, [visibleTables]);

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!dragging || !canvasRef.current) return;
    const rect = canvasRef.current.getBoundingClientRect();
    const xPct = Math.max(8, Math.min(92, ((e.clientX - rect.left) / rect.width) * 100));
    const yPct = Math.max(22, Math.min(86, ((e.clientY - rect.top) / rect.height) * 100));
    dragMovedRef.current = true;
    setDragging({ id: dragging.id, leftPct: xPct, topPct: yPct });
  };

  const handlePointerUp = () => {
    if (!dragging) return;
    const { id, leftPct, topPct } = dragging;
    setDragging(null);
    if (dragMovedRef.current && onMoveTable) {
      onMoveTable(id, Math.round(leftPct * 10), Math.round(topPct * 10));
    }
    dragMovedRef.current = false;
  };

  return (
    <div className="space-y-3">
      {/* Legend, Zone Filter & Live Counters */}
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

        <div className="flex flex-wrap items-center gap-1.5">
          {zones.length > 1 ? (
            <>
              <button
                type="button"
                onClick={() => setZoneFilter("__all__")}
                className={cn(
                  "rounded-full px-2.5 py-1 text-[11px] font-medium transition-colors cursor-pointer",
                  zoneFilter === "__all__"
                    ? "bg-primary text-primary-foreground"
                    : "border border-border text-muted-foreground hover:text-foreground"
                )}
              >
                {tx("allAreas")}
              </button>
              {zones.map((z) => (
                <button
                  key={z}
                  type="button"
                  onClick={() => setZoneFilter(z)}
                  className={cn(
                    "rounded-full px-2.5 py-1 text-[11px] font-medium transition-colors cursor-pointer",
                    zoneFilter === z
                      ? "bg-primary text-primary-foreground"
                      : "border border-border text-muted-foreground hover:text-foreground"
                  )}
                >
                  {z}
                </button>
              ))}
            </>
          ) : null}
          {layoutSummary ? (
            <span className="inline-flex items-center gap-1.5 text-[11px] text-muted-foreground">
              <Sparkles className="h-3.5 w-3.5 text-brass" />
              {layoutSummary}
            </span>
          ) : null}
        </div>
      </div>

      {/* 2D Architectural Café Map — Zero Overlapping Counter Strip + Drag & Drop */}
      <div
        ref={canvasRef}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerLeave={handlePointerUp}
        className="relative flex w-full min-h-[360px] sm:min-h-[410px] flex-col overflow-hidden rounded-2xl border border-border/80 bg-gradient-to-br from-background via-muted/25 to-background shadow-inner select-none"
        style={{
          backgroundImage:
            "radial-gradient(circle at 1px 1px, color-mix(in srgb, var(--color-foreground) 11%, transparent) 1px, transparent 0)",
          backgroundSize: "24px 24px",
        }}
      >
        {/* Pinned Architectural Top Bar: Comptoir & Caisse POS (Never overlaps tables or empty state) */}
        <div className="z-10 mx-4 mt-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-brass/50 bg-card/90 px-4 py-2.5 shadow-sm backdrop-blur-md">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-foreground">
            <Coffee className="h-4 w-4 text-brass" aria-hidden="true" />
            <span>{tx("counterPos")}</span>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-[11px]">
            {counterOrdersCount > 0 ? (
              <span className="rounded-full bg-brass/20 px-2.5 py-0.5 font-semibold text-foreground">
                {counterOrdersCount} {tx("ordersInProgress")}
              </span>
            ) : (
              <span className="text-muted-foreground">{tx("espressoBarOrderPickUp")}</span>
            )}
            {drinksOnCounterCount > 0 ? (
              <span className="rounded-full bg-emerald-500/20 px-2.5 py-0.5 font-semibold text-emerald-700 dark:text-emerald-300">
                {drinksOnCounterCount} {tx("drinksReady")}
              </span>
            ) : null}
            {placedTables.length > 0 && onMoveTable ? (
              <span className="hidden sm:inline-flex items-center gap-1 rounded-full border border-border bg-background/80 px-2.5 py-0.5 text-[10px] text-muted-foreground">
                <Move className="h-3 w-3" aria-hidden="true" />
                {tx("dragTableHint")}
              </span>
            ) : null}
          </div>
        </div>

        {/* Main Interactive Room Floor Area */}
        <div className="relative flex-1 min-h-[290px]">
          {placedTables.length === 0 ? (
            <div className="flex h-full min-h-[290px] flex-col items-center justify-center px-6 py-8 text-center">
              <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-2xl border border-brass/35 bg-brass/10 text-brass">
                <Users className="h-5 w-5" aria-hidden="true" />
              </div>
              <p className="text-sm font-semibold text-foreground">
                {tx("noTablePlacedOnThe2d")}
              </p>
              <p className="mt-1 max-w-md text-xs text-muted-foreground">
                {tx("useGenerateTheCafePlanWith")}
              </p>
            </div>
          ) : (
            placedTables.map((t) => {
              const st = STATUS_STYLE[t.status] ?? DEFAULT_STATUS_STYLE;
              const isSelected = selected?.id === t.id;
              const isBeingDragged = dragging?.id === t.id;
              const shapeClass =
                t.capacity <= 2
                  ? "rounded-full w-[78px] h-[78px]"
                  : t.capacity >= 6
                    ? "rounded-2xl w-[118px] h-[74px]"
                    : "rounded-2xl w-[90px] h-[74px]";

              return (
                <button
                  key={t.id}
                  type="button"
                  onPointerDown={(e) => {
                    e.stopPropagation();
                    setSelectedId(t.id);
                    if (onMoveTable) {
                      dragMovedRef.current = false;
                      setDragging({ id: t.id, leftPct: t.leftPct, topPct: t.topPct });
                    }
                  }}
                  style={{
                    left: `${t.leftPct}%`,
                    top: `${t.topPct}%`,
                    transform: "translate(-50%, -50%)",
                  }}
                  className={cn(
                    "absolute flex flex-col items-center justify-center border-2 p-1.5 shadow-sm transition-shadow touch-none",
                    onMoveTable ? "cursor-grab active:cursor-grabbing" : "cursor-pointer",
                    shapeClass,
                    st.bg,
                    isBeingDragged
                      ? "z-30 scale-110 border-brass ring-4 ring-brass/35 shadow-xl"
                      : t.deliveryDelayed
                        ? "z-20 border-red-500 ring-4 ring-red-500/30 animate-pulse"
                        : isSelected
                          ? "z-20 border-brass ring-4 ring-brass/25"
                          : `${st.border} z-10 hover:scale-105`
                  )}
                >
                  <div className="flex items-center gap-1 text-xs font-bold leading-none">
                    <span className={`h-2 w-2 rounded-full ${st.dot}`} />
                    <span>{t.tableNumber}</span>
                  </div>
                  <div className="mt-1 flex items-center gap-1 text-[10px] opacity-85">
                    <Users className="h-2.5 w-2.5" />
                    <span>{t.capacity}p</span>
                    {t.qrCode ? <QrCode className="h-2.5 w-2.5 text-brass" /> : null}
                  </div>
                  <span className="mt-0.5 max-w-[78px] truncate text-[9px] opacity-75">
                    {t.zone}
                  </span>
                  {t.activeOrderNumber ? (
                    <span className="mt-0.5 max-w-full truncate rounded bg-background/85 px-1 text-[9px] font-mono font-semibold text-foreground">
                      {t.waitMinutes != null ? `${t.waitMinutes}m` : "CMD"}
                    </span>
                  ) : null}
                </button>
              );
            })
          )}

          {/* Clean Bottom Entrance Marker */}
          <div className="pointer-events-none absolute bottom-3 left-4 inline-flex items-center gap-1.5 rounded-full border border-border/70 bg-background/90 px-3 py-0.5 text-[10px] font-semibold uppercase tracking-widest text-muted-foreground backdrop-blur">
            {tx("cafeEntrance")}
          </div>
        </div>
      </div>

      {/* Selected Table Quick Inspector */}
      {selected ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border/80 bg-card/85 p-3.5 text-xs">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-bold text-foreground">
                {tx("table")} {selected.tableNumber}
              </span>
              <span className="rounded-full bg-muted px-2.5 py-0.5 text-[11px] font-medium text-muted-foreground">
                {selected.zone} · {selected.capacity} {tx("seats")}
              </span>
              <span className="rounded-full border border-border px-2 py-0.5 text-[11px] font-semibold">
                {tx((STATUS_STYLE[selected.status] ?? DEFAULT_STATUS_STYLE).label)}
              </span>
              {selected.activeOrderNumber ? (
                <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/15 px-2 py-0.5 font-mono text-[11px] font-semibold text-amber-700 dark:text-amber-300">
                  <Clock className="h-3 w-3" />
                  {selected.activeOrderNumber}
                  {selected.waitMinutes != null ? ` ${tx("min3", { v0: selected.waitMinutes })}` : ""}
                </span>
              ) : null}
            </div>
            <div className="flex flex-wrap items-center gap-3 text-[11px] text-muted-foreground">
              {selected.assignedServerName ? (
                <span className="inline-flex items-center gap-1">
                  <UserCheck className="h-3 w-3 text-brass" />
                  {tx("waiter2")}{" "}
                  <strong className="text-foreground">{selected.assignedServerName}</strong>
                </span>
              ) : null}
              {selected.notes ? (
                <span>
                  {tx("landmarkLabel")} {selected.notes}
                </span>
              ) : null}
              {selected.nextReservationName ? (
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
              ) : null}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            {onStatusChange ? (
              <>
                {(["available", "occupied", "reserved", "needs_cleaning"] as TableStatus[]).map(
                  (stKey) => (
                    <Button
                      key={stKey}
                      size="sm"
                      type="button"
                      variant={selected.status === stKey ? "primary" : "secondary"}
                      onClick={() => onStatusChange(selected.id, stKey)}
                    >
                      {tx((STATUS_STYLE[stKey] ?? DEFAULT_STATUS_STYLE).label)}
                    </Button>
                  )
                )}
              </>
            ) : null}
            {onOpenQr ? (
              <Button
                size="sm"
                type="button"
                variant="gold"
                onClick={() => onOpenQr(selected)}
              >
                <QrCode className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{tx("tableQr")}</span>
              </Button>
            ) : null}
            {onAlertDelay && selected.deliveryDelayed ? (
              <Button
                size="sm"
                type="button"
                variant="destructive"
                onClick={() => onAlertDelay(selected)}
              >
                <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{tx("alertLate")}</span>
              </Button>
            ) : null}
          </div>
        </div>
      ) : null}
    </div>
  );
}
