import type { Series } from "@/components/app/bar-chart";
import type { ChartFormat } from "@/components/app/chart-parts";
import type { Usage, UsageRow } from "@/lib/api/memory";
import { formatCompact, formatNumber, formatUsd } from "@/lib/format";

export const sum = (values: readonly number[]) => values.reduce((n, v) => n + v, 0);

// ---------- days ----------

/** The last `days` days up to `today` (`YYYY-MM-DD`), oldest first, so a day without calls is still a bar. */
export function dayRange(today: string, days: number): string[] {
  const end = Date.parse(`${today}T00:00:00Z`);
  return Array.from({ length: days }, (_, i) => new Date(end - (days - 1 - i) * 86_400_000).toISOString().slice(0, 10));
}

/** The days to draw: none before the first record, which would only be empty ground. */
export function drawnDays(today: string, days: number, first: string | null): string[] {
  const range = dayRange(today, days);
  return first ? range.filter((d, i) => d >= first || i === range.length - 1) : range;
}

/** "12월 30일", without a year whatever the year: there is no room for it under an axis. */
export const shortDay = (day: string) => {
  const [, m, d] = day.split("-").map(Number);
  return `${m}월 ${d}일`;
};

/** "12월 30일", "오늘": the newest day is still filling up. */
export const dayLabels = (days: string[]) => days.map((d, i) => (i === days.length - 1 ? "오늘" : shortDay(d)));

// ---------- what the calls were for ----------

type Work = "search" | "index" | "dream" | "extract" | "rest";

/** The kinds of work, in the order they stack. The colours never change with the data. */
export const WORKS: { key: Work; label: string; about: string; color: string }[] = [
  { key: "search", label: "검색", about: "물음에 맞는 기억을 찾고 순위를 매깁니다", color: "var(--color-chart-1)" },
  { key: "index", label: "색인", about: "새 기억을 뜻으로 찾을 수 있게 바꿔 둡니다", color: "var(--color-chart-2)" },
  { key: "dream", label: "드림", about: "노트를 모아 페이지로 묶습니다", color: "var(--color-chart-3)" },
  { key: "extract", label: "노트 뽑기", about: "대화에서 남길 사실을 고릅니다", color: "var(--color-chart-4)" },
  { key: "rest", label: "그 밖", about: "한 일 정리, 기억에 답하기, 오늘 스탠드업, AI 연결 확인 등", color: "var(--color-chart-rest)" },
];

const PURPOSE: Record<string, { work: Work; label: string }> = {
  recall_embed: { work: "search", label: "검색어 바꾸기" },
  rerank: { work: "search", label: "순위 매기기" },
  embed: { work: "index", label: "색인" },
  extract: { work: "extract", label: "노트 뽑기" },
  dream: { work: "dream", label: "드림" },
  worklog: { work: "rest", label: "한 일 정리" },
  answer: { work: "rest", label: "기억에 답하기" },
  standup: { work: "rest", label: "스탠드업" },
  check: { work: "rest", label: "연결 확인" },
};

const purposeOf = (code: string) => (Object.hasOwn(PURPOSE, code) ? PURPOSE[code] : { work: "rest" as const, label: code });
export const purposeLabel = (code: string) => purposeOf(code).label;
export const purposeColor = (code: string) => WORKS.find((w) => w.key === purposeOf(code).work)!.color;

// ---------- what is measured ----------

export type Measure = "cost" | "calls" | "tokens";

const tokensOf = (r: UsageRow) => (r.input_tokens ?? 0) + (r.output_tokens ?? 0);
const usdOf = (r: UsageRow) => (r.input_usd ?? 0) + (r.output_usd ?? 0);
const MEASURE: Record<Measure, (r: UsageRow) => number> = { cost: usdOf, calls: (r) => r.calls, tokens: tokensOf };

export const TIMES: ChartFormat = { value: (n) => `${formatNumber(n)}번`, axis: formatCompact };
export const USD: ChartFormat = { value: formatUsd, axis: (n) => `$${n}`, least: 0.01 };
export const FORMAT: Record<Measure, ChartFormat> = { cost: USD, calls: TIMES, tokens: { value: formatCompact } };

/** Calls that used tokens of a model whose price is not known: their money is missing from every sum. */
const isUnpriced = (r: UsageRow) => tokensOf(r) > 0 && r.input_usd == null && r.output_usd == null;
export const unpricedModels = (rows: UsageRow[]) => [...new Set(rows.filter(isUnpriced).map((r) => r.model))].sort();
/** Whether any price is known at all; without one there is no money to draw. */
export const hasPrices = (rows: UsageRow[]) => rows.some((r) => r.input_usd != null || r.output_usd != null);
export const totalOf = (series: WorkSeries[]) => sum(series.map((s) => s.total ?? 0));

function perDay(rows: UsageRow[], days: string[], pick: (r: UsageRow) => number): number[] {
  const at = new Map(days.map((d, i) => [d, i]));
  const out = days.map(() => 0);
  for (const r of rows) {
    const i = at.get(r.day);
    if (i != null) out[i] += pick(r);
  }
  return out;
}

export type WorkSeries = Series & {
  key: Work;
  about: string;
  /** Null: money for models whose price is not known. */
  total: number | null;
};

/** One series per kind of work that has any calls, the same kinds and colours for every measure. */
export function workSeries(rows: UsageRow[], days: string[], measure: Measure): WorkSeries[] {
  const mine = (key: Work) => rows.filter((r) => purposeOf(r.purpose).work === key);
  return WORKS.filter((w) => mine(w.key).some((r) => r.calls > 0)).map((w) => {
    const values = perDay(mine(w.key), days, MEASURE[measure]);
    const isUnknown = measure === "cost" && !hasPrices(mine(w.key)) && mine(w.key).some(isUnpriced);
    return { key: w.key, name: w.label, about: w.about, color: w.color, values, total: isUnknown ? null : sum(values) };
  });
}

/** How often something was searched for, day by day: every search turns its words into a vector once. */
export const searchesPerDay = (rows: UsageRow[], days: string[]) => perDay(rows.filter((r) => r.purpose === "recall_embed"), days, (r) => r.calls);

// ---------- by model ----------

export type Total = {
  key: string;
  provider: string;
  model: string;
  purpose: string;
  calls: number;
  input: number;
  output: number;
  limited: number;
  latency: number | null;
  /** Null: the price is not known. */
  inputUsd: number | null;
  outputUsd: number | null;
  usd: number | null;
};

const plus = (a: number | null, b: number | null) => (a == null && b == null ? null : (a ?? 0) + (b ?? 0));

/** Rows summed over the days, per provider · model · purpose: the most expensive first, then the most called. */
export function totalsByModel(rows: UsageRow[]): Total[] {
  const map = new Map<string, Total & { timed: number; time: number }>();
  for (const r of rows) {
    const key = `${r.provider}\u0000${r.model}\u0000${r.purpose}`;
    const t = map.get(key) ?? {
      key, provider: r.provider, model: r.model, purpose: r.purpose, calls: 0, input: 0, output: 0, limited: 0, latency: null, inputUsd: null, outputUsd: null, usd: null, timed: 0, time: 0,
    };
    t.calls += r.calls;
    t.input += r.input_tokens ?? 0;
    t.output += r.output_tokens ?? 0;
    t.limited += r.rate_limited ?? 0;
    t.inputUsd = plus(t.inputUsd, r.input_usd);
    t.outputUsd = plus(t.outputUsd, r.output_usd);
    t.usd = plus(t.inputUsd, t.outputUsd);
    if (r.avg_latency_ms != null) {
      t.timed += r.calls;
      t.time += r.calls * r.avg_latency_ms;
    }
    map.set(key, t);
  }
  return [...map.values()]
    .map(({ timed, time, ...t }) => ({ ...t, latency: timed ? time / timed : null }))
    .sort((a, b) => (b.usd ?? -1) - (a.usd ?? -1) || b.calls - a.calls || a.key.localeCompare(b.key));
}

/** The average wait of one kind of call, day by day; null on a day without one. */
export function waitPerDay(rows: UsageRow[], days: string[], purpose: string): (number | null)[] {
  const timed = rows.filter((r) => r.purpose === purpose && r.avg_latency_ms != null);
  const calls = perDay(timed, days, (r) => r.calls);
  return perDay(timed, days, (r) => r.calls * (r.avg_latency_ms ?? 0)).map((time, i) => (calls[i] ? time / calls[i] : null));
}

// ---------- where the money is going ----------

const MONTH = 30;

/** What was spent so far, added up day by day, and on to the 30th day at the same average. */
export function pace(perDay: number[]) {
  let sofar = 0;
  const spent = perDay.map((v) => (sofar += v));
  const average = perDay.length ? sofar / perDay.length : 0;
  const ahead = Array.from({ length: Math.max(0, MONTH - perDay.length) }, (_, i) => sofar + average * (i + 1));
  return { total: sofar, average, month: average * MONTH, spent, ahead };
}

/** The `count` days after `day`. */
export const daysAfter = (day: string, count: number) => dayRange(new Date(Date.parse(`${day}T00:00:00Z`) + count * 86_400_000).toISOString().slice(0, 10), count);

// ---------- background jobs ----------

const JOB_KIND: Record<string, string> = {
  extract: "노트 뽑기",
  dream: "드림",
  worklog: "한 일 정리",
  reindex: "색인 다시 만들기",
  redact: "가리기",
  purge: "지우기",
  switch_index: "검색용 AI 바꾸기",
};
export const jobKindLabel = (kind: string) => (Object.hasOwn(JOB_KIND, kind) ? JOB_KIND[kind] : kind);

export const JOB_STATES = [
  { key: "queued", label: "대기" },
  { key: "running", label: "도는 중" },
  { key: "done", label: "끝남" },
  { key: "failed", label: "실패" },
] as const;

/** One row per kind of job with the number in each state. */
export function jobRows(jobs: Usage["jobs"]): { kind: string; counts: Record<string, number> }[] {
  const map = new Map<string, Record<string, number>>();
  for (const j of jobs) map.set(j.kind, { ...map.get(j.kind), [j.status]: j.n });
  return [...map].map(([kind, counts]) => ({ kind, counts }));
}

export const jobsIn = (jobs: Usage["jobs"], status: string) => sum(jobs.filter((j) => j.status === status).map((j) => j.n));
