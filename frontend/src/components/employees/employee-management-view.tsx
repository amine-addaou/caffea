"use client";

import * as React from "react";
import { useTranslations } from "next-intl";
import {
  AlertTriangle,
  ArrowLeft,
  Camera,
  Coffee,
  MailPlus,
  PauseCircle,
  PlayCircle,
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

type TabKey = "directory" | "invitations" | "removalHistory";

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

  const [bannerMsg, setBannerMsg] = React.useState<string | null>(null);
  const [errorMsg, setErrorMsg] = React.useState<string | null>(null);

  // Add Employee form state
  const [showAddModal, setShowAddModal] = React.useState(false);
  const [empCode, setEmpCode] = React.useState("");
  const [empName, setEmpName] = React.useState("");
  const [empTitle, setEmpTitle] = React.useState("");
  const [empDept, setEmpDept] = React.useState("");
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

  const handleCreateEmployee = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setBannerMsg(null);
    setSubmitting(true);
    try {
      await createEmployee({
        employee_code: empCode,
        full_name: empName,
        job_title: empTitle,
        department: empDept.trim() || undefined,
        email: empEmail.trim() || undefined,
        phone_number: empPhone.trim() || undefined,
        branch_id: empBranchId || null,
      });
      setShowAddModal(false);
      setEmpCode("");
      setEmpName("");
      setEmpTitle("");
      setEmpDept("");
      setEmpEmail("");
      setEmpPhone("");
      setBannerMsg("Employee profile created cleanly.");
      triggerRefresh();
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.detail : "Unable to create employee.");
    } finally {
      setSubmitting(false);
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
      setBannerMsg("Single-use signed invitation created and logged in audit trail.");
      triggerRefresh();
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.detail : "Unable to create invitation.");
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
        setBannerMsg(`${emp.full_name} reactivated.`);
      } else {
        await suspendEmployee(emp.id);
        setBannerMsg(`${emp.full_name} suspended and active org sessions revoked.`);
      }
      triggerRefresh();
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.detail : "Unable to update status.");
    }
  };

  const handlePhotoSelect = async (empId: string, file: File | undefined) => {
    if (!file) return;
    setErrorMsg(null);
    setBannerMsg(null);
    try {
      await uploadEmployeePhoto(empId, file);
      setBannerMsg("Private employee photo validated (magic bytes) and saved securely.");
      triggerRefresh();
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.detail : "Photo upload rejected.");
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
        `${res.message} (Sessions revoked: ${res.removal_record.revoked_sessions_count}, ` +
          `Invitations cancelled: ${res.removal_record.revoked_invitations_count})`
      );
      setRemoveTarget(null);
      setJustification("");
      setConfirmed(false);
      setConfirmPassword("");
      triggerRefresh();
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.detail : "Employee removal failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const trimmedJustification = justification.trim();
  const justificationLooksValid =
    trimmedJustification.length >= 12 &&
    trimmedJustification.split(/\s+/).filter(Boolean).length >= 2;

  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="sticky top-0 z-30 border-b border-border bg-card/85 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-5 sm:px-8">
          <div className="flex items-center gap-3">
            <Link
              href="/dashboard"
              className={cn(buttonVariants({ variant: "ghost", size: "sm" }))}
            >
              <ArrowLeft className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />
              <span>{tBrand("name")}</span>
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
          subtitle="Gérez vos collaborateurs, leurs rôles, leurs invitations et le journal d'accès en toute sérénité."
        />
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="space-y-2 max-w-2xl">
            <p className="text-sm text-muted-foreground">{t("subtitle")}</p>
          </div>

          {authMe?.active_organization_id ? (
            <div className="flex flex-wrap items-center gap-2.5">
              {perms.has("employees.create") ? (
                <Button variant="primary" onClick={() => setShowAddModal(true)}>
                  <UserPlus className="h-4 w-4" aria-hidden="true" />
                  <span>{t("addBtn")}</span>
                </Button>
              ) : null}
              {perms.has("employees.invite") ? (
                <Button variant="secondary" onClick={() => setShowInviteModal(true)}>
                  <MailPlus className="h-4 w-4" aria-hidden="true" />
                  <span>{t("inviteBtn")}</span>
                </Button>
              ) : null}
            </div>
          ) : null}
        </div>

        {!loading && !authMe ? (
          <Card className="p-8 text-center space-y-4">
            <Coffee className="mx-auto h-8 w-8 text-brass" aria-hidden="true" />
            <p className="text-sm text-muted-foreground">
              Sign in as an authorized owner or manager to manage employees and audit records.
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
          <div className="rounded-xl border border-sage/40 bg-sage/10 px-4 py-3 text-sm text-sage">
            {bannerMsg}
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
              Local Dev Single-Use Invitation Token (pass to /invitations/accept):
            </p>
            <p className="font-mono select-all text-primary">{lastDevToken}</p>
          </div>
        ) : null}

        {authMe?.active_organization_id ? (
          <>
            {/* Navigation Tabs */}
            <div className="flex flex-wrap gap-2 border-b border-border pb-3">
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

            {/* TAB 1: EMPLOYEE DIRECTORY */}
            {tab === "directory" ? (
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {employees.map((emp) => {
                  const isRemoved = emp.employment_status === "removed";
                  const isSuspended = emp.employment_status === "suspended";
                  return (
                    <Card key={emp.id} className={cn(isRemoved && "opacity-75")}>
                      <CardHeader className="pb-3">
                        <div className="flex items-start justify-between gap-3">
                          <div className="space-y-1">
                            <div className="flex items-center gap-2">
                              <CardTitle>{emp.full_name}</CardTitle>
                              <span className="font-mono text-xs text-muted-foreground">
                                {emp.employee_code}
                              </span>
                            </div>
                            <CardDescription>
                              {emp.job_title}
                              {emp.department ? ` · ${emp.department}` : ""}
                            </CardDescription>
                          </div>
                          <div className="flex flex-wrap gap-1.5 justify-end">
                            <Badge
                              variant={
                                isRemoved
                                  ? "terracotta"
                                  : isSuspended
                                    ? "brass"
                                    : "sage"
                              }
                            >
                              {emp.employment_status}
                            </Badge>
                            <Badge variant={emp.has_login_account ? "brass" : "default"}>
                              {emp.has_login_account
                                ? emp.role_name ?? t("hasLoginBadge")
                                : t("noLoginBadge")}
                            </Badge>
                          </div>
                        </div>
                      </CardHeader>
                      <CardContent className="space-y-4">
                        <div className="text-xs text-muted-foreground space-y-1">
                          {emp.email ? <p>{emp.email}</p> : null}
                          {emp.phone_number ? <p>{emp.phone_number}</p> : null}
                        </div>

                        {!isRemoved ? (
                          <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-border">
                            {perms.has("employees.update") ? (
                              <label className={cn(buttonVariants({ variant: "secondary", size: "sm" }))}>
                                <Camera className="h-3.5 w-3.5" aria-hidden="true" />
                                <span>{t("uploadPhoto")}</span>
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
                        {inv.role_name} · Expires {new Date(inv.expires_at).toLocaleString()}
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
                          Revoke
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
                            Removed by {rec.acting_user_name ?? rec.acting_user_id} ·{" "}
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
                        <span>Event: {rec.id.slice(0, 8)}…</span>
                        <span>
                          Membership: {rec.previous_membership_status ?? "none"} →{" "}
                          {rec.new_membership_status ?? "none"}
                        </span>
                        <span>Sessions revoked: {rec.revoked_sessions_count}</span>
                        <span>Invites cancelled: {rec.revoked_invitations_count}</span>
                        <span>Global user preserved: {String(rec.global_user_preserved)}</span>
                      </div>
                    </CardContent>
                  </Card>
                ))}
              </div>
            ) : null}
          </>
        ) : null}
      </main>

      {/* ADD EMPLOYEE MODAL */}
      {showAddModal ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-obsidian/60 p-4 backdrop-blur-xs"
          role="dialog"
          aria-modal="true"
        >
          <Card className="w-full max-w-lg">
            <CardHeader className="flex-row items-center justify-between">
              <CardTitle>{t("addBtn")}</CardTitle>
              <Button variant="ghost" size="icon" onClick={() => setShowAddModal(false)}>
                <X className="h-4 w-4" aria-hidden="true" />
              </Button>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleCreateEmployee} className="space-y-3.5">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <Input
                    label="Employee ID"
                    required
                    value={empCode}
                    onChange={(e) => setEmpCode(e.target.value.toUpperCase())}
                    placeholder="EMP-001"
                  />
                  <Input
                    label="Full name"
                    required
                    value={empName}
                    onChange={(e) => setEmpName(e.target.value)}
                    placeholder="Youssef Benali"
                  />
                </div>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <Input
                    label="Job title"
                    required
                    value={empTitle}
                    onChange={(e) => setEmpTitle(e.target.value)}
                    placeholder="Barista"
                  />
                  <Input
                    label="Department"
                    value={empDept}
                    onChange={(e) => setEmpDept(e.target.value)}
                    placeholder="Coffee Bar"
                  />
                </div>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <Input
                    label="Email (optional)"
                    type="email"
                    value={empEmail}
                    onChange={(e) => setEmpEmail(e.target.value)}
                  />
                  <Input
                    label="Phone (optional)"
                    value={empPhone}
                    onChange={(e) => setEmpPhone(e.target.value)}
                  />
                </div>
                {branches.length > 0 ? (
                  <div className="flex flex-col gap-1.5">
                    <label className="text-xs font-medium">Branch</label>
                    <select
                      value={empBranchId}
                      onChange={(e) => setEmpBranchId(e.target.value)}
                      className="h-11 rounded-xl border border-border bg-background px-3 text-sm"
                    >
                      <option value="">All / Unassigned</option>
                      {branches.map((b) => (
                        <option key={b.id} value={b.id}>
                          {b.name} ({b.code})
                        </option>
                      ))}
                    </select>
                  </div>
                ) : null}
                <Button type="submit" variant="primary" disabled={submitting} className="w-full">
                  {t("addBtn")}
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
                  label="Employee email"
                  type="email"
                  required
                  value={invEmail}
                  onChange={(e) => setInvEmail(e.target.value)}
                />
                <div className="flex flex-col gap-1.5">
                  <label className="text-xs font-medium">Role</label>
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
                  <label className="text-xs font-medium">Link to employee profile (optional)</label>
                  <select
                    value={invEmpId}
                    onChange={(e) => setInvEmpId(e.target.value)}
                    className="h-11 rounded-xl border border-border bg-background px-3 text-sm"
                  >
                    <option value="">None</option>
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
                  <span>Grant access to all branches</span>
                </label>
                <Button type="submit" variant="primary" disabled={submitting} className="w-full">
                  {t("inviteBtn")}
                </Button>
              </form>
            </CardContent>
          </Card>
        </div>
      ) : null}

      {/* MANDATORY-JUSTIFICATION REMOVE EMPLOYEE MODAL (Section 5.4) */}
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
                    {trimmedJustification.length} / 12+ chars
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
