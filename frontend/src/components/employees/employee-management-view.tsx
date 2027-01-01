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
  ApiClientError,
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
  { key: "mon", label: "Lun" },
  { key: "tue", label: "Mar" },
  { key: "wed", label: "Mer" },
  { key: "thu", label: "Jeu" },
  { key: "fri", label: "Ven" },
  { key: "sat", label: "Sam" },
  { key: "sun", label: "Dim" },
] as const;

type TabKey = "directory" | "invitations" | "removalHistory";

function readScheduleField(emp: EmployeeData): {
  assignedZone: string;
  workStart: string;
  workEnd: string;
  workDays: string[];
  whatsappEnabled: boolean;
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
    whatsappEnabled: s.whatsapp_alerts_enabled !== false,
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
  const [whatsappTestUrl, setWhatsappTestUrl] = React.useState<string | null>(null);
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
  const [empWhatsappAlerts, setEmpWhatsappAlerts] = React.useState(true);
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
    setEmpWhatsappAlerts(true);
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
    setEmpWhatsappAlerts(sched.whatsappEnabled);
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
    setWhatsappTestUrl(null);
    setSubmitting(true);
    const schedulePayload = {
      assigned_zone: empZone.trim() || "Salle Principale",
      work_start: empWorkStart,
      work_end: empWorkEnd,
      work_days: empWorkDays,
      whatsapp_alerts_enabled: empWhatsappAlerts,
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
          `Affectation et horaires de ${empName.trim()} mis à jour (${empZone} · ${empWorkStart}–${empWorkEnd}).`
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
          `${empName.trim()} ajouté(e) sur la zone « ${empZone} » (${empWorkStart}–${empWorkEnd}) avec routage WhatsApp prêt.`
        );
      }
      setShowAddModal(false);
      setEditingEmp(null);
      triggerRefresh();
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.detail : "Impossible d'enregistrer l'employé.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleTestWhatsappAlert = async (emp: EmployeeData) => {
    const sched = readScheduleField(emp);
    setErrorMsg(null);
    setBannerMsg(null);
    setWhatsappTestUrl(null);
    try {
      const res = await dispatchVisionDelayAlert({
        table_number: sched.assignedZone,
        wait_minutes: 10,
        server_name: emp.full_name,
        server_phone: emp.phone_number ?? null,
        custom_note: `Test d'alerte automatique CAFFÉA (${sched.assignedZone} · ${sched.workStart}-${sched.workEnd}).`,
      });
      setWhatsappTestUrl(res.whatsapp_url);
      setBannerMsg(
        res.whatsapp_api_sent
          ? `Alerte WhatsApp envoyée directement à ${emp.full_name} (${emp.phone_number}) !`
          : `Alerte enregistrée pour ${emp.full_name}. Cliquez sur « Ouvrir WhatsApp » pour envoyer le test.`
      );
    } catch (err) {
      setErrorMsg(
        err instanceof ApiClientError ? err.detail : "Impossible de tester l'alerte WhatsApp."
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
      setBannerMsg("Invitation sécurisée à usage unique créée et envoyée.");
      triggerRefresh();
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.detail : "Impossible de créer l'invitation.");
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
        setBannerMsg(`${emp.full_name} réactivé(e).`);
      } else {
        await suspendEmployee(emp.id);
        setBannerMsg(`${emp.full_name} suspendu(e) et sessions révoquées.`);
      }
      triggerRefresh();
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.detail : "Mise à jour impossible.");
    }
  };

  const handlePhotoSelect = async (empId: string, file: File | undefined) => {
    if (!file) return;
    setErrorMsg(null);
    setBannerMsg(null);
    try {
      await uploadEmployeePhoto(empId, file);
      setBannerMsg("Photo employé validée et enregistrée en privé.");
      triggerRefresh();
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.detail : "Téléversement photo refusé.");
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
        `${res.message} (Sessions révoquées : ${res.removal_record.revoked_sessions_count})`
      );
      setRemoveTarget(null);
      setJustification("");
      setConfirmed(false);
      setConfirmPassword("");
      triggerRefresh();
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.detail : "Retrait employé refusé.");
    } finally {
      setSubmitting(false);
    }
  };

  const trimmedJustification = justification.trim();
  const justificationLooksValid =
    trimmedJustification.length >= 12 &&
    trimmedJustification.split(/\s+/).filter(Boolean).length >= 2;

  const activeEmps = employees.filter((e) => e.employment_status === "active");
  const whatsappReadyCount = activeEmps.filter((e) => {
    const s = readScheduleField(e);
    return Boolean(e.phone_number?.trim()) && s.whatsappEnabled;
  }).length;

  const filteredEmployees = employees.filter((emp) => {
    const sched = readScheduleField(emp);
    if (zoneFilter !== "all" && sched.assignedZone.toLowerCase() !== zoneFilter.toLowerCase()) {
      return false;
    }
    const q = searchQuery.trim().toLowerCase();
    if (!q) return true;
    return [emp.full_name, emp.employee_code, emp.job_title, sched.assignedZone, emp.phone_number ?? ""]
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
              <span>Shifts &amp; Pointages</span>
            </Link>
            <Link
              href="/operations?tab=tablesQr"
              className={cn(buttonVariants({ variant: "secondary", size: "sm" }))}
            >
              <MapPin className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Zones &amp; Tables</span>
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
          subtitle="Affectez chaque serveur ou barista à sa zone, définissez ses horaires et son numéro WhatsApp pour recevoir automatiquement les alertes caméras & retards commandes."
        />

        {/* Quick Team Summary & Actions */}
        {authMe?.active_organization_id ? (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Card className="p-4">
              <p className="text-[11px] uppercase tracking-wider text-muted-foreground">
                Équipe active
              </p>
              <p className="mt-1 font-mono text-2xl font-bold text-foreground">
                {activeEmps.length}
              </p>
            </Card>
            <Card className="p-4">
              <p className="text-[11px] uppercase tracking-wider text-muted-foreground">
                Alertes WhatsApp prêtes
              </p>
              <p className="mt-1 font-mono text-2xl font-bold text-sage">
                {whatsappReadyCount}
              </p>
            </Card>
            <Card className="p-4">
              <p className="text-[11px] uppercase tracking-wider text-muted-foreground">
                Invitations en attente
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
              Connectez-vous en tant que responsable pour gérer votre équipe.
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
            {whatsappTestUrl ? (
              <a
                href={whatsappTestUrl}
                target="_blank"
                rel="noopener noreferrer"
                className={cn(buttonVariants({ variant: "primary", size: "sm" }))}
              >
                <MessageCircle className="h-3.5 w-3.5" />
                <span>Ouvrir WhatsApp</span>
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
              Code d&apos;invitation (à transmettre à l&apos;employé sur /invitations/accept) :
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
                      placeholder="Rechercher un employé..."
                      className="h-9 rounded-full border border-border bg-card pl-8 pr-3 text-xs outline-none focus:border-brass"
                    />
                  </div>
                  <select
                    aria-label="Filtrer par zone"
                    value={zoneFilter}
                    onChange={(e) => setZoneFilter(e.target.value)}
                    className="h-9 rounded-full border border-border bg-card px-3 text-xs"
                  >
                    <option value="all">Toutes les zones</option>
                    {ZONE_PRESETS.map((z) => (
                      <option key={z} value={z}>
                        {z}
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
                  const hasWhatsapp = Boolean(emp.phone_number?.trim()) && sched.whatsappEnabled;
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
                                {onDutyNow ? "En service" : "Hors horaire"}
                              </Badge>
                            ) : (
                              <Badge variant={isRemoved ? "terracotta" : "brass"}>
                                {isRemoved ? "Retiré" : "Suspendu"}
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
                              Zone : <strong className="text-foreground">{sched.assignedZone}</strong>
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
                              {emp.phone_number || "Aucun numéro WhatsApp renseigné"}
                            </span>
                            {hasWhatsapp ? (
                              <Badge variant="sage" className="ms-auto">
                                <BellRing className="h-2.5 w-2.5" />
                                Alertes WhatsApp
                              </Badge>
                            ) : (
                              <Badge variant="outline" className="ms-auto">
                                WhatsApp inactif
                              </Badge>
                            )}
                          </div>
                        </div>

                        {emp.email ? (
                          <p className="text-xs text-muted-foreground">E-mail : {emp.email}</p>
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
                                <span>Modifier zone &amp; horaire</span>
                              </Button>
                            ) : null}

                            {hasWhatsapp && perms.has("vision.manage") ? (
                              <Button
                                size="sm"
                                variant="secondary"
                                onClick={() => void handleTestWhatsappAlert(emp)}
                              >
                                <MessageCircle className="h-3.5 w-3.5" aria-hidden="true" />
                                <span>Tester WhatsApp</span>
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
                                <span>Photo</span>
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
                        {inv.role_name} · Expire le {new Date(inv.expires_at).toLocaleString()}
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
                          Révoquer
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
                            Retiré par {rec.acting_user_name ?? rec.acting_user_id} ·{" "}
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
                        <span>Réf : {rec.id.slice(0, 8)}…</span>
                        <span>Sessions révoquées : {rec.revoked_sessions_count}</span>
                        <span>Invitations annulées : {rec.revoked_invitations_count}</span>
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
                    ? `Modifier ${editingEmp.full_name} (Zone & Horaire)`
                    : "Ajouter un membre d'équipe"}
                </CardTitle>
                <CardDescription>
                  Définissez son poste, son numéro WhatsApp, sa zone de service et ses horaires
                  (modifiables à tout moment).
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
                    label="Matricule"
                    required
                    disabled={Boolean(editingEmp)}
                    value={empCode}
                    onChange={(e) => setEmpCode(e.target.value.toUpperCase())}
                    placeholder="EMP-001"
                  />
                  <Input
                    label="Nom complet"
                    required
                    value={empName}
                    onChange={(e) => setEmpName(e.target.value)}
                    placeholder="Youssef Benali"
                  />
                </div>

                {/* Job Title + Quick Presets */}
                <div className="space-y-1.5">
                  <Input
                    label="Poste / Fonction"
                    required
                    value={empTitle}
                    onChange={(e) => setEmpTitle(e.target.value)}
                    placeholder="Serveur"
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
                    label="Zone d'occupation dans le café"
                    required
                    value={empZone}
                    onChange={(e) => setEmpZone(e.target.value)}
                    placeholder="Salle Principale / Terrasse / Comptoir"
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
                        {z}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Work Hours & Days */}
                <div className="space-y-2.5 rounded-2xl border border-border bg-muted/25 p-3.5">
                  <p className="text-xs font-semibold text-foreground">
                    Horaire de travail habituel (utilisé pour le routage automatique des alertes)
                  </p>
                  <div className="grid grid-cols-2 gap-3">
                    <Input
                      label="Début de service"
                      type="time"
                      required
                      value={empWorkStart}
                      onChange={(e) => setEmpWorkStart(e.target.value)}
                    />
                    <Input
                      label="Fin de service"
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

                {/* WhatsApp Phone + Auto Alert Toggle */}
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <Input
                    label="Téléphone WhatsApp (ex. +212 6...)"
                    value={empPhone}
                    onChange={(e) => setEmpPhone(e.target.value)}
                    placeholder="+212 6 12 34 56 78"
                  />
                  <Input
                    label="E-mail (optionnel)"
                    type="email"
                    value={empEmail}
                    onChange={(e) => setEmpEmail(e.target.value)}
                  />
                </div>

                <label className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-sage/40 bg-sage/8 p-3 text-xs">
                  <input
                    type="checkbox"
                    checked={empWhatsappAlerts}
                    onChange={(e) => setEmpWhatsappAlerts(e.target.checked)}
                    className="mt-0.5"
                  />
                  <span>
                    <strong className="text-foreground">
                      Recevoir automatiquement les alertes de commandes &amp; de salle sur WhatsApp
                    </strong>{" "}
                    pendant ses horaires et sur sa zone d&apos;affectation.
                  </span>
                </label>

                {branches.length > 0 ? (
                  <div className="flex flex-col gap-1.5">
                    <label className="text-xs font-medium">Établissement / Branche</label>
                    <select
                      value={empBranchId}
                      onChange={(e) => setEmpBranchId(e.target.value)}
                      className="h-11 rounded-xl border border-border bg-background px-3 text-sm"
                    >
                      <option value="">Toutes les branches</option>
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
                    ? "Enregistrement..."
                    : editingEmp
                      ? "Enregistrer les modifications"
                      : "Ajouter l'employé"}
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
                  label="Adresse e-mail de l'employé"
                  type="email"
                  required
                  value={invEmail}
                  onChange={(e) => setInvEmail(e.target.value)}
                />
                <div className="flex flex-col gap-1.5">
                  <label className="text-xs font-medium">Rôle plateforme</label>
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
                  <label className="text-xs font-medium">Relier à une fiche employé</label>
                  <select
                    value={invEmpId}
                    onChange={(e) => setInvEmpId(e.target.value)}
                    className="h-11 rounded-xl border border-border bg-background px-3 text-sm"
                  >
                    <option value="">Aucune</option>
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
                  <span>Donner accès à toutes les branches</span>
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
                    {trimmedJustification.length} / 12+ car.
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
