"use client";

import * as React from "react";
import { useTranslations } from "next-intl";
import {
  AlertTriangle,
  ArrowLeft,
  BellRing,
  Camera,
  Clock,
  Coffee,
  Edit3,
  MailPlus,
  MapPin,
  MessageCircle,
  PauseCircle,
  Phone,
  PlayCircle,
  Search,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  UserPlus,
  Users,
  X,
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
import { WorkspacePhotoBanner } from "@/components/ui/workspace-hero";
import {
  createEmployee,
  createInvitation,
  dispatchVisionDelayAlert,
  fetchAuthMe,
  fetchBranches,
  fetchEmployees,
  fetchInvitations,
  fetchRemovalHistory,
  fetchRoles,
  reactivateEmployee,
  removeEmployee,
  revokeInvitation,
  suspendEmployee,
  updateEmployee,
  uploadEmployeePhoto,
  type AuthMeResponse,
  type BranchData,
  type EmployeeData,
  type EmployeeRemovalRecordData,
  type InvitationData,
  type RemovalReasonCode,
  type RoleData,
} from "@/lib/api";
import { apiErrorText, presetText } from "@/lib/ui-text";
import { cn } from "@/lib/utils";

const REASON_CODES: RemovalReasonCode[] = [
  "end_of_employment",
  "resignation",
  "contract_termination",
  "account_no_longer_needed",
  "branch_transfer",
  "security_concern",
  "other",
];

const ROLE_PRESETS = [
  "Serveur",
  "Barista",
  "Caissier",
  "Chef de rang",
  "Manager",
  "Cuisinier",
] as const;

const ZONE_PRESETS = [
  "Salle Principale",
  "Terrasse",
  "Comptoir",
  "Salon VIP",
  "Cuisine",
] as const;

const WORK_DAYS = [
  { key: "mon", label: "mon" },
  { key: "tue", label: "tue" },
  { key: "wed", label: "wed" },
  { key: "thu", label: "thu" },
  { key: "fri", label: "fri" },
  { key: "sat", label: "sat" },
  { key: "sun", label: "sun" },
] as const;

type TabKey = "directory" | "invitations" | "removalHistory";

function readScheduleField(emp: EmployeeData): {
  assignedZone: string;
  workStart: string;
  workEnd: string;
  workDays: string[];
  telegramEnabled: boolean;
  telegramUsername: string;
  telegramChatId: string;
} {
  const s = (emp.schedule ?? {}) as Record<string, unknown>;
  const rawDays = Array.isArray(s.work_days) ? (s.work_days as string[]) : [];
  return {
    assignedZone:
      typeof s.assigned_zone === "string" && s.assigned_zone.trim()
        ? s.assigned_zone
        : emp.department ?? "Salle Principale",
    workStart: typeof s.work_start === "string" && s.work_start ? s.work_start : "08:00",
    workEnd: typeof s.work_end === "string" && s.work_end ? s.work_end : "16:00",
    workDays:
      rawDays.length > 0 ? rawDays : ["mon", "tue", "wed", "thu", "fri", "sat"],
    telegramEnabled: s.telegram_alerts_enabled !== false && s.whatsapp_alerts_enabled !== false,
    telegramUsername:
      typeof s.telegram_username === "string" ? s.telegram_username.trim() : "",
    telegramChatId:
      typeof s.telegram_chat_id === "string" || typeof s.telegram_chat_id === "number"
        ? String(s.telegram_chat_id).trim()
        : "",
  };
}

function isEmployeeOnDutyNow(sched: {
  workStart: string;
  workEnd: string;
  workDays: string[];
}): boolean {
  const now = new Date();
  const dayKeys = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"];
  const todayKey = dayKeys[now.getDay()] ?? "mon";
  if (!sched.workDays.includes(todayKey)) return false;
  const toMin = (hhmm: string) => {
    const parts = hhmm.split(":").map(Number);
    const h = parts[0] ?? 0;
    const m = parts[1] ?? 0;
    return (Number.isFinite(h) ? h : 0) * 60 + (Number.isFinite(m) ? m : 0);
  };
  const cur = now.getHours() * 60 + now.getMinutes();
  const start = toMin(sched.workStart);
  const end = toMin(sched.workEnd);
  if (end >= start) return cur >= start && cur <= end;
  return cur >= start || cur <= end;
}

export function EmployeeManagementView() {
  const tx = useTranslations("ui");
  const t = useTranslations("employees");
  const tBrand = useTranslations("brand");
  const tAuth = useTranslations("auth");

  const [tab, setTab] = React.useState<TabKey>("directory");
  const [refreshTick, setRefreshTick] = React.useState(0);
  const triggerRefresh = React.useCallback(() => setRefreshTick((n) => n + 1), []);

  const [authMe, setAuthMe] = React.useState<AuthMeResponse | null>(null);
  const [employees, setEmployees] = React.useState<EmployeeData[]>([]);
  const [branches, setBranches] = React.useState<BranchData[]>([]);
  const [roles, setRoles] = React.useState<RoleData[]>([]);
  const [invitations, setInvitations] = React.useState<InvitationData[]>([]);
  const [removalHistory, setRemovalHistory] = React.useState<EmployeeRemovalRecordData[]>([]);
  const [loading, setLoading] = React.useState(true);

  const [searchQuery, setSearchQuery] = React.useState("");
  const [zoneFilter, setZoneFilter] = React.useState<string>("all");

  const [bannerMsg, setBannerMsg] = React.useState<string | null>(null);
  const [telegramTestUrl, setTelegramTestUrl] = React.useState<string | null>(null);
  const [errorMsg, setErrorMsg] = React.useState<string | null>(null);

  // Add / Edit Employee modal state
  const [showAddModal, setShowAddModal] = React.useState(false);
  const [editingEmp, setEditingEmp] = React.useState<EmployeeData | null>(null);
  const [empCode, setEmpCode] = React.useState("");
  const [empName, setEmpName] = React.useState("");
  const [empTitle, setEmpTitle] = React.useState("Serveur");
  const [empZone, setEmpZone] = React.useState("Salle Principale");
  const [empWorkStart, setEmpWorkStart] = React.useState("08:00");
  const [empWorkEnd, setEmpWorkEnd] = React.useState("16:00");
  const [empWorkDays, setEmpWorkDays] = React.useState<string[]>([
    "mon",
    "tue",
    "wed",
    "thu",
    "fri",
    "sat",
  ]);
  const [empTelegramAlerts, setEmpTelegramAlerts] = React.useState(true);
  const [empTelegramUser, setEmpTelegramUser] = React.useState("");
  const [empTelegramChatId, setEmpTelegramChatId] = React.useState("");
  const [empEmail, setEmpEmail] = React.useState("");
  const [empPhone, setEmpPhone] = React.useState("");
  const [empBranchId, setEmpBranchId] = React.useState("");

  // Invite form state
  const [showInviteModal, setShowInviteModal] = React.useState(false);
  const [invEmail, setInvEmail] = React.useState("");
  const [invRoleSlug, setInvRoleSlug] = React.useState("cashier");
  const [invEmpId, setInvEmpId] = React.useState("");
  const [invAllBranches, setInvAllBranches] = React.useState(true);
  const [lastDevToken, setLastDevToken] = React.useState<string | null>(null);

  // Secure Mandatory-Justification Remove Employee modal state
  const [removeTarget, setRemoveTarget] = React.useState<EmployeeData | null>(null);
  const [reasonCode, setReasonCode] = React.useState<RemovalReasonCode>("end_of_employment");
  const [justification, setJustification] = React.useState("");
  const [confirmed, setConfirmed] = React.useState(false);
  const [confirmPassword, setConfirmPassword] = React.useState("");
  const [submitting, setSubmitting] = React.useState(false);

  React.useEffect(() => {
    let active = true;
    const controller = new AbortController();

    async function load() {
      try {
        const me = await fetchAuthMe(controller.signal);
        if (!active) return;
        setAuthMe(me);
        if (!me.active_organization_id) {
          setLoading(false);
          return;
        }
        const perms = new Set(me.permissions);
        const [empList, branchList, roleList, invList, remList] = await Promise.all([
          perms.has("employees.read") ? fetchEmployees(controller.signal) : Promise.resolve([]),
          perms.has("branches.read") ? fetchBranches(controller.signal) : Promise.resolve([]),
          perms.has("roles.read") ? fetchRoles(controller.signal) : Promise.resolve([]),
          perms.has("employees.invite") ? fetchInvitations(controller.signal) : Promise.resolve([]),
          perms.has("employees.removal_audit.read")
            ? fetchRemovalHistory(50, controller.signal)
            : Promise.resolve([]),
        ]);
        if (!active) return;
        setEmployees(empList);
        setBranches(branchList);
        setRoles(roleList);
        setInvitations(invList);
        setRemovalHistory(remList);
      } catch {
        if (active) setAuthMe(null);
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

  const perms = React.useMemo(
    () => new Set(authMe?.permissions ?? []),
    [authMe?.permissions]
  );

  const openCreateModal = () => {
    setEditingEmp(null);
    setEmpCode(`EMP-${String(employees.length + 1).padStart(3, "0")}`);
    setEmpName("");
    setEmpTitle("Serveur");
    setEmpZone("Salle Principale");
    setEmpWorkStart("08:00");
    setEmpWorkEnd("16:00");
    setEmpWorkDays(["mon", "tue", "wed", "thu", "fri", "sat"]);
    setEmpTelegramAlerts(true);
    setEmpTelegramUser("");
    setEmpTelegramChatId("");
    setEmpEmail("");
    setEmpPhone("");
    setEmpBranchId(branches[0]?.id ?? "");
    setShowAddModal(true);
  };

  const openEditModal = (emp: EmployeeData) => {
    const sched = readScheduleField(emp);
    setEditingEmp(emp);
    setEmpCode(emp.employee_code);
    setEmpName(emp.full_name);
    setEmpTitle(emp.job_title);
    setEmpZone(sched.assignedZone);
    setEmpWorkStart(sched.workStart);
    setEmpWorkEnd(sched.workEnd);
    setEmpWorkDays(sched.workDays);
    setEmpTelegramAlerts(sched.telegramEnabled);
    setEmpTelegramUser(sched.telegramUsername);
    setEmpTelegramChatId(sched.telegramChatId);
    setEmpEmail(emp.email ?? "");
    setEmpPhone(emp.phone_number ?? "");
    setEmpBranchId(emp.branch_id ?? "");
    setShowAddModal(true);
  };

  const toggleWorkDay = (dayKey: string) => {
    setEmpWorkDays((prev) =>
      prev.includes(dayKey) ? prev.filter((d) => d !== dayKey) : [...prev, dayKey]
    );
  };

  const handleSaveEmployee = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setBannerMsg(null);
    setTelegramTestUrl(null);
    setSubmitting(true);
    const schedulePayload: Record<string, unknown> = {
      assigned_zone: empZone.trim() || "Salle Principale",
      work_start: empWorkStart,
      work_end: empWorkEnd,
      work_days: empWorkDays,
      telegram_alerts_enabled: empTelegramAlerts,
      whatsapp_alerts_enabled: empTelegramAlerts,
      telegram_username: empTelegramUser.trim().replace(/^@+/, "") || null,
      telegram_chat_id: empTelegramChatId.trim() || null,
    };
    try {
      if (editingEmp) {
        await updateEmployee(editingEmp.id, {
          full_name: empName.trim(),
          job_title: empTitle.trim(),
          department: empZone.trim() || null,
          email: empEmail.trim() || null,
          phone_number: empPhone.trim() || null,
          branch_id: empBranchId || null,
          schedule: schedulePayload,
        });
        setBannerMsg(
          tx("areaAndHoursOfUpdated", { v0: empName.trim(), v1: empZone, v2: empWorkStart, v3: empWorkEnd })
        );
      } else {
        await createEmployee({
          employee_code: empCode.trim().toUpperCase(),
          full_name: empName.trim(),
          job_title: empTitle.trim(),
          department: empZone.trim() || undefined,
          email: empEmail.trim() || undefined,
          phone_number: empPhone.trim() || undefined,
          branch_id: empBranchId || null,
          schedule: schedulePayload,
        });
        setBannerMsg(
          tx("addedToTheAreaWhatsappAlerts", { v0: empName.trim(), v1: empZone, v2: empWorkStart, v3: empWorkEnd })
        );
      }
      setShowAddModal(false);
      setEditingEmp(null);
      triggerRefresh();
    } catch (err) {
      setErrorMsg(apiErrorText(err, tx, tx("theEmployeeCouldNotBeSaved")));
    } finally {
      setSubmitting(false);
    }
  };

  const handleTestTelegramAlert = async (emp: EmployeeData) => {
    const sched = readScheduleField(emp);
    setErrorMsg(null);
    setBannerMsg(null);
    setTelegramTestUrl(null);
    try {
      const res = await dispatchVisionDelayAlert({
        table_number: sched.assignedZone,
        wait_minutes: 10,
        server_name: emp.full_name,
        server_phone: emp.phone_number ?? null,
        server_telegram_username: sched.telegramUsername || null,
        server_telegram_chat_id: sched.telegramChatId || null,
        custom_note: tx("caffeaAutomaticAlertTest", { v0: sched.assignedZone, v1: sched.workStart, v2: sched.workEnd }),
      });
      setTelegramTestUrl(res.telegram_url ?? null);
      const targetHandle =
        sched.telegramUsername
          ? `@${sched.telegramUsername}`
          : sched.telegramChatId || emp.phone_number || "";
      setBannerMsg(
        res.telegram_api_sent
          ? tx("whatsappAlertSentTo", { v0: emp.full_name, v1: targetHandle })
          : tx("alertSavedForClickOpenWhatsapp", { v0: emp.full_name })
      );
    } catch (err) {
      setErrorMsg(
        apiErrorText(err, tx, tx("theWhatsappAlertCouldNotBe"))
      );
    }
  };

  const handleCreateInvitation = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setBannerMsg(null);
    setSubmitting(true);
    try {
      const res = await createInvitation({
        email: invEmail,
        role_slug: invRoleSlug,
        employee_profile_id: invEmpId || null,
        all_branches: invAllBranches,
      });
      setLastDevToken(res.dev_invitation_token ?? null);
      setShowInviteModal(false);
      setInvEmail("");
      setInvEmpId("");
      setBannerMsg(tx("secureOneTimeInvitationCreatedAnd"));
      triggerRefresh();
    } catch (err) {
      setErrorMsg(apiErrorText(err, tx, tx("theInvitationCouldNotBeCreated")));
    } finally {
      setSubmitting(false);
    }
  };

  const handleSuspendToggle = async (emp: EmployeeData) => {
    setErrorMsg(null);
    setBannerMsg(null);
    try {
      if (emp.employment_status === "suspended") {
        await reactivateEmployee(emp.id);
        setBannerMsg(tx("isActiveAgain", { v0: emp.full_name }));
      } else {
        await suspendEmployee(emp.id);
        setBannerMsg(tx("suspendedAndSignedOutEverywhere", { v0: emp.full_name }));
      }
      triggerRefresh();
    } catch (err) {
      setErrorMsg(apiErrorText(err, tx, tx("updateFailed")));
    }
  };

  const handlePhotoSelect = async (empId: string, file: File | undefined) => {
    if (!file) return;
    setErrorMsg(null);
    setBannerMsg(null);
    try {
      await uploadEmployeePhoto(empId, file);
      setBannerMsg(tx("employeePhotoCheckedAndSavedPrivately"));
      triggerRefresh();
    } catch (err) {
      setErrorMsg(apiErrorText(err, tx, tx("photoRefused")));
    }
  };

  const handleConfirmRemoval = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!removeTarget) return;
    setErrorMsg(null);
    setBannerMsg(null);
    setSubmitting(true);
    try {
      const res = await removeEmployee(removeTarget.id, {
        reason_code: reasonCode,
        justification,
        confirmed,
        confirm_password: confirmPassword.trim() || undefined,
      });
      setBannerMsg(
        tx("sessionsClosed", { v0: res.message, v1: res.removal_record.revoked_sessions_count })
      );
      setRemoveTarget(null);
      setJustification("");
      setConfirmed(false);
      setConfirmPassword("");
      triggerRefresh();
    } catch (err) {
      setErrorMsg(apiErrorText(err, tx, tx("theEmployeeCouldNotBeRemoved")));
    } finally {
      setSubmitting(false);
    }
  };

  const trimmedJustification = justification.trim();
  const justificationLooksValid =
    trimmedJustification.length >= 12 &&
    trimmedJustification.split(/\s+/).filter(Boolean).length >= 2;

  const activeEmps = employees.filter((e) => e.employment_status === "active");
  const telegramReadyCount = activeEmps.filter((e) => {
    const s = readScheduleField(e);
    return (
      s.telegramEnabled &&
      Boolean(s.telegramChatId || s.telegramUsername || e.phone_number?.trim())
    );
  }).length;

  const filteredEmployees = employees.filter((emp) => {
    const sched = readScheduleField(emp);
    if (zoneFilter !== "all" && sched.assignedZone.toLowerCase() !== zoneFilter.toLowerCase()) {
      return false;
    }
    const q = searchQuery.trim().toLowerCase();
    if (!q) return true;
    return [
      emp.full_name,
      emp.employee_code,
      emp.job_title,
      sched.assignedZone,
      sched.telegramUsername,
      emp.phone_number ?? "",
    ]
      .join(" ")
      .toLowerCase()
      .includes(q);
  });

  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="sticky top-0 z-30 border-b border-border bg-card/85 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-5 sm:px-8">
          <div className="flex items-center gap-2">
            <Link
              href="/dashboard"
              className={cn(buttonVariants({ variant: "ghost", size: "sm" }))}
            >
              <ArrowLeft className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />
              <span>{tBrand("name")}</span>
            </Link>
            <Link
              href="/workforce"
              className={cn(buttonVariants({ variant: "secondary", size: "sm" }))}
            >
              <Clock className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{tx("shiftsAndAttendance")}</span>
            </Link>
            <Link
              href="/operations?tab=tablesQr"
              className={cn(buttonVariants({ variant: "secondary", size: "sm" }))}
            >
              <MapPin className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{tx("zonesAndTables")}</span>
            </Link>
          </div>
          <div className="flex items-center gap-2.5">
            <LocaleSwitcher />
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 px-5 py-8 sm:px-8">
        <WorkspacePhotoBanner
          imageSrc="/images/hero/chapter-4-lounge.jpg"
          eyebrow={<span>{t("eyebrow")}</span>}
          title={t("title")}
          subtitle={tx("giveEachWaiterOrBaristaAn")}
        />

        {/* Quick Team Summary & Actions */}
        {authMe?.active_organization_id ? (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Card className="p-4">
              <p className="text-[11px] uppercase tracking-wider text-muted-foreground">
                {tx("activeTeam")}
              </p>
              <p className="mt-1 font-mono text-2xl font-bold text-foreground">
                {activeEmps.length}
              </p>
            </Card>
            <Card className="p-4">
              <p className="text-[11px] uppercase tracking-wider text-muted-foreground">
                {tx("aiWhatsappAlertsReady")}
              </p>
              <p className="mt-1 font-mono text-2xl font-bold text-sage">
                {telegramReadyCount}
              </p>
            </Card>
            <Card className="p-4">
              <p className="text-[11px] uppercase tracking-wider text-muted-foreground">
                {tx("pendingInvitations")}
              </p>
              <p className="mt-1 font-mono text-2xl font-bold text-primary">
                {invitations.filter((i) => i.status === "pending").length}
              </p>
            </Card>
            <Card className="p-4 flex flex-col justify-center gap-2">
              {perms.has("employees.create") ? (
                <Button variant="gold" size="sm" onClick={openCreateModal} className="w-full">
                  <UserPlus className="h-4 w-4" aria-hidden="true" />
                  <span>{t("addBtn")}</span>
                </Button>
              ) : null}
              {perms.has("employees.invite") ? (
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => setShowInviteModal(true)}
                  className="w-full"
                >
                  <MailPlus className="h-4 w-4" aria-hidden="true" />
                  <span>{t("inviteBtn")}</span>
                </Button>
              ) : null}
            </Card>
          </div>
        ) : null}

        {!loading && !authMe ? (
          <Card className="p-8 text-center space-y-4">
            <Coffee className="mx-auto h-8 w-8 text-brass" aria-hidden="true" />
            <p className="text-sm text-muted-foreground">
              {tx("signInAsAManagerTo")}
            </p>
            <Link
              href="/login"
              className={cn(buttonVariants({ variant: "primary", size: "md" }))}
            >
              {tAuth("loginLink")}
            </Link>
          </Card>
        ) : null}

        {bannerMsg ? (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-sage/40 bg-sage/10 px-4 py-3 text-sm text-sage">
            <span>{bannerMsg}</span>
            {telegramTestUrl ? (
              <a
                href={telegramTestUrl}
                target="_blank"
                rel="noopener noreferrer"
                className={cn(buttonVariants({ variant: "primary", size: "sm" }))}
              >
                <MessageCircle className="h-3.5 w-3.5" />
                <span>{tx("openWhatsapp")}</span>
              </a>
            ) : null}
          </div>
        ) : null}
        {errorMsg ? (
          <div
            role="alert"
            className="rounded-xl border border-terracotta/40 bg-terracotta/10 px-4 py-3 text-sm text-terracotta"
          >
            {errorMsg}
          </div>
        ) : null}
        {lastDevToken ? (
          <div className="rounded-xl border border-brass/40 bg-brass/10 px-4 py-3 text-xs space-y-1">
            <p className="font-semibold text-foreground">
              {tx("invitationCodeGiveItToThe")}
            </p>
            <p className="font-mono select-all text-primary">{lastDevToken}</p>
          </div>
        ) : null}

        {authMe?.active_organization_id ? (
          <>
            {/* Navigation Tabs */}
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3">
              <div className="flex flex-wrap gap-2">
                <Button
                  size="sm"
                  variant={tab === "directory" ? "primary" : "ghost"}
                  onClick={() => setTab("directory")}
                >
                  <Users className="h-4 w-4" aria-hidden="true" />
                  <span>
                    {t("tabs.directory")} ({employees.length})
                  </span>
                </Button>
                {perms.has("employees.invite") ? (
                  <Button
                    size="sm"
                    variant={tab === "invitations" ? "primary" : "ghost"}
                    onClick={() => setTab("invitations")}
                  >
                    <MailPlus className="h-4 w-4" aria-hidden="true" />
                    <span>
                      {t("tabs.invitations")} ({invitations.length})
                    </span>
                  </Button>
                ) : null}
                {perms.has("employees.removal_audit.read") ? (
                  <Button
                    size="sm"
                    variant={tab === "removalHistory" ? "primary" : "ghost"}
                    onClick={() => setTab("removalHistory")}
                  >
                    <ShieldCheck className="h-4 w-4" aria-hidden="true" />
                    <span>
                      {t("tabs.removalHistory")} ({removalHistory.length})
                    </span>
                  </Button>
                ) : null}
              </div>

              {tab === "directory" ? (
                <div className="flex flex-wrap items-center gap-2">
                  <div className="relative">
                    <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
                    <input
                      type="search"
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      placeholder={tx("searchForAnEmployee")}
                      className="h-9 rounded-full border border-border bg-card pl-8 pr-3 text-xs outline-none focus:border-brass"
                    />
                  </div>
                  <select
                    aria-label={tx("filterByArea")}
                    value={zoneFilter}
                    onChange={(e) => setZoneFilter(e.target.value)}
                    className="h-9 rounded-full border border-border bg-card px-3 text-xs"
                  >
                    <option value="all">{tx("allAreas")}</option>
                    {ZONE_PRESETS.map((z) => (
                      <option key={z} value={z}>
                        {presetText(tx, z)}
                      </option>
                    ))}
                  </select>
                </div>
              ) : null}
            </div>

            {/* TAB 1: EMPLOYEE DIRECTORY */}
            {tab === "directory" ? (
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {filteredEmployees.map((emp) => {
                  const isRemoved = emp.employment_status === "removed";
                  const isSuspended = emp.employment_status === "suspended";
                  const sched = readScheduleField(emp);
                  const hasTelegram =
                    sched.telegramEnabled &&
                    Boolean(
                      sched.telegramChatId || sched.telegramUsername || emp.phone_number?.trim()
                    );
                  const onDutyNow = !isRemoved && !isSuspended && isEmployeeOnDutyNow(sched);
                  return (
                    <Card key={emp.id} className={cn(isRemoved && "opacity-70")}>
                      <CardHeader className="pb-3">
                        <div className="flex items-start justify-between gap-3">
                          <div className="space-y-1">
                            <div className="flex flex-wrap items-center gap-2">
                              <CardTitle className="text-lg">{emp.full_name}</CardTitle>
                              <span className="font-mono text-xs text-muted-foreground">
                                {emp.employee_code}
                              </span>
                            </div>
                            <CardDescription className="font-medium text-foreground/80">
                              {emp.job_title}
                            </CardDescription>
                          </div>
                          <div className="flex flex-wrap gap-1.5 justify-end">
                            {!isRemoved && !isSuspended ? (
                              <Badge variant={onDutyNow ? "sage" : "outline"}>
                                {onDutyNow ? tx("onDutyNow") : tx("offDutyNow")}
                              </Badge>
                            ) : (
                              <Badge variant={isRemoved ? "terracotta" : "brass"}>
                                {isRemoved ? tx("removed") : tx("suspended")}
                              </Badge>
                            )}
                            <Badge variant={emp.has_login_account ? "brass" : "default"}>
                              {emp.has_login_account
                                ? emp.role_name ?? t("hasLoginBadge")
                                : t("noLoginBadge")}
                            </Badge>
                          </div>
                        </div>
                      </CardHeader>
                      <CardContent className="space-y-3.5">
                        {/* Zone, Schedule & WhatsApp Routing Badges */}
                        <div className="grid grid-cols-1 gap-2 rounded-xl border border-border/80 bg-muted/30 p-3 text-xs sm:grid-cols-2">
                          <div className="flex items-center gap-2">
                            <MapPin className="h-3.5 w-3.5 text-brass shrink-0" />
                            <span>
                              {tx("area")} <strong className="text-foreground">{presetText(tx, sched.assignedZone)}</strong>
                            </span>
                          </div>
                          <div className="flex items-center gap-2">
                            <Clock className="h-3.5 w-3.5 text-brass shrink-0" />
                            <span className="font-mono">
                              {sched.workStart} – {sched.workEnd}
                            </span>
                          </div>
                          <div className="flex items-center gap-2 sm:col-span-2">
                            <Phone className="h-3.5 w-3.5 text-sage shrink-0" />
                            <span className="font-mono">
                              {sched.telegramUsername
                                ? `@${sched.telegramUsername}`
                                : emp.phone_number || tx("noWhatsappNumber")}
                              {sched.telegramUsername && emp.phone_number
                                ? ` · ${emp.phone_number}`
                                : ""}
                            </span>
                            {hasTelegram ? (
                              <Badge variant="sage" className="ms-auto">
                                <BellRing className="h-2.5 w-2.5" />
                                {sched.telegramChatId
                                  ? tx("telegramBotDirectBadge")
                                  : tx("aiWhatsappAlerts")}
                              </Badge>
                            ) : (
                              <Badge variant="outline" className="ms-auto">
                                {tx("whatsappOff")}
                              </Badge>
                            )}
                          </div>
                        </div>

                        {emp.email ? (
                          <p className="text-xs text-muted-foreground">{tx("email")} {emp.email}</p>
                        ) : null}

                        {!isRemoved ? (
                          <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-border">
                            {perms.has("employees.update") ? (
                              <Button
                                size="sm"
                                variant="gold"
                                onClick={() => openEditModal(emp)}
                              >
                                <Edit3 className="h-3.5 w-3.5" aria-hidden="true" />
                                <span>{tx("editAreaHours")}</span>
                              </Button>
                            ) : null}

                            {hasTelegram && perms.has("vision.manage") ? (
                              <Button
                                size="sm"
                                variant="secondary"
                                onClick={() => void handleTestTelegramAlert(emp)}
                              >
                                <MessageCircle className="h-3.5 w-3.5" aria-hidden="true" />
                                <span>{tx("testWhatsapp")}</span>
                              </Button>
                            ) : null}

                            {perms.has("employees.update") ? (
                              <label
                                className={cn(
                                  buttonVariants({ variant: "secondary", size: "sm" }),
                                  "cursor-pointer"
                                )}
                              >
                                <Camera className="h-3.5 w-3.5" aria-hidden="true" />
                                <span>{tx("photo")}</span>
                                <input
                                  type="file"
                                  accept="image/jpeg,image/png,image/webp"
                                  className="hidden"
                                  onChange={(e) =>
                                    void handlePhotoSelect(emp.id, e.target.files?.[0])
                                  }
                                />
                              </label>
                            ) : null}

                            {perms.has("employees.suspend") ? (
                              <Button
                                size="sm"
                                variant="secondary"
                                onClick={() => void handleSuspendToggle(emp)}
                              >
                                {isSuspended ? (
                                  <PlayCircle className="h-3.5 w-3.5" aria-hidden="true" />
                                ) : (
                                  <PauseCircle className="h-3.5 w-3.5" aria-hidden="true" />
                                )}
                                <span>{isSuspended ? t("reactivate") : t("suspend")}</span>
                              </Button>
                            ) : null}

                            {perms.has("employees.remove") ? (
                              <Button
                                size="sm"
                                variant="destructive"
                                onClick={() => {
                                  setRemoveTarget(emp);
                                  setErrorMsg(null);
                                }}
                              >
                                <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                                <span>{t("removeAction")}</span>
                              </Button>
                            ) : null}
                          </div>
                        ) : null}
                      </CardContent>
                    </Card>
                  );
                })}
              </div>
            ) : null}

            {/* TAB 2: INVITATIONS */}
            {tab === "invitations" ? (
              <div className="space-y-3">
                {invitations.map((inv) => (
                  <Card key={inv.id} className="p-4 flex flex-wrap items-center justify-between gap-3">
                    <div className="space-y-1">
                      <p className="text-sm font-semibold">{inv.email}</p>
                      <p className="text-xs text-muted-foreground">
                        {inv.role_name} {tx("expiresOn")} {new Date(inv.expires_at).toLocaleString()}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge
                        variant={
                          inv.status === "accepted"
                            ? "sage"
                            : inv.status === "pending"
                              ? "brass"
                              : "terracotta"
                        }
                      >
                        {inv.status}
                      </Badge>
                      {inv.status === "pending" ? (
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={async () => {
                            await revokeInvitation(inv.id);
                            triggerRefresh();
                          }}
                        >
                          {tx("cancelInvitation")}
                        </Button>
                      ) : null}
                    </div>
                  </Card>
                ))}
              </div>
            ) : null}

            {/* TAB 3: CONFIDENTIAL IMMUTABLE REMOVAL HISTORY */}
            {tab === "removalHistory" ? (
              <div className="space-y-4">
                {removalHistory.map((rec) => (
                  <Card key={rec.id} className="border-terracotta/30">
                    <CardHeader className="pb-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="space-y-0.5">
                          <CardTitle className="flex items-center gap-2">
                            <ShieldAlert className="h-4 w-4 text-terracotta" aria-hidden="true" />
                            <span>
                              {rec.employee_full_name ?? rec.employee_profile_id}{" "}
                              {rec.employee_code ? `(${rec.employee_code})` : ""}
                            </span>
                          </CardTitle>
                          <CardDescription>
                            {tx("removedBy")} {rec.acting_user_name ?? rec.acting_user_id} ·{" "}
                            {new Date(rec.created_at).toLocaleString()}
                          </CardDescription>
                        </div>
                        <Badge variant="terracotta">{rec.reason_code}</Badge>
                      </div>
                    </CardHeader>
                    <CardContent className="space-y-3 text-xs">
                      <div className="rounded-xl border border-border bg-muted/40 p-3.5 text-sm text-foreground">
                        {rec.justification_text}
                      </div>
                      <div className="flex flex-wrap gap-3 font-mono text-muted-foreground">
                        <span>{tx("ref")} {rec.id.slice(0, 8)}…</span>
                        <span>{tx("sessionsClosed2")} {rec.revoked_sessions_count}</span>
                        <span>{tx("invitationsCancelled")} {rec.revoked_invitations_count}</span>
                      </div>
                    </CardContent>
                  </Card>
                ))}
              </div>
            ) : null}
          </>
        ) : null}
      </main>

      {/* ADD / EDIT EMPLOYEE MODAL (WITH ZONE, SCHEDULE & WHATSAPP ALERTS) */}
      {showAddModal ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-obsidian/65 p-4 backdrop-blur-xs overflow-y-auto"
          role="dialog"
          aria-modal="true"
        >
          <Card className="w-full max-w-xl max-h-[92vh] overflow-y-auto">
            <CardHeader className="flex-row items-center justify-between">
              <div>
                <CardTitle>
                  {editingEmp
                    ? tx("editAreaHours2", { v0: editingEmp.full_name })
                    : tx("addATeamMember")}
                </CardTitle>
                <CardDescription>
                  {tx("setTheJobWhatsappNumberService")}
                </CardDescription>
              </div>
              <Button variant="ghost" size="icon" onClick={() => setShowAddModal(false)}>
                <X className="h-4 w-4" aria-hidden="true" />
              </Button>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleSaveEmployee} className="space-y-4">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <Input
                    label={tx("employeeNumber")}
                    required
                    disabled={Boolean(editingEmp)}
                    value={empCode}
                    onChange={(e) => setEmpCode(e.target.value.toUpperCase())}
                    placeholder="EMP-001"
                  />
                  <Input
                    label={tx("fullName2")}
                    required
                    value={empName}
                    onChange={(e) => setEmpName(e.target.value)}
                    placeholder="Youssef Benali"
                  />
                </div>

                {/* Job Title + Quick Presets */}
                <div className="space-y-1.5">
                  <Input
                    label={tx("job")}
                    required
                    value={empTitle}
                    onChange={(e) => setEmpTitle(e.target.value)}
                    placeholder={tx("waiter")}
                  />
                  <div className="flex flex-wrap gap-1.5">
                    {ROLE_PRESETS.map((r) => (
                      <button
                        key={r}
                        type="button"
                        onClick={() => setEmpTitle(r)}
                        className={cn(
                          "rounded-full border px-2.5 py-0.5 text-[11px] font-medium cursor-pointer",
                          empTitle === r
                            ? "border-primary bg-primary/15 text-foreground"
                            : "border-border text-muted-foreground hover:border-brass/60"
                        )}
                      >
                        {r}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Zone Assignment + Quick Presets */}
                <div className="space-y-1.5">
                  <Input
                    label={tx("workAreaInTheCafe")}
                    required
                    value={empZone}
                    onChange={(e) => setEmpZone(e.target.value)}
                    placeholder={tx("mainRoomTerraceCounter")}
                  />
                  <div className="flex flex-wrap gap-1.5">
                    {ZONE_PRESETS.map((z) => (
                      <button
                        key={z}
                        type="button"
                        onClick={() => setEmpZone(z)}
                        className={cn(
                          "rounded-full border px-2.5 py-0.5 text-[11px] font-medium cursor-pointer",
                          empZone === z
                            ? "border-brass bg-brass/20 text-foreground"
                            : "border-border text-muted-foreground hover:border-brass/60"
                        )}
                      >
                        {presetText(tx, z)}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Work Hours & Days */}
                <div className="space-y-2.5 rounded-2xl border border-border bg-muted/25 p-3.5">
                  <p className="text-xs font-semibold text-foreground">
                    {tx("usualWorkingHoursUsedToSend")}
                  </p>
                  <div className="grid grid-cols-2 gap-3">
                    <Input
                      label={tx("shiftStart")}
                      type="time"
                      required
                      value={empWorkStart}
                      onChange={(e) => setEmpWorkStart(e.target.value)}
                    />
                    <Input
                      label={tx("shiftEnd")}
                      type="time"
                      required
                      value={empWorkEnd}
                      onChange={(e) => setEmpWorkEnd(e.target.value)}
                    />
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {WORK_DAYS.map((d) => {
                      const on = empWorkDays.includes(d.key);
                      return (
                        <button
                          key={d.key}
                          type="button"
                          onClick={() => toggleWorkDay(d.key)}
                          className={cn(
                            "rounded-lg border px-2.5 py-1 text-[11px] font-semibold cursor-pointer",
                            on
                              ? "border-primary bg-primary text-primary-foreground"
                              : "border-border bg-background text-muted-foreground"
                          )}
                        >
                          {d.label}
                        </button>
                      );
                    })}
                  </div>
                </div>

                {/* Telegram Contact + Bot Push + Auto Alert Toggle */}
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <Input
                    label={tx("whatsappPhoneEG2126")}
                    value={empPhone}
                    onChange={(e) => setEmpPhone(e.target.value)}
                    placeholder="+212 6 12 34 56 78"
                  />
                  <Input
                    label={tx("telegramUsernameOptional")}
                    value={empTelegramUser}
                    onChange={(e) => setEmpTelegramUser(e.target.value)}
                    placeholder="@serveur_ahmed"
                  />
                </div>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <Input
                    label={tx("telegramChatIdOptional")}
                    value={empTelegramChatId}
                    onChange={(e) => setEmpTelegramChatId(e.target.value)}
                    placeholder="123456789"
                  />
                  <Input
                    label={tx("emailOptional")}
                    type="email"
                    value={empEmail}
                    onChange={(e) => setEmpEmail(e.target.value)}
                  />
                </div>
                <p className="text-[11px] text-muted-foreground">
                  {tx("telegramChatIdHelper")}
                </p>

                <label className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-sage/40 bg-sage/8 p-3 text-xs">
                  <input
                    type="checkbox"
                    checked={empTelegramAlerts}
                    onChange={(e) => setEmpTelegramAlerts(e.target.checked)}
                    className="mt-0.5"
                  />
                  <span>
                    <strong className="text-foreground">
                      {tx("automaticallyGetLateOrderAiCamera")}
                    </strong>{" "}
                    {tx("duringWorkingHoursAndForThe")}
                  </span>
                </label>

                {branches.length > 0 ? (
                  <div className="flex flex-col gap-1.5">
                    <label className="text-xs font-medium">{tx("branch3")}</label>
                    <select
                      value={empBranchId}
                      onChange={(e) => setEmpBranchId(e.target.value)}
                      className="h-11 rounded-xl border border-border bg-background px-3 text-sm"
                    >
                      <option value="">{tx("allBranches3")}</option>
                      {branches.map((b) => (
                        <option key={b.id} value={b.id}>
                          {b.name} ({b.code})
                        </option>
                      ))}
                    </select>
                  </div>
                ) : null}

                <Button type="submit" variant="gold" disabled={submitting} className="w-full">
                  {submitting
                    ? tx("saving")
                    : editingEmp
                      ? tx("saveChanges")
                      : tx("addEmployee")}
                </Button>
              </form>
            </CardContent>
          </Card>
        </div>
      ) : null}

      {/* INVITE EMPLOYEE MODAL */}
      {showInviteModal ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-obsidian/60 p-4 backdrop-blur-xs"
          role="dialog"
          aria-modal="true"
        >
          <Card className="w-full max-w-lg">
            <CardHeader className="flex-row items-center justify-between">
              <CardTitle>{t("inviteBtn")}</CardTitle>
              <Button variant="ghost" size="icon" onClick={() => setShowInviteModal(false)}>
                <X className="h-4 w-4" aria-hidden="true" />
              </Button>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleCreateInvitation} className="space-y-3.5">
                <Input
                  label={tx("employeeEmail")}
                  type="email"
                  required
                  value={invEmail}
                  onChange={(e) => setInvEmail(e.target.value)}
                />
                <div className="flex flex-col gap-1.5">
                  <label className="text-xs font-medium">{tx("platformRole")}</label>
                  <select
                    value={invRoleSlug}
                    onChange={(e) => setInvRoleSlug(e.target.value)}
                    className="h-11 rounded-xl border border-border bg-background px-3 text-sm"
                  >
                    {roles.map((r) => (
                      <option key={r.slug} value={r.slug}>
                        {r.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="flex flex-col gap-1.5">
                  <label className="text-xs font-medium">{tx("linkToAnEmployeeRecord")}</label>
                  <select
                    value={invEmpId}
                    onChange={(e) => setInvEmpId(e.target.value)}
                    className="h-11 rounded-xl border border-border bg-background px-3 text-sm"
                  >
                    <option value="">{tx("none")}</option>
                    {employees
                      .filter((e) => e.employment_status !== "removed")
                      .map((e) => (
                        <option key={e.id} value={e.id}>
                          {e.full_name} ({e.employee_code})
                        </option>
                      ))}
                  </select>
                </div>
                <label className="flex items-center gap-2 text-xs">
                  <input
                    type="checkbox"
                    checked={invAllBranches}
                    onChange={(e) => setInvAllBranches(e.target.checked)}
                  />
                  <span>{tx("giveAccessToAllBranches")}</span>
                </label>
                <Button type="submit" variant="primary" disabled={submitting} className="w-full">
                  {t("inviteBtn")}
                </Button>
              </form>
            </CardContent>
          </Card>
        </div>
      ) : null}

      {/* MANDATORY-JUSTIFICATION REMOVE EMPLOYEE MODAL */}
      {removeTarget ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-obsidian/70 p-4 backdrop-blur-sm"
          role="dialog"
          aria-modal="true"
          aria-label={t("removeModal.title")}
        >
          <Card className="w-full max-w-xl border-terracotta/50 shadow-2xl">
            <CardHeader className="flex-row items-start justify-between gap-3">
              <div className="space-y-1">
                <CardTitle className="flex items-center gap-2 text-terracotta">
                  <AlertTriangle className="h-5 w-5" aria-hidden="true" />
                  <span>{t("removeModal.title")}</span>
                </CardTitle>
                <CardDescription>
                  {removeTarget.full_name} ({removeTarget.employee_code}) · {removeTarget.job_title}
                </CardDescription>
              </div>
              <Button variant="ghost" size="icon" onClick={() => setRemoveTarget(null)}>
                <X className="h-4 w-4" aria-hidden="true" />
              </Button>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleConfirmRemoval} className="space-y-4">
                <div className="rounded-xl border border-terracotta/35 bg-terracotta/10 p-3.5 text-xs leading-relaxed text-foreground">
                  {t("removeModal.warning")}
                </div>

                <div className="flex flex-col gap-1.5">
                  <label className="text-xs font-medium">{t("removeModal.reasonLabel")}</label>
                  <select
                    value={reasonCode}
                    onChange={(e) => setReasonCode(e.target.value as RemovalReasonCode)}
                    className="h-11 rounded-xl border border-border bg-background px-3 text-sm"
                  >
                    {REASON_CODES.map((code) => (
                      <option key={code} value={code}>
                        {t(`reasons.${code}`)}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="flex flex-col gap-1.5">
                  <label className="text-xs font-medium">
                    {t("removeModal.justificationLabel")}
                  </label>
                  <textarea
                    required
                    rows={4}
                    value={justification}
                    onChange={(e) => setJustification(e.target.value)}
                    placeholder={t("removeModal.justificationPlaceholder")}
                    className="w-full rounded-xl border border-border bg-background p-3 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-terracotta"
                  />
                  <span className="font-mono text-[11px] text-muted-foreground">
                    {trimmedJustification.length} {tx("n12Char")}
                  </span>
                </div>

                <Input
                  label={t("removeModal.reauthLabel")}
                  type="password"
                  required
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                />

                <label className="flex items-start gap-2.5 text-xs text-foreground cursor-pointer">
                  <input
                    type="checkbox"
                    required
                    checked={confirmed}
                    onChange={(e) => setConfirmed(e.target.checked)}
                    className="mt-0.5"
                  />
                  <span>{t("removeModal.confirmCheck")}</span>
                </label>

                <div className="flex items-center justify-end gap-2.5 pt-2 border-t border-border">
                  <Button
                    type="button"
                    variant="secondary"
                    onClick={() => setRemoveTarget(null)}
                  >
                    {t("removeModal.cancel")}
                  </Button>
                  <Button
                    type="submit"
                    variant="destructive"
                    disabled={submitting || !confirmed || !justificationLooksValid}
                  >
                    <Trash2 className="h-4 w-4" aria-hidden="true" />
                    <span>{t("removeModal.confirmSubmit")}</span>
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>
        </div>
      ) : null}
    </div>
  );
}
