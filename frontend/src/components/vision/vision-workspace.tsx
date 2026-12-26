"use client";

import * as React from "react";
import { useTranslations } from "next-intl";
import {
  Activity,
  ArrowLeft,
  Camera,
  CheckCircle2,
  Eye,
  KeyRound,
  PauseCircle,
  PlayCircle,
  Printer,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Users,
} from "lucide-react";
import {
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
import {
  ApiClientError,
  acknowledgeCameraCndp,
  decideVisionReview,
  fetchAuthMe,
  fetchBranches,
  fetchVisionCameras,
  fetchVisionEvents,
  fetchVisionOverview,
  fetchVisionReviews,
  registerVisionCamera,
  rotateCameraEdgeToken,
  updateVisionCamera,
  type AuthMeResponse,
  type BranchData,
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
  { key: "people_counting", label: "People Counting" },
  { key: "occupancy_intelligence", label: "Occupancy Intelligence" },
  { key: "counter_eye", label: "Counter Eye" },
  { key: "smart_till_check", label: "Smart Till Check" },
];

export function VisionWorkspace() {
  const t = useTranslations("vision");

  const [tab, setTab] = React.useState<VisionTab>("cameras");
  const [authMe, setAuthMe] = React.useState<AuthMeResponse | null>(null);
  const [branches, setBranches] = React.useState<BranchData[]>([]);
  const [overview, setOverview] = React.useState<VisionOverviewData | null>(null);
  const [cameras, setCameras] = React.useState<CameraDeviceData[]>([]);
  const [events, setEvents] = React.useState<VisionEventData[]>([]);
  const [reviews, setReviews] = React.useState<VisionAlertReviewData[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);
  const [issuedToken, setIssuedToken] = React.useState<{
    cameraName: string;
    token: string;
    securityNotice: string;
  } | null>(null);

  // Camera registration form state
  const [camBranchId, setCamBranchId] = React.useState("");
  const [camName, setCamName] = React.useState("");
  const [camLocation, setCamLocation] = React.useState("");
  const [camRole, setCamRole] = React.useState<
    "entrance" | "seating" | "counter" | "till_area" | "multi_purpose"
  >("multi_purpose");
  const [camRtsp, setCamRtsp] = React.useState("");
  const [camRetention, setCamRetention] = React.useState("0");
  const [applyDefaultZones, setApplyDefaultZones] = React.useState(true);
  const [camModules, setCamModules] = React.useState<VisionModuleKey[]>([
    "people_counting",
    "occupancy_intelligence",
  ]);
  const [cndpRefByCam, setCndpRefByCam] = React.useState<Record<string, string>>({});
  const [printCndpRef, setPrintCndpRef] = React.useState<string | null>(null);
  const [cndpModalOpen, setCndpModalOpen] = React.useState(false);

  // Human review notes & decision per alert
  const [reviewNotes, setReviewNotes] = React.useState<Record<string, string>>({});
  const [reviewDecisions, setReviewDecisions] = React.useState<
    Record<string, "verified_benign" | "pos_sync_gap" | "escalated_audit" | "dismissed">
  >({});

  const [refreshTick, setRefreshTick] = React.useState(0);
  const refresh = React.useCallback(() => setRefreshTick((n) => n + 1), []);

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
        const [branchList, ov, camList, evList, revList] = await Promise.all([
          fetchBranches(controller.signal),
          fetchVisionOverview(undefined, controller.signal),
          fetchVisionCameras(controller.signal),
          fetchVisionEvents({ limit: 80 }, controller.signal),
          fetchVisionReviews(controller.signal),
        ]);
        if (!active) return;
        setBranches(branchList);
        setOverview(ov);
        setCameras(camList);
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
  }, [refreshTick]);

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
        rtsp_url: camRtsp.trim() || undefined,
        zones: applyDefaultZones ? DEFAULT_CAFE_ZONES : undefined,
        privacy_mask_zones: applyDefaultZones ? DEFAULT_STREET_PRIVACY_MASK : undefined,
        enabled_modules: camModules,
        retention_days: Math.max(0, Math.min(90, Number(camRetention) || 0)),
      });
      setIssuedToken({
        cameraName: res.camera.name,
        token: res.edge_ingest_token,
        securityNotice: res.security_notice,
      });
      setCamName("");
      setCamLocation("");
      setCamRtsp("");
      setNotice("Edge camera registered. Confirm CNDP review & signage before activating.");
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Failed to register camera.");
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
      setNotice("Morocco Law 09-08 / CNDP review & on-site signage attestation recorded.");
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Unable to save CNDP acknowledgment.");
    }
  };

  const handleCameraStatus = async (cameraId: string, nextStatus: "active" | "paused") => {
    setError(null);
    setNotice(null);
    try {
      await updateVisionCamera(cameraId, { status: nextStatus });
      setNotice(
        nextStatus === "active"
          ? "Camera telemetry activated."
          : "Camera paused — incoming edge telemetry will be rejected until resumed."
      );
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Unable to update camera status.");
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
    <div className="min-h-screen bg-background text-foreground">
      <header className="sticky top-0 z-30 border-b border-border bg-card/85 px-5 py-4 backdrop-blur-md sm:px-8">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Link
              href="/dashboard"
              className={buttonVariants({ variant: "secondary", size: "sm" })}
            >
              <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Dashboard</span>
            </Link>
            <div>
              <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-primary">
                {t("eyebrow")}
              </p>
              <h1 className="font-editorial text-2xl font-semibold sm:text-3xl">{t("title")}</h1>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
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
            <Badge variant="brass">{t("optionalBadge")}</Badge>
            <Button size="sm" variant="secondary" onClick={refresh}>
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            </Button>
            <LocaleSwitcher />
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 p-5 sm:p-8">
        {/* Privacy & Optional Module Notice */}
        <Card className="border-brass/40 bg-brass/5">
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center gap-2 text-base">
              <ShieldCheck className="h-4 w-4 text-sage" aria-hidden="true" />
              <span>{t("cndpGateTitle")}</span>
            </CardTitle>
            <CardDescription>{t("subtitle")}</CardDescription>
          </CardHeader>
          <CardContent className="grid gap-3 text-xs text-muted-foreground md:grid-cols-2">
            <div className="rounded-xl border border-border bg-card p-3.5">
              <p className="font-semibold text-foreground">Zero Facial Recognition & Law 09-08</p>
              <p className="mt-1">
                {overview?.privacy_notice ??
                  "Facial recognition is disabled at the database level. CNDP review & visible customer signage are mandatory before camera activation."}
              </p>
            </div>
            <div className="rounded-xl border border-border bg-card p-3.5">
              <p className="font-semibold text-foreground">
                Commercial-Safe Edge Stack (Apache-2.0 / MIT)
              </p>
              <p className="mt-1">
                {overview?.validation_notice ??
                  "OpenCV + RF-DETR/RT-DETR (Apache-2.0) + ByteTrack (MIT). Real café footage evaluation is required before production reliance."}
              </p>
            </div>
          </CardContent>
        </Card>

        {notice ? (
          <div className="rounded-xl border border-sage/40 bg-sage/10 px-4 py-3 text-sm text-sage">
            {notice}
          </div>
        ) : null}
        {error ? (
          <div
            role="alert"
            className="rounded-xl border border-terracotta/40 bg-terracotta/10 px-4 py-3 text-sm text-terracotta"
          >
            {error}
          </div>
        ) : null}

        {issuedToken ? (
          <Card className="border-sage/50 bg-sage/5">
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-2 text-base text-sage">
                <KeyRound className="h-4 w-4" aria-hidden="true" />
                <span>One-Time Edge Ingest Token — {issuedToken.cameraName}</span>
              </CardTitle>
              <CardDescription>{issuedToken.securityNotice}</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2">
              <pre className="overflow-x-auto rounded-xl border border-border bg-background p-3 font-mono text-xs select-all">
                {`X-Vision-Edge-Token: ${issuedToken.token}`}
              </pre>
              <Button size="sm" variant="secondary" onClick={() => setIssuedToken(null)}>
                Hide Token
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
              <Card>
                <CardHeader className="pb-1">
                  <CardDescription className="text-xs uppercase">Edge Cameras</CardDescription>
                </CardHeader>
                <CardContent className="flex items-baseline justify-between">
                  <span className="font-mono text-2xl font-semibold">
                    {overview?.active_cameras ?? 0} / {overview?.total_cameras ?? 0}
                  </span>
                  <Badge variant="sage">{overview?.cndp_acknowledged_cameras ?? 0} CNDP OK</Badge>
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="pb-1">
                  <CardDescription className="text-xs uppercase">
                    People Counting (24h)
                  </CardDescription>
                </CardHeader>
                <CardContent className="flex items-baseline justify-between">
                  <span className="font-mono text-2xl font-semibold">
                    +{overview?.people_in_24h ?? 0} / -{overview?.people_out_24h ?? 0}
                  </span>
                  <Badge variant="outline">Anonymized</Badge>
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="pb-1">
                  <CardDescription className="text-xs uppercase">
                    Latest Occupancy & Wait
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
                      ? `${overview.avg_counter_wait_seconds_24h}s wait`
                      : "No wait data"}
                  </Badge>
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="pb-1">
                  <CardDescription className="text-xs uppercase">
                    Pending Human Reviews
                  </CardDescription>
                </CardHeader>
                <CardContent className="flex items-baseline justify-between">
                  <span className="font-mono text-2xl font-semibold">
                    {overview?.pending_human_reviews ?? 0}
                  </span>
                  <Badge
                    variant={(overview?.pending_human_reviews ?? 0) > 0 ? "terracotta" : "sage"}
                  >
                    Human Only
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
              <section className="grid grid-cols-1 gap-6 lg:grid-cols-12">
                <Card className="lg:col-span-5">
                  <CardHeader>
                    <CardTitle>{t("registerCamera")}</CardTitle>
                    <CardDescription>
                      RTSP credentials are encrypted at rest and never exposed in UI. Frame
                      retention defaults to 0 days (in-memory edge discard).
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <form onSubmit={handleRegisterCamera} className="space-y-3.5">
                      <div>
                        <label className="mb-1 block text-xs font-medium text-muted-foreground">
                          Branch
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
                        label="Camera Name"
                        required
                        value={camName}
                        onChange={(e) => setCamName(e.target.value)}
                        placeholder="Main Entrance Edge Cam"
                      />
                      <Input
                        label="Physical Location"
                        required
                        value={camLocation}
                        onChange={(e) => setCamLocation(e.target.value)}
                        placeholder="Front Door / Espresso Bar"
                      />
                      <div className="grid grid-cols-2 gap-3">
                        <div>
                          <label className="mb-1 block text-xs font-medium text-muted-foreground">
                            Role
                          </label>
                          <select
                            value={camRole}
                            onChange={(e) =>
                              setCamRole(
                                e.target.value as
                                  | "entrance"
                                  | "seating"
                                  | "counter"
                                  | "till_area"
                                  | "multi_purpose"
                              )
                            }
                            className="h-10 w-full rounded-xl border border-border bg-background px-3 text-sm"
                          >
                            <option value="entrance">Entrance</option>
                            <option value="seating">Seating</option>
                            <option value="counter">Counter</option>
                            <option value="till_area">Till Area</option>
                            <option value="multi_purpose">Multi-Purpose</option>
                          </select>
                        </div>
                        <Input
                          label="Retention Cap (0-90 days)"
                          type="number"
                          min={0}
                          max={90}
                          value={camRetention}
                          onChange={(e) => setCamRetention(e.target.value)}
                        />
                      </div>

                      <Input
                        label="Local LAN RTSP URL (Optional, Encrypted)"
                        value={camRtsp}
                        onChange={(e) => setCamRtsp(e.target.value)}
                        placeholder="rtsp://user:pass@192.168.1.50:554/stream1"
                      />

                      <div className="space-y-1.5">
                        <p className="text-xs font-medium text-muted-foreground">
                          Enabled Vision Modules
                        </p>
                        <div className="flex flex-wrap gap-2">
                          {ALL_MODULES.map((m) => {
                            const selected = camModules.includes(m.key);
                            return (
                              <button
                                key={m.key}
                                type="button"
                                onClick={() => toggleModule(m.key)}
                                className={`rounded-full border px-3 py-1 text-xs transition-colors ${
                                  selected
                                    ? "border-primary bg-primary/15 font-semibold text-primary"
                                    : "border-border bg-background text-muted-foreground"
                                }`}
                              >
                                {m.label}
                              </button>
                            );
                          })}
                        </div>
                      </div>

                      <label className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-border bg-muted/30 p-3 text-xs">
                        <input
                          type="checkbox"
                          checked={applyDefaultZones}
                          onChange={(e) => setApplyDefaultZones(e.target.checked)}
                          className="mt-0.5 rounded border-border"
                        />
                        <span className="text-muted-foreground">
                          <strong className="text-foreground">
                            Pré-configurer le masque rue Loi 09-08 &amp; 3 zones café
                          </strong>{" "}
                          (bandeau rue noirci en RAM + Salle / Retrait / Caisse)
                        </span>
                      </label>

                      <Button type="submit" variant="primary" className="w-full">
                        {t("registerCamera")}
                      </Button>
                    </form>
                  </CardContent>
                </Card>

                <Card className="lg:col-span-7">
                  <CardHeader>
                    <CardTitle>Registered Edge Cameras ({cameras.length})</CardTitle>
                    <CardDescription>
                      Activate only after confirming Morocco Law 09-08 / CNDP review and public
                      signage.
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    {cameras.length === 0 ? (
                      <p className="rounded-xl border border-dashed border-border p-6 text-center text-sm text-muted-foreground">
                        No cameras configured. Your café operates at 100% core functionality without
                        vision hardware.
                      </p>
                    ) : (
                      cameras.map((cam) => (
                        <div
                          key={cam.id}
                          className="space-y-3 rounded-xl border border-border bg-background p-4"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div>
                              <p className="font-semibold text-foreground">{cam.name}</p>
                              <p className="text-xs text-muted-foreground">
                                {cam.location_label} · {cam.camera_role} · Retention:{" "}
                                {cam.retention_days}d · Token: {cam.ingest_token_prefix ?? "—"}…
                              </p>
                              {cam.rtsp_host_masked ? (
                                <p className="font-mono text-[11px] text-muted-foreground">
                                  {cam.rtsp_host_masked}
                                </p>
                              ) : null}
                            </div>
                            <div className="flex flex-wrap items-center gap-1.5">
                              <Badge variant={cam.status === "active" ? "sage" : "brass"}>
                                {cam.status}
                              </Badge>
                              <EdgeHeartbeatBadge
                                lastHeartbeatAt={cam.last_heartbeat_at}
                                softwareVersion={cam.edge_software_version}
                              />
                              <Badge variant="outline">No Face ID</Badge>
                            </div>
                          </div>

                          <CameraZoneBlueprintSvg camera={cam} />

                          <div className="flex flex-wrap gap-1.5">
                            {cam.enabled_modules.map((m) => (
                              <Badge key={m} variant="default">
                                {m}
                              </Badge>
                            ))}
                          </div>

                          {!cam.cndp_review_acknowledged || !cam.public_signage_confirmed ? (
                            <div className="space-y-2 rounded-lg border border-brass/35 bg-brass/5 p-3">
                              <p className="text-xs font-medium text-foreground">
                                Law 09-08 / CNDP Gate Pending: confirm legal compliance review &
                                visible customer signage before activating.
                              </p>
                              <div className="flex flex-wrap items-end gap-2">
                                <div className="flex-1 min-w-[180px]">
                                  <Input
                                    label="CNDP Declaration Ref (Optional)"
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
                              CNDP & public signage confirmed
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
                            <Button
                              size="sm"
                              variant="secondary"
                              onClick={() => void handleRotateToken(cam)}
                            >
                              <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />
                              <span>{t("rotateToken")}</span>
                            </Button>
                            <EdgeConfigExportButton camera={cam} />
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
                  <CardTitle>Anonymized People Counting & Occupancy Events</CardTitle>
                  <CardDescription>
                    Append-only structured counts received from local café edge nodes (zero images,
                    zero individual tracking).
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-2.5">
                  <VisionTrafficChart events={trafficEvents} />
                  {trafficEvents.length === 0 ? (
                    <p className="text-sm text-muted-foreground">
                      No people-counting or occupancy snapshots received yet.
                    </p>
                  ) : (
                    trafficEvents.map((ev) => (
                      <div
                        key={ev.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-background px-4 py-3 text-xs"
                      >
                        <div className="space-y-0.5">
                          <div className="flex items-center gap-2">
                            <Badge variant="brass">{ev.event_type}</Badge>
                            <span className="font-semibold text-foreground">
                              {ev.zone_name ?? ev.zone_id ?? "Branch Scope"}
                            </span>
                          </div>
                          <p className="text-muted-foreground">
                            Model: {ev.model_name ?? "—"} · Confidence: {ev.confidence ?? "—"}
                          </p>
                        </div>
                        <div className="font-mono text-sm font-semibold text-foreground">
                          {ev.event_type === "people_count"
                            ? `In +${ev.people_in ?? 0} / Out -${ev.people_out ?? 0}`
                            : `${ev.occupancy_count ?? 0} / ${ev.occupancy_capacity ?? "?"} seats`}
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
                  <CardTitle>Counter Eye — Preparation, Ready & Pickup Dwell</CardTitle>
                  <CardDescription>
                    Operational service-zone wait estimates for workflow optimization.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-2.5">
                  {counterEvents.length === 0 ? (
                    <p className="text-sm text-muted-foreground">
                      No Counter Eye operational zone snapshots received yet.
                    </p>
                  ) : (
                    counterEvents.map((ev) => (
                      <div
                        key={ev.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-background px-4 py-3 text-xs"
                      >
                        <div className="space-y-0.5">
                          <div className="flex items-center gap-2">
                            <Badge variant="sage">{ev.counter_stage ?? "counter"}</Badge>
                            <span className="font-semibold text-foreground">
                              {ev.zone_name ?? ev.zone_id ?? "Espresso Bar"}
                            </span>
                          </div>
                          <p className="text-muted-foreground">
                            Model: {ev.model_name ?? "—"}
                          </p>
                        </div>
                        <div className="font-mono text-sm font-semibold text-foreground">
                          Queue: {ev.queue_length ?? 0} · Avg Wait: {ev.avg_wait_seconds ?? 0}s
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
                  <CardTitle>Smart Till Check & Anomaly Human-Review Queue</CardTitle>
                  <CardDescription>
                    Visual discrepancies are flagged purely for human POS reconciliation — never for
                    automated employee accusation or disciplinary action.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  {reviews.length === 0 ? (
                    <p className="text-sm text-muted-foreground">
                      No Smart Till Check or operational review alerts queued.
                    </p>
                  ) : (
                    reviews.map((rev) => (
                      <div
                        key={rev.id}
                        className="space-y-3 rounded-xl border border-border bg-background p-4"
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
                              {rev.status}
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
                                aria-label="Review decision"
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
                                <option value="verified_benign">Verified Benign</option>
                                <option value="pos_sync_gap">POS Sync Gap</option>
                                <option value="escalated_audit">Escalate for Human Audit</option>
                                <option value="dismissed">Dismiss False Positive</option>
                              </select>
                            </div>
                            <div className="md:col-span-6">
                              <Input
                                label="Human Verification Notes"
                                value={reviewNotes[rev.id] ?? ""}
                                onChange={(e) =>
                                  setReviewNotes((prev) => ({
                                    ...prev,
                                    [rev.id]: e.target.value,
                                  }))
                                }
                                placeholder="Checked POS receipt log / drawer balanced..."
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
                            Reviewed note: {rev.reviewer_notes}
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
    </div>
  );
}
