"use client";

import * as React from "react";
import { useTranslations } from "next-intl";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowUpRight,
  Camera,
  CheckCircle2,
  Coffee,
  Download,
  KeyRound,
  LayoutGrid,
  PauseCircle,
  PlayCircle,
  Plus,
  Printer,
  QrCode,
  Radio,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Smartphone,
  Sparkles,
  Trash2,
  UserCheck,
  Users,
  UtensilsCrossed,
  Video,
  Wand2,
} from "lucide-react";
import {
  buildZeroDockerBridgeLauncher,
  CameraQrConnectModal,
  CameraZoneBlueprintSvg,
  CndpSignagePrintModal,
  DEFAULT_CAFE_ZONES,
  DEFAULT_STREET_PRIVACY_MASK,
  EdgeConfigExportButton,
  EdgeHeartbeatBadge,
  VisionTrafficChart,
} from "@/components/vision/vision-edge-tools";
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
import { WorkspaceBackdrop, WorkspacePhotoBanner } from "@/components/ui/workspace-hero";
import {
  ApiClientError,
  acknowledgeCameraCndp,
  calibrateCameraWithAi,
  createVisionBridgePairing,
  decideVisionReview,
  deleteVisionCamera,
  fetchAuthMe,
  fetchBranches,
  fetchVisionBridges,
  fetchVisionCameras,
  fetchVisionEvents,
  fetchVisionLiveOperations,
  fetchVisionOverview,
  fetchVisionReviews,
  generateAiCafeFloorplan,
  registerVisionCamera,
  revokeVisionBridge,
  rotateCameraEdgeToken,
  updateVisionCamera,
  type AuthMeResponse,
  type BranchData,
  type BridgePairingData,
  type CameraAiCalibrateData,
  type CameraAiFloorplanData,
  type CameraDeviceData,
  type VisionAlertReviewData,
  type VisionEventData,
  type VisionLiveOperationsData,
  type VisionOverviewData,
} from "@/lib/api";

type VisionModuleKey =
  | "people_counting"
  | "occupancy_intelligence"
  | "counter_eye"
  | "smart_till_check";

const ALL_MODULES: ReadonlyArray<{ key: VisionModuleKey; label: string }> = [
  { key: "people_counting", label: "Comptage clients" },
  { key: "occupancy_intelligence", label: "Occupation des tables" },
  { key: "counter_eye", label: "Attente au comptoir" },
  { key: "smart_till_check", label: "Contrôle caisse assisté" },
];

type CameraBrandPreset =
  | "browser_device"
  | "hikvision"
  | "dahua"
  | "tapo"
  | "reolink"
  | "uniview"
  | "ipwebcam"
  | "custom";

const CAMERA_BRAND_PRESETS: ReadonlyArray<{
  key: CameraBrandPreset;
  label: string;
  buildUrl: (ip: string, user: string, pass: string) => string;
}> = [
  {
    key: "browser_device",
    label: "Caméra de cet appareil (0 installation)",
    buildUrl: () => "",
  },
  {
    key: "hikvision",
    label: "Hikvision",
    buildUrl: (ip, u, p) =>
      `rtsp://${encodeURIComponent(u || "admin")}:${encodeURIComponent(p)}@${ip}:554/Streaming/Channels/101`,
  },
  {
    key: "dahua",
    label: "Dahua",
    buildUrl: (ip, u, p) =>
      `rtsp://${encodeURIComponent(u || "admin")}:${encodeURIComponent(p)}@${ip}:554/cam/realmonitor?channel=1&subtype=0`,
  },
  {
    key: "tapo",
    label: "TP-Link Tapo",
    buildUrl: (ip, u, p) =>
      `rtsp://${encodeURIComponent(u || "admin")}:${encodeURIComponent(p)}@${ip}:554/stream1`,
  },
  {
    key: "reolink",
    label: "Reolink",
    buildUrl: (ip, u, p) =>
      `rtsp://${encodeURIComponent(u || "admin")}:${encodeURIComponent(p)}@${ip}:554/h264Preview_01_main`,
  },
  {
    key: "uniview",
    label: "Uniview",
    buildUrl: (ip, u, p) =>
      `rtsp://${encodeURIComponent(u || "admin")}:${encodeURIComponent(p)}@${ip}:554/unicast/c1/s0/live`,
  },
  {
    key: "ipwebcam",
    label: "IP Webcam (Android)",
    buildUrl: (ip) => `http://${ip}:8080/video`,
  },
  {
    key: "custom",
    label: "Autre / Manuel",
    buildUrl: () => "",
  },
];

const ROLE_LABELS_FR: Record<string, string> = {
  entrance: "Entrée",
  dining_room: "Salle & tables",
  seating: "Salle & tables",
  counter: "Comptoir & Stock",
  till: "Caisse",
  till_area: "Caisse",
  multi_purpose: "Polyvalente",
};

export function VisionWorkspace() {
  const t = useTranslations("vision");

  const [authMe, setAuthMe] = React.useState<AuthMeResponse | null>(null);
  const [branches, setBranches] = React.useState<BranchData[]>([]);
  const [overview, setOverview] = React.useState<VisionOverviewData | null>(null);
  const [liveOps, setLiveOps] = React.useState<VisionLiveOperationsData | null>(null);
  const [cameras, setCameras] = React.useState<CameraDeviceData[]>([]);
  const [bridges, setBridges] = React.useState<BridgePairingData[]>([]);
  const [events, setEvents] = React.useState<VisionEventData[]>([]);
  const [reviews, setReviews] = React.useState<VisionAlertReviewData[]>([]);
  const [showAddForm, setShowAddForm] = React.useState(false);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);
  const [qrModal, setQrModal] = React.useState<{
    cameraName: string;
    token: string;
  } | null>(null);
  const [calibratingCamId, setCalibratingCamId] = React.useState<string | null>(null);
  const [calibrationByCam, setCalibrationByCam] = React.useState<
    Record<string, CameraAiCalibrateData>
  >({});
  const [floorplanByCam, setFloorplanByCam] = React.useState<
    Record<string, CameraAiFloorplanData>
  >({});
  const [floorplanCamId, setFloorplanCamId] = React.useState<string | null>(null);
  const [issuedToken, setIssuedToken] = React.useState<{
    cameraName: string;
    token: string;
    securityNotice: string;
  } | null>(null);

  // Camera registration form state (2 ultra-simple modes: phone_qr | cctv_bridge)
  const [setupMode, setSetupMode] = React.useState<"phone_qr" | "cctv_bridge">("phone_qr");
  const [camBranchId, setCamBranchId] = React.useState("");
  const [camName, setCamName] = React.useState("");
  const [camLocation, setCamLocation] = React.useState("");
  const camRole = "multi_purpose" as const;
  const [camRtsp, setCamRtsp] = React.useState("");
  const [camBrand, setCamBrand] = React.useState<CameraBrandPreset>("hikvision");
  const [camIp, setCamIp] = React.useState("");
  const [camUser, setCamUser] = React.useState("admin");
  const [camPass, setCamPass] = React.useState("");
  const camRetention = "0";
  const [applyDefaultZones, setApplyDefaultZones] = React.useState(true);
  const [confirmCndpOnCreate, setConfirmCndpOnCreate] = React.useState(true);
  const [camModules, setCamModules] = React.useState<VisionModuleKey[]>([
    "people_counting",
    "occupancy_intelligence",
    "counter_eye",
    "smart_till_check",
  ]);
  const [cndpRefByCam, setCndpRefByCam] = React.useState<Record<string, string>>({});
  const [printCndpRef, setPrintCndpRef] = React.useState<string | null>(null);
  const [cndpModalOpen, setCndpModalOpen] = React.useState(false);

  // Human review notes & decision per alert
  const [reviewNotes, setReviewNotes] = React.useState<Record<string, string>>({});
  const [reviewDecisions, setReviewDecisions] = React.useState<
    Record<string, "verified_benign" | "pos_sync_gap" | "escalated_audit" | "dismissed">
  >({});

  const [statsSince, setStatsSince] = React.useState<string | undefined>(() => {
    if (typeof window === "undefined") return undefined;
    return window.localStorage.getItem("caffea.vision.statsSince") || undefined;
  });
  const [refreshTick, setRefreshTick] = React.useState(0);
  const [lastLiveSyncAt, setLastLiveSyncAt] = React.useState<string | null>(null);
  const refresh = React.useCallback(() => setRefreshTick((n) => n + 1), []);

  // Silent real-time auto-sync every 3s whenever any camera is active & tab is visible
  const hasActiveCamera = React.useMemo(
    () => cameras.some((c) => c.status === "active"),
    [cameras]
  );

  React.useEffect(() => {
    if (!hasActiveCamera || !authMe?.permissions.includes("vision.manage")) return;
    let cancelled = false;
    let inflight = false;

    const silentPull = () => {
      if (cancelled || inflight) return;
      if (typeof document !== "undefined" && document.visibilityState !== "visible") return;
      inflight = true;
      void Promise.all([
        fetchVisionOverview(undefined, undefined, statsSince),
        fetchVisionLiveOperations(undefined).catch(() => null),
        fetchVisionEvents({ limit: 80, since: statsSince }),
        fetchVisionCameras(),
      ])
        .then(([ov, opsData, evList, camList]) => {
          if (cancelled) return;
          setOverview(ov);
          if (opsData) setLiveOps(opsData);
          setEvents(evList);
          setCameras(camList);
          setLastLiveSyncAt(
            new Date().toLocaleTimeString([], {
              hour: "2-digit",
              minute: "2-digit",
              second: "2-digit",
            })
          );
        })
        .catch(() => undefined)
        .finally(() => {
          inflight = false;
        });
    };

    const timer = window.setInterval(silentPull, 3000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [hasActiveCamera, authMe, statsSince]);

  const handleResetStatsZero = () => {
    const nowIso = new Date().toISOString();
    if (typeof window !== "undefined") {
      window.localStorage.setItem("caffea.vision.statsSince", nowIso);
    }
    setStatsSince(nowIso);
    setNotice("Compteurs remis à 0 ! Les nouvelles détections en direct apparaîtront ici dès maintenant.");
  };

  const handleRestore24hStats = () => {
    if (typeof window !== "undefined") {
      window.localStorage.removeItem("caffea.vision.statsSince");
    }
    setStatsSince(undefined);
    setNotice("Historique complet des 24 dernières heures restauré.");
  };

  React.useEffect(() => {
    let active = true;
    const controller = new AbortController();

    async function load() {
      try {
        const me = await fetchAuthMe(controller.signal);
        if (!active) return;
        setAuthMe(me);
        if (!me.active_organization_id || !me.permissions.includes("vision.manage")) {
          setLoading(false);
          return;
        }
        const [branchList, ov, opsData, camList, bridgeList, evList, revList] =
          await Promise.all([
            fetchBranches(controller.signal),
            fetchVisionOverview(undefined, controller.signal, statsSince),
            fetchVisionLiveOperations(undefined, controller.signal).catch(() => null),
            fetchVisionCameras(controller.signal),
            fetchVisionBridges(controller.signal).catch(() => [] as BridgePairingData[]),
            fetchVisionEvents({ limit: 80, since: statsSince }, controller.signal),
            fetchVisionReviews(controller.signal),
          ]);
        if (!active) return;
        setBranches(branchList);
        setOverview(ov);
        setLiveOps(opsData);
        setCameras(camList);
        setBridges(bridgeList);
        setEvents(evList);
        setReviews(revList);
        if (camList.length === 0) {
          setShowAddForm(true);
        }
        const firstBranch = branchList[0];
        if (firstBranch) {
          setCamBranchId((prev) => prev || firstBranch.id);
        }
        setError(null);
      } catch (err) {
        if (!active) return;
        if (err instanceof ApiClientError) {
          setError(err.detail);
        } else {
          setError("Unable to load Smart Vision workspace.");
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    void load();
    return () => {
      active = false;
      controller.abort();
    };
  }, [refreshTick, statsSince]);

  const toggleModule = (mod: VisionModuleKey) => {
    setCamModules((prev) => {
      if (prev.includes(mod)) {
        return prev.length > 1 ? prev.filter((m) => m !== mod) : prev;
      }
      return [...prev, mod];
    });
  };

  const handleRegisterCamera = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    if (!camBranchId) {
      setError("Please select a branch first.");
      return;
    }
    try {
      const res = await registerVisionCamera({
        branch_id: camBranchId,
        name: camName,
        location_label: camLocation,
        camera_role: camRole,
        rtsp_url: setupMode === "cctv_bridge" ? camRtsp.trim() || undefined : undefined,
        zones: applyDefaultZones ? DEFAULT_CAFE_ZONES : undefined,
        privacy_mask_zones: applyDefaultZones ? DEFAULT_STREET_PRIVACY_MASK : undefined,
        enabled_modules: camModules,
        retention_days: Math.max(0, Math.min(90, Number(camRetention) || 0)),
        cndp_signage_confirmed: confirmCndpOnCreate,
      });
      if (setupMode === "phone_qr") {
        setQrModal({
          cameraName: res.camera.name,
          token: res.edge_ingest_token,
        });
        setNotice(
          `Caméra « ${res.camera.name} » activée ! Scannez le QR Code avec votre téléphone pour démarrer en 10 secondes.`
        );
      } else {
        setIssuedToken({
          cameraName: res.camera.name,
          token: res.edge_ingest_token,
          securityNotice: res.security_notice,
        });
        setNotice(
          `Caméra de surveillance « ${res.camera.name} » ajoutée ! Votre CAFFÉA Bridge la synchronise automatiquement.`
        );
      }
      setCamName("");
      setCamLocation("");
      setCamRtsp("");
      setCamIp("");
      setShowAddForm(false);
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Impossible d'enregistrer la caméra.");
    }
  };

  const handleCreateBridgeCode = async () => {
    if (!camBranchId) {
      setError("Sélectionnez d'abord un établissement.");
      return;
    }
    setError(null);
    setNotice(null);
    try {
      const b = await createVisionBridgePairing({
        branch_id: camBranchId,
        bridge_name: "PC Caisse / Boîtier Café",
      });
      setNotice(
        `Code d'appairage généré : ${b.pairing_code} (valable 30 min). Entrez-le une seule fois dans CAFFÉA Bridge.`
      );
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Impossible de générer le code.");
    }
  };

  const handleDownloadBridgeLauncher = (pairingCode?: string) => {
    const content = buildZeroDockerBridgeLauncher(pairingCode);
    const blob = new Blob([content], { type: "application/x-bat" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "lancer-caffea-bridge.bat";
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleOpenPhoneQr = async (camera: CameraDeviceData) => {
    setError(null);
    setNotice(null);
    try {
      const res = await rotateCameraEdgeToken(camera.id);
      setQrModal({
        cameraName: camera.name,
        token: res.edge_ingest_token,
      });
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Impossible d'afficher le QR Code.");
    }
  };

  const handleConfirmCndp = async (cameraId: string) => {
    setError(null);
    setNotice(null);
    try {
      await acknowledgeCameraCndp(cameraId, {
        cndp_review_acknowledged: true,
        public_signage_confirmed: true,
        cndp_declaration_reference: cndpRefByCam[cameraId]?.trim() || undefined,
      });
      setNotice("Conformité Loi 09-08 / CNDP et affichage en salle confirmés.");
      refresh();
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.detail : "Impossible d'enregistrer la confirmation CNDP."
      );
    }
  };

  const handleCameraStatus = async (cameraId: string, nextStatus: "active" | "paused") => {
    setError(null);
    setNotice(null);
    try {
      await updateVisionCamera(cameraId, { status: nextStatus });
      setNotice(
        nextStatus === "active"
          ? "Caméra activée ! Cliquez sur « Voir le téléphone en direct » ou « Caméra de cet appareil » pour démarrer le suivi."
          : "Caméra mise en pause."
      );
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Unable to update camera status.");
    }
  };

  const handleAiCalibrateCamera = async (camera: CameraDeviceData) => {
    setError(null);
    setNotice(null);
    setCalibratingCamId(camera.id);
    try {
      const res = await calibrateCameraWithAi(camera.id, { apply_changes: true });
      setCalibrationByCam((prev) => ({ ...prev, [camera.id]: res }));
      setNotice(
        `Calibration IA terminée pour « ${camera.name} » : zone détectée = ${ROLE_LABELS_FR[res.detected_role] ?? res.detected_role}.`
      );
      refresh();
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err.detail
          : "Impossible de calibrer cette caméra par IA."
      );
    } finally {
      setCalibratingCamId(null);
    }
  };

  const handleAiFloorplanPhotoForCam = async (camera: CameraDeviceData, file: File) => {
    setError(null);
    setNotice(null);
    setFloorplanCamId(camera.id);
    try {
      const b64 = await new Promise<string>((resolve, reject) => {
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
              reject(new Error("Canvas indisponible."));
              return;
            }
            ctx.drawImage(img, 0, 0, w, h);
            const dataUrl = canvas.toDataURL("image/jpeg", 0.84);
            URL.revokeObjectURL(objectUrl);
            resolve(dataUrl);
          } catch (e) {
            URL.revokeObjectURL(objectUrl);
            reject(e);
          }
        };
        img.onerror = () => {
          URL.revokeObjectURL(objectUrl);
          reject(new Error("Image illisible."));
        };
        img.src = objectUrl;
      });
      const res = await generateAiCafeFloorplan(camera.id, {
        masked_frame_jpeg_b64: b64,
        apply_to_cafe: true,
        auto_create_qr: true,
      });
      setFloorplanByCam((prev) => ({ ...prev, [camera.id]: res }));
      setNotice(
        `Plan 2D IA généré depuis « ${camera.name} » : ${res.detected_tables.length} tables détectées, ${res.tables_created} créées, ${res.tables_updated} positionnées, ${res.qr_codes_created} QR Codes générés !`
      );
      refresh();
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err.detail
          : "Impossible de cartographier automatiquement la salle par IA."
      );
    } finally {
      setFloorplanCamId(null);
    }
  };

  const handleDeleteCamera = async (camera: CameraDeviceData) => {
    const ok = window.confirm(
      `Supprimer la caméra « ${camera.name} » ? Sa clé d'accès sera immédiatement révoquée.`
    );
    if (!ok) return;
    setError(null);
    setNotice(null);
    try {
      await deleteVisionCamera(camera.id);
      setNotice(`Caméra « ${camera.name} » supprimée avec succès.`);
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Impossible de supprimer la caméra.");
    }
  };

  const handleRotateToken = async (camera: CameraDeviceData) => {
    setError(null);
    setNotice(null);
    try {
      const res = await rotateCameraEdgeToken(camera.id);
      setIssuedToken({
        cameraName: camera.name,
        token: res.edge_ingest_token,
        securityNotice: res.security_notice,
      });
      setNotice("Edge ingest token rotated; previous token immediately revoked.");
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Unable to rotate edge token.");
    }
  };

  const handleSubmitReview = async (reviewId: string) => {
    setError(null);
    setNotice(null);
    const notes = (reviewNotes[reviewId] ?? "").trim();
    const statusChoice = reviewDecisions[reviewId] ?? "verified_benign";
    if (notes.length < 5) {
      setError("Veuillez saisir au moins 5 caractères pour enregistrer votre vérification.");
      return;
    }
    try {
      await decideVisionReview(reviewId, { status: statusChoice, reviewer_notes: notes });
      setNotice("Vérification enregistrée dans le journal d'audit.");
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Échec de l'enregistrement.");
    }
  };

  const canManageVision = Boolean(authMe?.permissions.includes("vision.manage"));
  const trafficEvents = events.filter(
    (e) => e.event_type === "people_count" || e.event_type === "occupancy_snapshot"
  );
  const pendingReviews = reviews.filter((r) => r.status === "pending_human_review");

  const fusion = liveOps?.live_camera_fusion;
  const capacityMax = Math.max(1, overview?.latest_occupancy_capacity ?? 24);
  const guestsInRoom = fusion?.clients_in_room_now ?? overview?.latest_occupancy_count ?? 0;
  const occupancyPct = Math.min(100, Math.round((guestsInRoom / capacityMax) * 100));
  const counterQueueNow = fusion?.clients_at_counter_now ?? 0;
  const avgWaitSec = overview?.avg_counter_wait_seconds_24h ?? 0;
  const totalAttentionCount =
    (overview?.pending_human_reviews ?? 0) +
    (liveOps?.low_stock_count ?? 0) +
    (liveOps?.delayed_orders_count ?? 0);

  return (
    <WorkspaceBackdrop>
      <header className="sticky top-0 z-30 border-b border-border/80 bg-card/85 px-5 py-3.5 backdrop-blur-xl sm:px-8">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Link
              href="/dashboard"
              className={buttonVariants({ variant: "secondary", size: "sm" })}
            >
              <ArrowLeft className="h-3.5 w-3.5 rtl:rotate-180" aria-hidden="true" />
              <span>{t("backDashboard")}</span>
            </Link>
            <span className="hidden sm:inline font-editorial text-lg font-semibold text-foreground">
              {t("title")}
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {hasActiveCamera ? (
              <Badge variant="sage" className="inline-flex items-center gap-1.5">
                <Radio className="h-3 w-3 animate-pulse" aria-hidden="true" />
                <span>
                  Direct · Synchro 3s{lastLiveSyncAt ? ` (${lastLiveSyncAt})` : ""}
                </span>
              </Badge>
            ) : null}
            <Button
              size="sm"
              variant="secondary"
              type="button"
              onClick={handleResetStatsZero}
              title="Remettre les compteurs et la courbe à zéro pour un nouveau test"
            >
              <span>{t("resetZero")}</span>
            </Button>
            {statsSince ? (
              <Button
                size="sm"
                variant="secondary"
                type="button"
                onClick={handleRestore24hStats}
              >
                <span>{t("view24h")}</span>
              </Button>
            ) : null}
            <Button
              size="sm"
              variant="secondary"
              type="button"
              onClick={() => {
                setPrintCndpRef(cameras[0]?.cndp_declaration_reference ?? null);
                setCndpModalOpen(true);
              }}
            >
              <Printer className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{t("cndpPoster")}</span>
            </Button>
            <Button size="sm" variant="secondary" onClick={refresh} title="Actualiser">
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            </Button>
            <LocaleSwitcher />
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 p-5 sm:p-8">
        {/* Cinematic Photographic Header Banner */}
        <WorkspacePhotoBanner
          imageSrc="/images/hero/chapter-2-espresso.jpg"
          eyebrow={
            <>
              <Camera className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{t("eyebrow")}</span>
            </>
          }
          title={t("heroTitle")}
          subtitle={t("heroSubtitle")}
          badges={
            <>
              <span className="inline-flex items-center gap-1.5 rounded-full border border-cream/25 bg-white/10 px-3 py-1 text-[11px] font-medium text-cream backdrop-blur-md">
                <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
                <span>{t("badgeLaw")}</span>
              </span>
              <span className="inline-flex items-center gap-1.5 rounded-full border border-cream/25 bg-white/10 px-3 py-1 text-[11px] font-medium text-cream backdrop-blur-md">
                <span>{t("badgeSync")}</span>
              </span>
            </>
          }
          actions={
            <div className="flex flex-wrap items-center gap-2">
              <Button
                size="md"
                variant="gold"
                type="button"
                className="btn-sheen"
                onClick={() => setShowAddForm((v) => !v)}
              >
                <Plus className="h-4 w-4" aria-hidden="true" />
                <span>{showAddForm ? t("closeAdd") : t("addCamera")}</span>
              </Button>
              <Button
                size="md"
                variant="secondary"
                type="button"
                onClick={() => {
                  setPrintCndpRef(cameras[0]?.cndp_declaration_reference ?? null);
                  setCndpModalOpen(true);
                }}
              >
                <Printer className="h-4 w-4" aria-hidden="true" />
                <span>{t("legalPoster")}</span>
              </Button>
            </div>
          }
        />

        {notice ? (
          <div className="animate-pop-spring rounded-xl border border-sage/40 bg-sage/10 px-4 py-3 text-sm text-sage">
            {notice}
          </div>
        ) : null}
        {error ? (
          <div
            role="alert"
            className="animate-pop-spring rounded-xl border border-terracotta/40 bg-terracotta/10 px-4 py-3 text-sm text-terracotta"
          >
            {error}
          </div>
        ) : null}

        {issuedToken ? (
          <Card className="animate-pop-spring border-sage/50 bg-sage/8">
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-2 text-base text-sage">
                <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                <span>Caméra « {issuedToken.cameraName} » prête !</span>
              </CardTitle>
              <CardDescription>
                Confirmez simplement la conformité CNDP, cliquez sur <strong>Activer</strong>,
                puis lancez le suivi en direct.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-2.5">
              <details className="rounded-xl border border-border/80 bg-background/80 px-3 py-2 text-xs">
                <summary className="cursor-pointer font-medium text-muted-foreground hover:text-foreground">
                  Afficher la clé technique (uniquement pour boîtier 24/7 Hikvision / Dahua)
                </summary>
                <pre className="mt-2 overflow-x-auto rounded-lg border border-border bg-background p-2.5 font-mono text-xs select-all">
                  {issuedToken.token}
                </pre>
              </details>
              <Button size="sm" variant="secondary" onClick={() => setIssuedToken(null)}>
                Compris, fermer
              </Button>
            </CardContent>
          </Card>
        ) : null}

        {loading ? (
          <div className="h-40 animate-pulse rounded-2xl bg-muted/60" />
        ) : !authMe ? (
          <Card>
            <CardContent className="flex items-center justify-between py-6">
              <p className="text-sm text-muted-foreground">
                Sign in with an Owner account (`vision.manage`) to configure optional Smart Vision.
              </p>
              <Link href="/login" className={buttonVariants({ variant: "primary", size: "sm" })}>
                Sign In
              </Link>
            </CardContent>
          </Card>
        ) : !canManageVision ? (
          <Card>
            <CardContent className="flex items-center gap-3 py-6 text-sm text-terracotta">
              <ShieldAlert className="h-5 w-5 shrink-0" aria-hidden="true" />
              <span>
                Access restricted: `vision.manage` permission is required to inspect camera
                configurations, edge telemetry, or Smart Till Check human-review alerts.
              </span>
            </CardContent>
          </Card>
        ) : (
          <>
            {/* Unified Pro Real-Time Café Cockpit — Clear, Human-Friendly, Zero Tech Jargon */}
            <section className="rounded-3xl border border-brass/35 bg-card/90 p-5 sm:p-6 shadow-sm space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border/70 pb-4">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <span
                      className={`h-2.5 w-2.5 rounded-full ${
                        (fusion?.cameras_online_now ?? 0) > 0
                          ? "bg-emerald-400 animate-pulse"
                          : "bg-brass"
                      }`}
                    />
                    <h2 className="font-editorial text-xl font-semibold text-foreground">
                      Activité du café en direct
                    </h2>
                    <Badge
                      variant={(fusion?.cameras_online_now ?? 0) > 0 ? "sage" : "outline"}
                    >
                      {(fusion?.cameras_online_now ?? 0) > 0
                        ? `${fusion?.cameras_online_now} caméra connectée`
                        : "En attente du direct"}
                      {fusion?.last_detection_at
                        ? ` · ${new Date(fusion.last_detection_at).toLocaleTimeString([], {
                            hour: "2-digit",
                            minute: "2-digit",
                          })}`
                        : ""}
                    </Badge>
                    {liveOps?.cafe_status_label ? (
                      <Badge variant={liveOps.cafe_is_open === false ? "brass" : "sage"}>
                        {liveOps.cafe_status_label}
                        {liveOps.cafe_hours_label ? ` · ${liveOps.cafe_hours_label}` : ""}
                      </Badge>
                    ) : null}
                  </div>
                  <p className="text-xs text-muted-foreground">
                    Synthèse en temps réel synchronisée automatiquement avec vos tables, commandes,
                    stocks et votre équipe.
                  </p>
                </div>

                {/* Direct Jump Links to Dedicated Modules (Replaces Cluttered Tabs) */}
                <div className="flex flex-wrap items-center gap-1.5">
                  <Link
                    href="/operations"
                    className={buttonVariants({ variant: "secondary", size: "sm" })}
                  >
                    <span>Tables &amp; Commandes</span>
                    <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </Link>
                  <Link
                    href="/inventory"
                    className={buttonVariants({ variant: "secondary", size: "sm" })}
                  >
                    <span>Stock</span>
                    <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </Link>
                  <Link
                    href="/workforce"
                    className={buttonVariants({ variant: "secondary", size: "sm" })}
                  >
                    <span>Équipe</span>
                    <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </Link>
                </div>
              </div>

              {/* 6 Crystal-Clear Human-Readable Live Metric Cards */}
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {/* 1. Clients en salle */}
                <div className="rounded-2xl border border-border/80 bg-background/85 p-4 space-y-3 transition-all hover:border-brass/50">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2.5">
                      <span className="inline-flex h-9 w-9 items-center justify-center rounded-xl bg-sage/15 text-sage">
                        <Users className="h-4.5 w-4.5" aria-hidden="true" />
                      </span>
                      <span className="text-sm font-semibold text-foreground">
                        Clients en salle
                      </span>
                    </div>
                    <Badge
                      variant={
                        occupancyPct >= 80
                          ? "terracotta"
                          : occupancyPct >= 40
                            ? "brass"
                            : "sage"
                      }
                    >
                      {occupancyPct >= 80
                        ? "Salle pleine"
                        : occupancyPct >= 40
                          ? "Affluence modérée"
                          : "Salle calme"}
                    </Badge>
                  </div>
                  <div className="flex items-baseline gap-2">
                    <span className="font-mono text-3xl font-bold text-foreground">
                      {guestsInRoom}
                    </span>
                    <span className="text-xs text-muted-foreground">
                      client{guestsInRoom > 1 ? "s" : ""} présent{guestsInRoom > 1 ? "s" : ""} sur{" "}
                      {capacityMax} places
                    </span>
                  </div>
                  <div className="h-1.5 w-full overflow-hidden rounded-full bg-muted">
                    <div
                      className="h-full rounded-full bg-sage transition-all duration-500"
                      style={{ width: `${occupancyPct}%` }}
                    />
                  </div>
                  <p className="text-xs text-muted-foreground">
                    {overview?.people_in_24h ?? 0} entrée
                    {(overview?.people_in_24h ?? 0) > 1 ? "s" : ""} enregistrée
                    {(overview?.people_in_24h ?? 0) > 1 ? "s" : ""} aujourd&apos;hui
                  </p>
                </div>

                {/* 2. File au comptoir */}
                <div className="rounded-2xl border border-border/80 bg-background/85 p-4 space-y-3 transition-all hover:border-brass/50">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2.5">
                      <span className="inline-flex h-9 w-9 items-center justify-center rounded-xl bg-brass/15 text-primary">
                        <Coffee className="h-4.5 w-4.5" aria-hidden="true" />
                      </span>
                      <span className="text-sm font-semibold text-foreground">
                        File au comptoir
                      </span>
                    </div>
                    <Badge
                      variant={
                        counterQueueNow >= 5
                          ? "terracotta"
                          : counterQueueNow >= 2
                            ? "brass"
                            : "sage"
                      }
                    >
                      {counterQueueNow >= 5
                        ? "Forte attente"
                        : counterQueueNow >= 2
                          ? "File modérée"
                          : "Fluide"}
                    </Badge>
                  </div>
                  <div className="flex items-baseline gap-2">
                    <span className="font-mono text-3xl font-bold text-foreground">
                      {counterQueueNow}
                    </span>
                    <span className="text-xs text-muted-foreground">
                      personne{counterQueueNow > 1 ? "s" : ""} devant le comptoir
                    </span>
                  </div>
                  <p className="text-xs text-muted-foreground pt-1">
                    {avgWaitSec > 0
                      ? `Temps d'attente moyen estimé : ${avgWaitSec < 60 ? `${avgWaitSec} sec` : `${Math.round(avgWaitSec / 60)} min`}`
                      : "Aucune attente au comptoir en ce moment"}
                  </p>
                </div>

                {/* 3. État des tables en direct */}
                <div className="rounded-2xl border border-border/80 bg-background/85 p-4 space-y-3 transition-all hover:border-brass/50">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2.5">
                      <span className="inline-flex h-9 w-9 items-center justify-center rounded-xl bg-brass/15 text-primary">
                        <LayoutGrid className="h-4.5 w-4.5" aria-hidden="true" />
                      </span>
                      <span className="text-sm font-semibold text-foreground">
                        État des tables
                      </span>
                    </div>
                    {(fusion?.tables_waiting_service_now ?? 0) > 0 ? (
                      <Badge variant="terracotta">
                        {fusion?.tables_waiting_service_now} à servir
                      </Badge>
                    ) : (
                      <Badge variant="sage">Service fluide</Badge>
                    )}
                  </div>
                  <div className="grid grid-cols-3 gap-2 pt-0.5 text-center">
                    <div className="rounded-xl bg-muted/45 px-2 py-2">
                      <p className="font-mono text-lg font-bold text-foreground">
                        {fusion?.tables_occupied_vision_now ?? liveOps?.tables_occupied ?? 0}
                      </p>
                      <p className="text-[11px] text-muted-foreground">Occupées</p>
                    </div>
                    <div className="rounded-xl bg-muted/45 px-2 py-2">
                      <p
                        className={`font-mono text-lg font-bold ${
                          (fusion?.tables_waiting_service_now ?? 0) > 0
                            ? "text-terracotta"
                            : "text-foreground"
                        }`}
                      >
                        {fusion?.tables_waiting_service_now ?? 0}
                      </p>
                      <p className="text-[11px] text-muted-foreground">À servir</p>
                    </div>
                    <div className="rounded-xl bg-muted/45 px-2 py-2">
                      <p
                        className={`font-mono text-lg font-bold ${
                          (fusion?.tables_needing_cleanup_now ?? 0) > 0
                            ? "text-primary"
                            : "text-foreground"
                        }`}
                      >
                        {fusion?.tables_needing_cleanup_now ?? 0}
                      </p>
                      <p className="text-[11px] text-muted-foreground">À débarrasser</p>
                    </div>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    {liveOps?.tables_available ?? 0} table
                    {(liveOps?.tables_available ?? 0) > 1 ? "s" : ""} libre
                    {(liveOps?.tables_available ?? 0) > 1 ? "s" : ""} sur le plan du café
                  </p>
                </div>

                {/* 4. Commandes & Boissons */}
                <div className="rounded-2xl border border-border/80 bg-background/85 p-4 space-y-3 transition-all hover:border-brass/50">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2.5">
                      <span className="inline-flex h-9 w-9 items-center justify-center rounded-xl bg-brass/15 text-primary">
                        <UtensilsCrossed className="h-4.5 w-4.5" aria-hidden="true" />
                      </span>
                      <span className="text-sm font-semibold text-foreground">
                        Commandes &amp; Boissons
                      </span>
                    </div>
                    {(fusion?.drinks_on_counter_now ?? 0) > 0 ? (
                      <Badge variant="brass">
                        {fusion?.drinks_on_counter_now} prête
                        {(fusion?.drinks_on_counter_now ?? 0) > 1 ? "s" : ""}
                      </Badge>
                    ) : (
                      <Badge variant="outline">En suivi</Badge>
                    )}
                  </div>
                  <div className="grid grid-cols-2 gap-2.5 pt-0.5">
                    <div className="rounded-xl bg-muted/45 px-3 py-2">
                      <p className="font-mono text-xl font-bold text-primary">
                        {fusion?.drinks_on_counter_now ?? 0}
                      </p>
                      <p className="text-[11px] text-muted-foreground">Prêtes au comptoir</p>
                    </div>
                    <div className="rounded-xl bg-muted/45 px-3 py-2">
                      <p className="font-mono text-xl font-bold text-foreground">
                        {fusion?.drinks_in_room_now ?? 0}
                      </p>
                      <p className="text-[11px] text-muted-foreground">Servies en salle</p>
                    </div>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    {Math.max(
                      liveOps?.orders_served_today ?? 0,
                      fusion?.vision_drinks_estimated_today ?? 0
                    )}{" "}
                    boisson(s) / commande(s) suivies aujourd&apos;hui
                  </p>
                </div>

                {/* 5. Équipe au poste */}
                <div className="rounded-2xl border border-border/80 bg-background/85 p-4 space-y-3 transition-all hover:border-brass/50">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2.5">
                      <span className="inline-flex h-9 w-9 items-center justify-center rounded-xl bg-sky-500/15 text-sky-400">
                        <UserCheck className="h-4.5 w-4.5" aria-hidden="true" />
                      </span>
                      <span className="text-sm font-semibold text-foreground">
                        Équipe au poste
                      </span>
                    </div>
                    <Badge variant={(liveOps?.staff_late_count ?? 0) > 0 ? "terracotta" : "sage"}>
                      {(liveOps?.staff_late_count ?? 0) > 0
                        ? `${liveOps?.staff_late_count} retard`
                        : "À l'heure"}
                    </Badge>
                  </div>
                  <div className="flex items-baseline gap-2">
                    <span className="font-mono text-3xl font-bold text-foreground">
                      {fusion?.staff_at_counter_now ?? 0}
                    </span>
                    <span className="text-xs text-muted-foreground">
                      membre{(fusion?.staff_at_counter_now ?? 0) > 1 ? "s" : ""} présent
                      {(fusion?.staff_at_counter_now ?? 0) > 1 ? "s" : ""} au comptoir
                    </span>
                  </div>
                  <p className="text-xs text-muted-foreground pt-1">
                    {liveOps?.staff_on_time_count ?? 0} serveur(s) pointé(s) à l&apos;heure
                    aujourd&apos;hui
                  </p>
                </div>

                {/* 6. Alertes, Stock & Caisse */}
                <div className="rounded-2xl border border-border/80 bg-background/85 p-4 space-y-3 transition-all hover:border-brass/50">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2.5">
                      <span
                        className={`inline-flex h-9 w-9 items-center justify-center rounded-xl ${
                          totalAttentionCount > 0
                            ? "bg-terracotta/15 text-terracotta"
                            : "bg-sage/15 text-sage"
                        }`}
                      >
                        {totalAttentionCount > 0 ? (
                          <AlertTriangle className="h-4.5 w-4.5" aria-hidden="true" />
                        ) : (
                          <ShieldCheck className="h-4.5 w-4.5" aria-hidden="true" />
                        )}
                      </span>
                      <span className="text-sm font-semibold text-foreground">
                        Alertes &amp; Caisse
                      </span>
                    </div>
                    <Badge variant={totalAttentionCount > 0 ? "terracotta" : "sage"}>
                      {totalAttentionCount > 0 ? "À vérifier" : "Tout est fluide"}
                    </Badge>
                  </div>
                  <div className="flex items-baseline gap-2">
                    <span className="font-mono text-3xl font-bold text-foreground">
                      {totalAttentionCount}
                    </span>
                    <span className="text-xs text-muted-foreground">
                      point{totalAttentionCount > 1 ? "s" : ""} d&apos;attention en cours
                    </span>
                  </div>
                  <p className="text-xs text-muted-foreground pt-1">
                    {overview?.pending_human_reviews ?? 0} contrôle caisse ·{" "}
                    {liveOps?.low_stock_count ?? 0} stock bas ·{" "}
                    {liveOps?.delayed_orders_count ?? 0} commande en retard
                  </p>
                </div>
              </div>
            </section>

            {/* Live Cross-System Operational Alerts (Only shown when alerts exist) */}
            {liveOps && liveOps.operational_alerts.length > 0 ? (
              <section className="grid grid-cols-1 gap-2.5 md:grid-cols-2">
                {liveOps.operational_alerts.slice(0, 4).map((al, idx) => (
                  <div
                    key={`${al.category}-${idx}`}
                    className="flex items-start gap-3 rounded-xl border border-brass/45 bg-brass/10 px-4 py-3 text-xs"
                  >
                    <AlertTriangle
                      className="mt-0.5 h-4 w-4 shrink-0 text-primary"
                      aria-hidden="true"
                    />
                    <div>
                      <p className="font-semibold text-foreground">{al.title}</p>
                      <p className="text-muted-foreground">{al.detail}</p>
                    </div>
                  </div>
                ))}
              </section>
            ) : null}

            <section className="space-y-6">
                {showAddForm ? (
                <Card>
                  <CardHeader>
                    <CardTitle>Connecter une nouvelle caméra</CardTitle>
                    <CardDescription>
                      Choisissez simplement le type d&apos;appareil que vous souhaitez utiliser dans
                      votre établissement.
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <form onSubmit={handleRegisterCamera} className="space-y-5">
                      {/* 2 Clean Luxury Mode Cards (Zero tech jargon!) */}
                      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                        <button
                          type="button"
                          onClick={() => {
                            setSetupMode("phone_qr");
                            setCamRtsp("");
                            setCamIp("");
                          }}
                          className={`flex items-start gap-3 rounded-2xl border p-4 text-start transition-all cursor-pointer ${
                            setupMode === "phone_qr"
                              ? "border-primary bg-primary/10 shadow-sm ring-1 ring-primary/40"
                              : "border-border bg-background hover:border-brass/60"
                          }`}
                        >
                          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-primary/15 text-primary">
                            <Smartphone className="h-5 w-5" aria-hidden="true" />
                          </span>
                          <div className="space-y-0.5">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="text-sm font-semibold text-foreground">
                                Smartphone ou Tablette
                              </span>
                              <Badge variant="sage">Recommandé</Badge>
                            </div>
                            <p className="text-xs text-muted-foreground">
                              Scannez un simple QR Code pour transformer un téléphone ou une
                              tablette en capteur de salle intelligent.
                            </p>
                          </div>
                        </button>

                        <button
                          type="button"
                          onClick={() => setSetupMode("cctv_bridge")}
                          className={`flex items-start gap-3 rounded-2xl border p-4 text-start transition-all cursor-pointer ${
                            setupMode === "cctv_bridge"
                              ? "border-primary bg-primary/10 shadow-sm ring-1 ring-primary/40"
                              : "border-border bg-background hover:border-brass/60"
                          }`}
                        >
                          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-brass/20 text-primary">
                            <Video className="h-5 w-5" aria-hidden="true" />
                          </span>
                          <div className="space-y-0.5">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="text-sm font-semibold text-foreground">
                                Caméra de surveillance
                              </span>
                              <Badge variant="brass">Hikvision · Dahua · NVR</Badge>
                            </div>
                            <p className="text-xs text-muted-foreground">
                              Reliez les caméras déjà installées au plafond ou au comptoir via un
                              code d&apos;appairage sécurisé.
                            </p>
                          </div>
                        </button>
                      </div>

                      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                        <div>
                          <label className="mb-1 block text-xs font-medium text-muted-foreground">
                            Établissement
                          </label>
                          <select
                            value={camBranchId}
                            onChange={(e) => setCamBranchId(e.target.value)}
                            className="h-10 w-full rounded-xl border border-border bg-background px-3 text-sm"
                          >
                            {branches.map((b) => (
                              <option key={b.id} value={b.id}>
                                {b.name} ({b.code})
                              </option>
                            ))}
                          </select>
                        </div>

                        <Input
                          label="Nom de la caméra"
                          required
                          value={camName}
                          onChange={(e) => setCamName(e.target.value)}
                          placeholder={
                            setupMode === "phone_qr" ? "Téléphone Entrée" : "Caméra Plafond Salle"
                          }
                        />
                        <Input
                          label="Emplacement dans le café"
                          required
                          value={camLocation}
                          onChange={(e) => setCamLocation(e.target.value)}
                          placeholder="Porte principale / Comptoir"
                        />
                      </div>

                      {setupMode === "cctv_bridge" ? (
                        <div className="space-y-4 rounded-2xl border border-brass/35 bg-muted/25 p-4">
                          {/* Zero-Docker CAFFÉA Bridge 6-Digit Pairing + ONVIF Discovery */}
                          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border/70 pb-3">
                            <div>
                              <p className="text-xs font-semibold text-foreground">
                                Connecteur caméras du café · Détection automatique
                              </p>
                              <p className="text-[11px] text-muted-foreground">
                                Générez un code à 6 chiffres et entrez-le une seule fois dans le
                                connecteur de votre PC de caisse : vos caméras apparaissent toutes
                                seules.
                              </p>
                            </div>
                            <div className="flex flex-wrap items-center gap-2">
                              <Button
                                size="sm"
                                variant="gold"
                                type="button"
                                onClick={() => void handleCreateBridgeCode()}
                              >
                                <Radio className="h-3.5 w-3.5" aria-hidden="true" />
                                <span>Générer code 6 chiffres</span>
                              </Button>
                              <Button
                                size="sm"
                                variant="secondary"
                                type="button"
                                onClick={() =>
                                  handleDownloadBridgeLauncher(bridges[0]?.pairing_code)
                                }
                              >
                                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                                <span>Télécharger CAFFÉA Bridge</span>
                              </Button>
                            </div>
                          </div>

                          {bridges.length > 0 ? (
                            <div className="space-y-2">
                              {bridges.slice(0, 3).map((br) => (
                                <div
                                  key={br.id}
                                  className="space-y-2 rounded-xl border border-border bg-background/90 p-3 text-xs"
                                >
                                  <div className="flex flex-wrap items-center justify-between gap-2">
                                    <div className="flex items-center gap-2">
                                      <Badge variant={br.status === "paired" ? "sage" : "brass"}>
                                        {br.status === "paired"
                                          ? "Bridge connecté"
                                          : "En attente du code"}
                                      </Badge>
                                      <span className="font-semibold text-foreground">
                                        {br.bridge_name}
                                      </span>
                                      {br.status === "pending" ? (
                                        <span className="rounded-lg bg-primary/15 px-2.5 py-0.5 font-mono text-sm font-bold tracking-widest text-primary">
                                          {br.pairing_code}
                                        </span>
                                      ) : null}
                                    </div>
                                    <button
                                      type="button"
                                      onClick={() => {
                                        void revokeVisionBridge(br.id).then(() => refresh());
                                      }}
                                      className="text-[11px] text-terracotta hover:underline cursor-pointer"
                                    >
                                      Déconnecter
                                    </button>
                                  </div>

                                  {br.discovered_cameras.length > 0 ? (
                                    <div className="space-y-1.5 pt-1">
                                      <p className="text-[11px] font-medium text-sage">
                                        Caméras détectées automatiquement sur votre Wi-Fi :
                                      </p>
                                      <div className="flex flex-wrap gap-2">
                                        {br.discovered_cameras.map((dc) => (
                                          <button
                                            key={`${dc.ip}-${dc.hardware_id ?? ""}`}
                                            type="button"
                                            onClick={() => {
                                              const brandKey: CameraBrandPreset =
                                                dc.brand.toLowerCase().includes("dahua")
                                                  ? "dahua"
                                                  : dc.brand.toLowerCase().includes("tapo")
                                                    ? "tapo"
                                                    : dc.brand.toLowerCase().includes("reolink")
                                                      ? "reolink"
                                                      : dc.brand.toLowerCase().includes("uniview")
                                                        ? "uniview"
                                                        : "hikvision";
                                              setCamBrand(brandKey);
                                              setCamIp(dc.ip);
                                              setCamName((prev) => prev || `${dc.brand} ${dc.ip}`);
                                              setCamLocation((prev) => prev || "Salle Principale");
                                              const preset = CAMERA_BRAND_PRESETS.find(
                                                (p) => p.key === brandKey
                                              );
                                              if (preset) {
                                                setCamRtsp(
                                                  preset.buildUrl(dc.ip, camUser, camPass)
                                                );
                                              }
                                            }}
                                            className="inline-flex items-center gap-1.5 rounded-full border border-sage/45 bg-sage/10 px-3 py-1 text-[11px] font-medium text-foreground hover:bg-sage/20 cursor-pointer"
                                          >
                                            <span>
                                              {dc.brand} · {dc.ip}
                                            </span>
                                            <span className="font-semibold text-sage">
                                              + Utiliser
                                            </span>
                                          </button>
                                        ))}
                                      </div>
                                    </div>
                                  ) : null}
                                </div>
                              ))}
                            </div>
                          ) : null}

                          {/* Brand & IP Configuration */}
                          <div className="space-y-2.5">
                            <p className="text-xs font-semibold text-foreground">
                              Marque de votre caméra
                            </p>
                            <div className="flex flex-wrap gap-1.5">
                              {CAMERA_BRAND_PRESETS.filter((p) => p.key !== "browser_device").map(
                                (preset) => (
                                  <button
                                    key={preset.key}
                                    type="button"
                                    onClick={() => {
                                      setCamBrand(preset.key);
                                      if (preset.key !== "custom" && camIp.trim()) {
                                        setCamRtsp(preset.buildUrl(camIp.trim(), camUser, camPass));
                                      }
                                    }}
                                    className={`rounded-full border px-3 py-1 text-xs transition-all cursor-pointer ${
                                      camBrand === preset.key
                                        ? "border-primary bg-primary text-primary-foreground font-semibold shadow-xs"
                                        : "border-border bg-background text-muted-foreground hover:border-brass/60"
                                    }`}
                                  >
                                    {preset.label}
                                  </button>
                                )
                              )}
                            </div>

                            {camBrand !== "custom" ? (
                              <div className="grid grid-cols-1 gap-2.5 pt-1 sm:grid-cols-3">
                                <Input
                                  label="Adresse IP locale"
                                  value={camIp}
                                  onChange={(e) => {
                                    const ip = e.target.value;
                                    setCamIp(ip);
                                    const preset = CAMERA_BRAND_PRESETS.find(
                                      (p) => p.key === camBrand
                                    );
                                    if (preset && ip.trim()) {
                                      setCamRtsp(preset.buildUrl(ip.trim(), camUser, camPass));
                                    } else {
                                      setCamRtsp("");
                                    }
                                  }}
                                  placeholder="192.168.1.50"
                                />
                                {camBrand !== "ipwebcam" ? (
                                  <>
                                    <Input
                                      label="Identifiant"
                                      value={camUser}
                                      onChange={(e) => {
                                        const u = e.target.value;
                                        setCamUser(u);
                                        const preset = CAMERA_BRAND_PRESETS.find(
                                          (p) => p.key === camBrand
                                        );
                                        if (preset && camIp.trim()) {
                                          setCamRtsp(preset.buildUrl(camIp.trim(), u, camPass));
                                        }
                                      }}
                                      placeholder="admin"
                                    />
                                    <Input
                                      label="Mot de passe"
                                      type="password"
                                      value={camPass}
                                      onChange={(e) => {
                                        const p = e.target.value;
                                        setCamPass(p);
                                        const preset = CAMERA_BRAND_PRESETS.find(
                                          (b) => b.key === camBrand
                                        );
                                        if (preset && camIp.trim()) {
                                          setCamRtsp(preset.buildUrl(camIp.trim(), camUser, p));
                                        }
                                      }}
                                      placeholder="••••••"
                                    />
                                  </>
                                ) : null}
                              </div>
                            ) : (
                              <Input
                                label="Lien vidéo local (RTSP ou HTTP local, chiffré)"
                                value={camRtsp}
                                onChange={(e) => setCamRtsp(e.target.value)}
                                placeholder="rtsp://admin:pass@192.168.1.50:554/stream1"
                              />
                            )}
                          </div>
                        </div>
                      ) : null}

                      <div className="space-y-1.5">
                        <p className="text-xs font-medium text-muted-foreground">
                          Fonctions IA à activer
                        </p>
                        <div className="flex flex-wrap gap-2">
                          {ALL_MODULES.map((m) => {
                            const selected = camModules.includes(m.key);
                            return (
                              <button
                                key={m.key}
                                type="button"
                                onClick={() => toggleModule(m.key)}
                                className={`rounded-full border px-3 py-1 text-xs transition-all cursor-pointer ${
                                  selected
                                    ? "border-primary bg-primary/15 font-semibold text-primary"
                                    : "border-border bg-background text-muted-foreground hover:border-brass/60"
                                }`}
                              >
                                {m.label}
                              </button>
                            );
                          })}
                        </div>
                      </div>

                      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                        <label className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-sage/35 bg-sage/8 p-3 text-xs">
                          <input
                            type="checkbox"
                            checked={applyDefaultZones}
                            onChange={(e) => setApplyDefaultZones(e.target.checked)}
                            className="mt-0.5 rounded border-border"
                          />
                          <span className="text-muted-foreground">
                            <strong className="text-foreground">
                              Masquage automatique de la rue (Loi 09-08)
                            </strong>{" "}
                            — zéro vidéo stockée, zéro reconnaissance faciale.
                          </span>
                        </label>

                        <label className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-brass/35 bg-brass/8 p-3 text-xs">
                          <input
                            type="checkbox"
                            checked={confirmCndpOnCreate}
                            onChange={(e) => setConfirmCndpOnCreate(e.target.checked)}
                            className="mt-0.5 rounded border-border"
                          />
                          <span className="text-muted-foreground">
                            <strong className="text-foreground">
                              Activer immédiatement (Affiche Loi 09-08 confirmée)
                            </strong>{" "}
                            — je confirme afficher l&apos;affiche légale en salle.
                          </span>
                        </label>
                      </div>

                      <Button type="submit" variant="primary" className="w-full sm:w-auto btn-sheen">
                        {setupMode === "phone_qr" ? (
                          <>
                            <QrCode className="h-4 w-4" aria-hidden="true" />
                            <span>Créer et afficher le QR Code</span>
                          </>
                        ) : (
                          <>
                            <Camera className="h-4 w-4" aria-hidden="true" />
                            <span>Ajouter cette caméra de surveillance</span>
                          </>
                        )}
                      </Button>
                    </form>
                  </CardContent>
                </Card>
                ) : null}

                {/* Stacked Full-Width Camera List — Clean, Essential Controls Only */}
                <Card>
                  <CardHeader>
                    <CardTitle>
                      Caméras en direct ({cameras.filter((c) => c.status === "active").length}{" "}
                      active{cameras.filter((c) => c.status === "active").length > 1 ? "s" : ""})
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-5">
                    {cameras.length === 0 ? (
                      <p className="rounded-xl border border-dashed border-border p-6 text-center text-sm text-muted-foreground">
                        Aucune caméra connectée. Cliquez sur « Ajouter une caméra » pour relier un
                        téléphone, une tablette ou une caméra de surveillance.
                      </p>
                    ) : (
                      [...cameras]
                        .sort((a, b) =>
                          a.status === "active" && b.status !== "active"
                            ? -1
                            : b.status === "active" && a.status !== "active"
                              ? 1
                              : 0
                        )
                        .map((cam) => {
                          const isQrDevice = !cam.rtsp_host_masked;
                          return (
                            <div
                              key={cam.id}
                              className={`space-y-4 rounded-2xl border p-5 transition-all ${
                                cam.status === "active"
                                  ? "border-brass/40 bg-background/95 shadow-xs"
                                  : "border-border bg-background/80"
                              }`}
                            >
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <div className="flex items-center gap-3">
                                  <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-brass/15 text-primary">
                                    {isQrDevice ? (
                                      <Smartphone className="h-5 w-5" aria-hidden="true" />
                                    ) : (
                                      <Video className="h-5 w-5" aria-hidden="true" />
                                    )}
                                  </span>
                                  <div>
                                    <p className="text-base font-semibold text-foreground">
                                      {cam.name}
                                    </p>
                                    <p className="text-xs text-muted-foreground">
                                      {cam.location_label}
                                      {isQrDevice
                                        ? " · Téléphone / Tablette QR"
                                        : ` · ${ROLE_LABELS_FR[cam.camera_role] ?? cam.camera_role}`}
                                    </p>
                                  </div>
                                </div>
                                <div className="flex items-center gap-2">
                                  <EdgeHeartbeatBadge lastHeartbeatAt={cam.last_heartbeat_at} />
                                  {cam.status !== "active" ? (
                                    <Badge variant="brass">En pause</Badge>
                                  ) : null}
                                </div>
                              </div>

                              <CameraZoneBlueprintSvg
                                camera={cam}
                                onTelemetrySent={refresh}
                                onOpenQr={
                                  isQrDevice ? () => void handleOpenPhoneQr(cam) : undefined
                                }
                              />

                              {calibrationByCam[cam.id] ? (
                                <div className="rounded-xl border border-sage/45 bg-sage/10 p-3 text-xs space-y-1">
                                  <p className="font-semibold text-sage">
                                    Zone détectée :{" "}
                                    {ROLE_LABELS_FR[calibrationByCam[cam.id]!.detected_role] ??
                                      calibrationByCam[cam.id]!.detected_role}
                                  </p>
                                  <p className="text-foreground">
                                    {calibrationByCam[cam.id]!.scene_summary_fr}
                                  </p>
                                </div>
                              ) : null}

                              {floorplanByCam[cam.id] ? (
                                <div className="rounded-xl border border-brass/45 bg-brass/10 p-3 text-xs space-y-1">
                                  <p className="font-semibold text-foreground">
                                    Plan 2D mis à jour :{" "}
                                    {floorplanByCam[cam.id]!.detected_tables.length} tables
                                    détectées ({floorplanByCam[cam.id]!.tables_created} créées ·{" "}
                                    {floorplanByCam[cam.id]!.qr_codes_created} QR générés)
                                  </p>
                                  <p className="text-muted-foreground">
                                    {floorplanByCam[cam.id]!.layout_summary_fr}
                                  </p>
                                </div>
                              ) : null}

                              {!cam.cndp_review_acknowledged || !cam.public_signage_confirmed ? (
                                <div className="space-y-2 rounded-lg border border-brass/35 bg-brass/5 p-3">
                                  <p className="text-xs font-medium text-foreground">
                                    Étape obligatoire (Loi 09-08 / CNDP) : confirmez l&apos;affichage
                                    d&apos;information en salle avant d&apos;activer la caméra.
                                  </p>
                                  <div className="flex flex-wrap items-end gap-2">
                                    <div className="flex-1 min-w-[180px]">
                                      <Input
                                        label="Référence déclaration CNDP (Optionnel)"
                                        value={cndpRefByCam[cam.id] ?? ""}
                                        onChange={(e) =>
                                          setCndpRefByCam((prev) => ({
                                            ...prev,
                                            [cam.id]: e.target.value,
                                          }))
                                        }
                                        placeholder="CNDP-MA-2026-..."
                                      />
                                    </div>
                                    <Button
                                      size="sm"
                                      variant="gold"
                                      onClick={() => void handleConfirmCndp(cam.id)}
                                    >
                                      <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                                      <span>{t("confirmCndp")}</span>
                                    </Button>
                                  </div>
                                </div>
                              ) : null}

                              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border/60 pt-3">
                                <div className="flex flex-wrap items-center gap-2">
                                  {cam.status !== "active" ? (
                                    <Button
                                      size="sm"
                                      variant="primary"
                                      onClick={() => void handleCameraStatus(cam.id, "active")}
                                    >
                                      <PlayCircle className="h-3.5 w-3.5" aria-hidden="true" />
                                      <span>{t("activateCamera")}</span>
                                    </Button>
                                  ) : (
                                    <Button
                                      size="sm"
                                      variant="secondary"
                                      onClick={() => void handleCameraStatus(cam.id, "paused")}
                                    >
                                      <PauseCircle className="h-3.5 w-3.5" aria-hidden="true" />
                                      <span>{t("pauseCamera")}</span>
                                    </Button>
                                  )}
                                  <label
                                    className={`${buttonVariants({ variant: "secondary", size: "sm" })} cursor-pointer ${
                                      floorplanCamId === cam.id
                                        ? "pointer-events-none opacity-60"
                                        : ""
                                    }`}
                                  >
                                    <Wand2 className="h-3.5 w-3.5" aria-hidden="true" />
                                    <span>
                                      {floorplanCamId === cam.id
                                        ? "Cartographie IA..."
                                        : "Plan 2D IA"}
                                    </span>
                                    <input
                                      type="file"
                                      accept="image/*"
                                      className="hidden"
                                      onChange={(e) => {
                                        const f = e.target.files?.[0];
                                        if (f) void handleAiFloorplanPhotoForCam(cam, f);
                                        e.target.value = "";
                                      }}
                                    />
                                  </label>
                                  {!isQrDevice ? (
                                    <>
                                      <Button
                                        size="sm"
                                        variant="secondary"
                                        type="button"
                                        disabled={calibratingCamId === cam.id}
                                        onClick={() => void handleAiCalibrateCamera(cam)}
                                      >
                                        <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                                        <span>
                                          {calibratingCamId === cam.id
                                            ? t("calibratingAi")
                                            : t("calibrateAi")}
                                        </span>
                                      </Button>
                                      <Button
                                        size="sm"
                                        variant="secondary"
                                        onClick={() => void handleRotateToken(cam)}
                                      >
                                        <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />
                                        <span>{t("rotateToken")}</span>
                                      </Button>
                                      <EdgeConfigExportButton camera={cam} />
                                    </>
                                  ) : null}
                                </div>
                                <Button
                                  size="sm"
                                  variant="destructive"
                                  type="button"
                                  onClick={() => void handleDeleteCamera(cam)}
                                >
                                  <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                                  <span>{t("deleteCam")}</span>
                                </Button>
                              </div>
                            </div>
                          );
                        })
                    )}
                  </CardContent>
                </Card>

                {/* Pending Human-Review Cash Alerts (Shown ONLY when action is needed) */}
                {pendingReviews.length > 0 ? (
                  <Card className="border-terracotta/45">
                    <CardHeader>
                      <CardTitle className="text-base">
                        Vérifications caisse à valider ({pendingReviews.length})
                      </CardTitle>
                      <CardDescription>
                        Vérification humaine uniquement — aucune décision automatique.
                      </CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-4">
                      {pendingReviews.map((rev) => (
                        <div
                          key={rev.id}
                          className="space-y-3 rounded-xl border border-border/70 bg-background/85 p-4"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <Badge variant={rev.severity === "high" ? "terracotta" : "brass"}>
                              {rev.alert_type}
                            </Badge>
                            <span className="font-mono text-[11px] text-muted-foreground">
                              {new Date(rev.created_at).toLocaleString()}
                            </span>
                          </div>
                          <p className="text-sm text-foreground">{rev.summary}</p>
                          <div className="grid gap-3 pt-1 md:grid-cols-12">
                            <div className="md:col-span-3">
                              <select
                                aria-label="Décision du gérant"
                                value={reviewDecisions[rev.id] ?? "verified_benign"}
                                onChange={(e) =>
                                  setReviewDecisions((prev) => ({
                                    ...prev,
                                    [rev.id]: e.target.value as
                                      | "verified_benign"
                                      | "pos_sync_gap"
                                      | "escalated_audit"
                                      | "dismissed",
                                  }))
                                }
                                className="h-10 w-full rounded-xl border border-border bg-card px-3 text-xs"
                              >
                                <option value="verified_benign">Vérifié conforme</option>
                                <option value="pos_sync_gap">Décalage caisse / commande</option>
                                <option value="escalated_audit">À approfondir</option>
                                <option value="dismissed">Fausse alerte</option>
                              </select>
                            </div>
                            <div className="md:col-span-6">
                              <Input
                                label="Note de vérification du gérant"
                                value={reviewNotes[rev.id] ?? ""}
                                onChange={(e) =>
                                  setReviewNotes((prev) => ({
                                    ...prev,
                                    [rev.id]: e.target.value,
                                  }))
                                }
                                placeholder="Ticket caisse vérifié, caisse équilibrée..."
                              />
                            </div>
                            <div className="flex items-end md:col-span-3">
                              <Button
                                size="sm"
                                variant="primary"
                                className="w-full"
                                onClick={() => void handleSubmitReview(rev.id)}
                              >
                                {t("submitReview")}
                              </Button>
                            </div>
                          </div>
                        </div>
                      ))}
                    </CardContent>
                  </Card>
                ) : null}

                {/* Subtle Collapsible Traffic Trend Curve */}
                {trafficEvents.length > 0 ? (
                  <details className="rounded-2xl border border-border/80 bg-card/85 p-4">
                    <summary className="cursor-pointer text-sm font-semibold text-foreground select-none">
                      Courbe d&apos;affluence du jour ({trafficEvents.length} mesures)
                    </summary>
                    <div className="pt-4">
                      <VisionTrafficChart events={trafficEvents} />
                    </div>
                  </details>
                ) : null}
              </section>

          </>
        )}
      </main>
      <CndpSignagePrintModal
        open={cndpModalOpen}
        onClose={() => setCndpModalOpen(false)}
        cafeName={branches[0]?.name ?? "Votre Café CAFFÉA"}
        cndpReference={printCndpRef}
      />
      <CameraQrConnectModal
        open={Boolean(qrModal)}
        onClose={() => setQrModal(null)}
        cameraName={qrModal?.cameraName ?? ""}
        edgeToken={qrModal?.token ?? ""}
      />
    </WorkspaceBackdrop>
  );
}
