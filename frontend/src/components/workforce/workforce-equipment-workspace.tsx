"use client";

import * as React from "react";
import { useTranslations } from "next-intl";
import {
  AlertTriangle,
  BellRing,
  CalendarClock,
  Camera,
  CheckCircle2,
  ClipboardList,
  Clock,
  ExternalLink,
  MessageCircle,
  Plus,
  Wrench,
} from "lucide-react";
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
  acknowledgeShiftHandover,
  clockInAttendance,
  clockOutAttendance,
  createEquipmentAsset,
  createMaintenanceRecord,
  createShiftHandover,
  createWorkforceShift,
  createWorkforceTask,
  dispatchVisionDelayAlert,
  fetchAttendanceRecords,
  fetchAuthMe,
  fetchBranches,
  fetchEmployees,
  fetchEquipmentAssets,
  fetchEquipmentReminders,
  fetchMaintenanceRecords,
  fetchShiftHandovers,
  fetchVisionLiveOperations,
  fetchWorkforceShifts,
  fetchWorkforceTasks,
  getMaintenanceAttachmentUrl,
  updateMaintenanceRecordStatus,
  updateWorkforceTaskStatus,
  type AttendanceRecordData,
  type AuthMeResponse,
  type BranchData,
  type EmployeeData,
  type EquipmentAssetData,
  type EquipmentRemindersData,
  type MaintenanceRecordData,
  type ShiftHandoverData,
  type VisionLiveOperationsData,
  type WorkforceShiftData,
  type WorkforceTaskData,
} from "@/lib/api";
import { cn } from "@/lib/utils";

type TabKey = "shifts" | "tasks" | "equipment" | "reminders";

export function WorkforceEquipmentWorkspace({
  initialTab = "shifts",
}: {
  initialTab?: TabKey;
}) {
  const t = useTranslations("workforceEquipment");
  const tBrand = useTranslations("brand");

  const [tab, setTab] = React.useState<TabKey>(initialTab);
  const [authMe, setAuthMe] = React.useState<AuthMeResponse | null>(null);
  const [branches, setBranches] = React.useState<BranchData[]>([]);
  const [employees, setEmployees] = React.useState<EmployeeData[]>([]);
  const [shifts, setShifts] = React.useState<WorkforceShiftData[]>([]);
  const [attendance, setAttendance] = React.useState<AttendanceRecordData[]>([]);
  const [tasks, setTasks] = React.useState<WorkforceTaskData[]>([]);
  const [handovers, setHandovers] = React.useState<ShiftHandoverData[]>([]);
  const [equipment, setEquipment] = React.useState<EquipmentAssetData[]>([]);
  const [selectedEquipmentId, setSelectedEquipmentId] = React.useState("");
  const [maintenanceLogs, setMaintenanceLogs] = React.useState<MaintenanceRecordData[]>([]);
  const [reminders, setReminders] = React.useState<EquipmentRemindersData | null>(null);
  const [visionLive, setVisionLive] = React.useState<VisionLiveOperationsData | null>(null);

  const [loading, setLoading] = React.useState(true);
  const [banner, setBanner] = React.useState<string | null>(null);
  const [alertWhatsappUrl, setAlertWhatsappUrl] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [refreshTick, setRefreshTick] = React.useState(0);
  const refresh = React.useCallback(() => setRefreshTick((n) => n + 1), []);

  // Forms
  const todayStr = new Date().toISOString().slice(0, 10);
  const [branchId, setBranchId] = React.useState("");
  const [empId, setEmpId] = React.useState("");
  const [shiftDate, setShiftDate] = React.useState(todayStr);
  const [startTime, setStartTime] = React.useState("08:00");
  const [endTime, setEndTime] = React.useState("16:00");
  const [roleLabel, setRoleLabel] = React.useState("Barista");
  const [shiftZone, setShiftZone] = React.useState("Salle Principale");
  const [shiftReplacementEmpId, setShiftReplacementEmpId] = React.useState("");

  const [taskTitle, setTaskTitle] = React.useState("");
  const [taskCategory, setTaskCategory] = React.useState("opening");
  const [taskPriority, setTaskPriority] = React.useState("normal");

  const [hoShiftLabel, setHoShiftLabel] = React.useState<
    "morning" | "afternoon" | "evening" | "closing"
  >("morning");
  const [hoSummary, setHoSummary] = React.useState("");
  const [hoEquipNote, setHoEquipNote] = React.useState("");

  const [eqCode, setEqCode] = React.useState("");
  const [eqName, setEqName] = React.useState("");
  const [eqType, setEqType] = React.useState("espresso_machine");
  const [eqBrand, setEqBrand] = React.useState("");
  const [eqInterval, setEqInterval] = React.useState("30");
  const [eqWarranty, setEqWarranty] = React.useState("");
  const [eqProvider, setEqProvider] = React.useState("");

  const [mType, setMType] = React.useState<
    "preventive" | "incident" | "repair" | "inspection" | "calibration"
  >("preventive");
  const [mSeverity, setMSeverity] = React.useState<"low" | "medium" | "high" | "critical">("low");
  const [mTitle, setMTitle] = React.useState("");
  const [mCost, setMCost] = React.useState("0.00");

  React.useEffect(() => {
    let active = true;
    const controller = new AbortController();

    async function load() {
      setLoading(true);
      try {
        const me = await fetchAuthMe(controller.signal);
        if (!active) return;
        setAuthMe(me);
        if (!me.active_organization_id) {
          setLoading(false);
          return;
        }
        const canWf = me.permissions.includes("workforce.manage");
        const canEq = me.permissions.includes("equipment.manage");
        const canEmp = me.permissions.includes("employees.read");
        const canVis = me.permissions.includes("vision.manage");

        const [brList, shList, tkList, hoList, empList, attList, eqList, remData, visOps] =
          await Promise.all([
            fetchBranches(controller.signal),
            fetchWorkforceShifts(controller.signal),
            fetchWorkforceTasks(controller.signal),
            fetchShiftHandovers(controller.signal),
            canEmp ? fetchEmployees(controller.signal) : Promise.resolve([]),
            canWf ? fetchAttendanceRecords(controller.signal) : Promise.resolve([]),
            canEq ? fetchEquipmentAssets(controller.signal) : Promise.resolve([]),
            canEq ? fetchEquipmentReminders(controller.signal) : Promise.resolve(null),
            canVis
              ? fetchVisionLiveOperations(undefined, controller.signal).catch(() => null)
              : Promise.resolve(null),
          ]);
        if (!active) return;
        setBranches(brList);
        setShifts(shList);
        setTasks(tkList);
        setHandovers(hoList);
        setEmployees(empList);
        setAttendance(attList);
        setEquipment(eqList);
        setReminders(remData);
        if (visOps) setVisionLive(visOps);

        const firstBr = brList[0];
        if (firstBr) setBranchId((prev) => prev || firstBr.id);
        const firstEmp = empList[0];
        if (firstEmp) setEmpId((prev) => prev || firstEmp.id);
        const firstEq = eqList[0];
        if (firstEq) setSelectedEquipmentId((prev) => prev || firstEq.id);
      } catch (err) {
        if (!active) return;
        setError(
          err instanceof ApiClientError
            ? err.detail
            : "Sign in to your café workspace to manage workforce and equipment."
        );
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

  // Silent real-time camera staff presence sync every 10s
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
    }, 10000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [authMe]);

  React.useEffect(() => {
    if (!selectedEquipmentId) return;
    let active = true;
    const controller = new AbortController();
    async function loadLogs() {
      try {
        const list = await fetchMaintenanceRecords(selectedEquipmentId, controller.signal);
        if (active) setMaintenanceLogs(list);
      } catch {
        if (active) setMaintenanceLogs([]);
      }
    }
    void loadLogs();
    return () => {
      active = false;
      controller.abort();
    };
  }, [selectedEquipmentId, refreshTick]);

  const canManageWorkforce = authMe?.permissions.includes("workforce.manage") ?? false;
  const canManageEquipment = authMe?.permissions.includes("equipment.manage") ?? false;

  const branchName = (id: string) => branches.find((b) => b.id === id)?.name ?? id.slice(0, 8);
  const empName = (id: string | null) =>
    id ? (employees.find((e) => e.id === id)?.full_name ?? id.slice(0, 8)) : "Unassigned";

  const handleCreateShift = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBanner(null);
    try {
      const repName = shiftReplacementEmpId
        ? employees.find((em) => em.id === shiftReplacementEmpId)?.full_name
        : null;
      const notesParts = [
        shiftZone.trim() ? `Zone: ${shiftZone.trim()}` : "",
        repName ? `Relève: ${repName}` : "",
      ].filter(Boolean);
      await createWorkforceShift({
        branch_id: branchId,
        employee_profile_id: empId,
        shift_date: shiftDate,
        start_time: `${startTime}:00`,
        end_time: `${endTime}:00`,
        role_label: roleLabel.trim(),
        notes: notesParts.length > 0 ? notesParts.join(" · ") : undefined,
      });
      setShiftReplacementEmpId("");
      setBanner("Shift added to branch schedule.");
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Failed to schedule shift.");
    }
  };

  const handleClockIn = async () => {
    if (!branchId || !empId) return;
    setError(null);
    try {
      await clockInAttendance({ branch_id: branchId, employee_profile_id: empId });
      setBanner("Attendance clock-in recorded.");
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Clock-in failed.");
    }
  };

  const handleClockOut = async (attendanceId: string) => {
    setError(null);
    try {
      await clockOutAttendance(attendanceId, { break_minutes: 0 });
      setBanner("Attendance clock-out recorded.");
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Clock-out failed.");
    }
  };

  const handleAlertStaffLate = async (
    employeeName: string,
    roleName: string,
    scheduledStart: string,
    lateMinutes: number,
    isNotClockedIn: boolean
  ) => {
    setError(null);
    setBanner(null);
    setAlertWhatsappUrl(null);
    try {
      const emp = employees.find(
        (e) => e.full_name.trim().toLowerCase() === employeeName.trim().toLowerCase()
      );
      const res = await dispatchVisionDelayAlert({
        table_number: `Équipe (${roleName})`,
        wait_minutes: Math.max(1, lateMinutes),
        server_name: employeeName,
        server_phone: emp?.phone_number ?? null,
        custom_note: isNotClockedIn
          ? `Shift prévu à ${scheduledStart} : ${employeeName} n'a pas encore pointé (+${lateMinutes} min).`
          : `Shift prévu à ${scheduledStart} : ${employeeName} est arrivé avec ${lateMinutes} min de retard.`,
      });
      setAlertWhatsappUrl(res.whatsapp_url);
      setBanner(res.alert_message_fr);
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.detail : "Impossible d'envoyer l'alerte au responsable."
      );
    }
  };

  const handleCreateTask = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await createWorkforceTask({
        branch_id: branchId,
        assigned_employee_id: empId || null,
        title: taskTitle.trim(),
        category: taskCategory,
        priority: taskPriority,
      });
      setTaskTitle("");
      setBanner("Operational task created.");
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Failed to create task.");
    }
  };

  const handleToggleTaskDone = async (task: WorkforceTaskData) => {
    setError(null);
    try {
      await updateWorkforceTaskStatus(
        task.id,
        task.status === "completed" ? "pending" : "completed"
      );
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Failed to update task.");
    }
  };

  const handleCreateHandover = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await createShiftHandover({
        branch_id: branchId,
        handover_date: todayStr,
        shift_label: hoShiftLabel,
        summary: hoSummary.trim(),
        equipment_note: hoEquipNote.trim() || undefined,
      });
      setHoSummary("");
      setHoEquipNote("");
      setBanner("Shift handover logged.");
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Failed to log handover.");
    }
  };

  const handleAckHandover = async (handoverId: string) => {
    setError(null);
    try {
      await acknowledgeShiftHandover(handoverId);
      setBanner("Shift handover acknowledged.");
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Failed to acknowledge handover.");
    }
  };

  const handleCreateEquipment = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const created = await createEquipmentAsset({
        branch_id: branchId,
        asset_code: eqCode.trim(),
        name: eqName.trim(),
        equipment_type: eqType,
        brand: eqBrand.trim() || undefined,
        maintenance_interval_days: eqInterval ? Number(eqInterval) : null,
        warranty_expires_on: eqWarranty || null,
        service_provider_name: eqProvider.trim() || undefined,
      });
      setEqCode("");
      setEqName("");
      setEqBrand("");
      setSelectedEquipmentId(created.id);
      setBanner(`Equipment ${created.name} registered with preventive schedule.`);
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Failed to register equipment.");
    }
  };

  const handleAddMaintenance = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedEquipmentId) return;
    setError(null);
    try {
      await createMaintenanceRecord(selectedEquipmentId, {
        record_type: mType,
        severity: mSeverity,
        status: mType === "preventive" ? "closed" : "open",
        title: mTitle.trim(),
        cost_amount: mCost,
      });
      setMTitle("");
      setMCost("0.00");
      setBanner("Maintenance record logged.");
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Failed to log maintenance.");
    }
  };

  const handleResolveMaintenance = async (recordId: string) => {
    setError(null);
    try {
      await updateMaintenanceRecordStatus(recordId, "resolved");
      setBanner("Maintenance record marked resolved.");
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Failed to resolve maintenance.");
    }
  };

  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="sticky top-0 z-20 border-b border-border bg-background/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-4 sm:px-6">
          <div className="flex items-center gap-3">
            <Link
              href="/dashboard"
              className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-espresso text-brass-soft"
              aria-label={tBrand("name")}
            >
              <Wrench className="h-5 w-5" aria-hidden="true" />
            </Link>
            <div>
              <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-brass">
                {t("eyebrow")}
              </p>
              <h1 className="font-serif text-xl font-semibold tracking-tight sm:text-2xl">
                {t("title")}
              </h1>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Link
              href="/dashboard"
              className={buttonVariants({ variant: "ghost", size: "sm" })}
            >
              Dashboard
            </Link>
            <LocaleSwitcher />
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6">
        <p className="max-w-3xl text-sm text-muted-foreground">{t("subtitle")}</p>

        {banner && (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-sage/40 bg-sage/10 px-4 py-3 text-sm">
            <div className="flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-sage" aria-hidden="true" />
              <span>{banner}</span>
            </div>
            {alertWhatsappUrl ? (
              <a
                href={alertWhatsappUrl}
                target="_blank"
                rel="noopener noreferrer"
                className={buttonVariants({ variant: "primary", size: "sm" })}
              >
                <MessageCircle className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Envoyer sur WhatsApp</span>
              </a>
            ) : null}
          </div>
        )}
        {error && (
          <div className="flex items-center gap-2 rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
            <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        {/* Preventive maintenance & incident summary strip */}
        {reminders && (
          <div className="grid gap-4 sm:grid-cols-4">
            <Card>
              <CardContent className="pt-5">
                <p className="text-xs uppercase tracking-wider text-muted-foreground">
                  Overdue Maintenance
                </p>
                <p className="font-serif text-3xl font-semibold">{reminders.overdue_count}</p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-5">
                <p className="text-xs uppercase tracking-wider text-muted-foreground">
                  Due Within 14d
                </p>
                <p className="font-serif text-3xl font-semibold">{reminders.due_soon_count}</p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-5">
                <p className="text-xs uppercase tracking-wider text-muted-foreground">
                  Open Incidents
                </p>
                <p className="font-serif text-3xl font-semibold">
                  {reminders.open_incidents_count}
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-5">
                <p className="text-xs uppercase tracking-wider text-muted-foreground">
                  Recurring Patterns (90d)
                </p>
                <p className="font-serif text-3xl font-semibold">
                  {reminders.recurring_pattern_count}
                </p>
              </CardContent>
            </Card>
          </div>
        )}

          <div className="flex flex-wrap gap-2 border-b border-border pb-3">
          {(
            [
              ["shifts", CalendarClock],
              ["tasks", ClipboardList],
              ["equipment", Wrench],
              ["reminders", BellRing],
            ] as const
          ).map(([key, Icon]) => (
            <button
              key={key}
              type="button"
              onClick={() => setTab(key)}
              className={cn(
                "inline-flex cursor-pointer items-center gap-2 rounded-xl px-4 py-2 text-sm font-medium transition-colors",
                tab === key
                  ? "bg-primary text-primary-foreground"
                  : "bg-card text-muted-foreground hover:bg-muted hover:text-foreground"
              )}
            >
              <Icon className="h-4 w-4" aria-hidden="true" />
              <span>{t(`tabs.${key}`)}</span>
            </button>
          ))}
          <Link
            href="/vision"
            className={buttonVariants({ variant: "secondary", size: "sm" })}
          >
            <Camera className="h-4 w-4" aria-hidden="true" />
            <span>{t("liveCamerasLink")}</span>
          </Link>
        </div>

        {loading ? (
          <div className="h-48 animate-pulse rounded-2xl bg-muted/60" />
        ) : (
          <>
            {/* TAB 1: SHIFTS & ATTENDANCE */}
            {tab === "shifts" && (
              <div className="grid gap-6 lg:grid-cols-3">
                {visionLive ? (
                  <Card className="lg:col-span-3 border-brass/35 bg-card/85">
                    <CardContent className="flex flex-wrap items-center justify-between gap-3 py-3.5 text-xs">
                      <div className="flex items-center gap-2 font-semibold text-foreground">
                        <Camera className="h-4 w-4 text-brass" aria-hidden="true" />
                        <span>Présence Équipe · Synchronisation Caméra IA en direct</span>
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge variant="sage">
                          Employés au poste (IA) :{" "}
                          {visionLive.live_camera_fusion.staff_at_counter_now}
                        </Badge>
                        <Badge variant="outline">
                          À l&apos;heure : {visionLive.staff_on_time_count}
                        </Badge>
                        <Badge variant={visionLive.staff_late_count > 0 ? "terracotta" : "outline"}>
                          En retard : {visionLive.staff_late_count}
                        </Badge>
                        <Badge variant="brass">
                          Charge salle : {visionLive.live_camera_fusion.clients_in_room_now} client(s)
                        </Badge>
                      </div>
                    </CardContent>
                  </Card>
                ) : null}
                {visionLive && visionLive.staff_punctuality_live.length > 0 ? (
                  <Card className="lg:col-span-3 border-border/80">
                    <CardHeader className="pb-3">
                      <CardTitle className="flex items-center gap-2 text-base">
                        <Clock className="h-4 w-4 text-brass" aria-hidden="true" />
                        <span>
                          Ponctualité &amp; Arrivées du jour ({visionLive.staff_punctuality_live.length})
                        </span>
                      </CardTitle>
                      <CardDescription>
                        Suivi automatique des heures d&apos;arrivée et de départ face aux shifts
                        prévus — alertez le responsable ou le serveur en 1 clic en cas de retard.
                      </CardDescription>
                    </CardHeader>
                    <CardContent className="grid gap-2.5 sm:grid-cols-2">
                      {visionLive.staff_punctuality_live.map((st) => {
                        const isLate =
                          st.punctuality_status === "late" ||
                          st.punctuality_status === "not_clocked_in";
                        return (
                          <div
                            key={st.shift_id}
                            className={cn(
                              "flex flex-wrap items-center justify-between gap-2 rounded-xl border p-3 text-xs",
                              isLate
                                ? "border-terracotta/55 bg-terracotta/8"
                                : "border-border bg-background/80"
                            )}
                          >
                            <div className="space-y-0.5">
                              <p className="font-semibold text-foreground">
                                {st.employee_name} · {st.role_label}
                              </p>
                              <p className="font-mono text-muted-foreground">
                                Prévu : {st.scheduled_start}–{st.scheduled_end}
                                {st.clock_in_at
                                  ? ` · Arrivée : ${new Date(st.clock_in_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`
                                  : " · Non pointé"}
                              </p>
                            </div>
                            <div className="flex flex-wrap items-center gap-1.5">
                              <Badge
                                variant={
                                  st.punctuality_status === "on_time"
                                    ? "sage"
                                    : st.punctuality_status === "upcoming"
                                      ? "outline"
                                      : "terracotta"
                                }
                              >
                                {st.punctuality_status === "on_time"
                                  ? "À l'heure"
                                  : st.punctuality_status === "late"
                                    ? `Retard +${st.late_minutes} min`
                                    : st.punctuality_status === "not_clocked_in"
                                      ? `Non pointé (+${st.late_minutes} min)`
                                      : "À venir"}
                              </Badge>
                              {isLate ? (
                                <Button
                                  size="sm"
                                  variant="destructive"
                                  onClick={() =>
                                    void handleAlertStaffLate(
                                      st.employee_name,
                                      st.role_label,
                                      st.scheduled_start,
                                      st.late_minutes,
                                      st.punctuality_status === "not_clocked_in"
                                    )
                                  }
                                >
                                  <BellRing className="h-3.5 w-3.5" aria-hidden="true" />
                                  <span>Alerter</span>
                                </Button>
                              ) : null}
                            </div>
                          </div>
                        );
                      })}
                    </CardContent>
                  </Card>
                ) : null}
                <div className="space-y-6 lg:col-span-2">
                  <Card>
                    <CardHeader>
                      <CardTitle>Scheduled Shifts ({shifts.length})</CardTitle>
                    </CardHeader>
                    <CardContent className="space-y-2.5">
                      {shifts.map((s) => (
                        <div
                          key={s.id}
                          className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border p-3 text-sm"
                        >
                          <div>
                            <p className="font-medium">
                              {empName(s.employee_profile_id)} · {s.role_label}
                            </p>
                            <p className="font-mono text-xs text-muted-foreground">
                              {s.shift_date} · {s.start_time.slice(0, 5)}–{s.end_time.slice(0, 5)}{" "}
                              · {branchName(s.branch_id)}
                              {s.notes ? ` · ${s.notes}` : ""}
                            </p>
                          </div>
                          <Badge variant="outline">{s.status}</Badge>
                        </div>
                      ))}
                    </CardContent>
                  </Card>

                  {canManageWorkforce && (
                    <Card>
                      <CardHeader>
                        <CardTitle className="flex items-center justify-between">
                          <span className="flex items-center gap-2">
                            <Clock className="h-4 w-4 text-brass" aria-hidden="true" />
                            Attendance Log ({attendance.length})
                          </span>
                          <Button size="sm" variant="secondary" onClick={handleClockIn}>
                            {t("clockIn")}
                          </Button>
                        </CardTitle>
                        <CardDescription>
                          Factual shift attendance records only — zero automated scoring or
                          disciplinary actions.
                        </CardDescription>
                      </CardHeader>
                      <CardContent className="space-y-2.5">
                        {attendance.map((a) => (
                          <div
                            key={a.id}
                            className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border p-3 text-sm"
                          >
                            <div>
                              <p className="font-medium">{empName(a.employee_profile_id)}</p>
                              <p className="font-mono text-xs text-muted-foreground">
                                Arrivée : {a.clock_in_at.slice(0, 16).replace("T", " ")}
                                {a.clock_out_at
                                  ? ` · Départ : ${a.clock_out_at.slice(0, 16).replace("T", " ")}`
                                  : " · En poste"}
                                {a.worked_minutes !== null
                                  ? ` · Durée : ${a.worked_minutes} min`
                                  : ""}
                              </p>
                            </div>
                            <div className="flex items-center gap-2">
                              <Badge variant={a.status === "clocked_in" ? "brass" : "sage"}>
                                {a.status}
                              </Badge>
                              {a.status === "clocked_in" && (
                                <Button
                                  size="sm"
                                  variant="secondary"
                                  onClick={() => handleClockOut(a.id)}
                                >
                                  {t("clockOut")}
                                </Button>
                              )}
                            </div>
                          </div>
                        ))}
                      </CardContent>
                    </Card>
                  )}
                </div>

                {canManageWorkforce && (
                  <Card>
                    <CardHeader>
                      <CardTitle className="flex items-center gap-2">
                        <Plus className="h-4 w-4 text-brass" aria-hidden="true" />
                        Schedule Shift
                      </CardTitle>
                    </CardHeader>
                    <CardContent>
                      <form onSubmit={handleCreateShift} className="space-y-3">
                        <select
                          aria-label="Branch"
                          value={branchId}
                          onChange={(e) => setBranchId(e.target.value)}
                          className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm"
                          required
                        >
                          {branches.map((b) => (
                            <option key={b.id} value={b.id}>
                              {b.name}
                            </option>
                          ))}
                        </select>
                        <select
                          aria-label="Employee"
                          value={empId}
                          onChange={(e) => setEmpId(e.target.value)}
                          className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm"
                          required
                        >
                          <option value="">Select employee...</option>
                          {employees.map((em) => (
                            <option key={em.id} value={em.id}>
                              {em.full_name} ({em.job_title})
                            </option>
                          ))}
                        </select>
                        <Input
                          type="date"
                          value={shiftDate}
                          onChange={(e) => setShiftDate(e.target.value)}
                          required
                        />
                        <div className="grid grid-cols-2 gap-2">
                          <Input
                            type="time"
                            value={startTime}
                            onChange={(e) => setStartTime(e.target.value)}
                            required
                          />
                          <Input
                            type="time"
                            value={endTime}
                            onChange={(e) => setEndTime(e.target.value)}
                            required
                          />
                        </div>
                        <Input
                          placeholder="Shift Role (e.g. Opening Barista)"
                          value={roleLabel}
                          onChange={(e) => setRoleLabel(e.target.value)}
                          required
                        />
                        <Input
                          placeholder={t("shiftZoneLabel")}
                          value={shiftZone}
                          onChange={(e) => setShiftZone(e.target.value)}
                        />
                        <select
                          aria-label={t("shiftReplacementLabel")}
                          value={shiftReplacementEmpId}
                          onChange={(e) => setShiftReplacementEmpId(e.target.value)}
                          className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm"
                        >
                          <option value="">{t("noReplacement")}</option>
                          {employees
                            .filter((em) => em.id !== empId)
                            .map((em) => (
                              <option key={em.id} value={em.id}>
                                {em.full_name} ({em.job_title})
                              </option>
                            ))}
                        </select>
                        <Button type="submit" className="w-full">
                          Schedule Shift
                        </Button>
                      </form>
                    </CardContent>
                  </Card>
                )}
              </div>
            )}

            {/* TAB 2: TASKS & SHIFT HANDOVERS */}
            {tab === "tasks" && (
              <div className="grid gap-6 lg:grid-cols-2">
                <Card>
                  <CardHeader>
                    <CardTitle>Operational Checklists & Tasks ({tasks.length})</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div className="space-y-2">
                      {tasks.map((tk) => (
                        <div
                          key={tk.id}
                          className="flex items-center justify-between gap-2 rounded-xl border border-border p-3 text-sm"
                        >
                          <div>
                            <p
                              className={cn(
                                "font-medium",
                                tk.status === "completed" && "line-through text-muted-foreground"
                              )}
                            >
                              {tk.title}
                            </p>
                            <p className="text-xs text-muted-foreground">
                              {tk.category} · {tk.priority} · {empName(tk.assigned_employee_id)}
                            </p>
                          </div>
                          {canManageWorkforce && (
                            <Button
                              size="sm"
                              variant="secondary"
                              onClick={() => handleToggleTaskDone(tk)}
                            >
                              {tk.status === "completed" ? "Reopen" : "Complete"}
                            </Button>
                          )}
                        </div>
                      ))}
                    </div>
                    {canManageWorkforce && (
                      <form
                        onSubmit={handleCreateTask}
                        className="space-y-2 border-t border-border pt-4"
                      >
                        <Input
                          placeholder="New checklist task..."
                          value={taskTitle}
                          onChange={(e) => setTaskTitle(e.target.value)}
                          required
                        />
                        <div className="grid grid-cols-2 gap-2">
                          <select
                            aria-label="Category"
                            value={taskCategory}
                            onChange={(e) => setTaskCategory(e.target.value)}
                            className="h-10 rounded-xl border border-input bg-background px-3 text-sm"
                          >
                            <option value="opening">Opening</option>
                            <option value="service">Service</option>
                            <option value="cleaning">Cleaning</option>
                            <option value="closing">Closing</option>
                            <option value="maintenance">Maintenance</option>
                          </select>
                          <select
                            aria-label="Priority"
                            value={taskPriority}
                            onChange={(e) => setTaskPriority(e.target.value)}
                            className="h-10 rounded-xl border border-input bg-background px-3 text-sm"
                          >
                            <option value="low">Low</option>
                            <option value="normal">Normal</option>
                            <option value="high">High</option>
                          </select>
                        </div>
                        <Button type="submit" size="sm" className="w-full">
                          Add Task
                        </Button>
                      </form>
                    )}
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle>Shift Handovers ({handovers.length})</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div className="space-y-2.5">
                      {handovers.map((ho) => (
                        <div key={ho.id} className="space-y-1.5 rounded-xl border border-border p-3">
                          <div className="flex items-center justify-between">
                            <span className="font-mono text-xs text-brass">
                              {ho.handover_date} · {ho.shift_label}
                            </span>
                            {ho.acknowledged_at ? (
                              <Badge variant="sage">Acknowledged</Badge>
                            ) : (
                              canManageWorkforce && (
                                <Button
                                  size="sm"
                                  variant="secondary"
                                  onClick={() => handleAckHandover(ho.id)}
                                >
                                  {t("acknowledge")}
                                </Button>
                              )
                            )}
                          </div>
                          <p className="text-sm">{ho.summary}</p>
                          {ho.equipment_note && (
                            <p className="text-xs text-muted-foreground">
                              Equipment: {ho.equipment_note}
                            </p>
                          )}
                        </div>
                      ))}
                    </div>

                    {canManageWorkforce && (
                      <form
                        onSubmit={handleCreateHandover}
                        className="space-y-2 border-t border-border pt-4"
                      >
                        <select
                          aria-label="Shift label"
                          value={hoShiftLabel}
                          onChange={(e) =>
                            setHoShiftLabel(
                              e.target.value as "morning" | "afternoon" | "evening" | "closing"
                            )
                          }
                          className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm"
                        >
                          <option value="morning">Morning</option>
                          <option value="afternoon">Afternoon</option>
                          <option value="evening">Evening</option>
                          <option value="closing">Closing</option>
                        </select>
                        <Input
                          placeholder="Shift handover summary..."
                          value={hoSummary}
                          onChange={(e) => setHoSummary(e.target.value)}
                          required
                        />
                        <Input
                          placeholder="Optional equipment observation..."
                          value={hoEquipNote}
                          onChange={(e) => setHoEquipNote(e.target.value)}
                        />
                        <Button type="submit" size="sm" className="w-full">
                          Log Shift Handover
                        </Button>
                      </form>
                    )}
                  </CardContent>
                </Card>
              </div>
            )}

            {/* TAB 3: EQUIPMENT REGISTRY & MAINTENANCE HISTORY */}
            {tab === "equipment" && (
              <div className="grid gap-6 lg:grid-cols-3">
                <Card>
                  <CardHeader>
                    <CardTitle>Equipment Assets ({equipment.length})</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div className="space-y-2">
                      {equipment.map((eq) => (
                        <button
                          key={eq.id}
                          type="button"
                          onClick={() => setSelectedEquipmentId(eq.id)}
                          className={cn(
                            "w-full cursor-pointer rounded-xl border p-3 text-start transition-colors",
                            selectedEquipmentId === eq.id
                              ? "border-primary bg-primary/5"
                              : "border-border hover:bg-muted/50"
                          )}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-medium">{eq.name}</span>
                            <Badge
                              variant={
                                eq.status === "operational"
                                  ? "sage"
                                  : eq.status === "under_repair"
                                    ? "terracotta"
                                    : "brass"
                              }
                            >
                              {eq.status}
                            </Badge>
                          </div>
                          <p className="mt-1 font-mono text-xs text-muted-foreground">
                            {eq.asset_code} · {eq.equipment_type}
                            {eq.next_maintenance_due ? ` · Next: ${eq.next_maintenance_due}` : ""}
                          </p>
                          {eq.is_maintenance_due && (
                            <Badge variant="brass" className="mt-1.5">
                              {t("maintenanceDue")}
                            </Badge>
                          )}
                        </button>
                      ))}
                    </div>

                    {canManageEquipment && (
                      <form
                        onSubmit={handleCreateEquipment}
                        className="space-y-2 border-t border-border pt-4"
                      >
                        <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                          Register Equipment
                        </p>
                        <Input
                          placeholder="Asset Code (e.g. ESP-LM-01)"
                          value={eqCode}
                          onChange={(e) => setEqCode(e.target.value)}
                          required
                        />
                        <Input
                          placeholder="Name (e.g. La Marzocco Linea PB)"
                          value={eqName}
                          onChange={(e) => setEqName(e.target.value)}
                          required
                        />
                        <select
                          aria-label="Equipment type"
                          value={eqType}
                          onChange={(e) => setEqType(e.target.value)}
                          className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm"
                        >
                          <option value="espresso_machine">Espresso Machine</option>
                          <option value="grinder">Grinder</option>
                          <option value="refrigerator">Refrigerator</option>
                          <option value="freezer">Freezer</option>
                          <option value="pos_terminal">POS Terminal</option>
                          <option value="receipt_printer">Receipt Printer</option>
                          <option value="camera">Camera</option>
                          <option value="network">Network</option>
                          <option value="other">Other</option>
                        </select>
                        <div className="grid grid-cols-2 gap-2">
                          <Input
                            placeholder="Brand"
                            value={eqBrand}
                            onChange={(e) => setEqBrand(e.target.value)}
                          />
                          <Input
                            placeholder="Interval (days)"
                            value={eqInterval}
                            onChange={(e) => setEqInterval(e.target.value)}
                          />
                        </div>
                        <Input
                          type="date"
                          aria-label="Warranty expiration"
                          value={eqWarranty}
                          onChange={(e) => setEqWarranty(e.target.value)}
                        />
                        <Input
                          placeholder="Service Provider"
                          value={eqProvider}
                          onChange={(e) => setEqProvider(e.target.value)}
                        />
                        <Button type="submit" size="sm" className="w-full">
                          Register Asset
                        </Button>
                      </form>
                    )}
                  </CardContent>
                </Card>

                <Card className="lg:col-span-2">
                  <CardHeader>
                    <CardTitle>Maintenance & Incident History ({maintenanceLogs.length})</CardTitle>
                    <CardDescription>
                      Completing a preventive entry automatically advances the asset&apos;s next
                      preventive due date.
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div className="space-y-2.5">
                      {maintenanceLogs.map((rec) => (
                        <div
                          key={rec.id}
                          className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border p-3 text-sm"
                        >
                          <div>
                            <div className="flex flex-wrap items-center gap-2">
                              <Badge variant="outline">{rec.record_type}</Badge>
                              <Badge
                                variant={
                                  rec.severity === "high" || rec.severity === "critical"
                                    ? "terracotta"
                                    : "brass"
                                }
                              >
                                {rec.severity}
                              </Badge>
                              <span className="font-medium">{rec.title}</span>
                            </div>
                            <p className="mt-1 text-xs text-muted-foreground">
                              Status: {rec.status} · Cost: {rec.cost_amount} {rec.currency}
                            </p>
                          </div>
                          <div className="flex items-center gap-2">
                            {rec.attachment_file_id && (
                              <a
                                href={getMaintenanceAttachmentUrl(rec.id)}
                                target="_blank"
                                rel="noreferrer"
                                className={buttonVariants({ variant: "ghost", size: "sm" })}
                              >
                                <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                                File
                              </a>
                            )}
                            {canManageEquipment &&
                              !["resolved", "closed"].includes(rec.status) && (
                                <Button
                                  size="sm"
                                  variant="secondary"
                                  onClick={() => handleResolveMaintenance(rec.id)}
                                >
                                  Resolve
                                </Button>
                              )}
                          </div>
                        </div>
                      ))}
                    </div>

                    {selectedEquipmentId && canManageEquipment && (
                      <form
                        onSubmit={handleAddMaintenance}
                        className="grid gap-2 border-t border-border pt-4 sm:grid-cols-4"
                      >
                        <select
                          aria-label="Record type"
                          value={mType}
                          onChange={(e) =>
                            setMType(
                              e.target.value as
                                | "preventive"
                                | "incident"
                                | "repair"
                                | "inspection"
                                | "calibration"
                            )
                          }
                          className="h-10 rounded-xl border border-input bg-background px-2 text-sm"
                        >
                          <option value="preventive">Preventive</option>
                          <option value="incident">Incident</option>
                          <option value="repair">Repair</option>
                          <option value="inspection">Inspection</option>
                          <option value="calibration">Calibration</option>
                        </select>
                        <select
                          aria-label="Severity"
                          value={mSeverity}
                          onChange={(e) =>
                            setMSeverity(
                              e.target.value as "low" | "medium" | "high" | "critical"
                            )
                          }
                          className="h-10 rounded-xl border border-input bg-background px-2 text-sm"
                        >
                          <option value="low">Low</option>
                          <option value="medium">Medium</option>
                          <option value="high">High</option>
                          <option value="critical">Critical</option>
                        </select>
                        <Input
                          placeholder="Title / Action"
                          value={mTitle}
                          onChange={(e) => setMTitle(e.target.value)}
                          required
                        />
                        <div className="flex gap-2">
                          <Input
                            placeholder="Cost"
                            value={mCost}
                            onChange={(e) => setMCost(e.target.value)}
                          />
                          <Button type="submit" size="sm">
                            Log
                          </Button>
                        </div>
                      </form>
                    )}
                  </CardContent>
                </Card>
              </div>
            )}

            {/* TAB 4: PREVENTIVE REMINDERS & RECURRING PATTERNS */}
            {tab === "reminders" && (
              <Card>
                <CardHeader>
                  <CardTitle>Preventive Reminders & Incident Patterns</CardTitle>
                  <CardDescription>
                    Evidence-based maintenance reminders — recurring patterns recommend human
                    technician inspection without claiming unverified hardware faults.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-3">
                  {!reminders || reminders.reminders.length === 0 ? (
                    <p className="text-sm text-muted-foreground">
                      All registered equipment is up to date with zero overdue maintenance or
                      open incidents.
                    </p>
                  ) : (
                    reminders.reminders.map((rem, idx) => (
                      <div
                        key={`${rem.equipment_id}-${rem.reminder_type}-${idx}`}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border p-3.5 text-sm"
                      >
                        <div>
                          <div className="flex items-center gap-2">
                            <Badge
                              variant={
                                rem.severity === "critical"
                                  ? "terracotta"
                                  : rem.severity === "warning"
                                    ? "brass"
                                    : "outline"
                              }
                            >
                              {rem.reminder_type}
                            </Badge>
                            <span className="font-mono text-xs text-muted-foreground">
                              {rem.asset_code}
                            </span>
                            <span className="font-medium">{rem.equipment_name}</span>
                          </div>
                          <p className="mt-1 text-xs text-muted-foreground">{rem.detail}</p>
                        </div>
                        {rem.due_date && (
                          <span className="font-mono text-xs text-muted-foreground">
                            {rem.due_date}
                          </span>
                        )}
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>
            )}
          </>
        )}
      </main>
    </div>
  );
}
