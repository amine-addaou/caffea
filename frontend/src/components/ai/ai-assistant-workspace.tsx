"use client";

import * as React from "react";
import { useLocale, useTranslations } from "next-intl";
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Cpu,
  MessageSquarePlus,
  Send,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { Link } from "@/i18n/navigation";
import { type AppLocale } from "@/i18n/routing";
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
  fetchAIAgents,
  fetchAIConversationDetail,
  fetchAIConversations,
  fetchAIUsageSummary,
  streamAIAssistant,
  type AIAgentCatalogData,
  type AIConversationSummaryData,
  type AIMessageData,
  type AIToolExecutionData,
  type AIUsageSummaryData,
} from "@/lib/api";
import { cn } from "@/lib/utils";

const QUICK_PROMPTS: Record<AppLocale, string[]> = {
  fr: [
    "Combien mon café a-t-il vendu cette semaine ?",
    "Quel stock est bas actuellement ?",
    "Quel fournisseur propose le meilleur prix ?",
    "Affiche la synthèse financière et les marges",
    "Quelles machines nécessitent une maintenance ?",
  ],
  en: [
    "How much did my café sell this week?",
    "What stock is running low right now?",
    "Which supplier has the best price?",
    "Show me the financial summary and gross margin",
    "Which equipment needs maintenance?",
  ],
  ar: [
    "كم بلغت مبيعات المقهى هذا الأسبوع؟",
    "ما هي الأصناف المنخفضة في المخزون؟",
    "أي مورد يقدم أفضل سعر حالياً؟",
    "أعرض لي الملخص المالي والهوامش",
    "ما هي المعدات التي تحتاج صيانة؟",
  ],
  ary: [
    "شحال بعنا هاد السيمانة؟",
    "شنو ناقص ف السطوك دابا؟",
    "شكون الفورنيسور اللي عندو أحسن ثمن؟",
    "عطيني الخلاصة المالية والربح",
    "واش كاينة شي ماكينة خاصها الصيانة؟",
  ],
};

export function AIAssistantWorkspace() {
  const t = useTranslations("aiAssistant");
  const tBrand = useTranslations("brand");
  const uiLocale = useLocale() as AppLocale;

  const [aiLocale, setAiLocale] = React.useState<AppLocale>(uiLocale);
  const [period, setPeriod] = React.useState<"today" | "7d" | "30d">("7d");
  const [preferredAgent, setPreferredAgent] = React.useState<string>("");

  const [agents, setAgents] = React.useState<AIAgentCatalogData[]>([]);
  const [conversations, setConversations] = React.useState<AIConversationSummaryData[]>([]);
  const [activeConvId, setActiveConvId] = React.useState<string | null>(null);
  const [messages, setMessages] = React.useState<AIMessageData[]>([]);
  const [latestTools, setLatestTools] = React.useState<AIToolExecutionData[]>([]);
  const [usage, setUsage] = React.useState<AIUsageSummaryData | null>(null);

  const [prompt, setPrompt] = React.useState("");
  const [pending, setPending] = React.useState<{ question: string; answer: string } | null>(null);
  const [loadingConversation, setLoadingConversation] = React.useState(false);
  const request = React.useRef<AbortController | null>(null);
  const pendingReply = React.useRef<HTMLDivElement>(null);
  const busy = pending !== null || loadingConversation;
  const [error, setError] = React.useState<string | null>(null);
  const [refreshTick, setRefreshTick] = React.useState(0);
  const refresh = React.useCallback(() => setRefreshTick((n) => n + 1), []);

  React.useEffect(() => () => request.current?.abort(), []);

  React.useEffect(() => {
    if (pending) pendingReply.current?.scrollIntoView({ block: "end", behavior: "instant" });
  }, [pending]);

  React.useEffect(() => {
    let active = true;
    const controller = new AbortController();
    async function loadBase() {
      try {
        const [agList, convList, usageData] = await Promise.all([
          fetchAIAgents(controller.signal),
          fetchAIConversations(controller.signal),
          fetchAIUsageSummary(controller.signal),
        ]);
        if (!active) return;
        setAgents(agList);
        setConversations(convList);
        setUsage(usageData);
      } catch (err) {
        if (!active) return;
        setError(
          err instanceof ApiClientError
            ? err.detail
            : "Sign in with AI Assistant permission to query live business intelligence."
        );
      }
    }
    void loadBase();
    return () => {
      active = false;
      controller.abort();
    };
  }, [refreshTick]);

  const handleSelectConversation = async (convId: string) => {
    setError(null);
    setLoadingConversation(true);
    try {
      const detail = await fetchAIConversationDetail(convId);
      setActiveConvId(convId);
      setMessages(detail.messages);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.detail : "Unable to load conversation.");
    } finally {
      setLoadingConversation(false);
    }
  };

  const handleAsk = async (textOverride?: string) => {
    const text = (textOverride ?? prompt).trim();
    if (text.length < 2 || request.current || loadingConversation) return;
    const controller = new AbortController();
    request.current = controller;
    setPending({ question: text, answer: "" });
    setError(null);
    try {
      const res = await streamAIAssistant(
        {
          message: text,
          conversation_id: activeConvId,
          preferred_agent: preferredAgent || null,
          response_locale: aiLocale,
          period_preset: period,
        },
        (delta) => setPending((current) => current && { ...current, answer: current.answer + delta }),
        controller.signal
      );
      setPrompt("");
      setLatestTools(res.tool_executions);
      refresh();
      const detail = await fetchAIConversationDetail(res.conversation_id, controller.signal);
      setActiveConvId(res.conversation_id);
      setMessages(detail.messages);
    } catch (err) {
      if (!controller.signal.aborted) {
        setError(err instanceof ApiClientError ? err.detail : "AI assistant request failed.");
      }
    } finally {
      request.current = null;
      setPending(null);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void handleAsk();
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
              <Sparkles className="h-5 w-5" aria-hidden="true" />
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

        {error && (
          <div className="flex items-center gap-2 rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
            <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        <div className="grid gap-6 lg:grid-cols-12">
          {/* Left rail: Conversations & Gateway Metering */}
          <div className="space-y-4 lg:col-span-3">
            <Button
              variant="secondary"
              disabled={busy}
              className="w-full justify-center"
              onClick={() => {
                setActiveConvId(null);
                setMessages([]);
                setLatestTools([]);
              }}
            >
              <MessageSquarePlus className="h-4 w-4" aria-hidden="true" />
              <span>{t("newChat")}</span>
            </Button>

            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">Conversations ({conversations.length})</CardTitle>
              </CardHeader>
              <CardContent className="space-y-1.5">
                {conversations.length === 0 ? (
                  <p className="text-xs text-muted-foreground">No conversations yet.</p>
                ) : (
                  conversations.map((c) => (
                    <button
                      key={c.id}
                      type="button"
                      disabled={busy}
                      onClick={() => void handleSelectConversation(c.id)}
                      className={cn(
                        "w-full cursor-pointer truncate rounded-xl border px-3 py-2 text-start text-xs transition-colors",
                        activeConvId === c.id
                          ? "border-primary bg-primary/10 font-semibold"
                          : "border-border hover:bg-muted/60"
                      )}
                    >
                      {c.title}
                    </button>
                  ))
                )}
              </CardContent>
            </Card>

            {usage && (
              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="flex items-center gap-2 text-sm">
                    <Cpu className="h-4 w-4 text-brass" aria-hidden="true" />
                    AI Gateway Metering
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-1.5 font-mono text-xs text-muted-foreground">
                  <p>
                    Provider: <span className="text-foreground">{usage.active_provider}</span>
                  </p>
                  <p>
                    Quota: {usage.monthly_request_count} / {usage.monthly_request_quota} req
                  </p>
                  <p>
                    Tokens: {usage.total_input_tokens} in · {usage.total_output_tokens} out
                  </p>
                  <p>Est. Cost: ${usage.total_estimated_cost_usd}</p>
                </CardContent>
              </Card>
            )}
          </div>

          {/* Center chat canvas */}
          <Card className="flex flex-col lg:col-span-6">
            <CardHeader className="border-b border-border pb-3">
              <div className="flex flex-wrap items-center gap-2">
                <select
                  aria-label="AI communication language"
                  value={aiLocale}
                  onChange={(e) => setAiLocale(e.target.value as AppLocale)}
                  className="h-9 rounded-xl border border-input bg-background px-2.5 text-xs"
                >
                  <option value="fr">AI: Français</option>
                  <option value="en">AI: English</option>
                  <option value="ar">AI: العربية</option>
                  <option value="ary">AI: الدارجة المغربية</option>
                </select>
                <select
                  aria-label="Analysis period"
                  value={period}
                  onChange={(e) => setPeriod(e.target.value as "today" | "7d" | "30d")}
                  className="h-9 rounded-xl border border-input bg-background px-2.5 text-xs"
                >
                  <option value="today">Today</option>
                  <option value="7d">Last 7 days</option>
                  <option value="30d">Last 30 days</option>
                </select>
                <select
                  aria-label="Specialized agent"
                  value={preferredAgent}
                  onChange={(e) => setPreferredAgent(e.target.value)}
                  className="h-9 flex-1 rounded-xl border border-input bg-background px-2.5 text-xs"
                >
                  <option value="">Auto-Route Agent</option>
                  {agents.map((ag) => (
                    <option key={ag.agent_name} value={ag.agent_name}>
                      {ag.agent_name}
                    </option>
                  ))}
                </select>
              </div>
            </CardHeader>

            <CardContent className="flex flex-1 flex-col justify-between gap-4 pt-4">
              <div className="max-h-[460px] space-y-3 overflow-y-auto pe-1">
                {messages.length === 0 && !pending ? (
                  <div className="space-y-3 py-6">
                    <p className="text-xs font-medium uppercase tracking-wider text-muted-foreground">
                      Suggested Questions ({aiLocale.toUpperCase()})
                    </p>
                    <div className="flex flex-wrap gap-2">
                      {QUICK_PROMPTS[aiLocale].map((q) => (
                        <button
                          key={q}
                          type="button"
                          disabled={busy}
                          onClick={() => void handleAsk(q)}
                          className="cursor-pointer rounded-xl border border-border bg-muted/40 px-3 py-2 text-start text-xs hover:border-brass/50 hover:bg-muted"
                        >
                          {q}
                        </button>
                      ))}
                    </div>
                  </div>
                ) : (
                  messages.map((m) => (
                    <div
                      key={m.id}
                      className={cn(
                        "rounded-2xl p-3.5 text-sm whitespace-pre-line",
                        m.role === "user"
                          ? "ms-8 bg-primary text-primary-foreground"
                          : "me-4 border border-border bg-card"
                      )}
                    >
                      {m.role === "assistant" && (
                        <div className="mb-2 flex flex-wrap items-center gap-1.5">
                          <Badge variant="brass">
                            <Bot className="me-1 h-3 w-3" aria-hidden="true" />
                            {m.agent_name}
                          </Badge>
                          <Badge variant="outline">{m.provider_used}</Badge>
                          {m.security_flags.length > 0 && (
                            <Badge variant="terracotta">
                              <ShieldAlert className="me-1 h-3 w-3" aria-hidden="true" />
                              Blocked
                            </Badge>
                          )}
                        </div>
                      )}
                      <p>{m.content}</p>
                      {m.suggested_actions.length > 0 && (
                        <div className="mt-3 space-y-2 border-t border-border/60 pt-2.5">
                          {m.suggested_actions.map((act, idx) => (
                            <div
                              key={idx}
                              className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-brass/10 p-2.5 text-xs"
                            >
                              <div>
                                <p className="font-semibold">{act.title}</p>
                                <p className="text-muted-foreground">{act.detail}</p>
                              </div>
                              <Link
                                href={
                                  act.target_route as
                                    | "/inventory"
                                    | "/operations"
                                    | "/equipment"
                                    | "/dashboard"
                                }
                                className={buttonVariants({ variant: "secondary", size: "sm" })}
                              >
                                {t("approvalGate")}
                              </Link>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  ))
                )}
                {pending && (
                  <div ref={pendingReply} className="space-y-3" aria-busy="true">
                    <p dir="auto" className="ms-8 rounded-2xl bg-primary p-3.5 text-sm text-primary-foreground">
                      {pending.question}
                    </p>
                    {pending.answer && (
                      <p dir="auto" className="me-4 whitespace-pre-line rounded-2xl border border-border bg-card p-3.5 text-sm">
                        {pending.answer}
                      </p>
                    )}
                  </div>
                )}
              </div>

              <form onSubmit={handleSubmit} className="flex gap-2 border-t border-border pt-3">
                <Input
                  placeholder={t("placeholder")}
                  value={prompt}
                  onChange={(e) => setPrompt(e.target.value)}
                  disabled={busy}
                  required
                />
                <Button type="submit" disabled={busy}>
                  <Send className="h-4 w-4" aria-hidden="true" />
                  <span className="hidden sm:inline">{t("send")}</span>
                </Button>
              </form>
            </CardContent>
          </Card>

          {/* Right rail: Tool Audit Trail & RBAC Transparency */}
          <Card className="lg:col-span-3">
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-sm">
                <ShieldCheck className="h-4 w-4 text-sage" aria-hidden="true" />
                Verified Query History
              </CardTitle>
              <CardDescription className="text-xs">
                Every request respects your access level and is saved in your protected activity log.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-2.5">
              {(latestTools.length > 0
                ? latestTools
                : (usage?.recent_tool_executions ?? []).slice(0, 8)
              ).map((tl) => (
                <div key={tl.id} className="rounded-xl border border-border p-2.5 text-xs">
                  <div className="flex items-center justify-between gap-1">
                    <span className="font-mono font-semibold">{tl.tool_name}</span>
                    <Badge variant={tl.authorized ? "sage" : "terracotta"}>
                      {tl.authorized ? (
                        <CheckCircle2 className="me-1 h-3 w-3" aria-hidden="true" />
                      ) : (
                        <ShieldAlert className="me-1 h-3 w-3" aria-hidden="true" />
                      )}
                      {tl.authorized ? "OK" : "DENIED"}
                    </Badge>
                  </div>
                  <p className="mt-1 font-mono text-[11px] text-muted-foreground">
                    {tl.agent_name} · {tl.required_permission} · {tl.latency_ms}ms
                  </p>
                </div>
              ))}
            </CardContent>
          </Card>
        </div>
      </main>
    </div>
  );
}
