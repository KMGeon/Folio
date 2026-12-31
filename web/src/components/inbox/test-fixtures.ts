import type { InboxAgent, InboxMessage, InboxWebhook } from "@/lib/api/inbox";

/** Test data for the inbox components. Not used by the app. */

export function agent(over: Partial<InboxAgent> & { name: string }): InboxAgent {
  return {
    is_me: over.name === "me",
    role: "",
    receives: "unknown",
    reply_speed: "알 수 없음",
    token_count: over.name === "me" ? 0 : 1,
    last_used_at: null,
    unread: 0,
    sent: 0,
    received: 0,
    webhook: null,
    ...over,
  };
}

export function letter(over: Partial<InboxMessage> & { id: number }): InboxMessage {
  return {
    from_agent: "me",
    to_agent: "research-bot",
    body: "안녕하세요",
    payload: {},
    created_at: "2026-12-06T01:00:00Z",
    read_at: null,
    read_via: null,
    ...over,
  };
}

export const HOOK: InboxWebhook = {
  url: "https://hermes.example/webhooks/folio-inbox",
  created_at: "2026-12-01T00:00:00Z",
  last_status: 200,
  last_delivered_at: "2026-12-05T00:00:00Z",
};

export const AGENTS: InboxAgent[] = [
  agent({ name: "me", unread: 1, sent: 2, received: 1 }),
  agent({ name: "research-bot", unread: 2, sent: 1, received: 3 }),
  agent({ name: "hermes", webhook: HOOK, sent: 1, received: 0 }),
];
