import type { ChartSeries } from "@/components/app/chart-parts";
import type { AgentUsage, AgentsUsage } from "@/lib/api/memory";
import { displayName } from "@/lib/inbox/letters";

import { sum } from "./usage-stats";

const COLORS = ["var(--color-chart-1)", "var(--color-chart-2)", "var(--color-chart-3)", "var(--color-chart-4)"];
const REST = "var(--color-chart-rest)";

export type AgentMeasure = "recalls" | "saved" | "sessions" | "letters";
export type AgentRow = AgentUsage & { agent: string; color: string; total: Record<AgentMeasure, number> };

const totalsOf = (a: AgentUsage): AgentRow["total"] => ({
  recalls: sum(a.recalls),
  saved: sum(a.saved),
  // One conversation can run over midnight: the days do not add up to it.
  sessions: a.sessions_total,
  letters: sum(a.letters),
});

const isQuiet = (a: AgentUsage) => Object.values(totalsOf(a)).every((n) => n === 0);

/**
 * Every agent with a name, the busiest first. The four busiest have a colour, given by name, so an
 * agent keeps its colour from one card and one span to the next; the others are grey.
 */
export function agentRows(data: AgentsUsage): AgentRow[] {
  const named = data.agents.filter((a) => a.agent != null && !(a.retired && isQuiet(a))) as (AgentUsage & { agent: string })[];
  const colored = named.slice(0, COLORS.length).map((a) => a.agent).sort();
  return named.map((a) => ({ ...a, color: COLORS[colored.indexOf(a.agent)] ?? REST, total: totalsOf(a) }));
}

/** What came without a name: searches from this website, and tools that do not say who they are. */
export const unnamed = (data: AgentsUsage) => data.agents.find((a) => a.agent == null);

/**
 * One line per agent with a colour; the grey ones are one line, by name if it is only one. `from`:
 * the place of the first day that was kept. Before it there is nothing to say, which is not zero.
 */
export function agentLines(rows: AgentRow[], measure: AgentMeasure, from = 0): ChartSeries[] {
  const known = (values: number[]) => values.map((v, i) => (i < from ? null : v));
  const colored = rows.filter((r) => r.color !== REST).sort((a, b) => a.color.localeCompare(b.color));
  const rest = rows.filter((r) => r.color === REST);
  const lines: ChartSeries[] = colored.map((r) => ({ name: r.agent, color: r.color, values: known(r[measure]) }));
  if (rest.length) {
    lines.push({ name: rest.length === 1 ? rest[0].agent : "그 밖", color: REST, values: known(rest[0][measure].map((_, i) => sum(rest.map((r) => r[measure][i])))) });
  }
  return lines;
}

/** The line an agent is drawn in. */
export const lineOf = (rows: AgentRow[], agent: string | null) =>
  agent == null ? undefined : agentLines(rows, "recalls").some((l) => l.name === agent) ? agent : "그 밖";

export type Flag = { text: string; isOdd: boolean };

/** Searches from which a low share of answers means something. */
const ENOUGH = 10;

/** What is worth a look, by fixed rules and not by an AI. */
export function flagOf(a: AgentRow): Flag {
  const { recalls, saved } = a.total;
  if (!recalls && !saved) return { text: "기억을 쓴 적 없음", isOdd: false };
  if (!recalls) return { text: "찾은 기록 없음", isOdd: false };
  if (!saved) return { text: "찾기만 하고 안 남김", isOdd: true };
  if (recalls >= ENOUGH && a.recalls_found / recalls < 0.5) return { text: "빈손이 잦음", isOdd: true };
  return { text: "고르게 씀", isOdd: false };
}

/** Names that fit side by side. */
const MOST = 8;

/** Who wrote to whom: the names with the most letters, and how many each wrote to each. */
export function letterGrid(data: AgentsUsage) {
  const of = new Map<string, number>();
  for (const l of data.letters) for (const name of new Set([l.from_agent, l.to_agent])) of.set(name, (of.get(name) ?? 0) + l.n);
  const names = [...of].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([name]) => name);
  const shown = names.slice(0, MOST);
  const count = (from: string, to: string) => sum(data.letters.filter((l) => l.from_agent === from && l.to_agent === to).map((l) => l.n));
  return { names: shown, left: names.length - shown.length, rows: shown.map((from) => ({ from, label: displayName(from), counts: shown.map((to) => count(from, to)) })) };
}

/** Repositories the saved memories belong to, over all agents or for one. */
export function repoTotals(rows: AgentRow[], agent: string | null): { repo: string; n: number }[] {
  const map = new Map<string, number>();
  for (const r of rows) if (!agent || r.agent === agent) for (const { repo, n } of r.repos) map.set(repo, (map.get(repo) ?? 0) + n);
  return [...map].map(([repo, n]) => ({ repo, n })).sort((a, b) => b.n - a.n || a.repo.localeCompare(b.repo)).slice(0, MOST);
}
