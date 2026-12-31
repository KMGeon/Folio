import { ME, isRegistered, unreadTotal, type InboxAgent, type InboxAgents, type InboxMessage, type ReadVia } from "@/lib/api/inbox";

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

export interface InboxSummary {
  unread: number;
  /** Agents that are on and have connected: the ones that read and write letters. */
  connected: number;
}

export function summarize(data: InboxAgents | undefined): InboxSummary | null {
  if (!data) return null;
  const agents = recipients(data.agents);
  return {
    unread: unreadTotal(data),
    connected: agents.filter(isConnected).length,
  };
}

/** When a request last came as this agent; null when none has. */
export function lastSeen(agent: Pick<InboxAgent, "last_seen_at" | "last_used_at">): string | null {
  return agent.last_seen_at ?? agent.last_used_at;
}

/** True once something came under the name, or while a token is pinned to it. */
export function isConnected(agent: InboxAgent): boolean {
  return agent.token_count > 0 || lastSeen(agent) !== null;
}

/** The agents by name, then the ones switched off, then the names left only in letters. */
export function orderAgents(agents: InboxAgent[]): InboxAgent[] {
  const place = (a: InboxAgent) => (!isRegistered(a) ? 2 : a.retired ? 1 : 0);
  return [...agents].sort((a, b) => place(a) - place(b) || a.name.localeCompare(b.name));
}

/** The agents a letter can go to: not one switched off, nor a name left only in letters. */
export function recipients(agents: InboxAgent[]): InboxAgent[] {
  return agents.filter((a) => !a.retired && isRegistered(a));
}

/** Tools any program may use: they do not tell which one the agent is. */
const SHARED_TOOLS = new Set(["cli", "mcp"]);

/** The program an agent said it runs in (`X-Agent-Tool`). Null when it never said, or only used a shared tool. */
export function saidProgram({ tool }: { tool?: string | null }): string | null {
  return tool && !SHARED_TOOLS.has(tool) ? tool : null;
}

/** The program an agent runs in: what it said, else a guess from its name. */
export function programOf({ name, tool }: { name: string; tool?: string | null }): string | null {
  const said = saidProgram({ tool });
  if (said) return said;
  const words = name.toLowerCase();
  if (words.includes("hermes")) return "hermes";
  if (words.includes("codex")) return "codex";
  if (words.includes("claude")) return "claude-code";
  return null;
}

/** True when only the words of its name tell the program: good for a suggestion, not to be shown as a fact. */
export function isProgramGuess(agent: { name: string; tool?: string | null }): boolean {
  return saidProgram(agent) === null && programOf(agent) !== null;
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
 * The style that fits an agent: its webhook when it has one; otherwise by the program
 * it runs in (Hermes takes webhooks). Null when nothing points either way.
 */
export function suggestStyle(agent: Pick<InboxAgent, "name" | "tool" | "webhook">): ReceiveStyle | null {
  return agent.webhook || programOf(agent) === "hermes" ? "webhook" : null;
}

/** How the newest letter this agent read reached it, if any. */
export function lastReadVia(agent: string, messages: InboxMessage[]): ReadVia | null {
  const read = messages.find((m) => m.to_agent === agent && m.read_via);
  return read?.read_via ?? null;
}
