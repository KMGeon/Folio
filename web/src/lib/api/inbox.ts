"use client";

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";

import { ApiError, apiFetch, buildQuery, json } from "./client";
import type { ServerSchemas } from "./schemas";

/** The user in the inbox: letters written from the web go out as this agent. */
export const ME = "me";
/** How often the inbox is read again while the tab is in front. */
export const INBOX_POLL_MS = 5_000;
/** Letters per page of the list. */
export const PAGE_SIZE = 50;
/** Letters read for the picture and the summary (the picture flies the newest 12). */
export const RECENT_SIZE = 50;

export type InboxMessage = ServerSchemas["MessageOut"];
export type ReadVia = NonNullable<InboxMessage["read_via"]>;
export type InboxWebhook = ServerSchemas["WebhookOut"];
/** One agent in the address book. `receives`: how letters reach it, as the server tells it. */
export type InboxAgent = ServerSchemas["AgentCard"];

/** The longest role line the server takes, in characters. */
export const ROLE_MAX = 300;

/** What making an agent, or switching it off or on, answers. */
export type AgentState = ServerSchemas["AgentState"];
export type InboxAgents = ServerSchemas["AgentsOverview"];
export type InboxPage = ServerSchemas["MessagesPage"];
/** What registering a webhook answers. `secret` is shown once and never again. */
export type WebhookCreated = ServerSchemas["WebhookCreated"];
export type WebhookTest = ServerSchemas["WebhookTestResult"];
/** The versions every agent should run, set by [모두 업데이트]. All null before the first press. */
export type InboxRelease = ServerSchemas["ReleaseOut"];

const BASE = "/api/inbox";

/** Every inbox key starts with this one, so one invalidation refreshes the whole screen. */
export const inboxQueryKey = ["inbox"] as const;
export const inboxAgentsKey = ["inbox", "agents"] as const;
export const inboxRecentKey = ["inbox", "recent"] as const;
export const inboxReleaseKey = ["inbox", "release"] as const;
/** Start of every list key: `["inbox", "messages", agent]`. */
export const inboxMessagesQueryKey = ["inbox", "messages"] as const;
export const inboxMessagesKey = (agent: string | null) => [...inboxMessagesQueryKey, agent ?? ""] as const;

/** `/api/inbox/messages?...`: letters from or to `agent` (all without it), older than `before`. */
export function messagesPath(agent: string | null, before?: number, limit = PAGE_SIZE): string {
  return `${BASE}/messages${buildQuery({ agent: agent ?? undefined, before, limit })}`;
}

/** Where the next page starts: the oldest letter shown, while the server says there are more. */
export function nextBefore(page: InboxPage): number | undefined {
  if (!page.has_more || page.messages.length === 0) return undefined;
  return page.messages[page.messages.length - 1].id;
}

/** Pages put together, newest first, each letter once (a letter can move between pages while new ones arrive). */
export function flattenPages(pages: InboxPage[] | undefined): InboxMessage[] {
  if (!pages) return [];
  const seen = new Set<number>();
  const out: InboxMessage[] = [];
  for (const page of pages) {
    for (const m of page.messages) {
      if (seen.has(m.id)) continue;
      seen.add(m.id);
      out.push(m);
    }
  }
  return out.sort((a, b) => b.id - a.id);
}

/** False for a name that only old letters still say. A server that does not tell lists agents. */
export function isRegistered(agent: Pick<InboxAgent, "registered">): boolean {
  return agent.registered !== false;
}

/** Letters nobody has read. An agent switched off, or a name with no agent, reads none: those are not waiting. */
export function unreadTotal(data: InboxAgents): number {
  return data.agents.reduce((n, a) => (a.retired || !isRegistered(a) ? n : n + a.unread), 0);
}

// ---------- hooks ----------

/** The agents and who wrote to whom. Read again every few seconds while the tab is in front. */
export function useInboxAgents() {
  return useQuery({
    queryKey: inboxAgentsKey,
    queryFn: ({ signal }) => apiFetch<InboxAgents>(`${BASE}/agents`, { signal }),
    refetchInterval: INBOX_POLL_MS,
    refetchIntervalInBackground: false,
  });
}

/** The versions the owner wants every agent on. Read only while the status window is open. */
export function useInboxRelease(enabled: boolean) {
  return useQuery({
    queryKey: inboxReleaseKey,
    queryFn: ({ signal }) => apiFetch<InboxRelease>(`${BASE}/release`, { signal }),
    enabled,
  });
}

/** How often the menu reads the unread count again: a quiet badge, not the live inbox. */
export const UNREAD_POLL_MS = 60_000;

/**
 * Letters nobody has read yet, across every agent that is on, for the badge on the menu's 우편함.
 * Shares the agents query, so the inbox screen's own polling keeps it fresh while it is open.
 */
export function useInboxUnread() {
  return useQuery({
    queryKey: inboxAgentsKey,
    queryFn: ({ signal }) => apiFetch<InboxAgents>(`${BASE}/agents`, { signal }),
    refetchInterval: UNREAD_POLL_MS,
    refetchIntervalInBackground: false,
    select: unreadTotal,
  });
}

/** The newest letters of every agent, for the picture and the summary. Polled like the agents. */
export function useInboxRecent() {
  return useQuery({
    queryKey: inboxRecentKey,
    queryFn: ({ signal }) => apiFetch<InboxPage>(messagesPath(null, undefined, RECENT_SIZE), { signal }),
    refetchInterval: INBOX_POLL_MS,
    refetchIntervalInBackground: false,
  });
}

/**
 * The letter list, one agent's or everyone's, a page at a time. Polled while only the
 * first page is open; with more pages open the screen refreshes it when the agents change
 * (see `inboxSignature`), so "더 보기" does not multiply the polling.
 */
export function useInboxMessages(agent: string | null) {
  return useInfiniteQuery({
    queryKey: inboxMessagesKey(agent),
    queryFn: ({ pageParam, signal }) => apiFetch<InboxPage>(messagesPath(agent, pageParam), { signal }),
    initialPageParam: undefined as number | undefined,
    getNextPageParam: nextBefore,
    refetchInterval: (query) => ((query.state.data?.pages.length ?? 1) <= 1 ? INBOX_POLL_MS : false),
    refetchIntervalInBackground: false,
  });
}

/**
 * Changes whenever a letter is written or read anywhere: the newest letter and every
 * agent's unread count. The screen refreshes the list when it changes.
 */
export function inboxSignature(data: InboxAgents | undefined, newestId: number | undefined): string {
  if (!data) return "";
  const unread = data.agents.map((a) => `${a.name}:${a.unread}:${a.sent}:${a.received}`).join(",");
  return `${newestId ?? 0}|${unread}`;
}

// ---------- changes ----------

export function markLetterRead(id: number) {
  return apiFetch<InboxMessage>(`${BASE}/messages/${id}/read`, { method: "POST" });
}

/**
 * An agent's name in the addresses that take one path part. The server cannot find a name with a
 * slash there (made before names were checked), so that is said before asking.
 */
function agentPart(agent: string): string {
  if (agent.includes("/")) {
    throw new ApiError(422, "이름에 '/'가 든 옛 형식의 이름이라 여기서는 고칠 수 없습니다. 고치려면 새 이름으로 에이전트를 만들어 쓰세요");
  }
  return encodeURIComponent(agent);
}

/** Registers (or replaces) an agent's webhook. The answer holds the signing secret, once. */
export function saveWebhook(agent: string, url: string) {
  return apiFetch<WebhookCreated>(`${BASE}/webhooks/${agentPart(agent)}`, {
    method: "PUT",
    body: JSON.stringify({ url }),
  });
}

export function deleteWebhook(agent: string) {
  return apiFetch<void>(`${BASE}/webhooks/${agentPart(agent)}`, { method: "DELETE" });
}

export function testWebhook(agent: string) {
  return apiFetch<WebhookTest>(`${BASE}/webhooks/${agentPart(agent)}/test`, { method: "POST" });
}

/** Puts a name in the address book before anything connects under it. */
export function createAgent(name: string) {
  return apiFetch<AgentState>(`${BASE}/agents`, json("POST", { name }));
}

/**
 * Switches an agent off or on again. The name goes as one encoded part, slash included:
 * the server reads it whole (names pinned before names were checked may hold one).
 */
export function retireAgent(agent: string) {
  return apiFetch<AgentState>(`${BASE}/agents/${encodeURIComponent(agent)}/retire`, { method: "POST" });
}

export function restoreAgent(agent: string) {
  return apiFetch<AgentState>(`${BASE}/agents/${encodeURIComponent(agent)}/restore`, { method: "POST" });
}

/** Writes an agent's (or the user's own, `me`) line in the address book. */
export function saveAgentRole(agent: string, role: string) {
  return apiFetch<{ agent: string; role: string }>(`${BASE}/agents/${agentPart(agent)}/profile`, {
    method: "PUT",
    body: JSON.stringify({ role }),
  });
}

/**
 * [모두 업데이트]: the server's newest plugin version and these instructions' version become the
 * target. No letter is written; the agents read the target themselves.
 */
export function saveRelease(handoffVersion: number) {
  return apiFetch<InboxRelease>(`${BASE}/release`, {
    method: "POST",
    body: JSON.stringify({ handoff_version: handoffVersion }),
  });
}
