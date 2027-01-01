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
  createTelegramLink,
  createWorkflow,
  decideWorkflowExecution,
  deleteTelegramLink,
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
import { apiErrorText } from "@/lib/ui-text";
import { cn } from "@/lib/utils";

type TabKey = "workflows" | "executions" | "notifications";

export function AutomationsWorkspace() {
  const tx = useTranslations("ui");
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
  const [telegramLink, setTelegramLink] = React.useState<string | null>(null);
  const [telegramBusy, setTelegramBusy] = React.useState(false);
  const [telegramError, setTelegramError] = React.useState(false);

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
        setWorkflows(wfList);
        setExecutions(execList);
      } catch (err) {
        if (!active) return;
        setError(
          apiErrorText(err, tx, tx("signInToManageAutomationsAnd"))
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
  }, [refreshTick, tx]);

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
          channel: "telegram",
          telegram_template: whatsAppTemplate,
          category: whatsAppTemplate === "daily_report" ? "reports" : "inventory",
          severity: whatsAppTemplate === "critical_stock" ? "critical" : "info",
        } : undefined,
        requires_approval: wfRequiresApproval,
      });
      setWfName("");
      setWfWhatsApp(false);
      setBanner(tx("controlledAutomationWorkflowCreated"));
      refresh();
    } catch (err) {
      setError(apiErrorText(err, tx, tx("failedToCreateWorkflow")));
    }
  };

  const handleToggleStatus = async (wf: WorkflowData) => {
    setError(null);
    const next = wf.status === "active" ? "paused" : "active";
    try {
      await updateWorkflowStatus(wf.id, next);
      setBanner(tx("workflowSetTo", { v0: wf.name, v1: next }));
      refresh();
    } catch (err) {
      setError(apiErrorText(err, tx, tx("unableToUpdateWorkflow")));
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
      setBanner(tx("executionIdempotency", { v0: ex.status, v1: ex.idempotency_key }));
      refresh();
    } catch (err) {
      setError(apiErrorText(err, tx, tx("workflowTriggerFailed")));
    }
  };

  const handleDecision = async (execId: string, decision: "approve" | "reject") => {
    setError(null);
    try {
      const ex = await decideWorkflowExecution(execId, decision);
      setBanner(tx("execution", { v0: ex.status }));
      refresh();
    } catch (err) {
      setError(apiErrorText(err, tx, tx("decisionFailed")));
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
      setError(apiErrorText(err, tx, t("retryFailed")));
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
      });
      setBanner(tx("notificationPreferencesSaved"));
      refresh();
    } catch (err) {
      setError(apiErrorText(err, tx, tx("failedToSavePreferences")));
    }
  };

  const handleReadNotif = async (id: string) => {
    setError(null);
    try {
      await markNotificationRead(id);
      refresh();
    } catch (err) {
      setError(apiErrorText(err, tx, tx("failedToMarkRead")));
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
              {tx("dashboard")}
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
                    <CardTitle>{tx("automationWorkflows")}{workflows.length})</CardTitle>
                    <CardDescription>
                      {tx("procurementDraftsAutomaticallyEnforceHumanApproval")}
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    {workflows.length === 0 ? (
                      <p className="text-sm text-muted-foreground">{tx("noWorkflowsConfiguredYet")}</p>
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
                                {tx("trigger")} {wf.trigger_type} {tx("action")} {wf.action_type}
                              </p>
                            </div>
                            <div className="flex items-center gap-1.5">
                              <Badge variant={wf.status === "active" ? "sage" : "brass"}>
                                {wf.status}
                              </Badge>
                              {wf.requires_approval && (
                                <Badge variant="outline">{tx("approvalGate")}</Badge>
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
                                {wf.status === "active" ? tx("pause") : tx("resume")}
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
                        {tx("newWorkflowRule")}
                      </CardTitle>
                    </CardHeader>
                    <CardContent>
                      <form onSubmit={handleCreateWorkflow} className="space-y-3">
                        <Input
                          placeholder={tx("workflowName")}
                          value={wfName}
                          onChange={(e) => setWfName(e.target.value)}
                          required
                        />
                        <select
                          aria-label={tx("triggerType")}
                          value={wfTrigger}
                          onChange={(e) => {
                            setWfTrigger(e.target.value);
                            setWfWhatsApp(false);
                          }}
                          className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm"
                        >
                          <option value="low_inventory">{tx("lowInventory")}</option>
                          <option value="scheduled">{tx("scheduledTime")}</option>
                          <option value="new_reservation">{tx("newReservation")}</option>
                          <option value="new_order">{tx("newOrder")}</option>
                          <option value="maintenance_due">{tx("maintenanceDue")}</option>
                          <option value="unusual_activity">{tx("unusualActivity")}</option>
                        </select>
                        <select
                          aria-label={tx("actionType")}
                          value={wfAction}
                          onChange={(e) => {
                            setWfAction(e.target.value);
                            setWfWhatsApp(false);
                          }}
                          className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm"
                        >
                          <option value="notify_owner">{tx("notifyOwner")}</option>
                          <option value="create_task">{tx("createOperationalTask")}</option>
                          <option value="generate_report">{tx("generateReportSnapshot")}</option>
                          <option value="draft_purchase_order">
                            {tx("draftPurchaseOrderApprovalGate")}
                          </option>
                          <option value="request_approval">{tx("requestOwnerApproval")}</option>
                        </select>
                        {whatsAppTemplate && (
                          <label className="flex items-center gap-2 text-xs text-muted-foreground">
                            <input
                              type="checkbox"
                              checked={wfWhatsApp}
                              onChange={(e) => setWfWhatsApp(e.target.checked)}
                            />
                            {t(`telegramTemplates.${whatsAppTemplate}`)}
                          </label>
                        )}
                        <select
                          aria-label={tx("scopeBranch")}
                          value={wfBranchId}
                          onChange={(e) => setWfBranchId(e.target.value)}
                          className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm"
                        >
                          <option value="">{tx("allBranches2")}</option>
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
                          {tx("requireOwnerApprovalBeforeSideEffect")}
                        </label>
                        <Button type="submit" className="w-full">
                          {tx("createWorkflow")}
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
                  <CardTitle>{tx("executionHistoryApprovalQueue")}{executions.length})</CardTitle>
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
                            {tx("key")} {ex.idempotency_key}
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
                    <CardTitle>{tx("inAppNotificationInbox")}{notifications.length})</CardTitle>
                    <CardDescription>
                      {tx("strictlyScopedToYourAccountConfidential")}
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-2.5">
                    {notifications.length === 0 ? (
                      <p className="text-sm text-muted-foreground">{tx("inboxIsClear")}</p>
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
                              {tx("markRead")}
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
                      <CardTitle>{tx("deliveryPreferences")}</CardTitle>
                    </CardHeader>
                    <CardContent>
                      <form onSubmit={handleSavePrefs} className="space-y-3">
                        <select
                          aria-label={tx("notificationLanguage")}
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
                          aria-label={tx("minimumSeverity")}
                          value={prefSeverity}
                          onChange={(e) =>
                            setPrefSeverity(e.target.value as "info" | "warning" | "critical")
                          }
                          className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm"
                        >
                          <option value="info">{tx("allInfo")}</option>
                          <option value="warning">{tx("warningsCritical")}</option>
                          <option value="critical">{tx("criticalOnly")}</option>
                        </select>
                        <select
                          aria-label={tx("frequency")}
                          value={prefFreq}
                          onChange={(e) =>
                            setPrefFreq(
                              e.target.value as "realtime" | "hourly_digest" | "daily_digest"
                            )
                          }
                          className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm"
                        >
                          <option value="realtime">{tx("realTime")}</option>
                          <option value="hourly_digest">{tx("hourlyDigest")}</option>
                          <option value="daily_digest">{tx("dailyDigest")}</option>
                        </select>
                        <div className="grid grid-cols-2 gap-2">
                          <Input
                            placeholder={tx("quietStart2200")}
                            value={prefQuietStart}
                            onChange={(e) => setPrefQuietStart(e.target.value)}
                          />
                          <Input
                            placeholder={tx("quietEnd0700")}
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
                          {tx("optOutOfNonCriticalNotifications")}
                        </label>
                        <div className="space-y-2 text-xs text-muted-foreground">
                          <p>{t(prefs?.telegram_linked ? "telegramLinked" : "telegramConsent")}</p>
                          <Button
                            type="button"
                            variant="secondary"
                            disabled={telegramBusy}
                            onClick={async () => {
                              setTelegramBusy(true);
                              setTelegramError(false);
                              try {
                                if (prefs?.telegram_linked) {
                                  await deleteTelegramLink();
                                  setTelegramLink(null);
                                  setPrefs(await fetchNotificationPreferences());
                                } else {
                                  setTelegramLink((await createTelegramLink()).url);
                                }
                              } catch {
                                setTelegramError(true);
                              } finally {
                                setTelegramBusy(false);
                              }
                            }}
                          >
                            {t(prefs?.telegram_linked ? "telegramUnlink" : "telegramLink")}
                          </Button>
                          {telegramLink && !prefs?.telegram_linked && (
                            <div className="flex items-center gap-2">
                              <a href={telegramLink} target="_blank" rel="noopener noreferrer">
                                {t("telegramOpen")}
                              </a>
                              <Button
                                type="button"
                                variant="secondary"
                                disabled={telegramBusy}
                                onClick={async () => {
                                  try {
                                    setTelegramError(false);
                                    setPrefs(await fetchNotificationPreferences());
                                  } catch {
                                    setTelegramError(true);
                                  }
                                }}
                              >
                                {t("telegramRefresh")}
                              </Button>
                            </div>
                          )}
                          {telegramError && <p role="alert">{t("telegramError")}</p>}
                        </div>
                        <Button type="submit" className="w-full">
                          {tx("savePreferences")}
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
