import { describe, expect, test } from "vitest";

import type { InboxAgent, InboxMessage } from "@/lib/api/inbox";

import {
  displayName,
  firstLine,
  isProgramGuess,
  lastReadVia,
  orderAgents,
  statusLabel,
  programOf,
  recipients,
  suggestStyle,
  summarize,
} from "./letters";

function agent(over: Partial<InboxAgent> & { name: string }): InboxAgent {
  return {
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
    to_agent: "research-bot",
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
    expect(displayName("research-bot")).toBe("research-bot");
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

describe("summarize", () => {
  test("adds up unread letters and live agents", () => {
    const s = summarize({
      agents: [
        agent({ name: "research-bot", unread: 3 }),
        agent({ name: "hermes", webhook: { url: "https://h", created_at: "", last_status: 200, last_delivered_at: null } }),
        agent({ name: "old", token_count: 0 }),
      ],
      links: [],
    });
    expect(s).toEqual({ unread: 3, connected: 2 });
    expect(summarize(undefined)).toBeNull();
  });

  test("an agent that connected counts without a token of its own; one switched off counts nowhere", () => {
    const hook = { url: "https://h", created_at: "", last_status: 200, last_delivered_at: null };
    const s = summarize({
      agents: [
        agent({ name: "laptop", token_count: 0, last_seen_at: "2026-12-06T01:00:00Z", unread: 1 }),
        agent({ name: "home-server", token_count: 0 }),
        agent({ name: "research-bot", retired: true, unread: 4, webhook: hook }),
        agent({ name: "codex", registered: false, token_count: 0, unread: 6, webhook: hook }),
      ],
      links: [],
    });
    expect(s).toEqual({ unread: 1, connected: 1 });
  });
});

describe("orderAgents", () => {
  test("by name", () => {
    expect(orderAgents([agent({ name: "research-bot" }), agent({ name: "hermes" })]).map((a) => a.name)).toEqual(["hermes", "research-bot"]);
  });
});

describe("agents switched off, and names left only in letters", () => {
  const agents = [agent({ name: "codex", registered: false }), agent({ name: "hermes", retired: true }), agent({ name: "laptop" })];

  test("come last in the address book", () => {
    expect(orderAgents(agents).map((a) => a.name)).toEqual(["laptop", "hermes", "codex"]);
  });

  test("cannot be written to", () => {
    expect(recipients(agents).map((a) => a.name)).toEqual(["laptop"]);
  });
});

describe("programOf", () => {
  test("what the agent said, else its name", () => {
    expect(programOf({ name: "laptop", tool: "claude-code" })).toBe("claude-code");
    expect(programOf({ name: "my-codex", tool: "mcp" })).toBe("codex");
    expect(programOf({ name: "laptop" })).toBeNull();
  });
});

describe("isProgramGuess", () => {
  test("true only when nothing but the name tells the program", () => {
    expect(isProgramGuess({ name: "my-codex" })).toBe(true);
    expect(isProgramGuess({ name: "my-codex", tool: "mcp" })).toBe(true);
    expect(isProgramGuess({ name: "my-codex", tool: "claude-code" })).toBe(false);
    expect(isProgramGuess({ name: "laptop" })).toBe(false);
  });
});

describe("suggestStyle", () => {
  test("a webhook wins, then the program", () => {
    const hook = { url: "https://h", created_at: "", last_status: null, last_delivered_at: null };
    expect(suggestStyle({ name: "claude-code", webhook: hook })).toBe("webhook");
    expect(suggestStyle({ name: "hermes-mini", webhook: null })).toBe("webhook");
    expect(suggestStyle({ name: "research-bot", tool: "hermes", webhook: null })).toBe("webhook");
    expect(suggestStyle({ name: "hermes-mini", tool: "codex", webhook: null })).toBeNull();
    expect(suggestStyle({ name: "claude-code", webhook: null })).toBeNull();
  });
});

describe("lastReadVia", () => {
  test("how the newest read letter to the agent arrived", () => {
    const letters = [
      letter({ id: 3, to_agent: "research-bot" }),
      letter({ id: 2, to_agent: "research-bot", read_at: "x", read_via: "pull" }),
      letter({ id: 1, to_agent: "research-bot", read_at: "x", read_via: "web" }),
    ];
    expect(lastReadVia("research-bot", letters)).toBe("pull");
    expect(lastReadVia("hermes", letters)).toBeNull();
  });
});
