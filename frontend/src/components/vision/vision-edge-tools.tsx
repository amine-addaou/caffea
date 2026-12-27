"use client";

import * as React from "react";
import {
  Check,
  Copy,
  Download,
  FileCode2,
  Printer,
  Radio,
  ShieldCheck,
  X,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { CameraDeviceData, VisionEventData } from "@/lib/api";

export const DEFAULT_STREET_PRIVACY_MASK = [
  {
    mask_id: "public_street_window",
    reason: "Masquer la voie publique extérieure (Loi 09-08 / CNDP)",
    polygon: [
      [0.0, 0.0],
      [1.0, 0.0],
      [1.0, 0.14],
      [0.0, 0.14],
    ],
  },
];

export const DEFAULT_CAFE_ZONES = [
  {
    zone_id: "z_seating_main",
    name: "Salle Principale",
    zone_type: "seating_area" as const,
    capacity: 24,
    polygon: [
      [0.05, 0.2],
      [0.54, 0.2],
      [0.54, 0.92],
      [0.05, 0.92],
    ],
  },
  {
    zone_id: "z_pickup",
    name: "Retrait Comptoir",
    zone_type: "counter_pickup" as const,
    polygon: [
      [0.58, 0.2],
      [0.95, 0.2],
      [0.95, 0.56],
      [0.58, 0.56],
    ],
  },
  {
    zone_id: "z_till",
    name: "Zone Caisse",
    zone_type: "till_zone" as const,
    polygon: [
      [0.58, 0.62],
      [0.95, 0.62],
      [0.95, 0.94],
      [0.58, 0.94],
    ],
  },
];

function computeHeartbeatState(lastHeartbeatAt: string | null): {
  label: string;
  variant: "sage" | "brass" | "terracotta" | "outline";
  pulse: boolean;
} {
  if (!lastHeartbeatAt) {
    return { label: "En attente de boîtier Edge", variant: "outline", pulse: false };
  }
  const diffSec = Math.max(0, Math.floor((Date.now() - new Date(lastHeartbeatAt).getTime()) / 1000));
  if (diffSec <= 180) {
    return {
      label: `Edge en ligne (${diffSec < 60 ? `${diffSec}s` : `${Math.floor(diffSec / 60)} min`})`,
      variant: "sage",
      pulse: true,
    };
  }
  if (diffSec <= 900) {
    return {
      label: `Signal tardif (${Math.floor(diffSec / 60)} min)`,
      variant: "brass",
      pulse: false,
    };
  }
  return {
    label: `Hors ligne (${Math.floor(diffSec / 60)} min)`,
    variant: "terracotta",
    pulse: false,
  };
}

export function EdgeHeartbeatBadge({
  lastHeartbeatAt,
  softwareVersion,
}: {
  lastHeartbeatAt: string | null;
  softwareVersion: string | null;
}) {
  const state = computeHeartbeatState(lastHeartbeatAt);
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <Badge variant={state.variant} className="inline-flex items-center gap-1.5">
        <Radio
          className={`h-3 w-3 ${state.pulse ? "animate-pulse" : ""}`}
          aria-hidden="true"
        />
        <span>{state.label}</span>
      </Badge>
      {softwareVersion ? (
        <Badge variant="outline" className="font-mono text-[10px]">
          {softwareVersion}
        </Badge>
      ) : null}
    </div>
  );
}

function toSvgPoints(rawPolygon: unknown): string {
  if (!Array.isArray(rawPolygon)) return "";
  return rawPolygon
    .filter((pt): pt is number[] => Array.isArray(pt) && pt.length >= 2)
    .map(([x, y]) => `${(Number(x) * 320).toFixed(1)},${(Number(y) * 180).toFixed(1)}`)
    .join(" ");
}

function zoneFillColor(zoneType: string): { fill: string; stroke: string } {
  if (zoneType === "seating_area") {
    return { fill: "rgba(92, 138, 102, 0.24)", stroke: "#5c8a66" };
  }
  if (zoneType === "till_zone") {
    return { fill: "rgba(196, 98, 69, 0.24)", stroke: "#c46245" };
  }
  return { fill: "rgba(194, 152, 74, 0.24)", stroke: "#c2984a" };
}

export function CameraZoneBlueprintSvg({ camera }: { camera: CameraDeviceData }) {
  const zones = camera.zones.length > 0 ? camera.zones : DEFAULT_CAFE_ZONES;
  const masks =
    camera.privacy_mask_zones.length > 0 ? camera.privacy_mask_zones : DEFAULT_STREET_PRIVACY_MASK;
  const isDefaultPreview = camera.zones.length === 0 && camera.privacy_mask_zones.length === 0;

  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between text-[11px] text-muted-foreground">
        <span className="font-medium text-foreground">
          Aperçu zones & masques RAM (normalisé 0–1)
        </span>
        {isDefaultPreview ? (
          <span className="font-mono text-[10px]">Prévisualisation par défaut</span>
        ) : null}
      </div>
      <svg
        viewBox="0 0 320 180"
        className="w-full rounded-xl border border-border bg-espresso-950/90"
        role="img"
        aria-label={`Plan des zones et masques de confidentialité pour ${camera.name}`}
      >
        <defs>
          <pattern
            id={`maskHatch-${camera.id}`}
            width="8"
            height="8"
            patternUnits="userSpaceOnUse"
            patternTransform="rotate(45)"
          >
            <rect width="8" height="8" fill="#0d0b0a" />
            <line x1="0" y1="0" x2="0" y2="8" stroke="#3f3630" strokeWidth="2" />
          </pattern>
        </defs>

        {/* Subtle reference grid */}
        <line x1="0" y1="90" x2="320" y2="90" stroke="rgba(255,255,255,0.10)" strokeDasharray="4 4" />
        <line x1="160" y1="0" x2="160" y2="180" stroke="rgba(255,255,255,0.08)" strokeDasharray="4 4" />

        {/* Operational Zones */}
        {zones.map((z, idx) => {
          const zObj = z as Record<string, unknown>;
          const pts = toSvgPoints(zObj.polygon ?? zObj.points);
          if (!pts) return null;
          const colors = zoneFillColor(String(zObj.zone_type ?? "seating_area"));
          const rawPoly = (zObj.polygon ?? zObj.points) as number[][];
          const lx = rawPoly[0] ? Number(rawPoly[0][0]) * 320 + 6 : 8;
          const ly = rawPoly[0] ? Number(rawPoly[0][1]) * 180 + 14 : 18;
          return (
            <g key={String(zObj.zone_id ?? idx)}>
              <polygon
                points={pts}
                fill={colors.fill}
                stroke={colors.stroke}
                strokeWidth="1.5"
              />
              <text x={lx} y={ly} fill="#f7f1e7" fontSize="9" fontFamily="monospace">
                {String(zObj.name ?? zObj.zone_id ?? "Zone")}
              </text>
            </g>
          );
        })}

        {/* Privacy Masks (Blacked out in RAM before inference) */}
        {masks.map((m, idx) => {
          const mObj = m as Record<string, unknown>;
          const pts = toSvgPoints(mObj.polygon ?? mObj.points);
          if (!pts) return null;
          return (
            <g key={String(mObj.mask_id ?? idx)}>
              <polygon
                points={pts}
                fill={`url(#maskHatch-${camera.id})`}
                stroke="#d6a34f"
                strokeWidth="1"
                strokeDasharray="3 2"
              />
              <text x="10" y="16" fill="#d6a34f" fontSize="8.5" fontFamily="monospace">
                MASQUE RAM LOI 09-08 (NOIRCI AVANT INFÉRENCE)
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export function buildEdgeConfigJson(camera: CameraDeviceData): string {
  const zones = (camera.zones.length > 0 ? camera.zones : DEFAULT_CAFE_ZONES).map((z) => {
    const zObj = z as Record<string, unknown>;
    return {
      zone_id: String(zObj.zone_id ?? "z_main"),
      name: String(zObj.name ?? "Zone"),
      zone_type: String(zObj.zone_type ?? "seating_area"),
      ...(zObj.capacity ? { capacity: Number(zObj.capacity) } : {}),
      polygon: zObj.polygon ?? zObj.points ?? [],
    };
  });
  const masks = (
    camera.privacy_mask_zones.length > 0
      ? camera.privacy_mask_zones
      : DEFAULT_STREET_PRIVACY_MASK
  ).map((m) => {
    const mObj = m as Record<string, unknown>;
    return {
      mask_id: String(mObj.mask_id ?? "privacy_mask_1"),
      reason: String(mObj.reason ?? "Law 09-08 privacy mask"),
      points: mObj.polygon ?? mObj.points ?? [],
    };
  });

  const payload = {
    api_base_url: "https://caffea-ma.vercel.app/api/v1",
    edge_node_id: `edge-${camera.id.slice(0, 8)}`,
    sqlite_outbox_path: "/var/lib/caffea-edge/outbox.sqlite3",
    sync_interval_seconds: 5.0,
    heartbeat_interval_seconds: 60.0,
    software_version: camera.edge_software_version || "edge-worker-1.0.0",
    cameras: [
      {
        camera_id: camera.id,
        name: camera.name,
        rtsp_url: "${CAM_1_RTSP_URL}",
        edge_ingest_token: "${CAM_1_EDGE_TOKEN}",
        target_fps: 3.0,
        model_path: "/models/rtdetr-r18-apache2.onnx",
        model_class_profile: "coco",
        enabled_modules: camera.enabled_modules,
        privacy_masks: masks,
        zones,
      },
    ],
  };
  return JSON.stringify(payload, null, 2);
}

export function EdgeConfigExportButton({ camera }: { camera: CameraDeviceData }) {
  const [copied, setCopied] = React.useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(buildEdgeConfigJson(camera));
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard API may be unavailable in restricted contexts
    }
  };

  const handleDownload = () => {
    const blob = new Blob([buildEdgeConfigJson(camera)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `edge-config-${camera.id.slice(0, 8)}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="inline-flex items-center gap-1.5">
      <Button size="sm" variant="secondary" type="button" onClick={() => void handleCopy()}>
        {copied ? (
          <Check className="h-3.5 w-3.5 text-sage" aria-hidden="true" />
        ) : (
          <Copy className="h-3.5 w-3.5" aria-hidden="true" />
        )}
        <span>{copied ? "config.json copié" : "Copier config.json"}</span>
      </Button>
      <Button
        size="sm"
        variant="secondary"
        type="button"
        onClick={handleDownload}
        title="Télécharger edge/config.json (zéro secret intégré)"
      >
        <Download className="h-3.5 w-3.5" aria-hidden="true" />
        <FileCode2 className="h-3.5 w-3.5" aria-hidden="true" />
      </Button>
    </div>
  );
}

export function CndpSignagePrintModal({
  open,
  onClose,
  cafeName,
  cndpReference,
}: {
  open: boolean;
  onClose: () => void;
  cafeName: string;
  cndpReference?: string | null;
}) {
  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label="Affiche légale CNDP Loi 09-08"
    >
      <div className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-2xl border border-border bg-card p-6 shadow-2xl">
        <div className="mb-4 flex items-center justify-between gap-3 border-b border-border pb-3 print:hidden">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-5 w-5 text-sage" aria-hidden="true" />
            <h2 className="font-editorial text-xl font-semibold">
              Affiche Légale Entrée Café — Loi 09-08 / CNDP (FR / العربية)
            </h2>
          </div>
          <div className="flex items-center gap-2">
            <Button size="sm" variant="primary" type="button" onClick={() => window.print()}>
              <Printer className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Imprimer</span>
            </Button>
            <Button size="sm" variant="secondary" type="button" onClick={onClose}>
              <X className="h-4 w-4" aria-hidden="true" />
            </Button>
          </div>
        </div>

        <div className="space-y-5">
          <div className="rounded-xl border-2 border-foreground/20 bg-background p-5">
            <p className="font-mono text-xs font-semibold uppercase tracking-wider text-primary">
              INFORMATION — ANALYSE ANONYME D&apos;AFFLUENCE & QUALITÉ DE SERVICE
            </p>
            <p className="mt-2 text-sm leading-relaxed text-foreground">
              Cet établissement (<strong>{cafeName}</strong>) utilise des capteurs optiques traités
              exclusivement en local (<strong>aucune vidéo envoyée dans le cloud</strong> et{" "}
              <strong>aucune reconnaissance faciale</strong>) afin d&apos;estimer l&apos;affluence
              et réduire les temps d&apos;attente au comptoir.
            </p>
            <p className="mt-2 text-xs text-muted-foreground">
              Conformément à la <strong>Loi marocaine n° 09-08</strong> relative à la protection
              des personnes physiques à l&apos;égard du traitement des données à caractère
              personnel, vous disposez d&apos;un droit d&apos;accès, de rectification et
              d&apos;opposition auprès de la direction de l&apos;établissement.
            </p>
            <p className="mt-2 font-mono text-xs text-foreground">
              Référence CNDP : {cndpReference || "[À compléter après déclaration CNDP]"}
            </p>
          </div>

          <div
            dir="rtl"
            className="rounded-xl border-2 border-foreground/20 bg-background p-5 text-right"
          >
            <p className="text-xs font-bold text-primary">
              إشعار — قياس الإقبال وجودة الخدمة بشكل مجهول الهوية
            </p>
            <p className="mt-2 text-sm leading-relaxed text-foreground">
              يستعمل هذا المقهى (<strong>{cafeName}</strong>) مستشعرات بصرية تشتغل محلياً فقط (
              <strong>بدون إرسال أي فيديو إلى السحابة</strong> و
              <strong>بدون أي تقنية للتعرف على الوجوه</strong>) بهدف قياس نسبة الإقبال وتحسين
              سرعة الخدمة وتقليص أوقات الانتظار.
            </p>
            <p className="mt-2 text-xs text-muted-foreground">
              طبقاً للقانون المغربي رقم <strong>09-08</strong> المتعلق بحماية الأشخاص الذاتيين
              تجاه معالجة المعطيات ذات الطابع الشخصي، يمكنكم ممارسة حقوقكم في الولوج والتصحيح
              والتعرض لدى إدارة المقهى.
            </p>
            <p className="mt-2 text-xs font-semibold text-foreground">
              مرجع اللجنة الوطنية (CNDP) : {cndpReference || "[يُستكمل بعد إيداع التصريح]"}
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}

export function VisionTrafficChart({ events }: { events: VisionEventData[] }) {
  const chartData = React.useMemo(() => {
    return [...events]
      .reverse()
      .slice(-24)
      .map((ev) => ({
        time: new Date(ev.captured_at).toLocaleTimeString([], {
          hour: "2-digit",
          minute: "2-digit",
        }),
        inCount: ev.people_in ?? 0,
        outCount: ev.people_out ?? 0,
        occupancy: ev.occupancy_count ?? 0,
      }));
  }, [events]);

  if (chartData.length === 0) return null;

  return (
    <div className="mb-4 h-56 w-full rounded-xl border border-border bg-card p-3">
      <p className="mb-2 text-xs font-medium text-muted-foreground">
        Courbe anonymisée d&apos;affluence & occupation (24 derniers points Edge)
      </p>
      <ResponsiveContainer width="100%" height="85%">
        <AreaChart data={chartData}>
          <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
          <XAxis dataKey="time" tick={{ fontSize: 10 }} />
          <YAxis tick={{ fontSize: 10 }} allowDecimals={false} />
          <Tooltip />
          <Area
            type="monotone"
            dataKey="occupancy"
            name="Occupation"
            stroke="#5c8a66"
            fill="#5c8a66"
            fillOpacity={0.22}
          />
          <Area
            type="monotone"
            dataKey="inCount"
            name="Entrées"
            stroke="#c2984a"
            fill="#c2984a"
            fillOpacity={0.18}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
