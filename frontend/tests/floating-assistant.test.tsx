import React from "react";
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  cleanup,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { FloatingAssistant } from "@/components/ai/floating-assistant";
import {
  fetchAuthMe,
  streamAIAssistant,
  type AuthMeResponse,
  type AIAssistantAskResponseData,
} from "@/lib/api";

let pathname = "/inventory";
vi.mock("next-intl", () => ({ useLocale: () => "en" }));
vi.mock("@/i18n/navigation", () => ({
  usePathname: () => pathname,
  Link: ({ children, href }: { children: React.ReactNode; href: string }) => (
    <a href={href}>{children}</a>
  ),
}));
vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  fetchAuthMe: vi.fn(),
  streamAIAssistant: vi.fn(),
}));

beforeEach(() => {
  vi.clearAllMocks();
  pathname = "/inventory";
  vi.mocked(fetchAuthMe).mockResolvedValue({
    active_organization_id: "cafe-a",
    user: { id: "owner" },
    permissions: ["ai.assistant.use"],
  } as AuthMeResponse);
  vi.mocked(streamAIAssistant).mockResolvedValue({
    conversation_id: "conversation-a",
    reply: {
      content: "Review the extracted invoice.",
      provider_used: "gemini",
    },
  } as AIAssistantAskResponseData);
});
afterEach(cleanup);

it("reacts to a request, streamed text, and a completed reply", async () => {
  let sendDelta: ((text: string) => void) | undefined;
  let complete: ((reply: AIAssistantAskResponseData) => void) | undefined;
  vi.mocked(streamAIAssistant).mockImplementationOnce((_, onDelta) => {
    sendDelta = onDelta;
    return new Promise((resolve) => { complete = resolve; });
  });

  render(<FloatingAssistant />);
  const trigger = await screen.findByRole("button", { name: "Open CAFFÉA assistant" });
  const mascot = trigger.querySelector("[data-expression]");
  expect(mascot).toHaveAttribute("data-expression", "idle");
  expect(mascot).toHaveAttribute("aria-hidden", "true");

  fireEvent.click(trigger);
  fireEvent.change(screen.getByRole("textbox"), { target: { value: "Hello" } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  expect(mascot).toHaveAttribute("data-expression", "thinking");

  act(() => sendDelta?.("Hel"));
  expect(mascot).toHaveAttribute("data-expression", "talking");

  await act(async () => complete?.({
    conversation_id: "conversation-a",
    reply: { content: "Hello!", provider_used: "gemini" },
  } as AIAssistantAskResponseData));
  expect(mascot).toHaveAttribute("data-expression", "happy");

  vi.mocked(streamAIAssistant).mockRejectedValueOnce(new Error("Request failed"));
  fireEvent.change(screen.getByRole("textbox"), { target: { value: "Try again" } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  expect(await screen.findByRole("status")).toHaveTextContent("Unable to answer");
  expect(mascot).toHaveAttribute("data-expression", "retry");
});

it("offers a direct Inventory link for the server’s stock guidance", async () => {
  pathname = "/dashboard";
  vi.mocked(streamAIAssistant).mockResolvedValueOnce({
    conversation_id: "conversation-a",
    routed_agent: "owner_assistant",
    tool_executions: [],
    reply: {
      id: "reply-a",
      conversation_id: "conversation-a",
      role: "assistant",
      agent_name: "owner_assistant",
      content: "Sir l-menu dyal l-workspace, 7ell Stock & Suppliers.",
      response_locale: "ary",
      provider_used: "deterministic_local",
      model_used: null,
      prompt_version: null,
      provenance: { workspace_target: "/inventory" },
      suggested_actions: [],
      security_flags: [],
      created_at: "2026-12-28T12:00:00Z",
    },
  });

  render(<FloatingAssistant />);
  fireEvent.click(await screen.findByRole("button", { name: "Open CAFFÉA assistant" }));
  fireEvent.change(screen.getByRole("textbox"), {
    target: { value: "fin ymknli nl9a stock" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  expect(await screen.findByRole("link", { name: "Open workspace page" })).toHaveAttribute(
    "href", "/inventory",
  );
});

it("sends current page context and uses the final reply once", async () => {
  const view = render(<FloatingAssistant />);
  fireEvent.click(
    await screen.findByRole("button", { name: "Open CAFFÉA assistant" }),
  );
  fireEvent.change(screen.getByRole("textbox"), {
    target: { value: "Explain invoices" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  expect(
    await screen.findByText("Review the extracted invoice."),
  ).toBeInTheDocument();
  expect(streamAIAssistant).toHaveBeenCalledExactlyOnceWith(
    expect.objectContaining({
      page_context: "inventory",
      message: "Explain invoices",
    }),
    expect.any(Function),
    expect.any(AbortSignal),
  );
  pathname = "/analytics";
  view.rerender(<FloatingAssistant />);
  expect(screen.getByText("/analytics")).toBeInTheDocument();
  expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
  fireEvent.change(screen.getByRole("textbox"), {
    target: { value: "Show sales" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  await waitFor(() =>
    expect(streamAIAssistant).toHaveBeenLastCalledWith(
      expect.objectContaining({
        page_context: "analytics",
        conversation_id: "conversation-a",
      }),
      expect.any(Function),
      expect.any(AbortSignal),
    ),
  );
});

it("hides the bubble without permission and on public routes", async () => {
  vi.mocked(fetchAuthMe).mockResolvedValue({
    permissions: [],
    user: { id: "cashier" },
  } as unknown as AuthMeResponse);
  const view = render(<FloatingAssistant />);
  await waitFor(() => expect(fetchAuthMe).toHaveBeenCalled());
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
  pathname = "/login";
  view.rerender(<FloatingAssistant />);
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
});

it("restores focus on Escape and clears the conversation on café changes", async () => {
  const view = render(<FloatingAssistant />);
  const trigger = await screen.findByRole("button", {
    name: "Open CAFFÉA assistant",
  });
  fireEvent.click(trigger);
  fireEvent.keyDown(screen.getByRole("textbox"), { key: "Escape" });
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(trigger).toHaveFocus();
  fireEvent.click(trigger);
  fireEvent.click(
    screen.getByText("Explain this page and how to get started."),
  );
  await screen.findByText("Review the extracted invoice.");
  vi.mocked(fetchAuthMe).mockResolvedValue({
    active_organization_id: "cafe-b",
    user: { id: "owner" },
    permissions: ["ai.assistant.use"],
  } as AuthMeResponse);
  pathname = "/dashboard";
  view.rerender(<FloatingAssistant />);
  await waitFor(() =>
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument(),
  );
  fireEvent.click(
    screen.getByRole("button", { name: "Open CAFFÉA assistant" }),
  );
  expect(
    screen.queryByText("Review the extracted invoice."),
  ).not.toBeInTheDocument();
});
