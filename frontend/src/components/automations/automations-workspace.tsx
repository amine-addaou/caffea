"use client";

import * as React from "react";
import { useTranslations } from "next-intl";
import {
  AlertTriangle,
  Bell,
  CheckCircle2,
  FlaskConical,
  History,
  Pause,
  Play,
  Plus,
  RotateCcw,
  Workflow,
  XCircle,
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
  createWorkflow,
  decideWorkflowExecution,
  fetchAuthMe,
  fetchBranches,
  fetchNotificationPreferences,
  fetchNotifications,
  fetchWorkflowExecutions,
  fetchWorkflows,
  markNotificationRead,
  retryWorkflowExecution,
  triggerWorkflow,
  updateNotificationPreferences,
  updateWorkflowStatus,
  type AuthMeResponse,
  type BranchData,
  type NotificationData,
  type NotificationPreferenceData,
  type WorkflowData,
  type WorkflowExecutionData,
} from "@/lib/api";
import { cn } from "@/lib/utils";

type TabKey = "workflows" | "executions" | "notifications";

export function AutomationsWorkspace() {
  const t = useTranslations("automations");
  const tBrand = useTranslations("brand");

  const [tab, setTab] = React.useState<TabKey>("workflows");
  const [authMe, setAuthMe] = React.useState<AuthMeResponse | null>(null);
  const [branches, setBranches] = React.useState<BranchData[]>([]);
  const [workflows, setWorkflows] = React.useState<WorkflowData[]>([]);
  const [executions, setExecutions] = React.useState<WorkflowExecutionData[]>([]);
  const [notifications, setNotifications] = React.useState<NotificationData[]>([]);
  const [prefs, setPrefs] = React.useState<NotificationPreferenceData | null>(null);

  const [loading, setLoading] = React.useState(true);
  const [banner, setBanner] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [refreshTick, setRefreshTick] = React.useState(0);
  const [retryingId, setRetryingId] = React.useState<string | null>(null);
  const refresh = React.useCallback(() => setRefreshTick((n) => n + 1), []);

  // Create workflow form
  const [wfName, setWfName] = React.useState("");
  const [wfTrigger, setWfTrigger] = React.useState("low_inventory");
  const [wfAction, setWfAction] = React.useState("notify_owner");
  const [wfBranchId, setWfBranchId] = React.useState("");
  const [wfRequiresApproval, setWfRequiresApproval] = React.useState(false);
  const [wfWhatsApp, setWfWhatsApp] = React.useState(false);

  // Notification prefs form
  const [prefLang, setPrefLang] = React.useState<"fr" | "en" | "ar" | "ary">("fr");
  const [prefSeverity, setPrefSeverity] = React.useState<"info" | "warning" | "critical">("info");
  const [prefFreq, setPrefFreq] = React.useState<"realtime" | "hourly_digest" | "daily_digest">(
    "realtime"
  );
  const [prefQuietStart, setPrefQuietStart] = React.useState("");
  const [prefQuietEnd, setPrefQuietEnd] = React.useState("");
  const [prefOptOut, setPrefOptOut] = React.useState(false);
  const [prefWhatsApp, setPrefWhatsApp] = React.useState(false);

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
        const canAuto = me.permissions.includes("automation.manage");
        const [brList, notifList, prefData, wfList, execList] = await Promise.all([
          fetchBranches(controller.signal),
          fetchNotifications(controller.signal),
          fetchNotificationPreferences(controller.signal),
          canAuto ? fetchWorkflows(controller.signal) : Promise.resolve([]),
          canAuto ? fetchWorkflowExecutions(controller.signal) : Promise.resolve([]),
        ]);
        if (!active) return;
        setBranches(brList);
        setNotifications(notifList);
        setPrefs(prefData);
        setPrefLang(prefData.language);
        setPrefSeverity(prefData.min_severity);
        setPrefFreq(prefData.frequency);
        setPrefQuietStart(prefData.quiet_hours_start ?? "");
        setPrefQuietEnd(prefData.quiet_hours_end ?? "");
        setPrefOptOut(prefData.opted_out);
        setPrefWhatsApp(prefData.whatsapp_opted_in);
        setWorkflows(wfList);
        setExecutions(execList);
      } catch (err) {
        if (!active) return;
        setError(
          err instanceof ApiClientError
            ? err.detail
            : "Sign in to manage automations and notifications."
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

  const canManageAutomations = authMe?.permissions.includes("automation.manage") ?? false;
  let whatsAppTemplate: "daily_report" | "critical_stock" | "purchase_approval" | null = null;
  if (wfTrigger === "scheduled" && wfAction === "generate_report") {
    whatsAppTemplate = "daily_report";
  } else if (wfTrigger === "low_inventory" && wfAction === "notify_owner") {
    whatsAppTemplate = "critical_stock";
  } else if (
    wfTrigger === "low_inventory" &&
    (wfAction === "draft_purchase_order" || wfAction === "request_approval")
  ) {
    whatsAppTemplate = "purchase_approval";
  }

  const handleCreateWorkflow = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBanner(null);
    try {
      await createWorkflow({
        branch_id: wfBranchId || null,
        name: wfName.trim(),
        trigger_type: wfTrigger,
        action_type: wfAction,
        action_config: wfWhatsApp && whatsAppTemplate ? {
          channel: "whatsapp_business",
          whatsapp_template: whatsAppTemplate,
          category: whatsAppTemplate === "daily_report" ? "reports" : "inventory",
          severity: whatsAppTemplate === "critical_stock" ? "critical" : "info",
        } : undefined,
        requires_approval: wfRequiresApproval,
      });
      setWfName("");
      setWfWhatsApp(false);
      setBanner("Controlled automation workflow created.");
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Failed to create workflow.");
    }
  };

  const handleToggleStatus = async (wf: WorkflowData) => {
    setError(null);
    const next = wf.status === "active" ? "paused" : "active";
    try {
      await updateWorkflowStatus(wf.id, next);
      setBanner(`Workflow '${wf.name}' set to ${next}.`);
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Unable to update workflow.");
    }
  };

  const handleTrigger = async (wf: WorkflowData, mode: "live" | "dry_run") => {
    setError(null);
    setBanner(null);
    const nonce =
      typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
        ? crypto.randomUUID().slice(0, 12)
        : String(refreshTick + 1);
    const idemKey = `${mode}-${wf.id.slice(0, 8)}-${nonce}`;
    try {
      const ex = await triggerWorkflow(wf.id, {
        idempotency_key: idemKey,
        mode,
        trigger_payload: { severity: "warning" },
      });
      setBanner(`Execution ${ex.status} (idempotency: ${ex.idempotency_key}).`);
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Workflow trigger failed.");
    }
  };

  const handleDecision = async (execId: string, decision: "approve" | "reject") => {
    setError(null);
    try {
      const ex = await decideWorkflowExecution(execId, decision);
      setBanner(`Execution ${ex.status}.`);
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Decision failed.");
    }
  };

  const handleRetry = async (execution: WorkflowExecutionData) => {
    setRetryingId(execution.id);
    setError(null);
    setBanner(null);
    try {
      const updated = await retryWorkflowExecution(execution.id, execution.attempt_count);
      setExecutions((rows) => rows.map((row) => (row.id === updated.id ? updated : row)));
      if (updated.status === "completed") {
        setBanner(t("retrySucceeded"));
      } else {
        setError(t("retryFailed"));
      }
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : t("retryFailed"));
      refresh();
    } finally {
      setRetryingId(null);
    }
  };

  const handleSavePrefs = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await updateNotificationPreferences({
        language: prefLang,
        min_severity: prefSeverity,
        frequency: prefFreq,
        quiet_hours_start: prefQuietStart || null,
        quiet_hours_end: prefQuietEnd || null,
        opted_out: prefOptOut,
        whatsapp_opt_in: prefWhatsApp === prefs?.whatsapp_opted_in ? undefined : prefWhatsApp,
      });
      setBanner("Notification preferences saved.");
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Failed to save preferences.");
    }
  };

  const handleReadNotif = async (id: string) => {
    setError(null);
    try {
      await markNotificationRead(id);
      refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Failed to mark read.");
    }
  };

  const unreadCount = notifications.filter((n) => !n.is_read).length;
  const pendingApprovalCount = executions.filter((e) => e.status === "pending_approval").length;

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
              <Workflow className="h-5 w-5" aria-hidden="true" />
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
          <div className="flex items-center gap-2 rounded-xl border border-sage/40 bg-sage/10 px-4 py-3 text-sm">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-sage" aria-hidden="true" />
            <span>{banner}</span>
          </div>
        )}
        {error && (
          <div className="flex items-center gap-2 rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
            <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        <div className="flex flex-wrap gap-2 border-b border-border pb-3">
          {(
            [
              ["workflows", Workflow, workflows.length],
              ["executions", History, pendingApprovalCount],
              ["notifications", Bell, unreadCount],
            ] as const
          ).map(([key, Icon, count]) => (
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
              {count > 0 && <Badge variant="brass">{count}</Badge>}
            </button>
          ))}
        </div>

        {loading ? (
          <div className="h-48 animate-pulse rounded-2xl bg-muted/60" />
        ) : (
          <>
            {/* TAB 1: WORKFLOWS */}
            {tab === "workflows" && (
              <div className="grid gap-6 lg:grid-cols-3">
                <Card className="lg:col-span-2">
                  <CardHeader>
                    <CardTitle>Automation Workflows ({workflows.length})</CardTitle>
                    <CardDescription>
                      Procurement drafts automatically enforce human approval gates; retries use
                      unique idempotency keys.
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    {workflows.length === 0 ? (
                      <p className="text-sm text-muted-foreground">No workflows configured yet.</p>
                    ) : (
                      workflows.map((wf) => (
                        <div
                          key={wf.id}
                          className="space-y-2.5 rounded-xl border border-border p-4 text-sm"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div>
                              <span className="font-semibold">{wf.name}</span>
                              <p className="font-mono text-xs text-muted-foreground">
                                Trigger: {wf.trigger_type} → Action: {wf.action_type}
                              </p>
                            </div>
                            <div className="flex items-center gap-1.5">
                              <Badge variant={wf.status === "active" ? "sage" : "brass"}>
                                {wf.status}
                              </Badge>
                              {wf.requires_approval && (
                                <Badge variant="outline">Approval Gate</Badge>
                              )}
                            </div>
                          </div>
                          {canManageAutomations && (
                            <div className="flex flex-wrap gap-2">
                              <Button
                                size="sm"
                                variant="secondary"
                                onClick={() => void handleTrigger(wf, "dry_run")}
                              >
                                <FlaskConical className="h-3.5 w-3.5" aria-hidden="true" />
                                {t("dryRun")}
                              </Button>
                              <Button
                                size="sm"
                                disabled={wf.status !== "active"}
                                onClick={() => void handleTrigger(wf, "live")}
                              >
                                <Play className="h-3.5 w-3.5" aria-hidden="true" />
                                {t("runLive")}
                              </Button>
                              <Button
                                size="sm"
                                variant="ghost"
                                onClick={() => void handleToggleStatus(wf)}
                              >
                                <Pause className="h-3.5 w-3.5" aria-hidden="true" />
                                {wf.status === "active" ? "Pause" : "Resume"}
                              </Button>
                            </div>
                          )}
                        </div>
                      ))
                    )}
                  </CardContent>
                </Card>

                {canManageAutomations && (
                  <Card>
                    <CardHeader>
                      <CardTitle className="flex items-center gap-2">
                        <Plus className="h-4 w-4 text-brass" aria-hidden="true" />
                        New Workflow Rule
                      </CardTitle>
                    </CardHeader>
                    <CardContent>
                      <form onSubmit={handleCreateWorkflow} className="space-y-3">
                        <Input
                          placeholder="Workflow Name"
                          value={wfName}
                          onChange={(e) => setWfName(e.target.value)}
                          required
                        />
                        <select
                          aria-label="Trigger type"
                          value={wfTrigger}
                          onChange={(e) => {
                            setWfTrigger(e.target.value);
                            setWfWhatsApp(false);
                          }}
                          className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm"
                        >
                          <option value="low_inventory">Low Inventory</option>
                          <option value="scheduled">Scheduled Time</option>
                          <option value="new_reservation">New Reservation</option>
                          <option value="new_order">New Order</option>
                          <option value="maintenance_due">Maintenance Due</option>
                          <option value="unusual_activity">Unusual Activity</option>
                        </select>
                        <select
                          aria-label="Action type"
                          value={wfAction}
                          onChange={(e) => {
                            setWfAction(e.target.value);
                            setWfWhatsApp(false);
                          }}
                          className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm"
                        >
                          <option value="notify_owner">Notify Owner</option>
                          <option value="create_task">Create Operational Task</option>
                          <option value="generate_report">Generate Report Snapshot</option>
                          <option value="draft_purchase_order">
                            Draft Purchase Order (Approval Gate)
                          </option>
                          <option value="request_approval">Request Owner Approval</option>
                        </select>
                        {whatsAppTemplate && (
                          <label className="flex items-center gap-2 text-xs text-muted-foreground">
                            <input
                              type="checkbox"
                              checked={wfWhatsApp}
                              onChange={(e) => setWfWhatsApp(e.target.checked)}
                            />
                            {t(`whatsappTemplates.${whatsAppTemplate}`)}
                          </label>
                        )}
                        <select
                          aria-label="Scope branch"
                          value={wfBranchId}
                          onChange={(e) => setWfBranchId(e.target.value)}
                          className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm"
                        >
                          <option value="">All Branches</option>
                          {branches.map((b) => (
                            <option key={b.id} value={b.id}>
                              {b.name}
                            </option>
                          ))}
                        </select>
                        <label className="flex items-center gap-2 text-xs text-muted-foreground">
                          <input
                            type="checkbox"
                            checked={wfRequiresApproval}
                            onChange={(e) => setWfRequiresApproval(e.target.checked)}
                          />
                          Require Owner approval before side effect executes
                        </label>
                        <Button type="submit" className="w-full">
                          Create Workflow
                        </Button>
                      </form>
                    </CardContent>
                  </Card>
                )}
              </div>
            )}

            {/* TAB 2: EXECUTIONS & APPROVAL QUEUE */}
            {tab === "executions" && (
              <Card>
                <CardHeader>
                  <CardTitle>Execution History & Approval Queue ({executions.length})</CardTitle>
                </CardHeader>
                <CardContent className="space-y-3">
                  {executions.map((ex) => (
                    <div
                      key={ex.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border p-3.5 text-sm"
                    >
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <Badge
                            variant={
                              ex.status === "completed"
                                ? "sage"
                                : ex.status === "pending_approval"
                                  ? "brass"
                                  : ex.status === "rejected" || ex.status === "failed"
                                    ? "terracotta"
                                    : "outline"
                            }
                          >
                            {ex.status}
                          </Badge>
                          <Badge variant="outline">{ex.mode}</Badge>
                          <span className="font-mono text-xs text-muted-foreground">
                            key: {ex.idempotency_key}
                          </span>
                        </div>
                        <p className="mt-1 font-mono text-xs text-muted-foreground">
                          {ex.created_at.slice(0, 19).replace("T", " ")} UTC
                        </p>
                      </div>
                      {ex.status === "pending_approval" && canManageAutomations && (
                        <div className="flex gap-2">
                          <Button
                            size="sm"
                            onClick={() => void handleDecision(ex.id, "approve")}
                          >
                            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                            {t("approve")}
                          </Button>
                          <Button
                            size="sm"
                            variant="destructive"
                            onClick={() => void handleDecision(ex.id, "reject")}
                          >
                            <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                            {t("reject")}
                          </Button>
                        </div>
                      )}
                      {ex.status === "failed" && canManageAutomations && (
                        ex.retry_block_reason ? (
                          <p className="max-w-sm text-xs text-muted-foreground">
                            {t(`retryBlocked.${ex.retry_block_reason}`)}
                          </p>
                        ) : ex.retry_block_reason === null ? (
                          <Button
                            size="sm"
                            variant="secondary"
                            disabled={retryingId !== null}
                            onClick={() => void handleRetry(ex)}
                          >
                            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                            {retryingId === ex.id ? t("retrying") : t("retry")}
                          </Button>
                        ) : null
                      )}
                    </div>
                  ))}
                </CardContent>
              </Card>
            )}

            {/* TAB 3: NOTIFICATION INBOX & PREFERENCES */}
            {tab === "notifications" && (
              <div className="grid gap-6 lg:grid-cols-3">
                <Card className="lg:col-span-2">
                  <CardHeader>
                    <CardTitle>In-App Notification Inbox ({notifications.length})</CardTitle>
                    <CardDescription>
                      Strictly scoped to your account; confidential business alerts never leak to
                      unauthorized staff.
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-2.5">
                    {notifications.length === 0 ? (
                      <p className="text-sm text-muted-foreground">Inbox is clear.</p>
                    ) : (
                      notifications.map((n) => (
                        <div
                          key={n.id}
                          className={cn(
                            "flex flex-wrap items-start justify-between gap-2 rounded-xl border p-3.5 text-sm",
                            n.is_read ? "border-border opacity-75" : "border-brass/50 bg-brass/5"
                          )}
                        >
                          <div className="space-y-1">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <Badge
                                variant={
                                  n.severity === "critical"
                                    ? "terracotta"
                                    : n.severity === "warning"
                                      ? "brass"
                                      : "outline"
                                }
                              >
                                {n.severity}
                              </Badge>
                              <Badge variant="outline">{n.channel}</Badge>
                              <Badge variant="outline">{n.delivery_status}</Badge>
                              <span className="font-semibold">{n.title}</span>
                            </div>
                            <p className="whitespace-pre-line text-xs text-muted-foreground">{n.body}</p>
                          </div>
                          {!n.is_read && (
                            <Button
                              size="sm"
                              variant="ghost"
                              onClick={() => void handleReadNotif(n.id)}
                            >
                              Mark Read
                            </Button>
                          )}
                        </div>
                      ))
                    )}
                  </CardContent>
                </Card>

                {prefs && (
                  <Card>
                    <CardHeader>
                      <CardTitle>Delivery Preferences</CardTitle>
                    </CardHeader>
                    <CardContent>
                      <form onSubmit={handleSavePrefs} className="space-y-3">
                        <select
                          aria-label="Notification language"
                          value={prefLang}
                          onChange={(e) =>
                            setPrefLang(e.target.value as "fr" | "en" | "ar" | "ary")
                          }
                          className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm"
                        >
                          <option value="fr">Français</option>
                          <option value="en">English</option>
                          <option value="ar">العربية</option>
                          <option value="ary">الدارجة المغربية</option>
                        </select>
                        <select
                          aria-label="Minimum severity"
                          value={prefSeverity}
                          onChange={(e) =>
                            setPrefSeverity(e.target.value as "info" | "warning" | "critical")
                          }
                          className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm"
                        >
                          <option value="info">All (Info+)</option>
                          <option value="warning">Warnings & Critical</option>
                          <option value="critical">Critical Only</option>
                        </select>
                        <select
                          aria-label="Frequency"
                          value={prefFreq}
                          onChange={(e) =>
                            setPrefFreq(
                              e.target.value as "realtime" | "hourly_digest" | "daily_digest"
                            )
                          }
                          className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm"
                        >
                          <option value="realtime">Real-Time</option>
                          <option value="hourly_digest">Hourly Digest</option>
                          <option value="daily_digest">Daily Digest</option>
                        </select>
                        <div className="grid grid-cols-2 gap-2">
                          <Input
                            placeholder="Quiet start 22:00"
                            value={prefQuietStart}
                            onChange={(e) => setPrefQuietStart(e.target.value)}
                          />
                          <Input
                            placeholder="Quiet end 07:00"
                            value={prefQuietEnd}
                            onChange={(e) => setPrefQuietEnd(e.target.value)}
                          />
                        </div>
                        <label className="flex items-center gap-2 text-xs text-muted-foreground">
                          <input
                            type="checkbox"
                            checked={prefOptOut}
                            onChange={(e) => setPrefOptOut(e.target.checked)}
                          />
                          Opt out of non-critical notifications
                        </label>
                        <label className="flex items-center gap-2 text-xs text-muted-foreground">
                          <input
                            type="checkbox"
                            checked={prefWhatsApp}
                            onChange={(e) => setPrefWhatsApp(e.target.checked)}
                          />
                          {t("whatsappConsent")}
                        </label>
                        <Button type="submit" className="w-full">
                          Save Preferences
                        </Button>
                      </form>
                    </CardContent>
                  </Card>
                )}
              </div>
            )}
          </>
        )}
      </main>
    </div>
  );
}
