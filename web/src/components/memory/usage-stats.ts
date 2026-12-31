import type { Series } from "@/components/app/bar-chart";
import type { Usage, UsageRow } from "@/lib/api/memory";

export type Total = { key: string; provider: string; model: string; purpose: string; calls: number; input: number; output: number; limited: number; latency: number | null };

/** Rows summed over the days, per provider · model · purpose, most calls first. */
export function totalsByModel(rows: UsageRow[]): Total[] {
  const map = new Map<string, Total & { timed: number; time: number }>();
  for (const r of rows) {
    const key = `${r.provider}\u0000${r.model}\u0000${r.purpose}`;
    const t = map.get(key) ?? { key, provider: r.provider, model: r.model, purpose: r.purpose, calls: 0, input: 0, output: 0, limited: 0, latency: null, timed: 0, time: 0 };
    t.calls += r.calls;
    t.input += r.input_tokens ?? 0;
    t.output += r.output_tokens ?? 0;
    t.limited += r.rate_limited ?? 0;
    if (r.avg_latency_ms != null) {
      t.timed += r.calls;
      t.time += r.calls * r.avg_latency_ms;
    }
    map.set(key, t);
  }
  return [...map.values()]
    .map(({ timed, time, ...t }) => ({ ...t, latency: timed ? time / timed : null }))
    .sort((a, b) => b.calls - a.calls || a.key.localeCompare(b.key));
}

type Work = "search" | "organize" | "index" | "standup" | "other";

/** What the calls were for, in the order they stack. The colours never change with the data. */
export const WORKS: { key: Work; label: string; about: string; color: string }[] = [
  { key: "search", label: "검색", about: "물음에 맞는 기억을 찾고 순위를 매깁니다", color: "var(--color-chart-1)" },
  { key: "index", label: "색인", about: "새 기억을 뜻으로 찾을 수 있게 바꿔 둡니다", color: "var(--color-chart-2)" },
  { key: "organize", label: "정리", about: "대화에서 노트를 뽑아 드림이 페이지로 묶고, 하루의 한 일을 적습니다", color: "var(--color-chart-3)" },
  { key: "standup", label: "스탠드업", about: "홈의 오늘 스탠드업을 씁니다", color: "var(--color-chart-4)" },
  { key: "other", label: "그 밖", about: "AI 연결 확인 등", color: "var(--color-chart-rest)" },
];

const PURPOSE: Record<string, { work: Work; label: string }> = {
  recall_embed: { work: "search", label: "검색어 바꾸기" },
  rerank: { work: "search", label: "순위 매기기" },
  embed: { work: "index", label: "색인" },
  extract: { work: "organize", label: "노트 뽑기" },
  dream: { work: "organize", label: "드림" },
  worklog: { work: "organize", label: "한 일 정리" },
  standup: { work: "standup", label: "스탠드업" },
  check: { work: "other", label: "연결 확인" },
};

const purposeOf = (code: string) => (Object.hasOwn(PURPOSE, code) ? PURPOSE[code] : { work: "other" as const, label: code });
export const purposeLabel = (code: string) => purposeOf(code).label;

/** The last `days` days up to `today` (`YYYY-MM-DD`), oldest first, so a day without calls is still a bar. */
export function dayRange(today: string, days: number): string[] {
  const end = Date.parse(`${today}T00:00:00Z`);
  return Array.from({ length: days }, (_, i) => new Date(end - (days - 1 - i) * 86_400_000).toISOString().slice(0, 10));
}

function perDay(rows: UsageRow[], days: string[], pick: (r: UsageRow) => number): number[] {
  const at = new Map(days.map((d, i) => [d, i]));
  const out = days.map(() => 0);
  for (const r of rows) {
    const i = at.get(r.day);
    if (i != null) out[i] += pick(r);
  }
  return out;
}

const tokens = (r: UsageRow) => (r.input_tokens ?? 0) + (r.output_tokens ?? 0);
export type Measure = "calls" | "tokens";

/** One series per kind of work that has any calls, the same kinds and colours for calls and tokens. */
export function workSeries(rows: UsageRow[], days: string[], measure: Measure): (Series & { about: string })[] {
  const mine = (key: Work) => rows.filter((r) => purposeOf(r.purpose).work === key);
  return WORKS.filter((w) => mine(w.key).some((r) => r.calls > 0)).map((w) => ({
    name: w.label,
    about: w.about,
    color: w.color,
    values: perDay(mine(w.key), days, measure === "calls" ? (r) => r.calls : tokens),
  }));
}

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
