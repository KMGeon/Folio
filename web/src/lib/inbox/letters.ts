import { ME, type InboxAgent, type InboxAgents, type InboxMessage, type ReadVia } from "@/lib/api/inbox";

/** How a name is shown: the user is "나", agents by their own name. */
export function displayName(name: string): string {
  return name === ME ? "나" : name;
}

/** The first non-empty line of a letter, for a short list (the home card). */
export function firstLine(body: string): string {
  const line = body.split(/\r?\n/).find((l) => l.trim() !== "");
  return (line ?? "").trim();
}

export const READ_VIA_LABELS: Record<ReadVia, string> = {
  pull: "가져감",
  webhook: "웹훅",
  web: "웹",
};

/** "안 읽음", or "읽음 · 가져감" and so on. */
export function statusLabel(m: Pick<InboxMessage, "read_at" | "read_via">): string {
  if (!m.read_at) return "안 읽음";
  return m.read_via ? `읽음 · ${READ_VIA_LABELS[m.read_via]}` : "읽음";
}

/** Letters from or to `agent`; every letter without one. */
export function matchesAgent(m: Pick<InboxMessage, "from_agent" | "to_agent">, agent: string | null): boolean {
  return agent == null || m.from_agent === agent || m.to_agent === agent;
}

export interface InboxSummary {
  unread: number;
  /** Agents with at least one live token: the ones that can read and write letters. */
  connected: number;
  webhooks: number;
}

export function summarize(data: InboxAgents | undefined): InboxSummary | null {
  if (!data) return null;
  const agents = data.agents.filter((a) => !a.is_me);
  return {
    unread: data.agents.reduce((n, a) => n + a.unread, 0),
    connected: agents.filter((a) => a.token_count > 0).length,
    webhooks: agents.filter((a) => a.webhook !== null).length,
  };
}

/** The user first, then the agents by name. */
export function orderAgents(agents: InboxAgent[]): InboxAgent[] {
  return [...agents].sort((a, b) => (a.is_me === b.is_me ? a.name.localeCompare(b.name) : a.is_me ? -1 : 1));
}

/** The ways a letter can reach an agent. */
export type ReceiveStyle = "webhook" | "pull";

export const RECEIVE_LABELS: Record<ReceiveStyle, string> = {
  webhook: "웹훅",
  pull: "가져가기",
};

export const RECEIVE_HINTS: Record<ReceiveStyle, string> = {
  webhook: "folio가 편지를 에이전트 주소로 바로 보내 줍니다",
  pull: "에이전트가 몇 초마다 새 편지가 있는지 묻고 가져갑니다",
};

/**
 * The style that fits an agent: its webhook when it has one; otherwise a guess from its
 * name (Muse runs a polling hook, Hermes takes webhooks). Null when nothing points either way.
 */
export function suggestStyle(agent: Pick<InboxAgent, "name" | "webhook">): ReceiveStyle | null {
  if (agent.webhook) return "webhook";
  const name = agent.name.toLowerCase();
  if (name.includes("muse")) return "pull";
  if (name.includes("hermes")) return "webhook";
  return null;
}

/** How the newest letter this agent read reached it, if any. */
export function lastReadVia(agent: string, messages: InboxMessage[]): ReadVia | null {
  const read = messages.find((m) => m.to_agent === agent && m.read_via);
  return read?.read_via ?? null;
}
