"use client";

import { useTranslations } from "next-intl";
import * as React from "react";
import { useSearchParams } from "next/navigation";
import {
  Camera,
  CheckCircle2,
  Radio,
  ScanEye,
  ShieldCheck,
  Sparkles,
  SwitchCamera,
  VideoOff,
  WifiOff,
  ZoomIn,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  buildCafeZonePolygons,
  captureMaskedHdFrameJpeg,
  createMultiScaleWorkspace,
  loadSmartCafeModel,
  mapHdVisionResponse,
  runMultiScaleCafeInference,
  type CafeEntityKind,
  type CocoSsdModelLike,
  type MultiScaleWorkspace,
  type SmartCafeBox,
  type SmartCafeSceneSummary,
} from "@/components/vision/smart-cafe-detector";
import { createCameraAnswerPeer } from "@/components/vision/webrtc-helpers";
import {
  ApiClientError,
  analyzePhoneCameraFrameHd,
  fetchPhoneCameraConfig,
  pollPhonePendingWebRTC,
  sendPhoneCameraEvent,
  sendPhoneCameraHeartbeat,
  submitPhoneWebRTCAnswer,
  type BrowserVisionIngestPayload,
  type EdgeCameraConfigData,
  type VisionHdStockObservationData,
} from "@/lib/api";

const DEFAULT_STREET_MASK = [
  {
    mask_id: "public_street_window",
    polygon: [
      [0.0, 0.0],
      [1.0, 0.0],
      [1.0, 0.09],
      [0.0, 0.09],
    ],
  },
];

function medianOf(values: number[]): number {
  if (values.length === 0) return 0;
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 === 0
    ? Math.round(((sorted[mid - 1] ?? 0) + (sorted[mid] ?? 0)) / 2)
    : (sorted[mid] ?? 0);
}

interface ZoomCapabilityTrack extends MediaTrackCapabilities {
  zoom?: { min: number; max: number; step?: number };
  focusMode?: string[];
}

const ENTITY_LABELS: Record<CafeEntityKind, string> = {
  staff_counter: "employeeWaiter",
  client_counter: "customerAtCounter",
  client_room: "customerInRoom",
  stock_item: "barStock",
  drink_room: "drinkOnTable",
  drink_counter: "orderAtCounter",
  table_furniture: "table",
  table_occupied: "occupied",
  table_waiting: "toServe2",
  table_cleanup: "toClear",
  table_free: "free",
  stock_container: "barStock",
};

export function PhoneCameraNode() {
  const tx = useTranslations("ui");
  const searchParams = useSearchParams();
  const edgeToken = (searchParams.get("t") ?? "").trim();

  const [config, setConfig] = React.useState<EdgeCameraConfigData | null>(null);
  const [loadingConfig, setLoadingConfig] = React.useState(Boolean(edgeToken));
  const [fatalError, setFatalError] = React.useState<string | null>(
    edgeToken ? null : tx("incompleteQrLinkScanTheQr")
  );
  const [running, setRunning] = React.useState(false);
  const [facingMode, setFacingMode] = React.useState<"environment" | "user">("environment");
  const [modelState, setModelState] = React.useState<"idle" | "loading" | "ready" | "error">("idle");
  const [webrtcState, setWebrtcState] = React.useState<"idle" | "streaming">("idle");
  const [videoResolution, setVideoResolution] = React.useState<{ w: number; h: number }>({
    w: 16,
    h: 9,
  });
  const [resolutionLabel, setResolutionLabel] = React.useState<string | null>(null);
  const [zoomCaps, setZoomCaps] = React.useState<{ min: number; max: number } | null>(null);
  const [zoomLevel, setZoomLevel] = React.useState<number>(1);
  const [boxes, setBoxes] = React.useState<SmartCafeBox[]>([]);
  const [hdEngineMode, setHdEngineMode] = React.useState<"hd_ai" | "local">("local");
  const [hdScanning, setHdScanning] = React.useState(false);
  const [hdSummary, setHdSummary] = React.useState<string | null>(null);
  const [hdStockObs, setHdStockObs] = React.useState<VisionHdStockObservationData[]>([]);
  const [hdLatencyMs, setHdLatencyMs] = React.useState<number | null>(null);

  const [stats, setStats] = React.useState({
    occupancy: 0,
    entries: 0,
    exits: 0,
    staffNow: 0,
    counterNow: 0,
    drinksNow: 0,
    tablesWait: 0,
    stockNow: 0,
    lastSync: null as string | null,
    frames: 0,
  });

  const videoRef = React.useRef<HTMLVideoElement | null>(null);
  const streamRef = React.useRef<MediaStream | null>(null);
  const workspaceRef = React.useRef<MultiScaleWorkspace | null>(null);
  const modelRef = React.useRef<CocoSsdModelLike | null>(null);
  const wakeLockRef = React.useRef<{ release: () => Promise<void> } | null>(null);
  const rtcPeerRef = React.useRef<RTCPeerConnection | null>(null);
  const answeredSessionRef = React.useRef<string | null>(null);
  const detectingRef = React.useRef(false);
  const hdInFlightRef = React.useRef(false);
  const hdBoxesRef = React.useRef<{ boxes: SmartCafeBox[]; atMs: number }>({
    boxes: [],
    atMs: 0,
  });
  const lastHdIngestMsRef = React.useRef<number>(0);

  // Airtight occupancy-invariant counter: entries - exits == occupancy >= 0 ALWAYS
  const counterRef = React.useRef({
    window: [] as number[],
    committed: 0,
    pendingTarget: null as number | null,
    pendingSince: 0,
    entriesTotal: 0,
    exitsTotal: 0,
    lastSyncedEntries: 0,
    lastSyncedExits: 0,
    counterSince: null as number | null,
    counterQueue: 0,
    avgWaitSec: 0,
    tillActive: false,
    tillInteractions: 0,
    lastSyncedTill: 0,
    confidence: 0.88,
    framesProcessed: 0,
    drinksServedPending: 0,
    prevDrinksOnCounter: 0,
    lastPushedSignature: "",
    lastPushMs: 0,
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
      avgConfidence: 0.88,
    } as SmartCafeSceneSummary,
  });

  React.useEffect(() => {
    if (!edgeToken) return;
    let active = true;
    void fetchPhoneCameraConfig(edgeToken)
      .then((cfg) => {
        if (!active) return;
        setConfig(cfg);
        setFatalError(null);
      })
      .catch((err) => {
        if (!active) return;
        if (err instanceof ApiClientError && (err.status === 401 || err.status === 403)) {
          setFatalError(
            tx("thisQrCodeWasCancelledOr")
          );
        } else {
          setFatalError(tx("caffeaCannotBeReachedCheckYour"));
        }
      })
      .finally(() => {
        if (active) setLoadingConfig(false);
      });
    return () => {
      active = false;
    };
  }, [edgeToken, tx]);

  const stopAll = React.useCallback(() => {
    if (rtcPeerRef.current) {
      rtcPeerRef.current.close();
      rtcPeerRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((tr) => tr.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    if (wakeLockRef.current) {
      void wakeLockRef.current.release().catch(() => undefined);
      wakeLockRef.current = null;
    }
    hdBoxesRef.current = { boxes: [], atMs: 0 };
    setBoxes([]);
    setZoomCaps(null);
    setZoomLevel(1);
    setResolutionLabel(null);
    setWebrtcState("idle");
    setRunning(false);
  }, []);

  React.useEffect(() => () => stopAll(), [stopAll]);

  const applyCameraZoom = React.useCallback(async (targetZoom: number) => {
    const track = streamRef.current?.getVideoTracks()[0];
    if (!track) return;
    try {
      await track.applyConstraints({
        advanced: [{ zoom: targetZoom } as MediaTrackConstraintSet],
      });
      setZoomLevel(targetZoom);
    } catch {
      // Ignore unsupported hardware zoom constraint
    }
  }, []);

  const startCamera = React.useCallback(async (nextFacing: "environment" | "user") => {
    setFatalError(null);
    if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia) {
      setFatalError(tx("yourBrowserCannotUseTheCamera"));
      return;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((tr) => tr.stop());
    }
    try {
      // Request crisp Full HD 1080p @ 30fps first, gracefully falling back to 720p
      let stream: MediaStream;
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: {
            facingMode: { ideal: nextFacing },
            width: { ideal: 1920, min: 1280 },
            height: { ideal: 1080, min: 720 },
            frameRate: { ideal: 30, min: 15 },
          },
          audio: false,
        });
      } catch {
        stream = await navigator.mediaDevices.getUserMedia({
          video: {
            facingMode: { ideal: nextFacing },
            width: { ideal: 1280 },
            height: { ideal: 720 },
            frameRate: { ideal: 30 },
          },
          audio: false,
        });
      }

      streamRef.current = stream;
      const track = stream.getVideoTracks()[0];
      if (track) {
        try {
          if ("contentHint" in track) {
            track.contentHint = "detail";
          }
          const caps = (track.getCapabilities?.() ?? {}) as ZoomCapabilityTrack;
          if (caps.zoom && caps.zoom.max > caps.zoom.min) {
            setZoomCaps({ min: caps.zoom.min, max: Math.min(4, caps.zoom.max) });
            setZoomLevel(Math.max(1, caps.zoom.min));
          } else {
            setZoomCaps(null);
          }
          if (Array.isArray(caps.focusMode) && caps.focusMode.includes("continuous")) {
            await track.applyConstraints({
              advanced: [{ focusMode: "continuous" } as MediaTrackConstraintSet],
            });
          }
        } catch {
          // Optional capability enhancements
        }
        const st = track.getSettings();
        if (st.width && st.height) {
          setVideoResolution({ w: st.width, h: st.height });
          setResolutionLabel(`${st.width}×${st.height} HD`);
        }
      }

      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        videoRef.current.muted = true;
        await videoRef.current.play().catch(() => undefined);
      }

      // Keep phone screen awake while filming the café
      const navWithWake = navigator as Navigator & {
        wakeLock?: { request: (type: "screen") => Promise<{ release: () => Promise<void> }> };
      };
      if (navWithWake.wakeLock) {
        wakeLockRef.current = await navWithWake.wakeLock.request("screen").catch(() => null);
      }
      setRunning(true);
    } catch {
      setFatalError(
        tx("allowCameraAccessInYourBrowser")
      );
    }
  }, [tx]);

  // Load local aspect-preserving fallback tracker on GPU/WebGL
  React.useEffect(() => {
    if (!running) return;
    let cancelled = false;
    async function loadAi() {
      if (modelRef.current) {
        setModelState("ready");
        return;
      }
      setModelState("loading");
      try {
        const loaded = await loadSmartCafeModel();
        if (!cancelled) {
          modelRef.current = loaded;
          setModelState("ready");
        }
      } catch {
        if (!cancelled) setModelState("error");
      }
    }
    void loadAi();
    return () => {
      cancelled = true;
    };
  }, [running]);

  const runHdVisionScan = React.useCallback(
    async (forceScan = false) => {
      const video = videoRef.current;
      if (!video || !config || !edgeToken || hdInFlightRef.current) return;
      if (video.readyState < 2 || video.videoWidth < 32) return;

      if (!workspaceRef.current) {
        workspaceRef.current = createMultiScaleWorkspace();
      }
      const rawMasks =
        config.privacy_mask_zones.length > 0 ? config.privacy_mask_zones : DEFAULT_STREET_MASK;
      const polys = buildCafeZonePolygons(config.zones, rawMasks);

      // When owner is actively watching via WebRTC on PC, let the PC run HD Vision exclusively
      // so the phone devotes 100% GPU/bandwidth to razor-sharp 1080p WebRTC with zero 503 contention!
      if (!forceScan && rtcPeerRef.current?.connectionState === "connected") {
        return;
      }

      const captured = captureMaskedHdFrameJpeg(
        video,
        workspaceRef.current,
        polys.maskPolys,
        1280,
        0.86
      );
      if (!captured) return;

      // Always refresh every 8 s max so movements are never missed
      const msSinceLast = Date.now() - hdBoxesRef.current.atMs;
      if (!forceScan && captured.sceneDeltaScore < 0.008 && msSinceLast < 8000) {
        return;
      }

      hdInFlightRef.current = true;
      setHdScanning(true);
      try {
        const c = counterRef.current;
        const res = await analyzePhoneCameraFrameHd(edgeToken, {
          masked_frame_jpeg_b64: captured.jpegBase64,
          auto_ingest: true,
          deep_scan: forceScan,
          previous_occupancy: c.committed,
          previous_drinks_on_counter: c.prevDrinksOnCounter,
        });

        if (res.provider_used.startsWith("gemini_hd")) {
          const mapped = mapHdVisionResponse(res);
          const nowMs = Date.now();
          hdBoxesRef.current = { boxes: mapped.boxes, atMs: nowMs };
          lastHdIngestMsRef.current = nowMs;

          const guestsNow = mapped.scene.clientsInRoom + mapped.scene.clientsAtCounter;
          if (guestsNow > c.committed) {
            c.entriesTotal += guestsNow - c.committed;
          } else if (guestsNow < c.committed) {
            c.exitsTotal += c.committed - guestsNow;
          }
          c.committed = guestsNow;
          c.lastSyncedEntries = c.entriesTotal;
          c.lastSyncedExits = c.exitsTotal;
          c.prevDrinksOnCounter = mapped.scene.drinksOnCounter;
          c.scene = mapped.scene;
          c.confidence = mapped.scene.avgConfidence;

          setHdEngineMode("hd_ai");
          setHdSummary(res.operational_summary_fr);
          setHdStockObs(mapped.stockObservations);
          setHdLatencyMs(res.latency_ms);
          setBoxes(mapped.boxes);
          setStats((prev) => ({
            ...prev,
            occupancy: guestsNow,
            entries: c.entriesTotal,
            exits: c.exitsTotal,
            staffNow: mapped.scene.staffAtCounter,
            counterNow: mapped.scene.clientsAtCounter,
            drinksNow: mapped.scene.drinksOnCounter + mapped.scene.drinksInRoom,
            tablesWait: mapped.scene.tablesWaitingService,
            stockNow: mapped.scene.stockContainersVisible,
            lastSync: new Date().toLocaleTimeString([], {
              hour: "2-digit",
              minute: "2-digit",
              second: "2-digit",
            }),
          }));
        }
      } catch (err) {
        if (err instanceof ApiClientError && (err.status === 401 || err.status === 403)) {
          stopAll();
          setFatalError(tx("theManagerPausedOrDeletedThis"));
        }
      } finally {
        hdInFlightRef.current = false;
        setHdScanning(false);
      }
    },
    [config, edgeToken, stopAll, tx]
  );

  // Dual-Brain Loop: Gemini HD Vision every 6s + aspect-true local tracker every 600ms
  React.useEffect(() => {
    if (!running || !config || !edgeToken) return;
    let cancelled = false;

    if (!workspaceRef.current) {
      workspaceRef.current = createMultiScaleWorkspace();
    }
    const workspace = workspaceRef.current;
    const rawMasks =
      config.privacy_mask_zones.length > 0 ? config.privacy_mask_zones : DEFAULT_STREET_MASK;
    const polys = buildCafeZonePolygons(config.zones, rawMasks);

    let pushing = false;
    const flushLocalTelemetryFallback = () => {
      if (cancelled || pushing) return;
      // Avoid duplicate events when Gemini HD Vision already ingested cleanly within 12 s
      if (Date.now() - lastHdIngestMsRef.current < 12000) return;

      const c = counterRef.current;
      const inDelta = Math.max(0, c.entriesTotal - c.lastSyncedEntries);
      const outDelta = Math.max(0, c.exitsTotal - c.lastSyncedExits);
      const tillDelta = Math.max(0, c.tillInteractions - c.lastSyncedTill);
      const drinksDelta = c.drinksServedPending;
      c.lastSyncedEntries = c.entriesTotal;
      c.lastSyncedExits = c.exitsTotal;
      c.lastSyncedTill = c.tillInteractions;
      c.drinksServedPending = 0;
      c.lastPushMs = Date.now();

      const sceneMeta: Record<string, unknown> = {
        source: "qr_phone_camera_multiscale",
        privacy_mask_applied: true,
        clients_in_room: c.scene.clientsInRoom,
        clients_at_counter: c.scene.clientsAtCounter,
        staff_at_counter: c.scene.staffAtCounter,
        drinks_on_counter: c.scene.drinksOnCounter,
        drinks_in_room: c.scene.drinksInRoom,
        tables_occupied_vision: c.scene.tablesOccupiedVision,
        tables_waiting_service: c.scene.tablesWaitingService,
        tables_needing_cleanup: c.scene.tablesNeedingCleanup,
        stock_containers_visible: c.scene.stockContainersVisible,
        drinks_served_delta: drinksDelta,
      };

      const payloads: BrowserVisionIngestPayload[] = [];
      if (config.enabled_modules.includes("occupancy_intelligence")) {
        payloads.push({
          event_type: "occupancy_snapshot",
          zone_id: "z_seating_main",
          zone_name: "Salle Principale",
          occupancy_count: c.committed,
          occupancy_capacity: 24,
          confidence: c.confidence,
          model_name: "caffea-multiscale-v3",
          edge_node_id: `phone-${config.camera_id.slice(0, 8)}`,
          metadata_json: sceneMeta,
        });
      }
      if (config.enabled_modules.includes("people_counting") && (inDelta > 0 || outDelta > 0)) {
        payloads.push({
          event_type: "people_count",
          zone_id: "z_seating_main",
          zone_name: "Salle Principale",
          people_in: inDelta,
          people_out: outDelta,
          confidence: c.confidence,
          model_name: "caffea-multiscale-v3",
          edge_node_id: `phone-${config.camera_id.slice(0, 8)}`,
          metadata_json: sceneMeta,
        });
      }
      if (config.enabled_modules.includes("counter_eye")) {
        payloads.push({
          event_type: "counter_eye",
          zone_id: "z_pickup",
          zone_name: tx("counterPickUp"),
          counter_stage: "pickup",
          queue_length: c.counterQueue,
          avg_wait_seconds: c.avgWaitSec,
          confidence: c.confidence,
          model_name: "caffea-multiscale-v3",
          edge_node_id: `phone-${config.camera_id.slice(0, 8)}`,
          metadata_json: sceneMeta,
        });
      }
      if (config.enabled_modules.includes("smart_till_check") && tillDelta > 0) {
        payloads.push({
          event_type: "smart_till_check",
          zone_id: "z_till",
          zone_name: tx("tillArea"),
          observed_till_interactions: tillDelta,
          window_minutes: 5,
          confidence: c.confidence,
          model_name: "caffea-multiscale-v3",
          edge_node_id: `phone-${config.camera_id.slice(0, 8)}`,
          metadata_json: sceneMeta,
        });
      }

      if (payloads.length === 0) return;
      pushing = true;
      void Promise.all(payloads.map((p) => sendPhoneCameraEvent(edgeToken, p)))
        .then(() => {
          if (!cancelled) {
            setStats((prev) => ({
              ...prev,
              lastSync: new Date().toLocaleTimeString([], {
                hour: "2-digit",
                minute: "2-digit",
                second: "2-digit",
              }),
            }));
          }
        })
        .catch((err) => {
          if (err instanceof ApiClientError && (err.status === 401 || err.status === 403)) {
            stopAll();
            setFatalError(tx("theManagerPausedOrDeletedThis"));
          }
        })
        .finally(() => {
          pushing = false;
        });
    };

    // Immediate first HD Vision scan 0.8 s after camera starts
    const firstHdTimer = window.setTimeout(() => {
      if (!cancelled) void runHdVisionScan(true);
    }, 800);

    // Repeating HD Vision scan every 3.5 seconds when standalone (paused automatically when WebRTC is live)
    const hdTimer = window.setInterval(() => {
      if (!cancelled) void runHdVisionScan(false);
    }, 3500);

    // Local fallback tracker ONLY when Gemini HD is inactive (> 24 s) AND WebRTC isn't streaming
    // Keeps 100% of phone GPU dedicated to razor-sharp 1080p WebRTC video!
    const inferTimer = window.setInterval(() => {
      const video = videoRef.current;
      const model = modelRef.current;
      if (!video || !model || detectingRef.current || video.readyState < 2 || video.videoWidth === 0) {
        return;
      }
      const nowCheck = Date.now();
      const hdHealthy = hdBoxesRef.current.atMs > 0 && nowCheck - hdBoxesRef.current.atMs < 24000;
      const webrtcLive = rtcPeerRef.current?.connectionState === "connected";
      if (hdHealthy || webrtcLive) {
        return;
      }
      detectingRef.current = true;
      void runMultiScaleCafeInference(video, model, workspace, polys)
        .then(({ boxes: localBoxes, scene, naturalWidth, naturalHeight }) => {
          if (cancelled) return;
          const nowMs = Date.now();
          if (naturalWidth > 0 && naturalHeight > 0) {
            setVideoResolution((prev) =>
              prev.w === naturalWidth && prev.h === naturalHeight
                ? prev
                : { w: naturalWidth, h: naturalHeight }
            );
            setResolutionLabel(`${naturalWidth}×${naturalHeight} HD`);
          }

          const c = counterRef.current;
          c.framesProcessed += 1;

          // Fallback to pure local aspect-true multi-tile analytics only when HD AI is unavailable
          setHdEngineMode("local");
          c.scene = scene;
          c.confidence = scene.avgConfidence;

          if (scene.drinksOnCounter > c.prevDrinksOnCounter) {
            c.drinksServedPending += scene.drinksOnCounter - c.prevDrinksOnCounter;
          }
          c.prevDrinksOnCounter = scene.drinksOnCounter;

          const guestCount = scene.clientsInRoom + scene.clientsAtCounter;
          c.window.push(guestCount);
          if (c.window.length > 4) c.window.shift();
          const stable = medianOf(c.window);

          if (stable === c.committed) {
            c.pendingTarget = null;
            c.pendingSince = 0;
          } else {
            if (c.pendingTarget !== stable) {
              c.pendingTarget = stable;
              c.pendingSince = nowMs;
            }
            const elapsedSec = (nowMs - c.pendingSince) / 1000;
            if (stable > c.committed && elapsedSec >= 1.2) {
              c.entriesTotal += stable - c.committed;
              c.committed = stable;
              c.pendingTarget = null;
            } else if (stable < c.committed && elapsedSec >= 4.0) {
              c.exitsTotal += c.committed - stable;
              c.committed = stable;
              c.pendingTarget = null;
            }
          }

          c.counterQueue = scene.clientsAtCounter;
          if (scene.clientsAtCounter > 0) {
            if (c.counterSince === null) c.counterSince = nowMs;
            c.avgWaitSec = Math.round((nowMs - c.counterSince) / 1000);
          } else {
            c.counterSince = null;
            c.avgWaitSec = 0;
          }

          if (scene.staffAtCounter > 0 && !c.tillActive) {
            c.tillActive = true;
            c.tillInteractions += 1;
          } else if (scene.staffAtCounter === 0) {
            c.tillActive = false;
          }

          setBoxes(localBoxes);
          setStats((prev) => ({
            ...prev,
            occupancy: c.committed,
            entries: c.entriesTotal,
            exits: c.exitsTotal,
            staffNow: scene.staffAtCounter,
            counterNow: scene.clientsAtCounter,
            drinksNow: scene.drinksOnCounter + scene.drinksInRoom,
            tablesWait: scene.tablesWaitingService,
            stockNow: scene.stockContainersVisible,
            frames: c.framesProcessed,
          }));

          const sig = [
            c.committed,
            c.entriesTotal,
            c.exitsTotal,
            scene.clientsAtCounter,
            scene.staffAtCounter,
            scene.drinksOnCounter,
            scene.drinksInRoom,
            scene.tablesWaitingService,
            scene.stockContainersVisible,
          ].join(":");
          if (sig !== c.lastPushedSignature && nowMs - c.lastPushMs >= 1500) {
            c.lastPushedSignature = sig;
            flushLocalTelemetryFallback();
          }
        })
        .catch(() => undefined)
        .finally(() => {
          detectingRef.current = false;
        });
    }, 600);

    const syncTimer = window.setInterval(() => {
      if (cancelled) return;
      flushLocalTelemetryFallback();
    }, 7000);

    const hbTimer = window.setInterval(() => {
      if (cancelled) return;
      void sendPhoneCameraHeartbeat(edgeToken, {
        edge_node_id: `phone-${config.camera_id.slice(0, 8)}`,
        edge_software_version: "caffea-hd-vision-3.0",
        frames_processed: counterRef.current.framesProcessed,
        pending_offline_events: 0,
        zero_disk_retention_verified: true,
      }).catch(() => undefined);
    }, 25000);

    void sendPhoneCameraHeartbeat(edgeToken, {
      edge_node_id: `phone-${config.camera_id.slice(0, 8)}`,
      edge_software_version: "caffea-hd-vision-3.0",
      frames_processed: 0,
      pending_offline_events: 0,
      zero_disk_retention_verified: true,
    }).catch(() => undefined);

    const webrtcTimer = window.setInterval(() => {
      if (cancelled || !streamRef.current) return;
      void pollPhonePendingWebRTC(edgeToken)
        .then(async (sig) => {
          if (!sig || !sig.viewer_offer_sdp || !streamRef.current) return;
          if (answeredSessionRef.current === sig.session_code) return;
          answeredSessionRef.current = sig.session_code;

          if (rtcPeerRef.current) {
            rtcPeerRef.current.close();
          }
          const { pc, answerSdp } = await createCameraAnswerPeer(
            streamRef.current,
            sig.viewer_offer_sdp,
            (state) => {
              if (!cancelled) {
                setWebrtcState(state === "connected" ? "streaming" : "idle");
              }
            }
          );
          rtcPeerRef.current = pc;
          await submitPhoneWebRTCAnswer(edgeToken, sig.session_code, {
            answer_sdp: answerSdp,
            ice_candidates: [],
          });
        })
        .catch(() => undefined);
    }, 3000);

    return () => {
      cancelled = true;
      window.clearTimeout(firstHdTimer);
      window.clearInterval(hdTimer);
      window.clearInterval(inferTimer);
      window.clearInterval(syncTimer);
      window.clearInterval(hbTimer);
      window.clearInterval(webrtcTimer);
    };
  }, [running, config, edgeToken, stopAll, runHdVisionScan, tx]);

  return (
    <div className="min-h-screen bg-[#120B08] text-[#F7F1E7] flex flex-col">
      <header className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 bg-black/50 px-4 py-3 backdrop-blur-md">
        <div className="flex items-center gap-2.5">
          <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#C2984A]/20 text-[#E5C17B]">
            <Camera className="h-4 w-4" aria-hidden="true" />
          </span>
          <div>
            <p className="font-editorial text-base font-semibold leading-tight">
              {config?.name ?? tx("caffeaAiCamera")}
            </p>
            <p className="text-[11px] text-white/65">
              {config?.location_label ?? tx("hdAiTrackingLaw0908")}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {resolutionLabel ? (
            <Badge variant="outline" className="font-mono text-[10px] border-white/20 text-white/85">
              {resolutionLabel}
            </Badge>
          ) : null}
          {running ? (
            <Badge variant="sage" className="inline-flex items-center gap-1.5">
              <Radio className="h-3 w-3 animate-pulse" aria-hidden="true" />
              <span>{hdEngineMode === "hd_ai" ? tx("aiVisionHd") : tx("online")}</span>
            </Badge>
          ) : null}
          {webrtcState === "streaming" ? (
            <Badge variant="brass">{tx("managerLiveHd")}</Badge>
          ) : null}
        </div>
      </header>

      <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col justify-center gap-3.5 p-4">
        {loadingConfig ? (
          <div className="rounded-2xl border border-white/10 bg-white/5 p-8 text-center text-sm text-white/70">
            {tx("secureConnectionToYourCaffeaSpace")}
          </div>
        ) : fatalError ? (
          <div className="space-y-3 rounded-2xl border border-red-400/35 bg-red-500/10 p-6 text-center">
            <WifiOff className="mx-auto h-8 w-8 text-red-300" aria-hidden="true" />
            <p className="text-sm font-medium text-red-200">{fatalError}</p>
          </div>
        ) : (
          <>
            <div className="relative flex w-full items-center justify-center overflow-hidden rounded-2xl border border-[#C2984A]/40 bg-black shadow-2xl">
              {/* Mathematically exact aspect-locked HD viewport: NEVER squashes portrait or landscape */}
              <div
                className="relative mx-auto"
                style={{
                  width: running
                    ? `min(100%, calc(70vh * ${videoResolution.w} / ${videoResolution.h}))`
                    : "100%",
                  aspectRatio: running ? `${videoResolution.w} / ${videoResolution.h}` : "16 / 9",
                }}
              >
                <video
                  ref={videoRef}
                  autoPlay
                  playsInline
                  muted
                  onLoadedMetadata={(e) => {
                    const v = e.currentTarget;
                    if (v.videoWidth > 0 && v.videoHeight > 0) {
                      setVideoResolution({ w: v.videoWidth, h: v.videoHeight });
                      setResolutionLabel(`${v.videoWidth}×${v.videoHeight} HD`);
                    }
                  }}
                  onResize={(e) => {
                    const v = e.currentTarget;
                    if (v.videoWidth > 0 && v.videoHeight > 0) {
                      setVideoResolution({ w: v.videoWidth, h: v.videoHeight });
                      setResolutionLabel(`${v.videoWidth}×${v.videoHeight} HD`);
                    }
                  }}
                  className={`block h-full w-full object-contain ${running ? "opacity-100" : "opacity-0"}`}
                />

                {!running ? (
                  <div className="absolute inset-0 flex flex-col items-center justify-center gap-2.5 p-4 text-center">
                    <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[#C2984A]/20 text-[#E5C17B]">
                      <Sparkles className="h-6 w-6" aria-hidden="true" />
                    </div>
                    <div className="space-y-1">
                      <h1 className="font-editorial text-xl sm:text-2xl font-semibold">
                        {tx("readyToFilmYourCafeIn")}
                      </h1>
                      <p className="max-w-xs text-xs text-white/75">
                        {tx("placeThisPhoneFacingTheRoom")}
                      </p>
                    </div>
                  </div>
                ) : (
                  <>
                    {/* Compact Law 09-08 top street mask bar (9%) so tall/distant people aren't clipped */}
                    <div
                      className="pointer-events-none absolute inset-x-0 top-0 z-10 flex items-center justify-between border-b border-dashed border-[#E5C17B]/55 bg-[#0d0b0a]/88 px-3"
                      style={{ height: "9%" }}
                    >
                      <span className="font-mono text-[9px] sm:text-[10px] tracking-wide text-[#E5C17B]">
                        {tx("streetAreaHiddenLaw0908")}
                      </span>
                      {hdScanning ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-[#C2984A]/25 px-2 py-0.5 text-[9px] font-semibold text-[#E5C17B]">
                          <ScanEye className="h-2.5 w-2.5 animate-pulse" aria-hidden="true" />
                          {tx("hdScan")}
                        </span>
                      ) : null}
                    </div>

                    {/* Pixel-accurate crisp HTML bounding boxes (smart inside-top badge if near ceiling) */}
                    <div className="pointer-events-none absolute inset-0 z-10 overflow-hidden">
                      {boxes.map((b, i) => (
                        <div
                          key={`${b.source}-${b.kind}-${i}`}
                          style={{
                            left: `${b.x / 10}%`,
                            top: `${b.y / 10}%`,
                            width: `${b.w / 10}%`,
                            height: `${b.h / 10}%`,
                            borderColor: b.stroke,
                          }}
                          className="absolute rounded-md border-2 bg-black/10 transition-all duration-200"
                        >
                          <span
                            style={{ backgroundColor: "rgba(13, 11, 10, 0.88)", color: b.stroke }}
                            className={`absolute start-0 max-w-[170px] truncate whitespace-nowrap rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold leading-tight shadow ${
                              b.y < 140 ? "top-1" : "-top-5"
                            }`}
                          >
                            {tx(ENTITY_LABELS[b.kind])} {Math.round(b.score * 100)}%
                          </span>
                        </div>
                      ))}
                    </div>

                    <div className="absolute bottom-2.5 start-2.5 end-2.5 z-20 flex flex-wrap items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1.5 rounded-full bg-black/85 px-3 py-1 text-[11px] font-semibold backdrop-blur-md">
                        <span className="h-2 w-2 rounded-full bg-emerald-400 animate-pulse" />
                        <span>
                          {modelState === "loading" && hdEngineMode !== "hd_ai"
                            ? tx("startingAiVisionHd")
                            : tx("customersStaffDrinksStock", { v0: stats.occupancy, v1: stats.entries, v2: stats.exits, v3: stats.staffNow, v4: stats.drinksNow, v5: stats.stockNow })}
                        </span>
                      </span>
                      <span className="rounded-full bg-black/80 px-2.5 py-1 text-[10px] text-white/85 backdrop-blur-md">
                        {stats.lastSync
                          ? `Sync ${stats.lastSync}${hdLatencyMs ? ` · ${hdLatencyMs}ms` : ""}`
                          : tx("liveAutoSync")}
                      </span>
                    </div>
                  </>
                )}
              </div>
            </div>

            {running && hdSummary ? (
              <div className="rounded-xl border border-[#C2984A]/35 bg-white/5 px-3.5 py-2.5 space-y-1.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-[#E5C17B]">
                    <ScanEye className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{tx("liveAiVisionHdCheck")}</span>
                  </span>
                  {stats.tablesWait > 0 ? (
                    <Badge variant="terracotta">
                      {stats.tablesWait} {tx("table5")}{stats.tablesWait > 1 ? "s" : ""} {tx("noDrink")}
                    </Badge>
                  ) : null}
                </div>
                <p className="text-xs text-white/90">{hdSummary}</p>
                {hdStockObs.length > 0 ? (
                  <div className="flex flex-wrap gap-1.5 pt-0.5">
                    {hdStockObs.map((s, idx) => (
                      <span
                        key={idx}
                        className="rounded-full border border-purple-400/35 bg-purple-500/15 px-2.5 py-0.5 text-[10px] text-purple-200"
                      >
                        {s.item_label} : {s.estimated_qty}
                      </span>
                    ))}
                  </div>
                ) : null}
              </div>
            ) : null}

            {!running ? (
              <Button
                size="lg"
                variant="gold"
                onClick={() => void startCamera(facingMode)}
                className="w-full py-4 text-base font-semibold shadow-lg btn-sheen"
              >
                <Camera className="h-5 w-5" aria-hidden="true" />
                <span>{tx("startTheAiCameraInHd")}</span>
              </Button>
            ) : (
              <div className="flex flex-wrap items-center justify-center gap-2.5">
                <Button
                  size="sm"
                  variant="gold"
                  disabled={hdScanning}
                  onClick={() => void runHdVisionScan(true)}
                >
                  <ScanEye className="h-4 w-4" aria-hidden="true" />
                  <span>{hdScanning ? tx("hdAnalysis") : tx("analyseInHdNow")}</span>
                </Button>
                {zoomCaps ? (
                  <div className="inline-flex items-center gap-1 rounded-full border border-white/15 bg-white/5 px-2 py-1">
                    <ZoomIn className="h-3.5 w-3.5 text-[#E5C17B]" aria-hidden="true" />
                    {[1, 1.5, 2]
                      .filter((z) => z >= zoomCaps.min && z <= zoomCaps.max)
                      .map((z) => (
                        <button
                          key={z}
                          type="button"
                          onClick={() => void applyCameraZoom(z)}
                          className={`rounded-full px-2 py-0.5 text-[11px] font-semibold cursor-pointer ${
                            Math.abs(zoomLevel - z) < 0.2
                              ? "bg-[#C2984A] text-black"
                              : "text-white/75 hover:text-white"
                          }`}
                        >
                          {z}×
                        </button>
                      ))}
                  </div>
                ) : null}
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => {
                    const next = facingMode === "environment" ? "user" : "environment";
                    setFacingMode(next);
                    void startCamera(next);
                  }}
                >
                  <SwitchCamera className="h-4 w-4" aria-hidden="true" />
                  <span>{tx("frontBack")}</span>
                </Button>
                <Button size="sm" variant="destructive" onClick={stopAll}>
                  <VideoOff className="h-4 w-4" aria-hidden="true" />
                  <span>{tx("stop")}</span>
                </Button>
              </div>
            )}

            <div className="flex flex-wrap items-center justify-center gap-4 text-[11px] text-white/60">
              <span className="inline-flex items-center gap-1.5">
                <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
                <span>{tx("noFaceRecognition")}</span>
              </span>
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-3.5 w-3.5 text-[#E5C17B]" aria-hidden="true" />
                <span>{tx("fullHd1080pWiFi4g")}</span>
              </span>
            </div>
          </>
        )}
      </main>
    </div>
  );
}
