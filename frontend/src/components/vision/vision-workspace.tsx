"use client";

import * as React from "react";
import { useTranslations } from "next-intl";
import {
  Activity,
  ArrowLeft,
  Camera,
  CheckCircle2,
  Download,
  Eye,
  KeyRound,
  PauseCircle,
  PlayCircle,
  Printer,
  QrCode,
  Radio,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Smartphone,
  Trash2,
  Users,
  Video,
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
  createVisionBridgePairing,
  decideVisionReview,
  deleteVisionCamera,
  fetchAuthMe,
  fetchBranches,
  fetchVisionBridges,
  fetchVisionCameras,
  fetchVisionEvents,
  fetchVisionOverview,
  fetchVisionReviews,
  registerVisionCamera,
  revokeVisionBridge,
  rotateCameraEdgeToken,
  updateVisionCamera,
  type AuthMeResponse,
  type BranchData,
  type BridgePairingData,
  type CameraDeviceData,
  type VisionAlertReviewData,
  type VisionEventData,
  type VisionOverviewData,
} from "@/lib/api";

type VisionTab = "cameras" | "traffic" | "counter" | "reviews";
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

const MODULE_LABELS_FR: Record<string, string> = {
  people_counting: "Comptage clients",
  occupancy_intelligence: "Occupation tables",
  counter_eye: "Attente comptoir",
  smart_till_check: "Contrôle caisse",
};

const ROLE_LABELS_FR: Record<string, string> = {
  entrance: "Entrée",
  seating: "Salle & tables",
  counter: "Comptoir",
  till_area: "Caisse",
  multi_purpose: "Polyvalente",
};

export function VisionWorkspace() {
  const t = useTranslations("vision");

  const [tab, setTab] = React.useState<VisionTab>("cameras");
  const [authMe, setAuthMe] = React.useState<AuthMeResponse | null>(null);
  const [branches, setBranches] = React.useState<BranchData[]>([]);
  const [overview, setOverview] = React.useState<VisionOverviewData | null>(null);
  const [cameras, setCameras] = React.useState<CameraDeviceData[]>([]);
  const [bridges, setBridges] = React.useState<BridgePairingData[]>([]);
  const [events, setEvents] = React.useState<VisionEventData[]>([]);
  const [reviews, setReviews] = React.useState<VisionAlertReviewData[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);
  const [qrModal, setQrModal] = React.useState<{
    cameraName: string;
    token: string;
  } | null>(null);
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
  const refresh = React.useCallback(() => setRefreshTick((n) => n + 1), []);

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
        const [branchList, ov, camList, bridgeList, evList, revList] = await Promise.all([
          fetchBranches(controller.signal),
          fetchVisionOverview(undefined, controller.signal, statsSince),
          fetchVisionCameras(controller.signal),
          fetchVisionBridges(controller.signal).catch(() => [] as BridgePairingData[]),
          fetchVisionEvents({ limit: 80, since: statsSince }, controller.signal),
          fetchVisionReviews(controller.signal),
        ]);
        if (!active) return;
        setBranches(branchList);
        setOverview(ov);
        setCameras(camList);
        setBridges(bridgeList);
        setEvents(evList);
        setReviews(revList);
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
          ? "Caméra activée ! Cliquez sur « Lancer l'IA en direct (0 installation) » pour démarrer le suivi."
          : "Caméra mise en pause."
      );
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Unable to update camera status.");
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
      setError("Please enter at least 5 characters explaining your human verification.");
      return;
    }
    try {
      await decideVisionReview(reviewId, { status: statusChoice, reviewer_notes: notes });
      setNotice("Human review decision saved to audit trail.");
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Failed to save human review.");
    }
  };

  const canManageVision = Boolean(authMe?.permissions.includes("vision.manage"));
  const trafficEvents = events.filter(
    (e) => e.event_type === "people_count" || e.event_type === "occupancy_snapshot"
  );
  const counterEvents = events.filter((e) => e.event_type === "counter_eye");

  return (
    <WorkspaceBackdrop>
      <header className="sticky top-0 z-30 border-b border-border/80 bg-card/85 px-5 py-3.5 backdrop-blur-xl sm:px-8">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Link
              href="/dashboard"
              className={buttonVariants({ variant: "secondary", size: "sm" })}
            >
              <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Tableau de bord</span>
            </Link>
            <span className="hidden sm:inline font-editorial text-lg font-semibold text-foreground">
              {t("title")}
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              size="sm"
              variant="secondary"
              type="button"
              onClick={handleResetStatsZero}
              title="Remettre les compteurs et la courbe à zéro pour un nouveau test"
            >
              <span>Remettre à 0</span>
            </Button>
            {statsSince ? (
              <Button
                size="sm"
                variant="secondary"
                type="button"
                onClick={handleRestore24hStats}
              >
                <span>Voir 24h</span>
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
              <span>Affiche CNDP (FR/AR)</span>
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
          title={t("title")}
          subtitle="Connectez vos caméras existantes en 3 clics simples : comptage clients, occupation des tables et temps d'attente au comptoir — sans jamais stocker de vidéos ni reconnaître de visages."
          badges={
            <>
              <span className="inline-flex items-center gap-1.5 rounded-full border border-cream/25 bg-white/10 px-3 py-1 text-[11px] font-medium text-cream backdrop-blur-md">
                <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
                <span>Zéro reconnaissance faciale · Loi 09-08</span>
              </span>
              <span className="inline-flex items-center gap-1.5 rounded-full border border-cream/25 bg-white/10 px-3 py-1 text-[11px] font-medium text-cream backdrop-blur-md">
                <span>100 % optionnel · Fonctionne avec vos caméras IP</span>
              </span>
            </>
          }
          actions={
            <Button
              size="md"
              variant="gold"
              type="button"
              className="btn-sheen"
              onClick={() => {
                setPrintCndpRef(cameras[0]?.cndp_declaration_reference ?? null);
                setCndpModalOpen(true);
              }}
            >
              <Printer className="h-4 w-4" aria-hidden="true" />
              <span>Imprimer l&apos;affiche légale</span>
            </Button>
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
                Aucune installation n&apos;est nécessaire : confirmez simplement la conformité CNDP,
                cliquez sur <strong>Activer</strong>, puis sur{" "}
                <strong>Lancer l&apos;IA en direct (0 installation)</strong>.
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
            {/* KPI Summary Row */}
            <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Card className="animate-hero-enter transition-all duration-300 hover:-translate-y-1 hover:border-brass/60">
                <CardHeader className="pb-1">
                  <CardDescription className="text-xs uppercase">Caméras actives</CardDescription>
                </CardHeader>
                <CardContent className="flex items-baseline justify-between">
                  <span className="font-mono text-2xl font-semibold">
                    {overview?.active_cameras ?? 0} / {overview?.total_cameras ?? 0}
                  </span>
                  <Badge variant="sage">{overview?.cndp_acknowledged_cameras ?? 0} CNDP OK</Badge>
                </CardContent>
              </Card>

              <Card className="animate-hero-enter-delay-1 transition-all duration-300 hover:-translate-y-1 hover:border-brass/60">
                <CardHeader className="pb-1">
                  <CardDescription className="text-xs uppercase">
                    Clients comptés (24h)
                  </CardDescription>
                </CardHeader>
                <CardContent className="flex items-baseline justify-between">
                  <span className="font-mono text-2xl font-semibold">
                    +{overview?.people_in_24h ?? 0} / -{overview?.people_out_24h ?? 0}
                  </span>
                  <Badge variant="outline">Anonyme</Badge>
                </CardContent>
              </Card>

              <Card className="animate-hero-enter-delay-2 transition-all duration-300 hover:-translate-y-1 hover:border-brass/60">
                <CardHeader className="pb-1">
                  <CardDescription className="text-xs uppercase">
                    Occupation &amp; attente
                  </CardDescription>
                </CardHeader>
                <CardContent className="flex items-baseline justify-between">
                  <span className="font-mono text-2xl font-semibold">
                    {overview?.latest_occupancy_count !== null &&
                    overview?.latest_occupancy_count !== undefined
                      ? `${overview.latest_occupancy_count}/${overview.latest_occupancy_capacity ?? "?"}`
                      : "—"}
                  </span>
                  <Badge variant="brass">
                    {overview?.avg_counter_wait_seconds_24h !== null &&
                    overview?.avg_counter_wait_seconds_24h !== undefined
                      ? `${overview.avg_counter_wait_seconds_24h}s d'attente`
                      : "En attente"}
                  </Badge>
                </CardContent>
              </Card>

              <Card className="animate-hero-enter-delay-3 transition-all duration-300 hover:-translate-y-1 hover:border-brass/60">
                <CardHeader className="pb-1">
                  <CardDescription className="text-xs uppercase">
                    Vérifications caisse
                  </CardDescription>
                </CardHeader>
                <CardContent className="flex items-baseline justify-between">
                  <span className="font-mono text-2xl font-semibold">
                    {overview?.pending_human_reviews ?? 0}
                  </span>
                  <Badge
                    variant={(overview?.pending_human_reviews ?? 0) > 0 ? "terracotta" : "sage"}
                  >
                    Revue humaine
                  </Badge>
                </CardContent>
              </Card>
            </section>

            {/* Tabs */}
            <div className="flex flex-wrap gap-2 border-b border-border pb-3">
              {(
                [
                  { id: "cameras", label: t("tabs.cameras"), icon: Camera },
                  { id: "traffic", label: t("tabs.traffic"), icon: Users },
                  { id: "counter", label: t("tabs.counter"), icon: Activity },
                  { id: "reviews", label: t("tabs.reviews"), icon: Eye },
                ] as const
              ).map((item) => {
                const Icon = item.icon;
                return (
                  <Button
                    key={item.id}
                    size="sm"
                    variant={tab === item.id ? "primary" : "secondary"}
                    onClick={() => setTab(item.id)}
                  >
                    <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{item.label}</span>
                  </Button>
                );
              })}
            </div>

            {tab === "cameras" ? (
              <section className="space-y-6">
                <Card>
                  <CardHeader>
                    <CardTitle>Ajouter une caméra en 2 étapes simples</CardTitle>
                    <CardDescription>
                      Choisissez votre matériel ci-dessous : téléphone/tablette (0 installation, QR
                      Code) ou caméras de surveillance existantes (0 Docker).
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <form onSubmit={handleRegisterCamera} className="space-y-5">
                      {/* 2 Clear Visual Mode Cards */}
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
                                Téléphone / Tablette
                              </span>
                              <Badge variant="sage">Recommandé · 0 installation</Badge>
                            </div>
                            <p className="text-xs text-muted-foreground">
                              Scannez simplement 1 QR Code avec votre téléphone (Wi-Fi ou 4G). Zéro
                              logiciel, zéro IP.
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
                              Connectez vos caméras plafond avec CAFFÉA Bridge (code à 6 chiffres,
                              détection auto, 0 Docker).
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
                                Relier le PC du café — CAFFÉA Bridge (0 Docker · Auto-détection)
                              </p>
                              <p className="text-[11px] text-muted-foreground">
                                Générez un code à 6 chiffres et entrez-le une fois dans le lanceur
                                CAFFÉA Bridge : vos caméras Hikvision/Dahua apparaissent toutes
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

                {/* Stacked Full-Width Camera List: Active Cameras First, One Below Another */}
                <Card>
                  <CardHeader>
                    <CardTitle>
                      Caméras du café ({cameras.filter((c) => c.status === "active").length} active
                      {cameras.filter((c) => c.status === "active").length > 1 ? "s" : ""} ·{" "}
                      {cameras.length} au total)
                    </CardTitle>
                    <CardDescription>
                      Les caméras actives apparaissent en premier, organisées une au-dessous de l&apos;autre avec leur affichage vidéo en direct.
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-5">
                    {cameras.length === 0 ? (
                      <p className="rounded-xl border border-dashed border-border p-6 text-center text-sm text-muted-foreground">
                        Aucune caméra ajoutée. Votre café fonctionne à 100 % sans matériel vidéo.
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
                        .map((cam) => (
                        <div
                          key={cam.id}
                          className={`space-y-4 rounded-2xl border p-5 transition-all hover:shadow-md ${
                            cam.status === "active"
                              ? "border-sage/50 bg-background/95 shadow-xs"
                              : "border-border bg-background/80"
                          }`}
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div>
                              <p className="font-semibold text-foreground">{cam.name}</p>
                              <p className="text-xs text-muted-foreground">
                                {cam.location_label} · {ROLE_LABELS_FR[cam.camera_role] ?? cam.camera_role} · Conservation :{" "}
                                {cam.retention_days} j
                              </p>
                              {cam.rtsp_host_masked ? (
                                <p className="font-mono text-[11px] text-muted-foreground">
                                  {cam.rtsp_host_masked}
                                </p>
                              ) : null}
                            </div>
                            <div className="flex flex-wrap items-center gap-1.5">
                              <Badge variant={cam.status === "active" ? "sage" : "brass"}>
                                {cam.status === "active" ? "Active" : "Prête à activer"}
                              </Badge>
                              <EdgeHeartbeatBadge
                                lastHeartbeatAt={cam.last_heartbeat_at}
                                softwareVersion={cam.edge_software_version}
                              />
                              <Badge variant="outline">Sans visage</Badge>
                            </div>
                          </div>

                          <CameraZoneBlueprintSvg camera={cam} onTelemetrySent={refresh} />

                          <div className="flex flex-wrap gap-1.5">
                            {cam.enabled_modules.map((m) => (
                              <Badge key={m} variant="default">
                                {MODULE_LABELS_FR[m] ?? m}
                              </Badge>
                            ))}
                          </div>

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
                          ) : (
                            <p className="text-xs text-sage">
                              Conformité Loi 09-08 et affichage en salle confirmés
                              {cam.cndp_declaration_reference
                                ? ` (Ref: ${cam.cndp_declaration_reference})`
                                : ""}
                              .
                            </p>
                          )}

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
                            {!cam.rtsp_host_masked ? (
                              <Button
                                size="sm"
                                variant="gold"
                                type="button"
                                onClick={() => void handleOpenPhoneQr(cam)}
                              >
                                <QrCode className="h-3.5 w-3.5" aria-hidden="true" />
                                <span>QR Code Téléphone</span>
                              </Button>
                            ) : (
                              <>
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
                            )}
                            <Button
                              size="sm"
                              variant="secondary"
                              type="button"
                              onClick={() => {
                                setPrintCndpRef(cam.cndp_declaration_reference ?? null);
                                setCndpModalOpen(true);
                              }}
                            >
                              <Printer className="h-3.5 w-3.5" aria-hidden="true" />
                              <span>Affiche CNDP</span>
                            </Button>
                            <Button
                              size="sm"
                              variant="destructive"
                              type="button"
                              onClick={() => void handleDeleteCamera(cam)}
                            >
                              <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                              <span>Supprimer</span>
                            </Button>
                          </div>
                        </div>
                      ))
                    )}
                  </CardContent>
                </Card>
              </section>
            ) : null}

            {tab === "traffic" ? (
              <Card>
                <CardHeader>
                  <CardTitle>Comptage clients &amp; occupation en temps réel</CardTitle>
                  <CardDescription>
                    Mesures anonymes reçues automatiquement de vos caméras (aucune photo stockée,
                    zéro reconnaissance faciale).
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-2.5">
                  <VisionTrafficChart events={trafficEvents} />
                  {trafficEvents.length === 0 ? (
                    <p className="text-sm text-muted-foreground">
                      Aucun passage ou comptage reçu pour le moment. Activez une caméra pour voir
                      l&apos;affluence apparaître en direct.
                    </p>
                  ) : (
                    trafficEvents.map((ev) => (
                      <div
                        key={ev.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border/70 bg-background/85 px-4 py-3 text-xs"
                      >
                        <div className="space-y-0.5">
                          <div className="flex items-center gap-2">
                            <Badge variant="brass">
                              {ev.event_type === "people_count"
                                ? "Passage client"
                                : "Occupation salle"}
                            </Badge>
                            <span className="font-semibold text-foreground">
                              {ev.zone_name ?? ev.zone_id ?? "Salle du café"}
                            </span>
                          </div>
                          <p className="text-muted-foreground">
                            {ev.confidence !== null && ev.confidence !== undefined
                              ? `Fiabilité : ${Math.round(Number(ev.confidence) * 100)} %`
                              : "Mesure vérifiée"}{" "}
                            · {new Date(ev.captured_at).toLocaleTimeString()}
                          </p>
                        </div>
                        <div className="font-mono text-sm font-semibold text-foreground">
                          {ev.event_type === "people_count"
                            ? `Entrées +${ev.people_in ?? 0} · Sorties -${ev.people_out ?? 0}`
                            : `${ev.occupancy_count ?? 0} / ${ev.occupancy_capacity ?? "?"} places`}
                        </div>
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>
            ) : null}

            {tab === "counter" ? (
              <Card>
                <CardHeader>
                  <CardTitle>Suivi du Comptoir — Préparation &amp; Temps d&apos;attente</CardTitle>
                  <CardDescription>
                    Mesure automatiquement le temps d&apos;attente au comptoir pour accélérer le
                    service aux heures de pointe.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-2.5">
                  {counterEvents.length === 0 ? (
                    <p className="text-sm text-muted-foreground">
                      Aucune mesure comptoir reçue pour le moment. Activez l&apos;option « Attente au
                      comptoir » sur une caméra pour démarrer.
                    </p>
                  ) : (
                    counterEvents.map((ev) => (
                      <div
                        key={ev.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border/70 bg-background/85 px-4 py-3 text-xs"
                      >
                        <div className="space-y-0.5">
                          <div className="flex items-center gap-2">
                            <Badge variant="sage">{ev.counter_stage ?? "Comptoir"}</Badge>
                            <span className="font-semibold text-foreground">
                              {ev.zone_name ?? ev.zone_id ?? "Comptoir"}
                            </span>
                          </div>
                          <p className="text-muted-foreground">
                            {new Date(ev.captured_at).toLocaleTimeString()}
                          </p>
                        </div>
                        <div className="font-mono text-sm font-semibold text-foreground">
                          File : {ev.queue_length ?? 0} · Attente moy. : {ev.avg_wait_seconds ?? 0}s
                        </div>
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>
            ) : null}

            {tab === "reviews" ? (
              <Card>
                <CardHeader>
                  <CardTitle>Vérification Caisse — Alertes à valider par le gérant</CardTitle>
                  <CardDescription>
                    Chaque écart éventuel entre la caisse et le comptoir est signalé uniquement pour
                    vérification humaine par le gérant — jamais de décision automatique.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  {reviews.length === 0 ? (
                    <p className="text-sm text-muted-foreground">
                      Aucune alerte caisse en attente — tout est conforme.
                    </p>
                  ) : (
                    reviews.map((rev) => (
                      <div
                        key={rev.id}
                        className="space-y-3 rounded-xl border border-border/70 bg-background/85 p-4"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <Badge
                              variant={rev.severity === "high" ? "terracotta" : "brass"}
                            >
                              {rev.alert_type}
                            </Badge>
                            <Badge
                              variant={
                                rev.status === "pending_human_review" ? "terracotta" : "sage"
                              }
                            >
                              {rev.status === "pending_human_review"
                                ? "À vérifier"
                                : "Vérifié"}
                            </Badge>
                          </div>
                          <span className="font-mono text-[11px] text-muted-foreground">
                            {new Date(rev.created_at).toLocaleString()}
                          </span>
                        </div>

                        <p className="text-sm text-foreground">{rev.summary}</p>

                        {rev.status === "pending_human_review" ? (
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
                        ) : (
                          <p className="rounded-lg bg-muted/40 p-2.5 text-xs text-muted-foreground">
                            Note enregistrée : {rev.reviewer_notes}
                          </p>
                        )}
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>
            ) : null}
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
