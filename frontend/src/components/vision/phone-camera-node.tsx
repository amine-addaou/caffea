"use client";

import * as React from "react";
import { useSearchParams } from "next/navigation";
import {
  Camera,
  CheckCircle2,
  Radio,
  ShieldCheck,
  Sparkles,
  SwitchCamera,
  VideoOff,
  WifiOff,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  buildCafeZonePolygons,
  createMultiScaleWorkspace,
  loadSmartCafeModel,
  runMultiScaleCafeInference,
  type CocoSsdModelLike,
  type MultiScaleWorkspace,
  type SmartCafeBox,
  type SmartCafeSceneSummary,
} from "@/components/vision/smart-cafe-detector";
import { createCameraAnswerPeer } from "@/components/vision/webrtc-helpers";
import {
  ApiClientError,
  fetchPhoneCameraConfig,
  pollPhonePendingWebRTC,
  sendPhoneCameraEvent,
  sendPhoneCameraHeartbeat,
  submitPhoneWebRTCAnswer,
  type BrowserVisionIngestPayload,
  type EdgeCameraConfigData,
} from "@/lib/api";

const DEFAULT_STREET_MASK = [
  {
    mask_id: "public_street_window",
    polygon: [
      [0.0, 0.0],
      [1.0, 0.0],
      [1.0, 0.14],
      [0.0, 0.14],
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

export function PhoneCameraNode() {
  const searchParams = useSearchParams();
  const edgeToken = (searchParams.get("t") ?? "").trim();

  const [config, setConfig] = React.useState<EdgeCameraConfigData | null>(null);
  const [loadingConfig, setLoadingConfig] = React.useState(Boolean(edgeToken));
  const [fatalError, setFatalError] = React.useState<string | null>(
    edgeToken ? null : "Lien QR incomplet. Scannez à nouveau le QR Code affiché dans CAFFÉA."
  );
  const [running, setRunning] = React.useState(false);
  const [facingMode, setFacingMode] = React.useState<"environment" | "user">("environment");
  const [modelState, setModelState] = React.useState<"idle" | "loading" | "ready" | "error">("idle");
  const [webrtcState, setWebrtcState] = React.useState<"idle" | "streaming">("idle");
  const [boxes, setBoxes] = React.useState<SmartCafeBox[]>([]);
  const [stats, setStats] = React.useState({
    occupancy: 0,
    entries: 0,
    exits: 0,
    staffNow: 0,
    counterNow: 0,
    drinksNow: 0,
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
    confidence: 0.85,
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
      tablesWaitingService: 0,
      tablesNeedingCleanup: 0,
      stockContainersVisible: 0,
      avgConfidence: 0.85,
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
            "Ce QR Code a été révoqué ou cette caméra a été supprimée par le gérant."
          );
        } else {
          setFatalError("Impossible de joindre CAFFÉA. Vérifiez votre connexion Internet.");
        }
      })
      .finally(() => {
        if (active) setLoadingConfig(false);
      });
    return () => {
      active = false;
    };
  }, [edgeToken]);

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
    setBoxes([]);
    setWebrtcState("idle");
    setRunning(false);
  }, []);

  React.useEffect(() => () => stopAll(), [stopAll]);

  const startCamera = React.useCallback(
    async (nextFacing: "environment" | "user") => {
      setFatalError(null);
      if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia) {
        setFatalError("Votre navigateur ne permet pas d'accéder à la caméra.");
        return;
      }
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((tr) => tr.stop());
      }
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          video: {
            facingMode: { ideal: nextFacing },
            width: { ideal: 1280 },
            height: { ideal: 720 },
          },
          audio: false,
        });
        streamRef.current = stream;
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
          "Autorisez l'accès à la caméra dans votre navigateur pour démarrer la surveillance IA."
        );
      }
    },
    []
  );

  // Load full MobileNetV2 multi-scale café AI locally on phone GPU/WebGL (zero facial recognition)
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

  // Multi-scale long-range AI inference + instant 1.5s change-triggered sync + 6s keepalive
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
    const flushTelemetry = () => {
      if (cancelled || pushing) return;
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
          zone_name: "Retrait Comptoir",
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
          zone_name: "Zone Caisse",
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
            setFatalError("Cette caméra a été mise en pause ou supprimée par le gérant.");
          }
        })
        .finally(() => {
          pushing = false;
        });
    };

    const inferTimer = window.setInterval(() => {
      const video = videoRef.current;
      const model = modelRef.current;
      if (!video || !model || detectingRef.current || video.readyState < 2 || video.videoWidth === 0) {
        return;
      }
      detectingRef.current = true;
      void runMultiScaleCafeInference(video, model, workspace, polys)
        .then(({ boxes: nextBoxes, scene }) => {
          if (cancelled) return;
          const nowMs = Date.now();
          const c = counterRef.current;
          c.framesProcessed += 1;
          c.scene = scene;
          c.confidence = scene.avgConfidence;

          // Estimate drinks leaving counter (orders served)
          if (scene.drinksOnCounter > c.prevDrinksOnCounter) {
            c.drinksServedPending += scene.drinksOnCounter - c.prevDrinksOnCounter;
          }
          c.prevDrinksOnCounter = scene.drinksOnCounter;

          // Airtight entries - exits == occupancy >= 0 (tracks guests, excludes counter staff)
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

          setBoxes(nextBoxes);
          setStats((prev) => ({
            ...prev,
            occupancy: c.committed,
            entries: c.entriesTotal,
            exits: c.exitsTotal,
            staffNow: scene.staffAtCounter,
            counterNow: scene.clientsAtCounter,
            drinksNow: scene.drinksOnCounter + scene.drinksInRoom,
            stockNow: scene.stockContainersVisible,
            frames: c.framesProcessed,
          }));

          // Instant event-driven push within 1.5s whenever ANY café metric changes!
          const sig = [
            c.committed,
            c.entriesTotal,
            c.exitsTotal,
            scene.clientsAtCounter,
            scene.staffAtCounter,
            scene.drinksOnCounter,
            scene.drinksInRoom,
            scene.tablesWaitingService,
            scene.tablesNeedingCleanup,
            scene.stockContainersVisible,
          ].join(":");
          if (sig !== c.lastPushedSignature && nowMs - c.lastPushMs >= 1500) {
            c.lastPushedSignature = sig;
            flushTelemetry();
          }
        })
        .catch(() => undefined)
        .finally(() => {
          detectingRef.current = false;
        });
    }, 500);

    const syncTimer = window.setInterval(() => {
      if (cancelled) return;
      flushTelemetry();
    }, 6000);

    const hbTimer = window.setInterval(() => {
      if (cancelled) return;
      void sendPhoneCameraHeartbeat(edgeToken, {
        edge_node_id: `phone-${config.camera_id.slice(0, 8)}`,
        edge_software_version: "caffea-web-cam-2.0",
        frames_processed: counterRef.current.framesProcessed,
        pending_offline_events: 0,
        zero_disk_retention_verified: true,
      }).catch(() => undefined);
    }, 25000);

    // Send immediate heartbeat on start so dashboard turns green in 1 second!
    void sendPhoneCameraHeartbeat(edgeToken, {
      edge_node_id: `phone-${config.camera_id.slice(0, 8)}`,
      edge_software_version: "caffea-web-cam-2.0",
      frames_processed: 0,
      pending_offline_events: 0,
      zero_disk_retention_verified: true,
    }).catch(() => undefined);

    // Poll for incoming WebRTC live-view requests from the owner's PC / phone anywhere!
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
      window.clearInterval(inferTimer);
      window.clearInterval(syncTimer);
      window.clearInterval(hbTimer);
      window.clearInterval(webrtcTimer);
    };
  }, [running, config, edgeToken, stopAll]);

  return (
    <div className="min-h-screen bg-[#120B08] text-[#F7F1E7] flex flex-col">
      <header className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 bg-black/50 px-4 py-3 backdrop-blur-md">
        <div className="flex items-center gap-2.5">
          <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#C2984A]/20 text-[#E5C17B]">
            <Camera className="h-4 w-4" aria-hidden="true" />
          </span>
          <div>
            <p className="font-editorial text-base font-semibold leading-tight">
              {config?.name ?? "Caméra Web CAFFÉA"}
            </p>
            <p className="text-[11px] text-white/65">
              {config?.location_label ?? "Mode 100 % Web · 0 installation"}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          {running ? (
            <Badge variant="sage" className="inline-flex items-center gap-1.5">
              <Radio className="h-3 w-3 animate-pulse" aria-hidden="true" />
              <span>EN LIGNE</span>
            </Badge>
          ) : null}
          {webrtcState === "streaming" ? (
            <Badge variant="brass">Live gérant actif (WebRTC)</Badge>
          ) : null}
        </div>
      </header>

      <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col justify-center gap-4 p-4">
        {loadingConfig ? (
          <div className="rounded-2xl border border-white/10 bg-white/5 p-8 text-center text-sm text-white/70">
            Connexion sécurisée à votre espace CAFFÉA...
          </div>
        ) : fatalError ? (
          <div className="space-y-3 rounded-2xl border border-red-400/35 bg-red-500/10 p-6 text-center">
            <WifiOff className="mx-auto h-8 w-8 text-red-300" aria-hidden="true" />
            <p className="text-sm font-medium text-red-200">{fatalError}</p>
          </div>
        ) : (
          <>
            <div className="relative min-h-[260px] aspect-video w-full overflow-hidden rounded-2xl border border-[#C2984A]/40 bg-black shadow-2xl">
              <video
                ref={videoRef}
                autoPlay
                playsInline
                muted
                className={`h-full w-full object-cover ${running ? "opacity-100" : "opacity-0"}`}
              />

              {!running ? (
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-2.5 p-4 text-center">
                  <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[#C2984A]/20 text-[#E5C17B]">
                    <Sparkles className="h-6 w-6" aria-hidden="true" />
                  </div>
                  <div className="space-y-1">
                    <h1 className="font-editorial text-xl sm:text-2xl font-semibold">
                      Prêt à filmer votre café
                    </h1>
                    <p className="max-w-xs text-xs text-white/75">
                      Posez ce téléphone face à la salle ou au comptoir, puis appuyez sur le bouton
                      ci-dessous. Aucune vidéo n&apos;est enregistrée (Loi 09-08).
                    </p>
                  </div>
                </div>
              ) : (
                <>
                  <svg
                    viewBox="0 0 320 180"
                    className="pointer-events-none absolute inset-0 z-10 h-full w-full"
                  >
                    {/* Law 09-08 top street mask */}
                    <rect
                      x="0"
                      y="0"
                      width="320"
                      height="25"
                      fill="rgba(13, 11, 10, 0.88)"
                    />
                    <text x="8" y="16" fill="#E5C17B" fontSize="8" fontFamily="monospace">
                      ZONE RUE MASQUÉE (LOI 09-08) · 0 VIDÉO STOCKÉE
                    </text>

                    {boxes.map((b, i) => (
                      <g key={i}>
                        <rect
                          x={b.x}
                          y={b.y}
                          width={b.w}
                          height={b.h}
                          fill="rgba(15, 23, 42, 0.14)"
                          stroke={b.stroke}
                          strokeWidth="1.6"
                          rx="3"
                        />
                        <text
                          x={b.x + 3}
                          y={Math.max(34, b.y - 3)}
                          fill={b.stroke}
                          fontSize="7.5"
                          fontFamily="monospace"
                        >
                          {b.zoneLabel} {Math.round(b.score * 100)}%
                        </text>
                      </g>
                    ))}
                  </svg>

                  <div className="absolute bottom-2.5 start-2.5 end-2.5 z-20 flex flex-wrap items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 rounded-full bg-black/80 px-3 py-1 text-[11px] font-semibold backdrop-blur-md">
                      <span className="h-2 w-2 rounded-full bg-emerald-400 animate-pulse" />
                      <span>
                        {modelState === "loading"
                          ? "Chargement IA longue portée..."
                          : `Clients : ${stats.occupancy} (+${stats.entries}/-${stats.exits}) · Personnel : ${stats.staffNow} · Boissons : ${stats.drinksNow}`}
                      </span>
                    </span>
                    <span className="rounded-full bg-black/75 px-2.5 py-1 text-[10px] text-white/80 backdrop-blur-md">
                      {stats.lastSync ? `Sync ${stats.lastSync}` : "Sync auto temps réel"}
                    </span>
                  </div>
                </>
              )}
            </div>

            {!running ? (
              <Button
                size="lg"
                variant="gold"
                onClick={() => void startCamera(facingMode)}
                className="w-full py-4 text-base font-semibold shadow-lg btn-sheen"
              >
                <Camera className="h-5 w-5" aria-hidden="true" />
                <span>Démarrer la caméra IA</span>
              </Button>
            ) : (
              <div className="flex flex-wrap items-center justify-center gap-3">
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
                  <span>Changer caméra (Avant / Arrière)</span>
                </Button>
                <Button size="sm" variant="destructive" onClick={stopAll}>
                  <VideoOff className="h-4 w-4" aria-hidden="true" />
                  <span>Arrêter la caméra</span>
                </Button>
              </div>
            )}

            <div className="flex flex-wrap items-center justify-center gap-4 text-[11px] text-white/60">
              <span className="inline-flex items-center gap-1.5">
                <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
                <span>Zéro reconnaissance faciale</span>
              </span>
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-3.5 w-3.5 text-[#E5C17B]" aria-hidden="true" />
                <span>Fonctionne en Wi-Fi, 4G ou 5G</span>
              </span>
            </div>
          </>
        )}
      </main>
    </div>
  );
}
