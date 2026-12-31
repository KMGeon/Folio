import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import { createElement, type ReactNode } from "react";
import { beforeEach, describe, expect, test, vi } from "vitest";

const apiFetch = vi.hoisted(() => vi.fn());

vi.mock("./client", async (orig) => ({
  ...(await orig<typeof import("./client")>()),
  apiFetch,
}));

import {
  createAgent,
  deleteWebhook,
  flattenPages,
  inboxAgentsKey,
  inboxMessagesKey,
  inboxMessagesQueryKey,
  inboxQueryKey,
  inboxRecentKey,
  inboxSignature,
  markLetterRead,
  messagesPath,
  nextBefore,
  restoreAgent,
  retireAgent,
  saveAgentRole,
  saveWebhook,
  testWebhook,
  useInboxAgents,
  useInboxMessages,
  useInboxUnread,
  type InboxMessage,
} from "./inbox";

/** One client per test, kept across re-renders so paging state survives. */
let client: QueryClient;

function wrapper({ children }: { children: ReactNode }) {
  return createElement(QueryClientProvider, { client }, children);
}

const m = (id: number): InboxMessage => ({
  id,
  from_agent: "me",
  to_agent: "research-bot",
  body: "b",
  payload: {},
  created_at: "2026-12-06T00:00:00Z",
  read_at: null,
  read_via: null,
});

beforeEach(() => {
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  apiFetch.mockReset();
  apiFetch.mockResolvedValue({});
});

describe("keys", () => {
  test("every inbox key starts with the inbox key", () => {
    for (const key of [inboxAgentsKey, inboxRecentKey, inboxMessagesKey(null), inboxMessagesKey("research-bot")]) {
      expect(key.slice(0, 1)).toEqual([...inboxQueryKey]);
    }
    expect(inboxMessagesKey("research-bot").slice(0, 2)).toEqual([...inboxMessagesQueryKey]);
    expect(inboxMessagesKey(null)).not.toEqual(inboxMessagesKey("research-bot"));
  });
});

describe("messagesPath", () => {
  test("leaves out what is not set", () => {
    expect(messagesPath(null)).toBe("/api/inbox/messages?limit=50");
    expect(messagesPath("claude code", 120, 20)).toBe("/api/inbox/messages?agent=claude%20code&before=120&limit=20");
  });
});

describe("paging", () => {
  test("the next page starts below the oldest letter, while there are more", () => {
    expect(nextBefore({ messages: [m(9), m(7)], has_more: true })).toBe(7);
    expect(nextBefore({ messages: [m(9), m(7)], has_more: false })).toBeUndefined();
    expect(nextBefore({ messages: [], has_more: true })).toBeUndefined();
  });

  test("pages are joined newest first with every letter once", () => {
    const flat = flattenPages([
      { messages: [m(10), m(8)], has_more: true },
      { messages: [m(8), m(5)], has_more: false },
    ]);
    expect(flat.map((x) => x.id)).toEqual([10, 8, 5]);
    expect(flattenPages(undefined)).toEqual([]);
  });
});

describe("inboxSignature", () => {
  test("changes when a letter arrives or is read", () => {
    const data = {
      agents: [{ name: "research-bot", is_me: false, role: "", receives: "unknown" as const, reply_speed: "알 수 없음", token_count: 1, last_used_at: null, unread: 1, sent: 0, received: 1, webhook: null }],
      links: [],
    };
    const base = inboxSignature(data, 5);
    expect(inboxSignature(data, 6)).not.toBe(base);
    expect(inboxSignature({ ...data, agents: [{ ...data.agents[0], unread: 0 }] }, 5)).not.toBe(base);
    expect(inboxSignature(data, 5)).toBe(base);
    expect(inboxSignature(undefined, 5)).toBe("");
  });
});

describe("hooks", () => {
  test("useInboxAgents reads /api/inbox/agents", async () => {
    apiFetch.mockResolvedValue({ agents: [], links: [] });
    const { result } = renderHook(() => useInboxAgents(), { wrapper });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(apiFetch.mock.calls[0][0]).toBe("/api/inbox/agents");
  });

  test("the menu's number leaves out letters to an agent that is switched off", async () => {
    apiFetch.mockResolvedValue({ agents: [{ name: "laptop", unread: 2 }, { name: "research-bot", unread: 5, retired: true }, { name: "codex", unread: 9, registered: false }], links: [] });
    const { result } = renderHook(() => useInboxUnread(), { wrapper });
    await waitFor(() => expect(result.current.data).toBe(2));
  });

  test("useInboxMessages pages with `before`", async () => {
    apiFetch.mockResolvedValueOnce({ messages: [m(9), m(7)], has_more: true });
    apiFetch.mockResolvedValueOnce({ messages: [m(3)], has_more: false });
    const { result } = renderHook(() => useInboxMessages("research-bot"), { wrapper });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(apiFetch.mock.calls[0][0]).toBe("/api/inbox/messages?agent=research-bot&limit=50");
    expect(result.current.hasNextPage).toBe(true);
    await result.current.fetchNextPage();
    await waitFor(() => expect(result.current.data?.pages).toHaveLength(2));
    expect(apiFetch.mock.calls[1][0]).toBe("/api/inbox/messages?agent=research-bot&before=7&limit=50");
    expect(result.current.hasNextPage).toBe(false);
  });
});

describe("changes", () => {
  test("markLetterRead posts to the letter's read address", async () => {
    await markLetterRead(42);
    expect(apiFetch).toHaveBeenCalledWith("/api/inbox/messages/42/read", { method: "POST" });
  });

  test("webhook calls go to the agent's encoded address", async () => {
    await saveWebhook("my agent", "https://h.example/x");
    expect(apiFetch).toHaveBeenLastCalledWith("/api/inbox/webhooks/my%20agent", {
      method: "PUT",
      body: JSON.stringify({ url: "https://h.example/x" }),
    });
    await deleteWebhook("hermes");
    expect(apiFetch).toHaveBeenLastCalledWith("/api/inbox/webhooks/hermes", { method: "DELETE" });
    await testWebhook("hermes");
    expect(apiFetch).toHaveBeenLastCalledWith("/api/inbox/webhooks/hermes/test", { method: "POST" });
  });

  test("an agent is made, switched off and on at its own address", async () => {
    await createAgent("research-bot");
    expect(apiFetch).toHaveBeenLastCalledWith("/api/inbox/agents", { method: "POST", body: JSON.stringify({ name: "research-bot" }) });
    await retireAgent("research-bot");
    expect(apiFetch).toHaveBeenLastCalledWith("/api/inbox/agents/research-bot/retire", { method: "POST" });
    await retireAgent("team/research-bot");
    expect(apiFetch).toHaveBeenLastCalledWith("/api/inbox/agents/team%2Fresearch-bot/retire", { method: "POST" });
    // A name pinned before names were checked may hold a slash; the server reads it whole.
    await restoreAgent("team/research-bot");
    expect(apiFetch).toHaveBeenLastCalledWith("/api/inbox/agents/team%2Fresearch-bot/restore", { method: "POST" });
  });

  test("a name with a slash cannot be edited, and the reason is said without asking the server", () => {
    for (const call of [() => saveWebhook("team/research-bot", "https://x"), () => deleteWebhook("team/research-bot"), () => testWebhook("team/research-bot"), () => saveAgentRole("team/research-bot", "x")]) {
      expect(call).toThrow(expect.objectContaining({ name: "ApiError", detail: expect.stringContaining("옛 형식의 이름") }));
    }
    expect(apiFetch).not.toHaveBeenCalled();
  });

  test("the other odd characters of an old name go encoded", async () => {
    await saveAgentRole("a?b#c", "x");
    expect(apiFetch.mock.calls[0][0]).toBe("/api/inbox/agents/a%3Fb%23c/profile");
  });
});
