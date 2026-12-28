"use client";

import * as React from "react";
import { useLocale } from "next-intl";
import { Send, Square, X, Plus } from "lucide-react";
import { Link, usePathname } from "@/i18n/navigation";
import type { AppLocale } from "@/i18n/routing";
import { Button } from "@/components/ui/button";
import { ApiClientError, fetchAuthMe, streamAIAssistant } from "@/lib/api";

const PAGES = [
  "dashboard",
  "analytics",
  "inventory",
  "operations",
  "workforce",
  "employees",
  "equipment",
  "customers",
  "automations",
  "billing",
  "profile",
  "vision",
  "supplier-portal",
  "assistant",
  "onboarding",
] as const;
type Page = (typeof PAGES)[number];

function HappyCoffeeCup() {
  return (
    <span aria-hidden="true" className="relative inline-block h-8 w-9 shrink-0 text-current">
      <span className="absolute top-0 left-3 h-2 w-0.5 rotate-12 rounded-full bg-current opacity-80" />
      <span className="absolute top-0 left-[18px] h-1.5 w-0.5 rotate-12 rounded-full bg-current opacity-80" />
      <span className="absolute top-2 left-6 h-3 w-2 rounded-r-full border-2 border-current" />
      <span className="absolute top-2 left-1 h-[19px] w-6 rounded-t-sm rounded-b-[9px] bg-current">
        <span className="absolute top-[5px] left-[6px] size-[3px] rounded-full bg-espresso" />
        <span className="absolute top-[5px] right-[6px] size-[3px] rounded-full bg-espresso" />
        <span className="absolute top-[9px] left-[8px] h-[5px] w-2 rounded-b-full border-2 border-t-0 border-espresso" />
      </span>
      <span className="absolute bottom-0.5 left-0.5 h-0.5 w-7 rounded-full bg-current" />
    </span>
  );
}

const COPY = {
  en: {
    open: "Open CAFFÉA assistant",
    close: "Close assistant",
    question: "Your question",
    send: "Send",
    stop: "Stop",
    fresh: "New conversation",
    full: "Full assistant",
    openWorkspace: "Open workspace page",
    intro: "Ask about this workspace or your café.",
    prompt: "Explain this page and how to get started.",
    working: "Thinking…",
    failed: "Unable to answer. Please try again.",
    stopped: "Reply stopped. A started AI call may count toward your quota.",
  },
  fr: {
    open: "Ouvrir l’assistant CAFFÉA",
    close: "Fermer l’assistant",
    question: "Votre question",
    send: "Envoyer",
    stop: "Arrêter",
    fresh: "Nouvelle conversation",
    full: "Assistant complet",
    openWorkspace: "Ouvrir la page",
    intro: "Posez une question sur cet espace ou votre café.",
    prompt: "Explique cette page et comment commencer.",
    working: "Réflexion…",
    failed: "Réponse indisponible. Réessayez.",
    stopped:
      "Réponse arrêtée. Un appel IA démarré peut être décompté du quota.",
  },
  ar: {
    open: "فتح مساعد كافيا",
    close: "إغلاق المساعد",
    question: "سؤالك",
    send: "إرسال",
    stop: "إيقاف",
    fresh: "محادثة جديدة",
    full: "المساعد الكامل",
    openWorkspace: "افتح الصفحة",
    intro: "اسأل عن مساحة العمل أو عن مقهاك.",
    prompt: "اشرح هذه الصفحة وكيف أبدأ.",
    working: "جارٍ التفكير…",
    failed: "تعذر الرد. حاول مجدداً.",
    stopped: "تم إيقاف الرد. قد يُحتسب الاتصال الذي بدأ ضمن حصتك.",
  },
  ary: {
    open: "حل مساعد كافيا",
    close: "سد المساعد",
    question: "سؤالك",
    send: "صيفط",
    stop: "وقف",
    fresh: "محادثة جديدة",
    full: "المساعد الكامل",
    openWorkspace: "حلّ الصفحة",
    intro: "سول على هاد الصفحة ولا على القهوة ديالك.",
    prompt: "شرح ليا هاد الصفحة وكيفاش نبدا.",
    working: "كنوجد الجواب…",
    failed: "ما قدرناش نجاوبو. عاود جرب.",
    stopped: "توقف الجواب. الاتصال اللي بدا يقدر يتحسب من الحصة.",
  },
};

export function FloatingAssistant() {
  const pathname = usePathname();
  const page = pathname.split("/")[1];
  const [identity, setIdentity] = React.useState<string | null>(null);

  React.useEffect(() => {
    const controller = new AbortController();
    async function checkSession() {
      try {
        const me = await fetchAuthMe(controller.signal);
        setIdentity(
          me.active_organization_id &&
            me.permissions.includes("ai.assistant.use")
            ? `${me.user.id}:${me.active_organization_id}`
            : null,
        );
      } catch {
        if (!controller.signal.aborted) setIdentity(null);
      }
    }
    void checkSession();
    window.addEventListener("focus", checkSession);
    return () => {
      controller.abort();
      window.removeEventListener("focus", checkSession);
    };
  }, [pathname]);

  if (!identity || !PAGES.includes(page as Page)) return null;
  return (
    <AssistantPanel
      key={identity}
      page={page as Page}
      onSessionExpired={() => setIdentity(null)}
    />
  );
}

function AssistantPanel({
  page,
  onSessionExpired,
}: {
  page: Page;
  onSessionExpired: () => void;
}) {
  const locale = useLocale() as AppLocale;
  const t = COPY[locale];
  const [open, setOpen] = React.useState(false);
  const [prompt, setPrompt] = React.useState("");
  const [conversationId, setConversationId] = React.useState<string | null>(
    null,
  );
  const [messages, setMessages] = React.useState<Array<{
    question: string;
    answer: string;
    provider: string | null;
    workspaceTarget: string | null;
  }>>([]);
  const [pending, setPending] = React.useState<{
    question: string;
    answer: string;
  } | null>(null);
  const [status, setStatus] = React.useState<string | null>(null);
  const request = React.useRef<AbortController | null>(null);
  const trigger = React.useRef<HTMLButtonElement>(null);
  const input = React.useRef<HTMLTextAreaElement>(null);
  const log = React.useRef<HTMLDivElement>(null);
  const id = React.useId();

  React.useEffect(() => () => request.current?.abort(), []);
  React.useEffect(() => {
    if (open) input.current?.focus();
  }, [open]);
  React.useEffect(() => {
    if (log.current) log.current.scrollTop = log.current.scrollHeight;
  }, [messages, pending, open]);

  function close() {
    setOpen(false);
    trigger.current?.focus();
  }

  async function ask(text: string) {
    if (request.current || text.trim().length < 2) return;
    const controller = new AbortController();
    request.current = controller;
    setPending({ question: text.trim(), answer: "" });
    setStatus(null);
    try {
      const result = await streamAIAssistant(
        {
          message: text.trim(),
          conversation_id: conversationId,
          page_context: page,
          response_locale: conversationId ? undefined : locale,
          period_preset: "7d",
        },
        (delta) =>
          setPending(
            (current) =>
              current && { ...current, answer: current.answer + delta },
          ),
        controller.signal,
      );
      const target = result.reply.provenance?.workspace_target;
      setMessages((current) => [
        ...current,
        {
          question: text.trim(),
          answer: result.reply.content,
          provider: result.reply.provider_used,
          workspaceTarget: PAGES.some((page) => target === `/${page}`) ? String(target) : null,
        },
      ]);
      setConversationId(result.conversation_id);
      setPrompt("");
    } catch (err) {
      if (err instanceof ApiClientError && err.status === 401)
        onSessionExpired();
      setStatus(
        controller.signal.aborted
          ? t.stopped
          : err instanceof ApiClientError
            ? err.detail
            : t.failed,
      );
    } finally {
      request.current = null;
      setPending(null);
    }
  }

  return (
    <div
      className="fixed right-4 bottom-[max(1rem,env(safe-area-inset-bottom))] z-50"
      dir={locale === "ar" || locale === "ary" ? "rtl" : "ltr"}
    >
      {open && (
        <section
          id={id}
          role="dialog"
          aria-modal="false"
          aria-labelledby={`${id}-title`}
          onKeyDown={(event) => {
            if (event.key === "Escape") {
              event.stopPropagation();
              close();
            }
          }}
          className="mb-3 flex h-[min(36rem,calc(100dvh-7rem))] w-[min(25rem,calc(100vw-2rem))] flex-col overflow-hidden rounded-2xl border border-border bg-background text-foreground shadow-2xl"
        >
          <header className="flex items-center justify-between border-b border-border px-4 py-3">
            <div className="flex items-center gap-2">
              <span className="grid size-10 place-items-center rounded-xl bg-espresso text-brass-soft"><HappyCoffeeCup /></span>
              <div>
                <h2 id={`${id}-title`} className="font-semibold">CAFFÉA</h2>
                <p className="text-xs text-muted-foreground">/{page}</p>
              </div>
            </div>
            <div className="flex gap-1">
              <Button
                variant="ghost"
                size="icon"
                aria-label={t.fresh}
                disabled={!!pending}
                onClick={() => {
                  setMessages([]);
                  setConversationId(null);
                  setStatus(null);
                }}
              >
                <Plus size={18} />
              </Button>
              <Button
                variant="ghost"
                size="icon"
                aria-label={t.close}
                onClick={close}
              >
                <X size={18} />
              </Button>
            </div>
          </header>
          <div
            ref={log}
            role="log"
            aria-live="polite"
            aria-busy={!!pending}
            className="min-h-0 flex-1 space-y-4 overflow-y-auto p-4 text-sm"
          >
            {messages.length === 0 && !pending && (
              <>
                <p className="text-muted-foreground">{t.intro}</p>
                <Button
                  variant="secondary"
                  className="h-auto whitespace-normal py-2 text-start"
                  onClick={() => void ask(t.prompt)}
                >
                  {t.prompt}
                </Button>
              </>
            )}
            {messages.map((message, index) => (
              <div key={index} className="space-y-2">
                <p className="ms-6 whitespace-pre-wrap rounded-xl bg-primary px-3 py-2 text-primary-foreground">
                  {message.question}
                </p>
                <p dir="auto" className="whitespace-pre-wrap break-words rounded-xl bg-muted px-3 py-2">
                  {message.answer}
                </p>
                {message.workspaceTarget && (
                  <Link
                    href={message.workspaceTarget}
                    className="inline-block text-sm font-medium underline underline-offset-4"
                  >
                    {t.openWorkspace}
                  </Link>
                )}
                {message.provider === "gemini" && (
                  <p className="text-xs text-muted-foreground">Gemini</p>
                )}
              </div>
            ))}
            {pending && (
              <div className="space-y-2">
                <p className="ms-6 whitespace-pre-wrap rounded-xl bg-primary px-3 py-2 text-primary-foreground">
                  {pending.question}
                </p>
                <p dir="auto" className="whitespace-pre-wrap break-words rounded-xl bg-muted px-3 py-2">
                  {pending.answer || t.working}
                </p>
              </div>
            )}
          </div>
          <form
            className="border-t border-border p-3"
            onSubmit={(event) => {
              event.preventDefault();
              void ask(prompt);
            }}
          >
            {status && (
              <p role="status" className="mb-2 text-sm text-terracotta">
                {status}
              </p>
            )}
            <label className="sr-only" htmlFor={`${id}-question`}>
              {t.question}
            </label>
            <textarea
              id={`${id}-question`}
              ref={input}
              rows={2}
              maxLength={2000}
              value={prompt}
              disabled={!!pending}
              onChange={(event) => setPrompt(event.target.value)}
              placeholder={t.question}
              className="w-full resize-none rounded-xl border border-border bg-background px-3 py-2 text-sm focus-visible:outline-brass"
            />
            <div className="mt-2 flex items-center justify-between">
              <Link
                href="/assistant"
                className="text-xs underline underline-offset-4"
              >
                {t.full}
              </Link>
              {pending ? (
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => request.current?.abort()}
                >
                  <Square size={14} />
                  {t.stop}
                </Button>
              ) : (
                <Button
                  type="submit"
                  size="sm"
                  disabled={prompt.trim().length < 2}
                >
                  <Send size={14} />
                  {t.send}
                </Button>
              )}
            </div>
          </form>
        </section>
      )}
      <Button
        ref={trigger}
        aria-label={t.open}
        aria-expanded={open}
        aria-controls={open ? id : undefined}
        onClick={() => setOpen((value) => !value)}
        className="ms-auto flex h-14 w-14 rounded-full bg-espresso p-0 text-brass-soft shadow-xl"
      >
        <HappyCoffeeCup />
      </Button>
    </div>
  );
}
