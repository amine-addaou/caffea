"use client";

import * as React from "react";
import {
  Check,
  ChevronDown,
  Copy,
  Download,
  FileCode2,
  Laptop,
  Maximize2,
  Minimize2,
  Printer,
  QrCode,
  Radio,
  ScanEye,
  Server,
  ShieldCheck,
  Smartphone,
  Sparkles,
  Video,
  VideoOff,
  X,
} from "lucide-react";
import QRCode from "qrcode";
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
import {
  buildCafeZonePolygons,
  captureMaskedHdFrameJpeg,
  createMultiScaleWorkspace,
  loadSmartCafeModel,
  mapHdVisionResponse,
  runMultiScaleCafeInference,
  type CocoSsdModelLike,
  type MultiScaleWorkspace,
  type SmartCafeBox,
  type SmartCafeSceneSummary,
} from "@/components/vision/smart-cafe-detector";
import { createViewerPeerAndOffer } from "@/components/vision/webrtc-helpers";
import {
  analyzeCameraFrameHd,
  createCameraWebRTCOffer,
  fetchCameraWebRTCSignal,
  ingestBrowserVisionEvent,
  type BrowserVisionIngestPayload,
  type CameraDeviceData,
  type VisionEventData,
  type VisionHdStockObservationData,
} from "@/lib/api";

export const DEFAULT_STREET_PRIVACY_MASK = [
  {
    mask_id: "public_street_window",
    reason: "Masquer la voie publique extérieure (Loi 09-08 / CNDP)",
    polygon: [
      [0.0, 0.0],
      [1.0, 0.0],
      [1.0, 0.09],
      [0.0, 0.09],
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
    return { label: "En attente de connexion", variant: "outline", pulse: false };
  }
  const diffSec = Math.max(0, Math.floor((Date.now() - new Date(lastHeartbeatAt).getTime()) / 1000));
  if (diffSec <= 180) {
    return {
      label: `Caméra en ligne (${diffSec < 60 ? `${diffSec}s` : `${Math.floor(diffSec / 60)} min`})`,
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
    .map(([x, y]) => `${(Number(x) * 1000).toFixed(1)},${(Number(y) * 1000).toFixed(1)}`)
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

export function CameraZoneBlueprintSvg({
  camera,
  onTelemetrySent,
}: {
  camera: CameraDeviceData;
  onTelemetrySent?: () => void;
}) {
  const zones = camera.zones.length > 0 ? camera.zones : DEFAULT_CAFE_ZONES;
  const masks =
    camera.privacy_mask_zones.length > 0 ? camera.privacy_mask_zones : DEFAULT_STREET_PRIVACY_MASK;

  const videoRef = React.useRef<HTMLVideoElement | null>(null);
  const streamRef = React.useRef<MediaStream | null>(null);
  const workspaceRef = React.useRef<MultiScaleWorkspace | null>(null);
  const modelRef = React.useRef<CocoSsdModelLike | null>(null);
  const detectingRef = React.useRef<boolean>(false);
  const pendingInRef = React.useRef<number>(0);
  const pendingOutRef = React.useRef<number>(0);
  const onTelemetrySentRef = React.useRef(onTelemetrySent);
  React.useEffect(() => {
    onTelemetrySentRef.current = onTelemetrySent;
  }, [onTelemetrySent]);

  // Persistent counter state in ref so dashboard refreshes NEVER reset committedOcc
  const trackerStateRef = React.useRef({
    occWindow: [] as number[],
    committedOcc: 0,
    pendingTarget: null as number | null,
    pendingSinceMs: 0,
    counterSinceMs: null as number | null,
    tillActive: false,
    prevDrinksOnCounter: 0,
    drinksServedPending: 0,
    lastPushedSignature: "",
    lastPushMs: 0,
  });
  const latestMetricsRef = React.useRef<{
    occupancy: number;
    capacity: number;
    queue: number;
    waitSec: number;
    tillInteractions: number;
    confidence: number;
    scene: SmartCafeSceneSummary;
  }>({
    occupancy: 0,
    capacity: 24,
    queue: 0,
    waitSec: 0,
    tillInteractions: 0,
    confidence: 0.85,
    scene: {
      personsTotal: 0,
      clientsInRoom: 0,
      clientsAtCounter: 0,
      staffAtCounter: 0,
      drinksOnCounter: 0,
      drinksInRoom: 0,
      tablesOccupiedVision: 0,
      tablesFreeVision: 0,
      tablesWaitingService: 0,
      tablesNeedingCleanup: 0,
      stockContainersVisible: 0,
      avgConfidence: 0.85,
    },
  });

  const isIpCamera = Boolean(camera.rtsp_host_masked);
  const [liveOn, setLiveOn] = React.useState(false);
  const [webrtcMode, setWebrtcMode] = React.useState<"idle" | "connecting" | "connected" | "error">(
    "idle"
  );
  const [webrtcError, setWebrtcError] = React.useState<string | null>(null);
  const webrtcPeerRef = React.useRef<RTCPeerConnection | null>(null);
  const webrtcVideoRef = React.useRef<HTMLVideoElement | null>(null);
  const webrtcPollRef = React.useRef<number | null>(null);

  const [edgePreviewOn, setEdgePreviewOn] = React.useState(false);
  const [edgePreviewError, setEdgePreviewError] = React.useState(false);
  const [edgeStreamNonce, setEdgeStreamNonce] = React.useState(0);
  const [showZonesOverlay, setShowZonesOverlay] = React.useState(false);
  const [edgeLiveStats, setEdgeLiveStats] = React.useState<{
    personsNow: number;
    entriesTotal: number;
    lastSync: string | null;
  }>({ personsNow: 0, entriesTotal: 0, lastSync: null });
  const lastSyncedEntriesRef = React.useRef<number>(0);
  const lastSyncedExitsRef = React.useRef<number>(0);
  const lastSyncedTillRef = React.useRef<number>(0);
  const [darkCameraWarning, setDarkCameraWarning] = React.useState(false);
  const [uploadedMediaUrl, setUploadedMediaUrl] = React.useState<string | null>(null);
  const [uploadedMediaType, setUploadedMediaType] = React.useState<"video" | "image" | null>(null);
  const uploadedImgRef = React.useRef<HTMLImageElement | null>(null);
  const fileInputRef = React.useRef<HTMLInputElement | null>(null);
  const [videoDims, setVideoDims] = React.useState<string | null>(null);
  const [mediaAspect, setMediaAspect] = React.useState<{ w: number; h: number }>({ w: 16, h: 9 });
  const [selectedDeviceId, setSelectedDeviceId] = React.useState<string>("");
  const [detections, setDetections] = React.useState<SmartCafeBox[]>([]);
  const [camError, setCamError] = React.useState<string | null>(null);
  const [hdEngineMode, setHdEngineMode] = React.useState<"hd_ai" | "local">("local");
  const [hdScanning, setHdScanning] = React.useState(false);
  const [hdSummary, setHdSummary] = React.useState<string | null>(null);
  const [hdStockObs, setHdStockObs] = React.useState<VisionHdStockObservationData[]>([]);
  const [hdLatencyMs, setHdLatencyMs] = React.useState<number | null>(null);
  const [hdModelUsed, setHdModelUsed] = React.useState<string | null>(null);
  const [isFullscreen, setIsFullscreen] = React.useState(false);
  const monitorContainerRef = React.useRef<HTMLDivElement | null>(null);
  const hdInFlightRef = React.useRef(false);
  const hdBoxesRef = React.useRef<{ boxes: SmartCafeBox[]; atMs: number }>({
    boxes: [],
    atMs: 0,
  });
  const lastHdIngestMsRef = React.useRef<number>(0);
  const [liveStats, setLiveStats] = React.useState<{
    personsNow: number;
    clientsRoom: number;
    occupancy: number;
    capacity: number;
    queue: number;
    staffNow: number;
    drinksCounter: number;
    drinksRoom: number;
    drinksNow: number;
    tablesOcc: number;
    tablesWait: number;
    tablesClean: number;
    tablesFree: number;
    stockNow: number;
    entries: number;
    sentCount: number;
    lastSync: string | null;
  }>({
    personsNow: 0,
    clientsRoom: 0,
    occupancy: 0,
    capacity: 24,
    queue: 0,
    staffNow: 0,
    drinksCounter: 0,
    drinksRoom: 0,
    drinksNow: 0,
    tablesOcc: 0,
    tablesWait: 0,
    tablesClean: 0,
    tablesFree: 0,
    stockNow: 0,
    entries: 0,
    sentCount: 0,
    lastSync: null,
  });

  React.useEffect(() => {
    const onFsChange = () => {
      setIsFullscreen(Boolean(document.fullscreenElement));
    };
    document.addEventListener("fullscreenchange", onFsChange);
    return () => document.removeEventListener("fullscreenchange", onFsChange);
  }, []);

  const toggleFullscreen = async () => {
    try {
      if (document.fullscreenElement) {
        await document.exitFullscreen();
      } else if (monitorContainerRef.current?.requestFullscreen) {
        await monitorContainerRef.current.requestFullscreen();
      }
    } catch {
      // Ignore fullscreen denial on restricted WebViews
    }
  };

  const canSendTelemetry =
    camera.status === "active" &&
    camera.cndp_review_acknowledged &&
    camera.public_signage_confirmed;

  const stopLiveCamera = React.useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((tr) => tr.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
      videoRef.current.removeAttribute("src");
    }
    if (uploadedMediaUrl) {
      URL.revokeObjectURL(uploadedMediaUrl);
      setUploadedMediaUrl(null);
      setUploadedMediaType(null);
    }
    pendingInRef.current = 0;
    pendingOutRef.current = 0;
    hdBoxesRef.current = { boxes: [], atMs: 0 };
    setDetections([]);
    setVideoDims(null);
    setMediaAspect({ w: 16, h: 9 });
    setHdSummary(null);
    setHdStockObs([]);
    setHdEngineMode("local");
    setDarkCameraWarning(false);
    setLiveOn(false);
  }, [uploadedMediaUrl]);

  const stopWebrtcLive = React.useCallback(() => {
    if (webrtcPollRef.current !== null) {
      window.clearInterval(webrtcPollRef.current);
      webrtcPollRef.current = null;
    }
    if (webrtcPeerRef.current) {
      webrtcPeerRef.current.close();
      webrtcPeerRef.current = null;
    }
    if (webrtcVideoRef.current) {
      webrtcVideoRef.current.srcObject = null;
    }
    setWebrtcMode("idle");
    setWebrtcError(null);
  }, []);

  React.useEffect(() => {
    return () => {
      if (webrtcPollRef.current !== null) {
        window.clearInterval(webrtcPollRef.current);
      }
      if (webrtcPeerRef.current) {
        webrtcPeerRef.current.close();
      }
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((tr) => tr.stop());
      }
    };
  }, []);

  const handleToggleWebrtcLive = async () => {
    if (webrtcMode !== "idle") {
      stopWebrtcLive();
      return;
    }
    if (liveOn) stopLiveCamera();
    if (edgePreviewOn) setEdgePreviewOn(false);
    setWebrtcError(null);
    setWebrtcMode("connecting");

    try {
      const { pc, offerSdp } = await createViewerPeerAndOffer(
        (remoteStream) => {
          if (webrtcVideoRef.current) {
            webrtcVideoRef.current.srcObject = remoteStream;
            void webrtcVideoRef.current.play().catch(() => undefined);
          }
          setWebrtcMode("connected");
        },
        (state) => {
          if (state === "connected") {
            setWebrtcMode("connected");
          } else if (state === "failed" || state === "disconnected") {
            setWebrtcMode("error");
            setWebrtcError(
              "Connexion au téléphone interrompue. Vérifiez que la page caméra est ouverte sur votre téléphone."
            );
          }
        }
      );
      webrtcPeerRef.current = pc;

      const signal = await createCameraWebRTCOffer(camera.id, {
        offer_sdp: offerSdp,
        ice_candidates: [],
      });

      let attempts = 0;
      webrtcPollRef.current = window.setInterval(() => {
        attempts += 1;
        if (attempts > 20) {
          stopWebrtcLive();
          setWebrtcMode("error");
          setWebrtcError(
            "Le téléphone n'a pas répondu. Scannez le QR Code sur votre téléphone et cliquez sur « Démarrer la caméra IA »."
          );
          return;
        }
        void fetchCameraWebRTCSignal(camera.id, signal.session_code)
          .then(async (updated) => {
            if (updated.status === "answered" && updated.camera_answer_sdp) {
              if (webrtcPollRef.current !== null) {
                window.clearInterval(webrtcPollRef.current);
                webrtcPollRef.current = null;
              }
              if (webrtcPeerRef.current && !webrtcPeerRef.current.currentRemoteDescription) {
                await webrtcPeerRef.current.setRemoteDescription({
                  type: "answer",
                  sdp: updated.camera_answer_sdp,
                });
              }
            }
          })
          .catch(() => undefined);
      }, 1500);
    } catch {
      stopWebrtcLive();
      setWebrtcMode("error");
      setWebrtcError("Impossible d'ouvrir le flux en direct WebRTC.");
    }
  };

  // Load full MobileNetV2 multi-scale café AI locally in the browser (zero facial recognition)
  React.useEffect(() => {
    if (!liveOn && webrtcMode !== "connected") return;
    let cancelled = false;

    async function ensureModel() {
      if (modelRef.current) return;
      try {
        const loaded = await loadSmartCafeModel();
        if (!cancelled) {
          modelRef.current = loaded;
        }
      } catch {
        // Local fallback tracker optional when Gemini HD Vision is active
      }
    }

    void ensureModel();
    return () => {
      cancelled = true;
    };
  }, [liveOn, webrtcMode]);

  const runViewerHdScan = React.useCallback(
    async (forceScan = false) => {
      const isWebrtcLive = webrtcMode === "connected";
      if ((!liveOn && !isWebrtcLive) || hdInFlightRef.current) return;

      const video = isWebrtcLive ? webrtcVideoRef.current : videoRef.current;
      const img = uploadedImgRef.current;
      const usingImage =
        !isWebrtcLive &&
        uploadedMediaType === "image" &&
        Boolean(img && img.complete && img.naturalWidth > 0);
      const usingVideo =
        (isWebrtcLive || uploadedMediaType !== "image") &&
        Boolean(video && video.readyState >= 2 && video.videoWidth > 0);
      if (!usingImage && !usingVideo) return;

      const sourceEl = usingImage && img ? img : video;
      if (!sourceEl) return;

      if (!workspaceRef.current) {
        workspaceRef.current = createMultiScaleWorkspace();
      }
      const polys = buildCafeZonePolygons(
        zones as Array<Record<string, unknown>>,
        masks as Array<Record<string, unknown>>
      );

      const captured = captureMaskedHdFrameJpeg(
        sourceEl,
        workspaceRef.current,
        polys.maskPolys,
        1280,
        0.86
      );
      if (!captured) return;

      setMediaAspect((prev) =>
        prev.w === captured.width && prev.h === captured.height
          ? prev
          : { w: captured.width, h: captured.height }
      );
      setVideoDims(`${captured.width}×${captured.height}`);

      const msSinceLast = Date.now() - hdBoxesRef.current.atMs;
      if (!forceScan && captured.sceneDeltaScore < 0.008 && msSinceLast < 8000) {
        return;
      }

      // Single-caller coordination: when WebRTC is connected, phone pauses its own Gemini loop
      // so the PC viewer is the sole authoritative HD Vision ingester -> zero 503 contention!
      const shouldIngest = canSendTelemetry;

      hdInFlightRef.current = true;
      setHdScanning(true);
      try {
        const st = trackerStateRef.current;
        const res = await analyzeCameraFrameHd(camera.id, {
          masked_frame_jpeg_b64: captured.jpegBase64,
          auto_ingest: shouldIngest,
          previous_occupancy: st.committedOcc,
          previous_drinks_on_counter: st.prevDrinksOnCounter,
        });

        if (res.provider_used.startsWith("gemini_hd")) {
          const mapped = mapHdVisionResponse(res);
          const nowMs = Date.now();
          hdBoxesRef.current = { boxes: mapped.boxes, atMs: nowMs };
          if (shouldIngest && res.ingested_events > 0) {
            lastHdIngestMsRef.current = nowMs;
          }

          const guestsNow = mapped.scene.clientsInRoom + mapped.scene.clientsAtCounter;
          const addedEntry = Math.max(0, guestsNow - st.committedOcc);
          st.committedOcc = guestsNow;
          st.prevDrinksOnCounter = mapped.scene.drinksOnCounter;

          const seatingCap = Math.max(1, latestMetricsRef.current.capacity);
          latestMetricsRef.current = {
            ...latestMetricsRef.current,
            occupancy: Math.min(seatingCap, guestsNow),
            queue: mapped.scene.clientsAtCounter,
            confidence: mapped.scene.avgConfidence,
            scene: mapped.scene,
          };

          setHdEngineMode("hd_ai");
          setHdModelUsed(res.model_used);
          setHdSummary(res.operational_summary_fr);
          setHdStockObs(mapped.stockObservations);
          setHdLatencyMs(res.latency_ms);
          setDetections(mapped.boxes);
          setLiveStats((s) => ({
            ...s,
            personsNow: guestsNow,
            clientsRoom: mapped.scene.clientsInRoom,
            occupancy: Math.min(seatingCap, guestsNow),
            queue: mapped.scene.clientsAtCounter,
            staffNow: mapped.scene.staffAtCounter,
            drinksCounter: mapped.scene.drinksOnCounter,
            drinksRoom: mapped.scene.drinksInRoom,
            drinksNow: mapped.scene.drinksOnCounter + mapped.scene.drinksInRoom,
            tablesOcc: mapped.scene.tablesOccupiedVision,
            tablesWait: mapped.scene.tablesWaitingService,
            tablesClean: mapped.scene.tablesNeedingCleanup,
            tablesFree: mapped.scene.tablesFreeVision,
            stockNow: mapped.scene.stockContainersVisible,
            entries: s.entries + addedEntry,
            sentCount: s.sentCount + res.ingested_events,
            lastSync: new Date().toLocaleTimeString([], {
              hour: "2-digit",
              minute: "2-digit",
              second: "2-digit",
            }),
          }));
          onTelemetrySentRef.current?.();
        }
      } catch {
        // Preserve last valid HD boxes smoothly on transient errors — never wipe blank!
      } finally {
        hdInFlightRef.current = false;
        setHdScanning(false);
      }
    },
    [
      liveOn,
      webrtcMode,
      uploadedMediaType,
      zones,
      masks,
      camera.id,
      canSendTelemetry,
    ]
  );

  // Dual-Brain HD Vision + aspect-true local tracker loop
  React.useEffect(() => {
    const isWebrtcLive = webrtcMode === "connected";
    if (!liveOn && !isWebrtcLive) return;

    if (!workspaceRef.current) {
      workspaceRef.current = createMultiScaleWorkspace();
    }
    const workspace = workspaceRef.current;

    const seatingZone = zones.find(
      (z) => String((z as Record<string, unknown>).zone_type ?? "") === "seating_area"
    ) as Record<string, unknown> | undefined;
    const pickupZone = zones.find(
      (z) => String((z as Record<string, unknown>).zone_type ?? "") === "counter_pickup"
    ) as Record<string, unknown> | undefined;
    const tillZone = zones.find(
      (z) => String((z as Record<string, unknown>).zone_type ?? "") === "till_zone"
    ) as Record<string, unknown> | undefined;

    const seatingCapacity = Math.max(1, Number(seatingZone?.capacity ?? 24));
    const polys = buildCafeZonePolygons(
      zones as Array<Record<string, unknown>>,
      masks as Array<Record<string, unknown>>
    );

    const st = trackerStateRef.current;
    let pushing = false;

    const emitTelemetryNow = () => {
      if (isWebrtcLive) {
        onTelemetrySentRef.current?.();
        return;
      }
      if (!canSendTelemetry || !modelRef.current || pushing) return;
      // Skip local fallback push if Gemini HD Vision already ingested within the last 12 s
      if (Date.now() - lastHdIngestMsRef.current < 12000) return;

      const m = latestMetricsRef.current;
      const inDelta = pendingInRef.current;
      const outDelta = pendingOutRef.current;
      const drinksDelta = st.drinksServedPending;
      pendingInRef.current = 0;
      pendingOutRef.current = 0;
      st.drinksServedPending = 0;
      st.lastPushMs = Date.now();

      const sceneMeta: Record<string, unknown> = {
        source: "browser_multiscale_ai",
        privacy_mask_applied: true,
        clients_in_room: m.scene.clientsInRoom,
        clients_at_counter: m.scene.clientsAtCounter,
        staff_at_counter: m.scene.staffAtCounter,
        drinks_on_counter: m.scene.drinksOnCounter,
        drinks_in_room: m.scene.drinksInRoom,
        tables_occupied_vision: m.scene.tablesOccupiedVision,
        tables_waiting_service: m.scene.tablesWaitingService,
        tables_needing_cleanup: m.scene.tablesNeedingCleanup,
        stock_containers_visible: m.scene.stockContainersVisible,
        drinks_served_delta: drinksDelta,
      };

      const payloads: BrowserVisionIngestPayload[] = [];
      if (camera.enabled_modules.includes("occupancy_intelligence")) {
        payloads.push({
          event_type: "occupancy_snapshot",
          zone_id: String(seatingZone?.zone_id ?? "z_seating_main"),
          zone_name: String(seatingZone?.name ?? "Salle Principale"),
          occupancy_count: m.occupancy,
          occupancy_capacity: m.capacity,
          confidence: m.confidence,
          model_name: "caffea-multiscale-v3",
          edge_node_id: `browser-${camera.id.slice(0, 8)}`,
          metadata_json: sceneMeta,
        });
      }
      if (camera.enabled_modules.includes("people_counting") && (inDelta > 0 || outDelta > 0)) {
        payloads.push({
          event_type: "people_count",
          zone_id: String(seatingZone?.zone_id ?? "z_seating_main"),
          zone_name: String(seatingZone?.name ?? "Salle Principale"),
          people_in: inDelta,
          people_out: outDelta,
          confidence: m.confidence,
          model_name: "caffea-multiscale-v3",
          edge_node_id: `browser-${camera.id.slice(0, 8)}`,
          metadata_json: sceneMeta,
        });
      }
      if (camera.enabled_modules.includes("counter_eye")) {
        payloads.push({
          event_type: "counter_eye",
          zone_id: String(pickupZone?.zone_id ?? "z_pickup"),
          zone_name: String(pickupZone?.name ?? "Retrait Comptoir"),
          counter_stage: "pickup",
          queue_length: m.queue,
          avg_wait_seconds: m.waitSec,
          confidence: m.confidence,
          model_name: "caffea-multiscale-v3",
          edge_node_id: `browser-${camera.id.slice(0, 8)}`,
          metadata_json: sceneMeta,
        });
      }
      if (camera.enabled_modules.includes("smart_till_check") && m.tillInteractions > 0) {
        const tillObs = m.tillInteractions;
        latestMetricsRef.current.tillInteractions = 0;
        payloads.push({
          event_type: "smart_till_check",
          zone_id: String(tillZone?.zone_id ?? "z_till"),
          zone_name: String(tillZone?.name ?? "Zone Caisse"),
          observed_till_interactions: tillObs,
          window_minutes: 5,
          confidence: m.confidence,
          model_name: "caffea-multiscale-v3",
          edge_node_id: `browser-${camera.id.slice(0, 8)}`,
          metadata_json: sceneMeta,
        });
      }

      if (payloads.length === 0) return;
      pushing = true;
      void Promise.all(payloads.map((p) => ingestBrowserVisionEvent(camera.id, p)))
        .then(() => {
          setLiveStats((s) => ({
            ...s,
            sentCount: s.sentCount + payloads.length,
            lastSync: new Date().toLocaleTimeString([], {
              hour: "2-digit",
              minute: "2-digit",
              second: "2-digit",
            }),
          }));
          onTelemetrySentRef.current?.();
        })
        .catch(() => undefined)
        .finally(() => {
          pushing = false;
        });
    };

    const initialHdTimer = window.setTimeout(() => {
      void runViewerHdScan(true);
    }, 500);

    const hdInterval = window.setInterval(() => {
      void runViewerHdScan(false);
    }, 3500);

    const analyzeInterval = window.setInterval(() => {
      const video = isWebrtcLive ? webrtcVideoRef.current : videoRef.current;
      const img = uploadedImgRef.current;
      const model = modelRef.current;
      if (!model || detectingRef.current) return;

      // Never mix hardcoded COCO-SSD boxes on top of authoritative Gemini HD Vision results!
      const nowCheck = Date.now();
      if (hdBoxesRef.current.atMs > 0 && nowCheck - hdBoxesRef.current.atMs < 35000) {
        return;
      }
      // While Gemini HD Vision is actively scanning, never flash messy COCO-SSD guesses
      if (hdInFlightRef.current) {
        return;
      }

      const usingImage =
        !isWebrtcLive && uploadedMediaType === "image" && img && img.complete && img.naturalWidth > 0;
      const usingVideo =
        (isWebrtcLive || uploadedMediaType !== "image") &&
        video &&
        video.readyState >= 2 &&
        video.videoWidth > 0;
      if (!usingImage && !usingVideo) return;

      const sourceEl = usingImage && img ? img : video;
      if (!sourceEl) return;

      detectingRef.current = true;
      void runMultiScaleCafeInference(sourceEl, model, workspace, polys)
        .then(({ boxes: localBoxes, scene, naturalWidth, naturalHeight }) => {
          if (naturalWidth > 0 && naturalHeight > 0) {
            setMediaAspect((prev) =>
              prev.w === naturalWidth && prev.h === naturalHeight
                ? prev
                : { w: naturalWidth, h: naturalHeight }
            );
            setVideoDims(`${naturalWidth}×${naturalHeight}`);
          }

          // Check if local webcam feed is completely black
          if (!isWebrtcLive && !usingImage) {
            const fCtx = workspace.hdCanvas.getContext("2d", { willReadFrequently: true });
            if (fCtx) {
              const sw = workspace.hdCanvas.width;
              const sh = workspace.hdCanvas.height;
              const sample = fCtx.getImageData(
                0,
                Math.floor(sh * 0.2),
                sw,
                Math.max(16, Math.floor(sh * 0.6))
              ).data;
              let lumaSum = 0;
              let sampleCount = 0;
              for (let i = 0; i < sample.length; i += 256) {
                lumaSum +=
                  0.299 * (sample[i] ?? 0) +
                  0.587 * (sample[i + 1] ?? 0) +
                  0.114 * (sample[i + 2] ?? 0);
                sampleCount += 1;
              }
              setDarkCameraWarning(sampleCount > 0 ? lumaSum / sampleCount < 4.5 : false);
            }
          }

          const nowMs = Date.now();
          // Re-check after async inference in case Gemini HD Vision completed meanwhile
          if (hdBoxesRef.current.atMs > 0 && nowMs - hdBoxesRef.current.atMs < 24000) {
            return;
          }

          setHdEngineMode("local");
          if (scene.drinksOnCounter > st.prevDrinksOnCounter) {
            st.drinksServedPending += scene.drinksOnCounter - st.prevDrinksOnCounter;
          }
          st.prevDrinksOnCounter = scene.drinksOnCounter;

          const guestCount = scene.clientsInRoom + scene.clientsAtCounter;
          st.occWindow.push(guestCount);
          if (st.occWindow.length > 4) st.occWindow.shift();
          const sorted = [...st.occWindow].sort((a, b) => a - b);
          const stableCount = sorted[Math.floor(sorted.length / 2)] ?? 0;

          let addedEntry = 0;
          if (stableCount === st.committedOcc) {
            st.pendingTarget = null;
            st.pendingSinceMs = 0;
          } else {
            if (st.pendingTarget !== stableCount) {
              st.pendingTarget = stableCount;
              st.pendingSinceMs = nowMs;
            }
            const elapsedSec = (nowMs - st.pendingSinceMs) / 1000;
            if (stableCount > st.committedOcc && elapsedSec >= 1.2) {
              addedEntry = stableCount - st.committedOcc;
              pendingInRef.current += addedEntry;
              st.committedOcc = stableCount;
              st.pendingTarget = null;
            } else if (stableCount < st.committedOcc && elapsedSec >= 4.0) {
              pendingOutRef.current += st.committedOcc - stableCount;
              st.committedOcc = stableCount;
              st.pendingTarget = null;
            }
          }

          let estWaitSec = 0;
          if (scene.clientsAtCounter > 0) {
            if (st.counterSinceMs === null) st.counterSinceMs = nowMs;
            estWaitSec = Math.round((nowMs - st.counterSinceMs) / 1000);
          } else {
            st.counterSinceMs = null;
          }

          if (scene.staffAtCounter > 0 && !st.tillActive) {
            st.tillActive = true;
            latestMetricsRef.current.tillInteractions += 1;
          } else if (scene.staffAtCounter === 0) {
            st.tillActive = false;
          }

          latestMetricsRef.current = {
            occupancy: Math.min(seatingCapacity, st.committedOcc),
            capacity: seatingCapacity,
            queue: scene.clientsAtCounter,
            waitSec: estWaitSec,
            tillInteractions: latestMetricsRef.current.tillInteractions,
            confidence: scene.avgConfidence,
            scene,
          };

          setDetections(localBoxes);
          setLiveStats((s) => ({
            ...s,
            personsNow: st.committedOcc,
            clientsRoom: scene.clientsInRoom,
            occupancy: Math.min(seatingCapacity, Math.max(scene.clientsInRoom, st.committedOcc)),
            capacity: seatingCapacity,
            queue: scene.clientsAtCounter,
            staffNow: scene.staffAtCounter,
            drinksCounter: scene.drinksOnCounter,
            drinksRoom: scene.drinksInRoom,
            drinksNow: scene.drinksOnCounter + scene.drinksInRoom,
            tablesOcc: scene.tablesOccupiedVision,
            tablesWait: scene.tablesWaitingService,
            tablesClean: scene.tablesNeedingCleanup,
            stockNow: scene.stockContainersVisible,
            entries: s.entries + addedEntry,
          }));

          const sig = [
            st.committedOcc,
            scene.clientsAtCounter,
            scene.staffAtCounter,
            scene.drinksOnCounter,
            scene.drinksInRoom,
            scene.tablesWaitingService,
            scene.tablesNeedingCleanup,
            scene.stockContainersVisible,
          ].join(":");
          if (sig !== st.lastPushedSignature && nowMs - st.lastPushMs >= 1500) {
            st.lastPushedSignature = sig;
            emitTelemetryNow();
          }
        })
        .catch(() => undefined)
        .finally(() => {
          detectingRef.current = false;
        });
    }, 550);

    const emitInterval = window.setInterval(
      () => {
        emitTelemetryNow();
      },
      isWebrtcLive ? 3000 : 6000
    );

    return () => {
      window.clearTimeout(initialHdTimer);
      window.clearInterval(hdInterval);
      window.clearInterval(analyzeInterval);
      window.clearInterval(emitInterval);
    };
  }, [
    liveOn,
    webrtcMode,
    uploadedMediaType,
    canSendTelemetry,
    camera.id,
    camera.enabled_modules,
    zones,
    masks,
    runViewerHdScan,
  ]);

  const handleSelectTestFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((tr) => tr.stop());
      streamRef.current = null;
    }
    if (uploadedMediaUrl) {
      URL.revokeObjectURL(uploadedMediaUrl);
    }
    const url = URL.createObjectURL(file);
    const isImg = file.type.startsWith("image/");
    setCamError(null);
    setDarkCameraWarning(false);
    setUploadedMediaUrl(url);
    setUploadedMediaType(isImg ? "image" : "video");
    if (!isImg && videoRef.current) {
      videoRef.current.srcObject = null;
      videoRef.current.src = url;
      videoRef.current.loop = true;
      videoRef.current.muted = true;
      void videoRef.current.play().catch(() => undefined);
    }
    setLiveOn(true);
    e.target.value = "";
  };

  const startStream = React.useCallback(async (deviceId?: string) => {
    setCamError(null);
    if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia) {
      setCamError("Caméra directe non disponible sur ce navigateur.");
      return;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((tr) => tr.stop());
      streamRef.current = null;
    }
    try {
      const baseHd: MediaTrackConstraints = deviceId
        ? {
            deviceId: { exact: deviceId },
            width: { ideal: 1920, min: 1280 },
            height: { ideal: 1080, min: 720 },
            frameRate: { ideal: 30 },
          }
        : {
            facingMode: { ideal: "environment" },
            width: { ideal: 1920, min: 1280 },
            height: { ideal: 1080, min: 720 },
            frameRate: { ideal: 30 },
          };
      let stream: MediaStream;
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: baseHd, audio: false });
      } catch {
        const fallbackConstraint: MediaTrackConstraints = deviceId
          ? { deviceId: { exact: deviceId }, width: { ideal: 1280 }, height: { ideal: 720 } }
          : { facingMode: { ideal: "environment" }, width: { ideal: 1280 }, height: { ideal: 720 } };
        stream = await navigator.mediaDevices.getUserMedia({
          video: fallbackConstraint,
          audio: false,
        });
      }
      streamRef.current = stream;

      const video = videoRef.current;
      if (video) {
        video.srcObject = stream;
        video.muted = true;
        await video.play().catch(() => undefined);
      }
      setLiveOn(true);

      const activeTrack = stream.getVideoTracks()[0];
      const activeId = activeTrack?.getSettings()?.deviceId;
      if (activeId) setSelectedDeviceId(activeId);
    } catch {
      setCamError(
        "Autorisez l'accès caméra dans votre navigateur (et vérifiez qu'aucune autre application n'utilise la webcam)."
      );
    }
  }, []);

  // Poll live RT-DETR counts from 127.0.0.1:8765/stats.json and sync automatically via owner session
  React.useEffect(() => {
    if (!edgePreviewOn) return;
    let cancelled = false;
    let lastEmitAt = 0;

    const seatingZone = zones.find(
      (z) => String((z as Record<string, unknown>).zone_type ?? "") === "seating_area"
    ) as Record<string, unknown> | undefined;
    const seatingCapacity = Math.max(1, Number(seatingZone?.capacity ?? 24));

    const poll = async () => {
      try {
        const res = await fetch("http://127.0.0.1:8765/stats.json", { cache: "no-store" });
        if (!res.ok || cancelled) return;
        const data = (await res.json()) as {
          persons_now?: number;
          entries_total?: number;
          exits_total?: number;
          counter_queue?: number;
          avg_wait_seconds?: number;
          till_interactions?: number;
          confidence?: number;
          model_name?: string;
        };
        if (cancelled) return;

        const personsNow = Number(data.persons_now ?? 0);
        const entriesTotal = Number(data.entries_total ?? 0);
        const exitsTotal = Number(data.exits_total ?? 0);
        const counterQueue = Number(data.counter_queue ?? 0);
        const avgWaitSeconds = Number(data.avg_wait_seconds ?? 0);
        const tillTotal = Number(data.till_interactions ?? 0);
        const conf = Number(data.confidence ?? 0.85) || 0.85;
        const modelName = String(data.model_name || "rtdetr-r18-apache2-onnx");

        setEdgeLiveStats((prev) => ({ ...prev, personsNow, entriesTotal }));

        const nowMs = Date.now();
        if (!canSendTelemetry || nowMs - lastEmitAt < 8000) return;
        lastEmitAt = nowMs;

        const inDelta = Math.max(0, entriesTotal - lastSyncedEntriesRef.current);
        const outDelta = Math.max(0, exitsTotal - lastSyncedExitsRef.current);
        const tillDelta = Math.max(0, tillTotal - lastSyncedTillRef.current);
        lastSyncedEntriesRef.current = entriesTotal;
        lastSyncedExitsRef.current = exitsTotal;
        lastSyncedTillRef.current = tillTotal;

        const payloads: BrowserVisionIngestPayload[] = [];
        if (camera.enabled_modules.includes("occupancy_intelligence")) {
          payloads.push({
            event_type: "occupancy_snapshot",
            zone_id: String(seatingZone?.zone_id ?? "z_seating_main"),
            zone_name: String(seatingZone?.name ?? "Salle Principale"),
            occupancy_count: Math.min(seatingCapacity, personsNow),
            occupancy_capacity: seatingCapacity,
            confidence: conf,
            model_name: modelName,
            edge_node_id: `edge-${camera.id.slice(0, 8)}`,
            metadata_json: { source: "edge_rtdetr_live_sync", privacy_mask_applied: true },
          });
        }
        if (camera.enabled_modules.includes("people_counting") && (inDelta > 0 || outDelta > 0)) {
          payloads.push({
            event_type: "people_count",
            zone_id: String(seatingZone?.zone_id ?? "z_seating_main"),
            zone_name: String(seatingZone?.name ?? "Salle Principale"),
            people_in: inDelta,
            people_out: outDelta,
            confidence: conf,
            model_name: modelName,
            edge_node_id: `edge-${camera.id.slice(0, 8)}`,
            metadata_json: { source: "edge_rtdetr_live_sync", privacy_mask_applied: true },
          });
        }
        if (camera.enabled_modules.includes("counter_eye")) {
          payloads.push({
            event_type: "counter_eye",
            zone_id: "z_pickup",
            zone_name: "Retrait Comptoir",
            counter_stage: "pickup",
            queue_length: counterQueue,
            avg_wait_seconds: avgWaitSeconds,
            confidence: conf,
            model_name: modelName,
            edge_node_id: `edge-${camera.id.slice(0, 8)}`,
            metadata_json: { source: "edge_rtdetr_live_sync", privacy_mask_applied: true },
          });
        }
        if (camera.enabled_modules.includes("smart_till_check") && tillDelta > 0) {
          payloads.push({
            event_type: "smart_till_check",
            zone_id: "z_till",
            zone_name: "Zone Caisse",
            observed_till_interactions: tillDelta,
            window_minutes: 5,
            confidence: conf,
            model_name: modelName,
            edge_node_id: `edge-${camera.id.slice(0, 8)}`,
            metadata_json: { source: "edge_rtdetr_live_sync", privacy_mask_applied: true },
          });
        }

        if (payloads.length > 0) {
          await Promise.all(payloads.map((p) => ingestBrowserVisionEvent(camera.id, p)));
          if (!cancelled) {
            setEdgeLiveStats((prev) => ({
              ...prev,
              lastSync: new Date().toLocaleTimeString([], {
                hour: "2-digit",
                minute: "2-digit",
                second: "2-digit",
              }),
            }));
            onTelemetrySent?.();
          }
        }
      } catch {
        // Ignore transient loopback poll errors
      }
    };

    void poll();
    const timer = window.setInterval(() => void poll(), 2500);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [edgePreviewOn, canSendTelemetry, camera.id, camera.enabled_modules, zones, onTelemetrySent]);

  const handleToggleEdgePreview = () => {
    if (edgePreviewOn) {
      setEdgePreviewOn(false);
      setEdgePreviewError(false);
      return;
    }
    if (liveOn) stopLiveCamera();
    setEdgePreviewError(false);
    setEdgeStreamNonce((n) => n + 1);
    setEdgePreviewOn(true);
  };

  const handleToggleLiveCamera = async () => {
    if (liveOn) {
      stopLiveCamera();
      return;
    }
    if (edgePreviewOn) setEdgePreviewOn(false);
    await startStream(selectedDeviceId || undefined);
  };

  return (
    <div className="space-y-2.5">
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted-foreground">
        <div>
          <span className="font-semibold text-foreground">
            {isIpCamera ? "Caméra de surveillance en direct" : "Flux caméra en direct"}
          </span>
          <p className="text-[11px] text-muted-foreground">
            Analyse temps réel en salle, comptoir et caisse · Zéro vidéo enregistrée.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {liveOn || webrtcMode === "connected" ? (
            <button
              type="button"
              disabled={hdScanning}
              onClick={() => void runViewerHdScan(true)}
              className="inline-flex items-center gap-1.5 rounded-full border border-brass/70 bg-brass/15 px-3 py-1.5 text-[11px] font-semibold text-foreground hover:bg-brass/25 disabled:opacity-60 cursor-pointer"
            >
              <ScanEye
                className={`h-3.5 w-3.5 text-brass ${hdScanning ? "animate-pulse" : ""}`}
                aria-hidden="true"
              />
              <span>{hdScanning ? "Analyse IA HD..." : "Analyser HD maintenant"}</span>
            </button>
          ) : null}
          {liveOn || edgePreviewOn || webrtcMode === "connected" ? (
            <button
              type="button"
              onClick={() => setShowZonesOverlay((v) => !v)}
              className="inline-flex items-center gap-1 rounded-full border border-border bg-card px-3 py-1.5 text-[11px] font-medium text-muted-foreground hover:border-brass/60 hover:text-foreground cursor-pointer"
            >
              <span>{showZonesOverlay ? "Masquer les zones" : "Afficher les zones"}</span>
            </button>
          ) : null}
          <input
            ref={fileInputRef}
            type="file"
            accept="video/*,image/*"
            onChange={handleSelectTestFile}
            className="hidden"
          />
          {!isIpCamera ? (
            <button
              type="button"
              onClick={() => void handleToggleWebrtcLive()}
              className={`inline-flex items-center gap-1.5 rounded-full border px-4 py-1.5 text-xs font-semibold transition-all cursor-pointer shadow-xs ${
                webrtcMode !== "idle"
                  ? "border-terracotta/50 bg-terracotta text-white hover:bg-terracotta/90"
                  : "border-brass/60 bg-primary text-primary-foreground hover:opacity-95 btn-sheen"
              }`}
            >
              {webrtcMode !== "idle" ? (
                <>
                  <VideoOff className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>
                    {webrtcMode === "connecting"
                      ? "Connexion au téléphone..."
                      : "Arrêter le direct téléphone"}
                  </span>
                </>
              ) : (
                <>
                  <Smartphone className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Voir le téléphone en direct</span>
                </>
              )}
            </button>
          ) : (
            <button
              type="button"
              onClick={handleToggleEdgePreview}
              className={`inline-flex items-center gap-1.5 rounded-full border px-4 py-1.5 text-xs font-semibold transition-all cursor-pointer shadow-xs ${
                edgePreviewOn
                  ? "border-terracotta/50 bg-terracotta text-white hover:bg-terracotta/90"
                  : "border-brass/60 bg-primary text-primary-foreground hover:opacity-95 btn-sheen"
              }`}
            >
              {edgePreviewOn ? (
                <>
                  <VideoOff className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Arrêter l&apos;affichage</span>
                </>
              ) : (
                <>
                  <Video className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Voir la caméra IP en direct</span>
                </>
              )}
            </button>
          )}
          <button
            type="button"
            onClick={() => void handleToggleLiveCamera()}
            className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-medium transition-all cursor-pointer ${
              liveOn
                ? "border-terracotta/50 bg-terracotta text-white hover:bg-terracotta/90"
                : "border-border bg-card text-foreground hover:border-brass/60"
            }`}
          >
            {liveOn ? (
              <>
                <VideoOff className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Arrêter cet appareil</span>
              </>
            ) : (
              <>
                <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Caméra de cet appareil</span>
              </>
            )}
          </button>
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-3 py-1.5 text-xs font-medium text-muted-foreground hover:border-brass/60 hover:text-foreground cursor-pointer"
          >
            <span>Tester vidéo / photo</span>
          </button>
        </div>
      </div>

      {webrtcError ? (
        <p className="rounded-lg border border-brass/45 bg-brass/12 px-3 py-2 text-xs text-foreground">
          {webrtcError}
        </p>
      ) : null}

      {liveOn && !canSendTelemetry ? (
        <p className="rounded-lg border border-brass/40 bg-brass/10 px-3 py-1.5 text-[11px] text-foreground">
          Aperçu actif. Cliquez sur <strong>Confirmer CNDP</strong> puis <strong>Activer</strong> ci-dessous pour enregistrer les chiffres dans vos statistiques.
        </p>
      ) : null}

      {darkCameraWarning ? (
        <p className="rounded-lg border border-brass/50 bg-brass/15 px-3 py-2 text-xs text-foreground">
          <strong>⚠️ Image noire détectée sur votre webcam :</strong> le cache physique de la caméra
          de votre PC est peut-être fermé (ou la touche confidentialité caméra <code>F8</code> est
          activée). Ouvrez-le, choisissez une autre caméra, utilisez{" "}
          <strong>Tester avec une vidéo / photo</strong>, ou ouvrez cette page directement sur votre{" "}
          <strong>téléphone</strong> !
        </p>
      ) : null}

      {camError ? (
        <p className="rounded-lg border border-terracotta/35 bg-terracotta/10 px-3 py-1.5 text-[11px] text-terracotta">
          {camError}
        </p>
      ) : null}

      {edgePreviewOn && edgePreviewError ? (
        <p className="rounded-lg border border-terracotta/35 bg-terracotta/10 px-3 py-2 text-xs text-terracotta">
          Flux local S21 / IP indisponible sur <code>127.0.0.1:8765</code>. Vérifiez que le boîtier
          local <code>caffea-edge-node</code> est démarré sur ce PC et que IP Webcam tourne sur
          votre téléphone.
        </p>
      ) : null}

      {/* Pro HD Live Monitor Shell (Cinema 16:9 Full-Width OR Portrait Dual-Column Command Center) */}
      <div
        ref={monitorContainerRef}
        className="overflow-hidden rounded-2xl border border-brass/40 bg-[#0F0906] shadow-xl"
      >
        {/* Top Monitor Status Bar — cleanly outside the video so nothing ever overlaps people */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 bg-[#170F0B] px-3.5 py-2 text-[11px] text-[#F7F1E7]">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 font-semibold">
              <span
                className={`h-2.5 w-2.5 rounded-full ${
                  liveOn || webrtcMode === "connected" || edgePreviewOn
                    ? "bg-emerald-400 animate-pulse"
                    : "bg-white/30"
                }`}
              />
              <span>
                {liveOn || webrtcMode === "connected"
                  ? hdEngineMode === "hd_ai"
                    ? "IA VISION HD ACTIVE"
                    : hdScanning
                      ? "ANALYSE IA HD..."
                      : "FLUX DIRECT HD"
                  : edgePreviewOn
                    ? "IA RT-DETR DIRECT"
                    : "MONITEUR CAMÉRA PRÊT"}
              </span>
            </span>
            {videoDims ? (
              <span className="rounded-md bg-white/10 px-2 py-0.5 font-mono text-[10px] text-[#E5C17B]">
                {videoDims} HD
              </span>
            ) : null}
            {hdLatencyMs ? (
              <span className="rounded-md bg-emerald-500/15 px-2 py-0.5 font-mono text-[10px] text-emerald-300">
                {(hdLatencyMs / 1000).toFixed(1)}s{hdModelUsed ? ` · ${hdModelUsed}` : ""}
              </span>
            ) : null}
          </div>
          <div className="flex items-center gap-2">
            {hdScanning ? (
              <span className="inline-flex items-center gap-1 text-[10px] font-medium text-[#E5C17B]">
                <ScanEye className="h-3 w-3 animate-pulse" aria-hidden="true" />
                <span>Scan scène...</span>
              </span>
            ) : null}
            {liveOn || webrtcMode === "connected" || edgePreviewOn ? (
              <button
                type="button"
                onClick={() => void toggleFullscreen()}
                className="inline-flex items-center gap-1 rounded-md border border-white/15 bg-white/5 px-2.5 py-1 text-[10px] font-semibold text-[#F7F1E7] hover:bg-white/15 cursor-pointer"
              >
                {isFullscreen ? (
                  <>
                    <Minimize2 className="h-3 w-3" aria-hidden="true" />
                    <span>Quitter plein écran</span>
                  </>
                ) : (
                  <>
                    <Maximize2 className="h-3 w-3" aria-hidden="true" />
                    <span>Plein écran</span>
                  </>
                )}
              </button>
            ) : null}
          </div>
        </div>

        {/* Main Adaptive Stage: Portrait uses Pro Split Monitor (BIG video + Live Telemetry Console) */}
        {(() => {
          const isStreamingActive = liveOn || webrtcMode === "connected";
          const isPortraitFeed = isStreamingActive && mediaAspect.h > mediaAspect.w;

          const videoStage = (
            <div className="relative flex w-full items-center justify-center bg-black">
              <div
                className="relative mx-auto w-full"
                style={
                  isPortraitFeed
                    ? {
                        width: isFullscreen
                          ? `min(100%, calc(82vh * ${mediaAspect.w} / ${mediaAspect.h}))`
                          : "100%",
                        maxWidth: isFullscreen ? undefined : "440px",
                        aspectRatio: `${mediaAspect.w} / ${mediaAspect.h}`,
                      }
                    : {
                        width: isStreamingActive
                          ? `min(100%, calc(${isFullscreen ? "84vh" : "74vh"} * ${mediaAspect.w} / ${mediaAspect.h}))`
                          : "100%",
                        aspectRatio: isStreamingActive
                          ? `${mediaAspect.w} / ${mediaAspect.h}`
                          : "16 / 9",
                      }
                }
              >
                {/* Remote Phone WebRTC P2P Live Video (Full HD 3 Mbps encrypted, zero cloud storage) */}
                <video
                  ref={webrtcVideoRef}
                  autoPlay
                  playsInline
                  muted
                  onLoadedMetadata={(e) => {
                    const v = e.currentTarget;
                    if (v.videoWidth > 0 && v.videoHeight > 0) {
                      setMediaAspect({ w: v.videoWidth, h: v.videoHeight });
                      setVideoDims(`${v.videoWidth}×${v.videoHeight}`);
                    }
                  }}
                  onResize={(e) => {
                    const v = e.currentTarget;
                    if (v.videoWidth > 0 && v.videoHeight > 0) {
                      setMediaAspect({ w: v.videoWidth, h: v.videoHeight });
                      setVideoDims(`${v.videoWidth}×${v.videoHeight}`);
                    }
                  }}
                  className={`absolute inset-0 z-0 block h-full w-full object-contain transition-opacity duration-300 ${
                    webrtcMode === "connected" ? "opacity-100" : "opacity-0 pointer-events-none"
                  }`}
                />

                {edgePreviewOn ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={`http://127.0.0.1:8765/live.mjpg?t=${edgeStreamNonce}`}
                    alt={`Flux direct S21 / IP de ${camera.name}`}
                    onLoad={() => setEdgePreviewError(false)}
                    onError={() => setEdgePreviewError(true)}
                    className="absolute inset-0 z-0 h-full w-full object-contain"
                  />
                ) : null}

                {/* Always mounted in DOM so srcObject binds reliably with zero race condition */}
                <video
                  ref={videoRef}
                  autoPlay
                  playsInline
                  muted
                  onLoadedMetadata={(e) => {
                    const v = e.currentTarget;
                    if (v.videoWidth > 0 && v.videoHeight > 0) {
                      setMediaAspect({ w: v.videoWidth, h: v.videoHeight });
                      setVideoDims(`${v.videoWidth}×${v.videoHeight}`);
                    }
                    void v.play().catch(() => undefined);
                  }}
                  onResize={(e) => {
                    const v = e.currentTarget;
                    if (v.videoWidth > 0 && v.videoHeight > 0) {
                      setMediaAspect({ w: v.videoWidth, h: v.videoHeight });
                      setVideoDims(`${v.videoWidth}×${v.videoHeight}`);
                    }
                  }}
                  className={`absolute inset-0 z-0 block h-full w-full object-contain transition-opacity duration-300 ${
                    liveOn && uploadedMediaType !== "image"
                      ? "opacity-100"
                      : "opacity-0 pointer-events-none"
                  }`}
                />

                {liveOn && uploadedMediaType === "image" && uploadedMediaUrl ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    ref={uploadedImgRef}
                    src={uploadedMediaUrl}
                    alt="Aperçu test IA"
                    onLoad={(e) => {
                      const im = e.currentTarget;
                      if (im.naturalWidth > 0 && im.naturalHeight > 0) {
                        setMediaAspect({ w: im.naturalWidth, h: im.naturalHeight });
                        setVideoDims(`${im.naturalWidth}×${im.naturalHeight}`);
                      }
                      void runViewerHdScan(true);
                    }}
                    className="absolute inset-0 z-0 block h-full w-full object-contain"
                  />
                ) : null}

                {/* Zones & Privacy Masks SVG (normalized 0..1000 matching HD aspect ratio cleanly) */}
                <svg
                  viewBox="0 0 1000 1000"
                  preserveAspectRatio="none"
                  className="relative z-10 h-full w-full pointer-events-none"
                  role="img"
                  aria-label={`Plan des zones et masques de confidentialité pour ${camera.name}`}
                >
                  <defs>
                    <pattern
                      id={`maskHatch-${camera.id}`}
                      width="20"
                      height="20"
                      patternUnits="userSpaceOnUse"
                      patternTransform="rotate(45)"
                    >
                      <rect width="20" height="20" fill="#0d0b0a" />
                      <line x1="0" y1="0" x2="0" y2="20" stroke="#3f3630" strokeWidth="5" />
                    </pattern>
                  </defs>

                  {(!liveOn && !edgePreviewOn && webrtcMode !== "connected") || showZonesOverlay ? (
                    <>
                      <line
                        x1="0"
                        y1="500"
                        x2="1000"
                        y2="500"
                        stroke="rgba(255,255,255,0.12)"
                        strokeDasharray="12 12"
                      />
                      <line
                        x1="500"
                        y1="0"
                        x2="500"
                        y2="1000"
                        stroke="rgba(255,255,255,0.10)"
                        strokeDasharray="12 12"
                      />
                      {zones.map((z, idx) => {
                        const zObj = z as Record<string, unknown>;
                        const pts = toSvgPoints(zObj.polygon ?? zObj.points);
                        if (!pts) return null;
                        const colors = zoneFillColor(String(zObj.zone_type ?? "seating_area"));
                        return (
                          <polygon
                            key={String(zObj.zone_id ?? idx)}
                            points={pts}
                            fill={liveOn || edgePreviewOn ? "rgba(0,0,0,0.06)" : colors.fill}
                            stroke={colors.stroke}
                            strokeWidth="4"
                          />
                        );
                      })}
                    </>
                  ) : null}

                  {masks.map((m, idx) => {
                    const mObj = m as Record<string, unknown>;
                    const pts = toSvgPoints(mObj.polygon ?? mObj.points);
                    if (!pts) return null;
                    return (
                      <polygon
                        key={String(mObj.mask_id ?? idx)}
                        points={pts}
                        fill={`url(#maskHatch-${camera.id})`}
                        stroke="#d6a34f"
                        strokeWidth="3"
                        strokeDasharray="10 6"
                      />
                    );
                  })}
                </svg>

                {/* Compact Law 09-08 top strip label */}
                <div className="pointer-events-none absolute inset-x-0 top-0 z-10 flex items-center justify-between px-2.5 py-1">
                  <span className="rounded bg-[#0d0b0a]/85 px-2 py-0.5 font-mono text-[9px] text-[#d6a34f]">
                    MASQUE RUE (LOI 09-08) · 0 VIDÉO STOCKÉE
                  </span>
                </div>

                {(!liveOn && !edgePreviewOn && webrtcMode !== "connected") || showZonesOverlay ? (
                  <div className="pointer-events-none absolute inset-0 z-10">
                    {zones.map((z, idx) => {
                      const zObj = z as Record<string, unknown>;
                      const rawPoly = (zObj.polygon ?? zObj.points) as number[][] | undefined;
                      if (!rawPoly?.[0]) return null;
                      return (
                        <span
                          key={String(zObj.zone_id ?? idx)}
                          style={{
                            left: `${Number(rawPoly[0][0]) * 100 + 1}%`,
                            top: `${Number(rawPoly[0][1]) * 100 + 1.5}%`,
                          }}
                          className="absolute rounded bg-black/55 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[#f7f1e7]"
                        >
                          {String(zObj.name ?? zObj.zone_id ?? "Zone")}
                        </span>
                      );
                    })}
                  </div>
                ) : null}

                {/* Pixel-accurate crisp HTML bounding boxes (smart inside-top label when near ceiling) */}
                {isStreamingActive ? (
                  <div className="pointer-events-none absolute inset-0 z-10 overflow-hidden">
                    {detections.map((det, idx) => (
                      <div
                        key={`${det.source}-${det.kind}-${idx}`}
                        style={{
                          left: `${det.x / 10}%`,
                          top: `${det.y / 10}%`,
                          width: `${det.w / 10}%`,
                          height: `${det.h / 10}%`,
                          borderColor: det.stroke,
                        }}
                        className="absolute rounded-md border-2 bg-black/10 transition-all duration-200"
                      >
                        <span
                          style={{ backgroundColor: "rgba(13, 11, 10, 0.90)", color: det.stroke }}
                          className={`absolute start-0 max-w-[180px] truncate whitespace-nowrap rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold leading-tight shadow ${
                            det.y < 140 ? "top-1" : "-top-5"
                          }`}
                        >
                          {det.zoneLabel} {Math.round(det.score * 100)}%
                        </span>
                      </div>
                    ))}
                  </div>
                ) : null}
              </div>
            </div>
          );

          const liveIntelConsole = (
            <div className="flex flex-col justify-between gap-3 border-t lg:border-t-0 lg:border-s border-white/10 bg-[#140D09] p-4 text-[#F7F1E7]">
              <div className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#E5C17B]">
                    <ScanEye className="h-4 w-4" aria-hidden="true" />
                    <span>Détection IA Temps Réel</span>
                  </span>
                  {liveStats.tablesWait > 0 ? (
                    <Badge variant="terracotta">
                      {liveStats.tablesWait} table{liveStats.tablesWait > 1 ? "s" : ""} à servir
                    </Badge>
                  ) : null}
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                  <div className="rounded-xl border border-white/10 bg-white/5 p-2.5">
                    <p className="text-[10px] uppercase tracking-wide text-white/60">Clients salle</p>
                    <p className="mt-0.5 font-mono text-xl font-bold text-emerald-400">
                      {liveStats.clientsRoom}
                    </p>
                  </div>
                  <div className="rounded-xl border border-white/10 bg-white/5 p-2.5">
                    <p className="text-[10px] uppercase tracking-wide text-white/60">Comptoir</p>
                    <p className="mt-0.5 font-mono text-xl font-bold text-amber-400">
                      {liveStats.queue}
                    </p>
                  </div>
                  <div className="rounded-xl border border-white/10 bg-white/5 p-2.5">
                    <p className="text-[10px] uppercase tracking-wide text-white/60">Employés</p>
                    <p className="mt-0.5 font-mono text-xl font-bold text-sky-400">
                      {liveStats.staffNow}
                    </p>
                  </div>
                  <div className="rounded-xl border border-white/10 bg-white/5 p-2.5">
                    <p className="text-[10px] uppercase tracking-wide text-white/60">Commandes / Boissons</p>
                    <p className="mt-0.5 font-mono text-xl font-bold text-cyan-300">
                      {liveStats.drinksNow}
                    </p>
                  </div>
                  <div className="rounded-xl border border-white/10 bg-white/5 p-2.5">
                    <p className="text-[10px] uppercase tracking-wide text-white/60">Tables occupées</p>
                    <p className="mt-0.5 font-mono text-xl font-bold text-lime-300">
                      {liveStats.tablesOcc}
                      {liveStats.tablesClean > 0 ? (
                        <span className="ms-1 text-[10px] text-orange-400">
                          ({liveStats.tablesClean} à débarrasser)
                        </span>
                      ) : null}
                    </p>
                  </div>
                  <div className="rounded-xl border border-white/10 bg-white/5 p-2.5">
                    <p className="text-[10px] uppercase tracking-wide text-white/60">Stock bar</p>
                    <p className="mt-0.5 font-mono text-xl font-bold text-purple-300">
                      {liveStats.stockNow}
                    </p>
                  </div>
                </div>

                {hdSummary ? (
                  <p className="rounded-xl border border-[#C2984A]/30 bg-black/35 px-3 py-2 text-xs text-white/90 leading-relaxed">
                    {hdSummary}
                  </p>
                ) : (
                  <p className="rounded-xl border border-white/10 bg-black/30 px-3 py-2 text-xs text-white/65">
                    Première analyse IA haute précision en cours (1 à 2 secondes)...
                  </p>
                )}

                {hdStockObs.length > 0 ? (
                  <div className="flex flex-wrap gap-1.5">
                    {hdStockObs.map((s, i) => (
                      <span
                        key={i}
                        className="rounded-full border border-purple-400/40 bg-purple-500/15 px-2.5 py-0.5 text-[11px] text-purple-100"
                      >
                        {s.item_label} : <strong>{s.estimated_qty}</strong>
                      </span>
                    ))}
                  </div>
                ) : null}
              </div>

              <div className="space-y-2 border-t border-white/10 pt-3">
                <p className="text-[10px] font-semibold uppercase tracking-wide text-white/55">
                  Services CAFFÉA synchronisés en direct
                </p>
                <div className="flex flex-wrap gap-1.5 text-[10px]">
                  <span className="rounded-full border border-emerald-400/35 bg-emerald-500/15 px-2 py-0.5 text-emerald-200">
                    ✓ Affluence & Alertes (/vision)
                  </span>
                  <span className="rounded-full border border-amber-400/35 bg-amber-500/15 px-2 py-0.5 text-amber-200">
                    ✓ Tables & POS (/operations)
                  </span>
                  <span className="rounded-full border border-purple-400/35 bg-purple-500/15 px-2 py-0.5 text-purple-200">
                    ✓ Stock IA (/inventory)
                  </span>
                  <span className="rounded-full border border-sky-400/35 bg-sky-500/15 px-2 py-0.5 text-sky-200">
                    ✓ Équipe (/workforce)
                  </span>
                </div>
                {isPortraitFeed ? (
                  <p className="text-[10px] text-white/55">
                    💡 Astuce : tournez le téléphone à l&apos;horizontale pour un affichage cinéma plein écran 16:9.
                  </p>
                ) : null}
              </div>
            </div>
          );

          if (isPortraitFeed && !isFullscreen) {
            return (
              <div className="grid grid-cols-1 lg:grid-cols-[minmax(340px,440px)_1fr] items-stretch">
                {videoStage}
                {liveIntelConsole}
              </div>
            );
          }

          return (
            <>
              {videoStage}
              {isStreamingActive && !isFullscreen ? liveIntelConsole : null}
            </>
          );
        })()}

        {/* Clean Bottom Monitor Footer Bar (outside video — never overlaps or overflows!) */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-white/10 bg-[#170F0B] px-3.5 py-2 text-[11px] text-white/80">
          <span>
            {edgePreviewOn
              ? `IA RT-DETR · ${edgeLiveStats.personsNow} personne(s) · Passages +${edgeLiveStats.entriesTotal}`
              : liveOn || webrtcMode === "connected"
                ? `Clients : ${liveStats.personsNow} (Passages +${liveStats.entries}) · Employés : ${liveStats.staffNow} · Boissons : ${liveStats.drinksNow} · Tables : ${liveStats.tablesOcc} · Stock : ${liveStats.stockNow}`
                : "Cliquez sur « Voir le téléphone en direct », « Caméra de cet appareil » ou « Tester vidéo / photo »."}
          </span>
          <span className="font-mono text-[10px] text-[#E5C17B]">
            {edgePreviewOn
              ? edgeLiveStats.lastSync
                ? `Sync ${edgeLiveStats.lastSync}`
                : "Sync auto"
              : liveStats.lastSync
                ? `Synchronisé à ${liveStats.lastSync} · 0 vidéo stockée`
                : "Direct chiffré · 0 vidéo stockée"}
          </span>
        </div>
      </div>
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

export function buildWindowsOneClickInstaller(camera: CameraDeviceData): string {
  const safeName = camera.name.replace(/[^a-zA-Z0-9_-]/g, "_");
  const configB64 =
    typeof window !== "undefined" && typeof window.btoa === "function"
      ? window.btoa(unescape(encodeURIComponent(buildEdgeConfigJson(camera))))
      : Buffer.from(buildEdgeConfigJson(camera), "utf-8").toString("base64");

  return [
    "@echo off",
    "chcp 65001 >nul",
    "title Installation Automatique Camera CAFFEA",
    "echo ========================================================",
    `echo   CAFFEA — Assistant d'installation 1-Clic (${safeName})`,
    "echo   Zero reconnaissance faciale · Masque rue Loi 09-08",
    "echo ========================================================",
    "echo.",
    "where docker >nul 2>nul",
    "if errorlevel 1 (",
    "  echo [!] Docker Desktop n'est pas encore installe sur ce PC.",
    "  echo     Telechargez-le gratuitement sur https://www.docker.com/products/docker-desktop/",
    "  pause",
    "  exit /b 1",
    ")",
    'set "DIR=%USERPROFILE%\\caffea-camera"',
    'if not exist "%DIR%\\models" mkdir "%DIR%\\models"',
    'cd /d "%DIR%"',
    "echo [1/3] Generation automatique de la configuration de votre camera...",
    `powershell -NoProfile -Command "[IO.File]::WriteAllBytes('config.json', [Convert]::FromBase64String('${configB64}'))"`,
    "echo.",
    "echo [2/3] Renseignez vos acces locaux (stockes uniquement sur votre PC, jamais en clair sur le web) :",
    'set /p CAM_RTSP="Lien video local de votre camera (ex: rtsp://admin:pass@192.168.1.50:554/stream1) : "',
    'set /p CAM_TOKEN="Cle d acces unique affichee dans CAFFEA (commence par vis_...) : "',
    "> .env.edge (",
    "  echo CAM_1_RTSP_URL=%CAM_RTSP%",
    "  echo CAM_1_EDGE_TOKEN=%CAM_TOKEN%",
    ")",
    "echo.",
    "echo [3/3] Demarrage du boitier camera 24/7...",
    "echo Pret ! Configuration enregistree dans %DIR%\\config.json et %DIR%\\.env.edge.",
    "echo Lancez ensuite : docker compose -f docker-compose.edge.yml up -d",
    "pause",
  ].join("\r\n");
}

export function buildLinuxOneClickInstaller(camera: CameraDeviceData): string {
  const safeName = camera.name.replace(/[^a-zA-Z0-9_-]/g, "_");
  const configJson = buildEdgeConfigJson(camera);
  return [
    "#!/usr/bin/env bash",
    "set -euo pipefail",
    `echo "=== CAFFEA — Installation 1-Clic (${safeName}) ==="`,
    'DIR="$HOME/caffea-camera"',
    'mkdir -p "$DIR/models"',
    'cd "$DIR"',
    "cat <<'CAFFEA_CFG_EOF' > config.json",
    configJson,
    "CAFFEA_CFG_EOF",
    'read -r -p "Lien video local RTSP de la camera : " CAM_RTSP',
    'read -r -s -p "Cle d acces unique CAFFEA (vis_...) : " CAM_TOKEN',
    'echo ""',
    "cat <<CAFFEA_ENV_EOF > .env.edge",
    "CAM_1_RTSP_URL=${CAM_RTSP}",
    "CAM_1_EDGE_TOKEN=${CAM_TOKEN}",
    "CAFFEA_ENV_EOF",
    "chmod 600 .env.edge",
    'echo "Configuration prete dans $DIR ! Demarrez le boitier avec docker compose -f docker-compose.edge.yml up -d"',
  ].join("\n");
}

export function EdgeConfigExportButton({ camera }: { camera: CameraDeviceData }) {
  const [modalOpen, setModalOpen] = React.useState(false);
  const [showTech, setShowTech] = React.useState(false);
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

  const triggerDownload = (content: string, filename: string, mime: string) => {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  const slug = camera.id.slice(0, 8);

  return (
    <>
      <Button
        size="sm"
        variant="secondary"
        type="button"
        onClick={() => setModalOpen(true)}
      >
        <Server className="h-3.5 w-3.5" aria-hidden="true" />
        <span>Boîtier 24/7 (Installateur)</span>
      </Button>

      {modalOpen ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-obsidian/65 p-4 backdrop-blur-sm animate-hero-enter"
          role="dialog"
          aria-modal="true"
          aria-label={`Assistant d'installation pour ${camera.name}`}
        >
          <div className="w-full max-w-xl rounded-2xl border border-brass/40 bg-card p-6 shadow-2xl space-y-5">
            <div className="flex items-start justify-between gap-3 border-b border-border pb-3">
              <div>
                <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-primary">
                  Installation simplifiée · Zéro fichier JSON à éditer
                </p>
                <h3 className="font-editorial text-2xl font-semibold text-foreground">
                  Connecter « {camera.name} » en 1 clic
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                aria-label="Fermer"
                className="rounded-lg p-1.5 text-muted-foreground hover:bg-muted cursor-pointer"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>

            <div className="rounded-xl border border-sage/35 bg-sage/8 p-3.5 text-xs text-foreground space-y-1">
              <p className="font-semibold text-sage">Comment ça marche pour le propriétaire du café :</p>
              <p className="text-muted-foreground">
                1. Téléchargez l&apos;assistant ci-dessous selon votre appareil (PC Windows ou Mini-PC café).
              </p>
              <p className="text-muted-foreground">
                2. Double-cliquez dessus et collez simplement votre clé d&apos;accès unique : il configure les zones, le masque rue Loi 09-08 et la connexion tout seul.
              </p>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <button
                type="button"
                onClick={() =>
                  triggerDownload(
                    buildWindowsOneClickInstaller(camera),
                    `installer-camera-caffea-${slug}.bat`,
                    "application/x-bat"
                  )
                }
                className="group flex flex-col items-start gap-2 rounded-2xl border border-brass/40 bg-background p-4 text-start transition-all hover:-translate-y-0.5 hover:border-brass hover:shadow-md cursor-pointer"
              >
                <div className="flex w-full items-center justify-between">
                  <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-primary/12 text-primary">
                    <Laptop className="h-4 w-4" aria-hidden="true" />
                  </span>
                  <Download className="h-4 w-4 text-muted-foreground group-hover:text-primary" />
                </div>
                <div>
                  <p className="text-sm font-semibold text-foreground">PC Windows (1 clic)</p>
                  <p className="text-[11px] text-muted-foreground">
                    Télécharge <code>.bat</code> prêt à double-cliquer
                  </p>
                </div>
              </button>

              <button
                type="button"
                onClick={() =>
                  triggerDownload(
                    buildLinuxOneClickInstaller(camera),
                    `installer-camera-caffea-${slug}.sh`,
                    "text/x-shellscript"
                  )
                }
                className="group flex flex-col items-start gap-2 rounded-2xl border border-border bg-background p-4 text-start transition-all hover:-translate-y-0.5 hover:border-brass hover:shadow-md cursor-pointer"
              >
                <div className="flex w-full items-center justify-between">
                  <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-sage/12 text-sage">
                    <Server className="h-4 w-4" aria-hidden="true" />
                  </span>
                  <Download className="h-4 w-4 text-muted-foreground group-hover:text-primary" />
                </div>
                <div>
                  <p className="text-sm font-semibold text-foreground">Mini-PC Linux / Mac</p>
                  <p className="text-[11px] text-muted-foreground">
                    Télécharge <code>.sh</code> pour boîtier 24/7 (N100 / Jetson)
                  </p>
                </div>
              </button>
            </div>

            <div className="border-t border-border pt-3">
              <button
                type="button"
                onClick={() => setShowTech((v) => !v)}
                className="flex w-full items-center justify-between text-xs font-medium text-muted-foreground hover:text-foreground cursor-pointer"
              >
                <span>Mode technicien / installateur (export config.json)</span>
                <ChevronDown
                  className={`h-4 w-4 transition-transform ${showTech ? "rotate-180" : ""}`}
                />
              </button>
              {showTech ? (
                <div className="mt-3 flex flex-wrap items-center gap-2">
                  <Button
                    size="sm"
                    variant="secondary"
                    type="button"
                    onClick={() => void handleCopy()}
                  >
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
                    onClick={() =>
                      triggerDownload(
                        buildEdgeConfigJson(camera),
                        `edge-config-${slug}.json`,
                        "application/json"
                      )
                    }
                  >
                    <Download className="h-3.5 w-3.5" aria-hidden="true" />
                    <FileCode2 className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Télécharger config.json</span>
                  </Button>
                </div>
              ) : null}
            </div>
          </div>
          <button
            type="button"
            aria-label="Fermer"
            onClick={() => setModalOpen(false)}
            className="fixed inset-0 -z-10 cursor-pointer"
          />
        </div>
      ) : null}
    </>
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

export function buildZeroDockerBridgeLauncher(pairingCode?: string): string {
  const codeArg = pairingCode ? ` --code ${pairingCode}` : "";
  return [
    "@echo off",
    "chcp 65001 >nul",
    "title CAFFEA Bridge — Connecteur Cameras IP (Zero Docker)",
    "echo ========================================================",
    "echo   CAFFEA Bridge — Connecteur Cameras de Surveillance",
    "echo   Zero Docker · Auto-detection ONVIF · Loi 09-08",
    "echo ========================================================",
    "echo.",
    "if exist \"CAFFEA-Bridge.exe\" (",
    `  CAFFEA-Bridge.exe${codeArg}`,
    "  pause",
    "  exit /b 0",
    ")",
    "where python >nul 2>nul",
    "if errorlevel 1 (",
    "  echo [!] Python 3.12 n'est pas installe sur ce PC.",
    "  echo     Telechargez-le gratuitement sur https://www.python.org/downloads/",
    "  pause",
    "  exit /b 1",
    ")",
    "echo [1/2] Verification des composants IA locaux...",
    "python -m pip install -q httpx numpy opencv-python-headless onnxruntime",
    "echo [2/2] Demarrage de CAFFEA Bridge (scan automatique des cameras Wi-Fi/LAN)...",
    `python -m edge.bridge${codeArg}`,
    "pause",
  ].join("\r\n");
}

export function CameraQrConnectModal({
  open,
  onClose,
  cameraName,
  edgeToken,
}: {
  open: boolean;
  onClose: () => void;
  cameraName: string;
  edgeToken: string;
}) {
  const [qrDataUrl, setQrDataUrl] = React.useState<string | null>(null);
  const [copied, setCopied] = React.useState(false);

  const cameraUrl = React.useMemo(() => {
    if (typeof window === "undefined" || !edgeToken) return "";
    return `${window.location.origin}/fr/cam?t=${encodeURIComponent(edgeToken)}`;
  }, [edgeToken]);

  React.useEffect(() => {
    if (!open || !cameraUrl) return;
    let active = true;
    void QRCode.toDataURL(cameraUrl, {
      width: 260,
      margin: 2,
      color: { dark: "#1B0C06", light: "#FFFFFF" },
    })
      .then((url) => {
        if (active) setQrDataUrl(url);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [open, cameraUrl]);

  if (!open) return null;

  const handleCopy = async () => {
    if (!cameraUrl) return;
    try {
      await navigator.clipboard.writeText(cameraUrl);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard may be unavailable
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-obsidian/70 p-4 backdrop-blur-sm animate-hero-enter"
      role="dialog"
      aria-modal="true"
      aria-label={`QR Code de connexion pour ${cameraName}`}
    >
      <div className="w-full max-w-md rounded-2xl border border-brass/45 bg-card p-6 shadow-2xl space-y-5">
        <div className="flex items-start justify-between gap-3 border-b border-border pb-3">
          <div>
            <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-primary">
              Connexion instantanée · Wi-Fi ou 4G
            </p>
            <h3 className="font-editorial text-2xl font-semibold text-foreground">
              Connecter « {cameraName} »
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Fermer"
            className="rounded-lg p-1.5 text-muted-foreground hover:bg-muted cursor-pointer"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <div className="flex flex-col items-center gap-3">
          {qrDataUrl ? (
            <div className="rounded-2xl border-2 border-brass/50 bg-white p-3 shadow-md">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={qrDataUrl}
                alt={`QR Code caméra ${cameraName}`}
                className="h-56 w-56 rounded-lg"
              />
            </div>
          ) : (
            <div className="flex h-56 w-56 items-center justify-center rounded-2xl border border-border bg-muted/40">
              <QrCode className="h-10 w-10 animate-pulse text-muted-foreground" />
            </div>
          )}

          <div className="w-full space-y-1.5 rounded-xl border border-sage/35 bg-sage/8 p-3.5 text-xs">
            <p className="font-semibold text-sage">3 étapes simples (10 secondes) :</p>
            <p className="text-foreground">
              1. Scannez ce QR Code avec votre <strong>téléphone ou tablette</strong> (aucune app à
              installer).
            </p>
            <p className="text-foreground">
              2. Appuyez sur <strong>Démarrer la caméra IA</strong> et posez le téléphone face au
              café.
            </p>
            <p className="text-foreground">
              3. Revenez ici et cliquez sur <strong>Voir le téléphone en direct</strong> !
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
          <Button size="sm" variant="secondary" type="button" onClick={() => void handleCopy()}>
            {copied ? (
              <Check className="h-3.5 w-3.5 text-sage" aria-hidden="true" />
            ) : (
              <Copy className="h-3.5 w-3.5" aria-hidden="true" />
            )}
            <span>{copied ? "Lien copié !" : "Copier le lien caméra"}</span>
          </Button>
          <Button size="sm" variant="primary" type="button" onClick={onClose}>
            Terminé
          </Button>
        </div>
      </div>
      <button
        type="button"
        aria-label="Fermer"
        onClick={onClose}
        className="fixed inset-0 -z-10 cursor-pointer"
      />
    </div>
  );
}

export function TableQrPrintModal({
  open,
  onClose,
  cafeName,
  tableNumber,
  zone,
  menuPath,
}: {
  open: boolean;
  onClose: () => void;
  cafeName: string;
  tableNumber: string;
  zone: string;
  menuPath: string;
}) {
  const [qrDataUrl, setQrDataUrl] = React.useState<string | null>(null);
  const fullMenuUrl = React.useMemo(() => {
    if (typeof window === "undefined" || !menuPath) return "";
    return `${window.location.origin}${menuPath.startsWith("/") ? menuPath : `/${menuPath}`}`;
  }, [menuPath]);

  React.useEffect(() => {
    if (!open || !fullMenuUrl) return;
    let active = true;
    void QRCode.toDataURL(fullMenuUrl, {
      width: 300,
      margin: 2,
      color: { dark: "#1B0C06", light: "#FFFFFF" },
    })
      .then((url) => {
        if (active) setQrDataUrl(url);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [open, fullMenuUrl]);

  if (!open) return null;

  const handlePrint = () => {
    if (!qrDataUrl) return;
    const win = window.open("", "_blank", "width=520,height=720");
    if (!win) {
      window.print();
      return;
    }
    win.document.write(`<!doctype html>
<html lang="fr">
<head>
  <meta charset="utf-8" />
  <title>Chevalet QR — Table ${tableNumber}</title>
  <style>
    body { margin: 0; font-family: Georgia, serif; background: #faf7f2; color: #1b0c06; display: flex; align-items: center; justify-content: center; min-height: 100vh; }
    .card { width: 340px; border: 2px solid #c2984a; border-radius: 24px; background: #ffffff; padding: 32px 26px; text-align: center; box-shadow: 0 12px 32px rgba(27,12,6,0.08); }
    .eyebrow { font-family: sans-serif; font-size: 11px; letter-spacing: 0.18em; text-transform: uppercase; color: #9c7228; margin-bottom: 6px; }
    h1 { font-size: 28px; margin: 0 0 4px; }
    .zone { font-family: sans-serif; font-size: 13px; color: #6e594d; margin: 0 0 20px; }
    .qr-wrap { display: inline-block; padding: 14px; border-radius: 18px; border: 2px solid #e6d5b8; background: #fff; }
    .qr-wrap img { width: 220px; height: 220px; display: block; }
    .cta { font-family: sans-serif; font-size: 14px; font-weight: 600; margin: 18px 0 6px; }
    .sub { font-family: sans-serif; font-size: 12px; color: #6e594d; margin: 0; }
    @media print { body { background: #fff; } .card { box-shadow: none; } }
  </style>
</head>
<body>
  <div class="card">
    <div class="eyebrow">${cafeName}</div>
    <h1>Table ${tableNumber}</h1>
    <p class="zone">${zone}</p>
    <div class="qr-wrap"><img src="${qrDataUrl}" alt="QR Table ${tableNumber}" /></div>
    <p class="cta">Scannez pour consulter la carte &amp; commander</p>
    <p class="sub">Votre commande est envoyée directement à votre serveur.</p>
  </div>
  <script>window.onload = function () { window.print(); };</script>
</body>
</html>`);
    win.document.close();
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-obsidian/70 p-4 backdrop-blur-sm animate-hero-enter"
      role="dialog"
      aria-modal="true"
      aria-label={`QR Code Table ${tableNumber}`}
    >
      <div className="w-full max-w-md space-y-5 rounded-2xl border border-brass/45 bg-card p-6 shadow-2xl">
        <div className="flex items-start justify-between gap-3 border-b border-border pb-3">
          <div>
            <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-primary">
              Chevalet de table · Commande directe
            </p>
            <h3 className="font-editorial text-2xl font-semibold text-foreground">
              Table {tableNumber} · {zone}
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Fermer"
            className="rounded-lg p-1.5 text-muted-foreground hover:bg-muted cursor-pointer"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <div className="flex flex-col items-center gap-3 text-center">
          {qrDataUrl ? (
            <div className="rounded-2xl border-2 border-brass/50 bg-white p-3.5 shadow-md">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={qrDataUrl}
                alt={`QR Code commande Table ${tableNumber}`}
                className="h-56 w-56 rounded-lg"
              />
            </div>
          ) : (
            <div className="flex h-56 w-56 items-center justify-center rounded-2xl border border-border bg-muted/40">
              <QrCode className="h-10 w-10 animate-pulse text-muted-foreground" />
            </div>
          )}
          <p className="text-xs text-muted-foreground">
            Placez ce chevalet sur la <strong>Table {tableNumber}</strong> : le client scanne,
            accède au menu avec le numéro de table pré-rempli et la commande arrive instantanément
            au serveur de la zone <strong>{zone}</strong>.
          </p>
        </div>

        <div className="flex flex-wrap items-center justify-end gap-2 pt-1">
          <Button size="sm" variant="secondary" type="button" onClick={onClose}>
            Fermer
          </Button>
          <Button size="sm" variant="gold" type="button" onClick={handlePrint}>
            <Printer className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Imprimer le chevalet QR</span>
          </Button>
        </div>
      </div>
      <button
        type="button"
        aria-label="Fermer"
        onClick={onClose}
        className="fixed inset-0 -z-10 cursor-pointer"
      />
    </div>
  );
}
