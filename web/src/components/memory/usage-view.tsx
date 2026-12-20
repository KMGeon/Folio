"use client";

import { SegmentedControl, SegmentedControlItem } from "@astryxdesign/core/SegmentedControl";
import { useState } from "react";

import { PageHeader } from "@/components/app/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/app/states";
import { useUsage, type Usage, type UsageRow } from "@/lib/api/memory";
import { formatNumber } from "@/lib/format";

const SPANS = [7, 30, 90];

type Total = { key: string; provider: string; model: string; purpose: string; calls: number; input: number; output: number; limited: number };

/** Rows summed over the days, per provider · model · purpose, most calls first. */
export function totalsByModel(rows: UsageRow[]): Total[] {
  const map = new Map<string, Total>();
  for (const r of rows) {
    const key = `${r.provider}\u0000${r.model}\u0000${r.purpose}`;
    const t = map.get(key) ?? { key, provider: r.provider, model: r.model, purpose: r.purpose, calls: 0, input: 0, output: 0, limited: 0 };
    t.calls += r.calls;
    t.input += r.input_tokens ?? 0;
    t.output += r.output_tokens ?? 0;
    t.limited += r.rate_limited ?? 0;
    map.set(key, t);
  }
  return [...map.values()].sort((a, b) => b.calls - a.calls || a.key.localeCompare(b.key));
}

/** Calls per day, oldest first. */
export function callsByDay(rows: UsageRow[]): { day: string; calls: number }[] {
  const map = new Map<string, number>();
  for (const r of rows) map.set(r.day, (map.get(r.day) ?? 0) + r.calls);
  return [...map.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([day, calls]) => ({ day, calls }));
}

/** AI calls the memory engine made (embeddings, extraction, dream) and its job queue (`GET /api/usage`). */
export function UsageView() {
  const [days, setDays] = useState(30);
  const usage = useUsage(days);

  return (
    <>
      <PageHeader title="사용량" description="기억 엔진이 부른 AI(임베딩·추출·드림)와 작업 큐 상태입니다." />
      <div className="mb-4">
        <SegmentedControl label="기간" value={String(days)} onChange={(v) => setDays(Number(v))}>
          {SPANS.map((d) => (
            <SegmentedControlItem key={d} value={String(d)} label={`${d}일`} />
          ))}
        </SegmentedControl>
      </div>
      {usage.isPending ? (
        <LoadingState />
      ) : usage.isError ? (
        <ErrorState error={usage.error} onRetry={() => void usage.refetch()} />
      ) : (
        <Loaded usage={usage.data} days={days} />
      )}
    </>
  );
}

function Loaded({ usage, days }: { usage: Usage; days: number }) {
  const totals = totalsByModel(usage.usage);
  const daily = callsByDay(usage.usage);
  const peak = Math.max(1, ...daily.map((d) => d.calls));
  const all = totals.reduce((n, t) => n + t.calls, 0);

  return (
    <div className="flex flex-col gap-4">
      <section aria-label="AI 호출" className="flex flex-col gap-3 rounded-lg border border-line bg-surface p-5">
        <h2 className="text-[15px] font-semibold">
          AI 호출 · 최근 {days}일 <span className="text-fg-muted tabular-nums">{formatNumber(all)}번</span>
        </h2>
        {totals.length === 0 ? (
          <EmptyState title="이 기간에 AI 호출이 없습니다" />
        ) : (
          <>
            <ol aria-label="하루 호출 수" className="flex h-24 items-end gap-0.5">
              {daily.map((d) => (
                <li
                  key={d.day}
                  title={`${d.day} · ${formatNumber(d.calls)}번`}
                  aria-label={`${d.day} ${formatNumber(d.calls)}번`}
                  className="min-w-1 flex-1 rounded-t bg-brand/70"
                  style={{ height: `${Math.max(4, (d.calls / peak) * 100)}%` }}
                />
              ))}
            </ol>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="text-xs text-fg-muted">
                  <tr className="border-b border-line">
                    <th className="py-2 pr-3 font-medium">제공자</th>
                    <th className="py-2 pr-3 font-medium">모델</th>
                    <th className="py-2 pr-3 font-medium">용도</th>
                    <th className="py-2 pr-3 text-right font-medium">호출</th>
                    <th className="py-2 pr-3 text-right font-medium">입력 토큰</th>
                    <th className="py-2 pr-3 text-right font-medium">출력 토큰</th>
                    <th className="py-2 text-right font-medium">속도 제한</th>
                  </tr>
                </thead>
                <tbody>
                  {totals.map((t) => (
                    <tr key={t.key} className="border-b border-line last:border-b-0">
                      <td className="py-2 pr-3">{t.provider}</td>
                      <td className="py-2 pr-3">{t.model}</td>
                      <td className="py-2 pr-3">{t.purpose}</td>
                      <td className="py-2 pr-3 text-right tabular-nums">{formatNumber(t.calls)}</td>
                      <td className="py-2 pr-3 text-right tabular-nums">{formatNumber(t.input)}</td>
                      <td className="py-2 pr-3 text-right tabular-nums">{formatNumber(t.output)}</td>
                      <td className={t.limited ? "py-2 text-right text-danger tabular-nums" : "py-2 text-right tabular-nums"}>
                        {formatNumber(t.limited)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </section>

      <section aria-label="작업 큐" className="flex flex-col gap-3 rounded-lg border border-line bg-surface p-5">
        <h2 className="text-[15px] font-semibold">작업 큐</h2>
        {usage.jobs.length === 0 ? (
          <p className="text-sm text-fg-muted">작업이 없습니다</p>
        ) : (
          <ul className="flex flex-wrap gap-2">
            {usage.jobs.map((j) => (
              <li
                key={`${j.kind}:${j.status}`}
                className={
                  j.status === "failed"
                    ? "rounded-full border border-danger px-3 py-1 text-[13px] text-danger"
                    : "rounded-full border border-line px-3 py-1 text-[13px]"
                }
              >
                {j.kind} · {j.status} <span className="tabular-nums">{formatNumber(j.n)}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
