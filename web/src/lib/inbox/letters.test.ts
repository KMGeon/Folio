import { describe, expect, test } from "vitest";

import type { InboxAgent, InboxMessage } from "@/lib/api/inbox";

import {
  displayName,
  firstLine,
  lastReadVia,
  matchesAgent,
  orderAgents,
  statusLabel,
  suggestStyle,
  summarize,
} from "./letters";

function agent(over: Partial<InboxAgent> & { name: string }): InboxAgent {
  return {
    is_me: over.name === "me",
    role: "",
    receives: "unknown",
    reply_speed: "알 수 없음",
    token_count: 1,
    last_used_at: null,
    unread: 0,
    sent: 0,
    received: 0,
    webhook: null,
    ...over,
  };
}

function letter(over: Partial<InboxMessage> & { id: number }): InboxMessage {
  return {
    from_agent: "me",
    to_agent: "muse",
    body: "안녕",
    payload: {},
    created_at: "2026-12-06T01:00:00Z",
    read_at: null,
    read_via: null,
    ...over,
  };
}

describe("names and lines", () => {
  test("the user is 나", () => {
    expect(displayName("me")).toBe("나");
    expect(displayName("muse")).toBe("muse");
  });

  test("the first line skips blank lines and trims", () => {
    expect(firstLine("\n\n  첫 줄  \n둘째 줄")).toBe("첫 줄");
    expect(firstLine("")).toBe("");
  });
});

describe("statusLabel", () => {
  test("says unread, or read and how", () => {
    expect(statusLabel({ read_at: null, read_via: null })).toBe("안 읽음");
    expect(statusLabel({ read_at: "x", read_via: "pull" })).toBe("읽음 · 가져감");
    expect(statusLabel({ read_at: "x", read_via: "webhook" })).toBe("읽음 · 웹훅");
    expect(statusLabel({ read_at: "x", read_via: "web" })).toBe("읽음 · 웹");
    expect(statusLabel({ read_at: "x", read_via: null })).toBe("읽음");
  });
});

describe("matchesAgent", () => {
  test("keeps letters from or to the agent, everything without one", () => {
    const m = { from_agent: "me", to_agent: "muse" };
    expect(matchesAgent(m, null)).toBe(true);
    expect(matchesAgent(m, "me")).toBe(true);
    expect(matchesAgent(m, "muse")).toBe(true);
    expect(matchesAgent(m, "hermes")).toBe(false);
  });
});

describe("summarize", () => {
  test("adds up unread letters, live agents and webhooks", () => {
    const s = summarize({
      agents: [
        agent({ name: "me", unread: 2, token_count: 0 }),
        agent({ name: "muse", unread: 3 }),
        agent({ name: "hermes", webhook: { url: "https://h", created_at: "", last_status: 200, last_delivered_at: null } }),
        agent({ name: "old", token_count: 0 }),
      ],
      links: [],
    });
    expect(s).toEqual({ unread: 5, connected: 2, webhooks: 1 });
    expect(summarize(undefined)).toBeNull();
  });
});

describe("orderAgents", () => {
  test("the user first, then by name", () => {
    expect(orderAgents([agent({ name: "muse" }), agent({ name: "me" }), agent({ name: "hermes" })]).map((a) => a.name)).toEqual([
      "me",
      "hermes",
      "muse",
    ]);
  });
});

describe("suggestStyle", () => {
  test("a webhook wins, then the name, then the search badge", () => {
    const hook = { url: "https://h", created_at: "", last_status: null, last_delivered_at: null };
    expect(suggestStyle({ name: "claude-code", webhook: hook })).toBe("webhook");
    expect(suggestStyle({ name: "Muse", webhook: null })).toBe("pull");
    expect(suggestStyle({ name: "hermes-mini", webhook: null })).toBe("webhook");
    expect(suggestStyle({ name: "claude-code", webhook: null })).toBeNull();
  });
});

describe("lastReadVia", () => {
  test("how the newest read letter to the agent arrived", () => {
    const letters = [
      letter({ id: 3, to_agent: "muse" }),
      letter({ id: 2, to_agent: "muse", read_at: "x", read_via: "pull" }),
      letter({ id: 1, to_agent: "muse", read_at: "x", read_via: "web" }),
    ];
    expect(lastReadVia("muse", letters)).toBe("pull");
    expect(lastReadVia("hermes", letters)).toBeNull();
  });
});
