import type { Series } from "@/components/app/bar-chart";
import type { Trend } from "@/lib/api/memory";

const COLORS = ["var(--color-chart-1)", "var(--color-chart-2)", "var(--color-chart-3)", "var(--color-chart-4)"];
const REST = { name: "그 밖", color: "var(--color-chart-rest)" };
/** The agents folio has plugins for keep the first colours on every span and profile. */
const KNOWN = ["claude-code", "antigravity", "codex"];

const rank = (agent: string) => (KNOWN.includes(agent) ? KNOWN.indexOf(agent) : KNOWN.length);

/** One series per agent: the four that saved most in a fixed order, the others added up as 그 밖. */
export function agentSeries(trend: Trend): Series[] {
  const top = trend.agents
    .slice(0, COLORS.length)
    .sort((a, b) => rank(a.agent) - rank(b.agent) || a.agent.localeCompare(b.agent));
  const series = top.map((a, i) => ({ name: a.agent, color: COLORS[i], values: a.counts }));
  const rest = trend.agents.slice(COLORS.length);
  if (rest.length) series.push({ ...REST, values: totals(trend, rest) });
  return series;
}

/** Everything saved in each bucket, whoever saved it. */
export function totals(trend: Trend, agents = trend.agents): number[] {
  return trend.buckets.map((_, i) => agents.reduce((n, a) => n + a.counts[i], 0));
}

/** "오전 9시", "12월 24일", "2026년 12월". */
export function bucketLabel(bucket: string, unit: Trend["unit"]): string {
  if (unit === "hour") {
    const h = Number(bucket);
    return `${h < 12 ? "오전" : "오후"} ${h % 12 === 0 ? 12 : h % 12}시`;
  }
  const [y, m, d] = bucket.split("-").map(Number);
  return unit === "day" ? `${m}월 ${d}일` : `${y}년 ${m}월`;
}
