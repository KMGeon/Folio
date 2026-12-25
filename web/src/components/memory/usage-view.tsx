"use client";

import { SegmentedControl, SegmentedControlItem } from "@astryxdesign/core/SegmentedControl";
import { Gauge } from "lucide-react";
import { useState } from "react";

import { BarChart, Dot } from "@/components/app/bar-chart";
import { MetricPanel } from "@/components/app/metric-panel";
import { PageHeader } from "@/components/app/page-header";
import { Quiet, Section } from "@/components/app/section";
import { EmptyState, ErrorState, LoadingState } from "@/components/app/states";
import { useUsage, type Usage } from "@/lib/api/memory";
import { formatNumber } from "@/lib/format";
import { timeZone } from "@/lib/time-zone";
import { cn } from "@/lib/utils";

import {
  JOB_STATES,
  dayRange,
  jobKindLabel,
  jobRows,
  purposeLabel,
  totalsByModel,
  workSeries,
  type Measure,
  type Total,
} from "./usage-stats";

const SPANS = [7, 30, 90];

const dayLabel = (day: string) => {
  const [, m, d] = day.split("-").map(Number);
  return `${m}월 ${d}일`;
};

/** "320ms", "1.8초". */
function latencyLabel(ms: number | null): string {
  if (ms == null) return "-";
  return ms < 1000 ? `${Math.round(ms)}ms` : `${(ms / 1000).toFixed(1)}초`;
}

/** AI calls the memory engine made and its job queue (`GET /api/usage`). */
export function UsageView() {
  const [days, setDays] = useState(30);
  const usage = useUsage(days);

  return (
    <>
      <PageHeader
        title="사용량"
        description="기억을 찾고 정리하는 데 AI를 얼마나 썼는지 봅니다."
        actions={
          <SegmentedControl label="기간" size="sm" value={String(days)} onChange={(v) => setDays(Number(v))}>
            {SPANS.map((d) => (
              <SegmentedControlItem key={d} value={String(d)} label={`${d}일`} />
            ))}
          </SegmentedControl>
        }
      />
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

const UNIT: Record<Measure, string> = { calls: "번", tokens: "" };

function Loaded({ usage, days }: { usage: Usage; days: number }) {
  const [measure, setMeasure] = useState<Measure>("calls");
  const rows = usage.usage;
  const models = totalsByModel(rows);
  const add = (pick: (t: Total) => number) => models.reduce((n, t) => n + pick(t), 0);
  const calls = add((t) => t.calls);
  const input = add((t) => t.input);
  const output = add((t) => t.output);
  const limited = add((t) => t.limited);
  const range = dayRange(new Date().toLocaleDateString("sv-SE", { timeZone: timeZone() }), days);
  const labels = range.map(dayLabel);
  // The newest bar is still filling up.
  labels[labels.length - 1] = "오늘";
  const series = workSeries(rows, range, measure);

  return (
    <div className="flex flex-col gap-3">
      {calls === 0 ? (
        <EmptyState title="이 기간에 AI 호출이 없습니다" />
      ) : (
        <>
          <div className="flex flex-col gap-3">
            <MetricPanel<Measure>
              label="AI 사용량"
              picked={measure}
              onPick={setMeasure}
              metrics={[
                { key: "calls", label: "AI 호출", value: formatNumber(calls), unit: "번", note: `하루 평균 ${formatNumber(Math.round(calls / days))}번` },
                {
                  key: "tokens",
                  label: "토큰",
                  value: formatNumber(input + output),
                  unit: "",
                  note: `읽기 ${formatNumber(input)}, 쓰기 ${formatNumber(output)}`,
                },
              ]}
            >
              <div className="grid gap-x-8 gap-y-4 xl:grid-cols-[minmax(0,1fr)_300px]">
                <BarChart
                  title={measure === "calls" ? "하루 AI 호출" : "하루 토큰"}
                  labels={labels}
                  unit={UNIT[measure]}
                  series={series}
                  hasLegend={false}
                />
                <WorkList series={series} unit={UNIT[measure]} />
              </div>
            </MetricPanel>
            {limited ? (
              <p className="flex items-center gap-2 text-[13px] text-danger">
                <Gauge aria-hidden className="size-4 shrink-0" />
                AI 회사의 속도 제한에 {formatNumber(limited)}번 걸렸습니다
              </p>
            ) : null}
          </div>
          <Section title="모델별">
            <ModelTable totals={models} />
          </Section>
        </>
      )}

      <Section title="작업 대기줄" note="기억을 정리하려고 뒤에서 도는 일입니다">
        <JobTable jobs={usage.jobs} />
      </Section>
    </div>
  );
}

/** What the AI was used for: the chart's legend, with what each kind of work is and its share. */
function WorkList({ series, unit }: { series: ReturnType<typeof workSeries>; unit: string }) {
  const rows = series.map((s) => ({ ...s, total: s.values.reduce((n, v) => n + v, 0) }));
  const all = rows.reduce((n, r) => n + r.total, 0);
  return (
    <ul aria-label="하는 일별" className="grid content-start gap-x-8 gap-y-3 sm:grid-cols-2 xl:grid-cols-1">
      {rows.map((r) => (
        <li key={r.name}>
          <p className="flex items-center gap-2">
            <Dot color={r.color} />
            <span className="font-semibold">{r.name}</span>
            <span className="ml-auto tabular-nums">
              {formatNumber(r.total)}
              {unit}
            </span>
            <span className="w-9 text-right text-fg-muted tabular-nums">{all ? Math.round((100 * r.total) / all) : 0}%</span>
          </p>
          <p className="mt-0.5 pl-4 text-[12px] text-fg-muted">{r.about}</p>
        </li>
      ))}
    </ul>
  );
}

const TH = "py-1.5 pr-4 font-medium whitespace-nowrap last:pr-0";
const TD = "py-2 pr-4 whitespace-nowrap last:pr-0";
const NUM = "text-right tabular-nums";

function ModelTable({ totals }: { totals: Total[] }) {
  return (
    // `relative` keeps the sideways scroll inside the card.
    <div className="relative overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="text-xs text-fg-muted">
          <tr className="border-b border-line">
            <th className={TH}>모델</th>
            <th className={TH}>회사</th>
            <th className={TH}>쓰임</th>
            <th className={cn(TH, NUM)}>호출</th>
            <th className={cn(TH, NUM)}>읽은 토큰</th>
            <th className={cn(TH, NUM)}>쓴 토큰</th>
            <th className={cn(TH, NUM)}>평균 응답</th>
          </tr>
        </thead>
        <tbody>
          {totals.map((t) => (
            <tr key={t.key} className="border-b border-line last:border-b-0">
              <td className={TD}>{t.model}</td>
              <td className={cn(TD, "text-fg-muted")}>{t.provider}</td>
              <td className={TD}>{purposeLabel(t.purpose)}</td>
              <td className={cn(TD, NUM)}>{formatNumber(t.calls)}</td>
              <td className={cn(TD, NUM)}>{formatNumber(t.input)}</td>
              <td className={cn(TD, NUM)}>{formatNumber(t.output)}</td>
              <td className={cn(TD, NUM)}>{latencyLabel(t.latency)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function JobTable({ jobs }: { jobs: Usage["jobs"] }) {
  if (!jobs.length) return <Quiet>작업이 없습니다</Quiet>;
  return (
    <div className="relative overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="text-xs text-fg-muted">
          <tr className="border-b border-line">
            <th className={TH}>작업</th>
            {JOB_STATES.map((s) => (
              <th key={s.key} className={cn(TH, NUM)}>
                {s.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {jobRows(jobs).map((row) => (
            <tr key={row.kind} className="border-b border-line last:border-b-0">
              <th scope="row" className={cn(TD, "font-normal")}>
                {jobKindLabel(row.kind)}
              </th>
              {JOB_STATES.map((s) => {
                const n = row.counts[s.key] ?? 0;
                return (
                  <td key={s.key} className={cn(TD, NUM, n === 0 ? "text-fg-faint" : s.key === "failed" && "text-danger")}>
                    {formatNumber(n)}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
