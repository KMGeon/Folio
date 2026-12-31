"use client";

import { Gauge } from "lucide-react";

import { BarRows } from "@/components/app/bar-rows";
import { ChartCard, type Sheet } from "@/components/app/chart-card";
import { ChartLegend, Dot } from "@/components/app/chart-parts";
import { DataTable, type TableColumn } from "@/components/app/data-table";
import { LineChart } from "@/components/app/line-chart";
import { Quiet, Section } from "@/components/app/section";
import { EmptyState } from "@/components/app/states";
import type { Usage } from "@/lib/api/memory";
import { formatCompact, formatMs, formatNumber, formatShare, formatUsd } from "@/lib/format";
import { cn } from "@/lib/utils";

import {
  JOB_STATES,
  USD,
  dayLabels,
  daysAfter,
  hasPrices,
  jobKindLabel,
  jobRows,
  pace,
  purposeColor,
  purposeLabel,
  shortDay,
  sum,
  totalsByModel,
  unpricedModels,
  waitPerDay,
  workSeries,
  type Total,
} from "./usage-stats";

/** AI 비용: where the money goes, how long a search waits, and what runs in the background. */
export function CostTab({ usage, days }: { usage: Usage; days: string[] }) {
  const rows = usage.usage;
  const models = totalsByModel(rows);
  const limited = sum(models.map((m) => m.limited));
  const unpriced = unpricedModels(rows);
  return (
    <>
      {models.length ? (
        <>
          {hasPrices(rows) ? (
            <div className="grid gap-3 lg:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)]">
              <Pace usage={usage} days={days} />
              <div className="grid grid-rows-[auto_1fr] gap-3">
                <DreamCall dreams={models.filter((m) => m.purpose === "dream")} />
                <DreamSpaces usage={usage} />
              </div>
            </div>
          ) : null}
          {unpriced.length ? <p className="text-[12px] text-fg-muted">공개 단가를 모르는 모델은 비용에서 뺐습니다: {unpriced.join(", ")}</p> : null}
          <Models models={models} />
          {limited ? (
            <p className="flex items-center gap-2 text-[13px] text-danger">
              <Gauge aria-hidden className="size-4 shrink-0" />
              AI 회사의 속도 제한에 {formatNumber(limited)}번 걸렸습니다
            </p>
          ) : null}
        </>
      ) : (
        <EmptyState title="이 기간에 AI 호출이 없습니다" />
      )}
      <div className="grid gap-3 lg:grid-cols-2">
        {models.length ? <Waits usage={usage} days={days} models={models} /> : null}
        <Section title="뒤에서 도는 일" note="기억을 정리하는 일의 대기줄" className={models.length ? undefined : "lg:col-span-2"}>
          <Jobs jobs={usage.jobs} />
        </Section>
      </div>
    </>
  );
}

// ---------- the money ----------

function Pace({ usage, days }: { usage: Usage; days: string[] }) {
  const perDay = workSeries(usage.usage, days, "cost").reduce((all, s) => all.map((v, i) => v + s.values[i]), days.map(() => 0));
  const p = pace(perDay);
  const labels = dayLabels(days);
  const ahead = p.ahead.length ? daysAfter(days[days.length - 1], p.ahead.length).map(shortDay) : [];
  return (
    <ChartCard
      title="쌓인 비용과 앞으로"
      note={`지금까지 ${formatUsd(p.total)}. 하루 ${formatUsd(p.average)}꼴이면 30일에 ${formatUsd(p.month)}입니다`}
      sheet={{ heads: ["날", "그날", "쌓인 비용"], rows: labels.map((l, i): Sheet["rows"][number] => [l, formatUsd(perDay[i]), formatUsd(p.spent[i])]).reverse() }}
    >
      <LineChart
        isFilled
        height="tall"
        title="쌓인 비용과 앞으로"
        labels={[...labels, ...ahead]}
        series={[{ name: "쌓인 비용", color: "var(--color-chart-1)", values: [...p.spent, ...p.ahead] }]}
        format={USD}
        guessFrom={ahead.length ? days.length : undefined}
      />
      <p className="mt-2 text-[12px] text-fg-muted">
        공개 단가에 쓴 토큰을 곱한 어림입니다. 무료로 받은 토큰과 할인은 빼지 않아 실제 청구보다 클 수 있습니다.
        {ahead.length ? " 점선은 하루 평균을 그대로 이은 것입니다." : null}
      </p>
    </ChartCard>
  );
}

const SIDES = [
  { key: "inputUsd" as const, name: "읽기", color: "var(--color-chart-3)" },
  { key: "outputUsd" as const, name: "쓰기", color: "var(--color-chart-rest)" },
];

function DreamCall({ dreams }: { dreams: Total[] }) {
  const title = "드림 한 번에 드는 돈";
  const add = (pick: (t: Total) => number | null) => sum(dreams.map((d) => pick(d) ?? 0));
  const [calls, usd] = [add((d) => d.calls), add((d) => d.usd)];
  if (!calls || !usd) return <Section title={title}><Quiet>{calls ? "드림이 쓰는 모델의 단가를 모릅니다" : "이 기간에 드림이 돌지 않았습니다"}</Quiet></Section>;
  return (
    <ChartCard title={title} note={`AI를 ${formatNumber(calls)}번 불러 ${formatUsd(usd)}`}>
      <p className="mb-2 font-pixel text-2xl leading-8 font-bold tabular-nums">{formatUsd(usd / calls)}</p>
      <BarRows
        isWhole
        label={title}
        rows={[
          {
            name: "비용",
            total: formatUsd(usd),
            parts: SIDES.map((s) => ({ name: s.name, value: add((d) => d[s.key]), color: s.color, text: formatUsd(add((d) => d[s.key])), share: formatShare(add((d) => d[s.key]), usd) })),
          },
        ]}
      />
      <ChartLegend label={title} items={SIDES} />
      <p className="mt-2 text-[12px] text-fg-muted">
        한 번에 토큰 {formatCompact(add((d) => d.input) / calls)} 개를 읽고 {formatCompact(add((d) => d.output) / calls)} 개를 씁니다.
      </p>
    </ChartCard>
  );
}

function DreamSpaces({ usage }: { usage: Usage }) {
  const title = "드림 비용이 큰 칸";
  const spaces = usage.dream_by_profile.filter((d) => d.usd).slice(0, 6);
  if (!spaces.length) return null;
  return (
    <ChartCard
      title={title}
      note="드림은 여러 에이전트의 노트를 함께 묶어 칸으로만 나눌 수 있습니다"
      sheet={{ heads: ["칸", "호출", "비용"], rows: usage.dream_by_profile.map((d): Sheet["rows"][number] => [d.profile, formatNumber(d.calls), formatUsd(d.usd)]) }}
    >
      <BarRows
        label={title}
        rows={spaces.map((d) => ({ name: d.profile, total: formatUsd(d.usd), parts: [{ name: d.profile, value: d.usd ?? 0, color: "var(--color-chart-3)", text: `${formatUsd(d.usd)} · ${formatNumber(d.calls)}번` }] }))}
      />
    </ChartCard>
  );
}

// ---------- by model ----------

const num = (text: string, className?: string) => <span className={cn("tabular-nums", className)}>{text}</span>;

function Models({ models }: { models: Total[] }) {
  const all = sum(models.map((m) => m.usd ?? 0));
  const columns: TableColumn<Total>[] = [
    {
      key: "purpose",
      header: "쓰임",
      minWidth: 150,
      renderCell: (t) => (
        <span className="flex items-center gap-2 font-semibold">
          <Dot color={purposeColor(t.purpose)} />
          {purposeLabel(t.purpose)}
        </span>
      ),
    },
    { key: "model", header: "모델", width: 190, renderCell: (t) => <span className="text-fg-muted">{t.model}</span> },
    { key: "usd", header: "비용", width: 110, align: "end", renderCell: (t) => num(formatUsd(t.usd)) },
    {
      key: "share",
      header: "비중",
      width: 170,
      renderCell: (t) =>
        t.usd == null ? null : (
          <span className="flex items-center gap-2">
            <span className="flex-1">
              <span className="block h-2 min-w-0.5" style={{ width: `${all ? (100 * t.usd) / all : 0}%`, background: purposeColor(t.purpose) }} />
            </span>
            {num(formatShare(t.usd, all), "w-13 text-right")}
          </span>
        ),
    },
    { key: "hundred", header: "100번에", width: 110, align: "end", renderCell: (t) => num(formatUsd(t.usd == null || !t.calls ? null : (100 * t.usd) / t.calls)) },
    { key: "calls", header: "호출", width: 90, align: "end", renderCell: (t) => num(formatNumber(t.calls)) },
    { key: "input", header: "읽은 토큰", width: 120, align: "end", renderCell: (t) => num(formatNumber(t.input)) },
    { key: "output", header: "쓴 토큰", width: 110, align: "end", renderCell: (t) => num(formatNumber(t.output), t.output ? undefined : "text-fg-faint") },
    { key: "latency", header: "평균 응답", width: 100, align: "end", renderCell: (t) => num(formatMs(t.latency)) },
  ];
  return (
    <Section title="무엇에 얼마" note="비용이 큰 순서">
      <DataTable
        isBare
        label="무엇에 얼마"
        rows={models}
        columns={columns}
        rowKey={(t) => t.key}
        renderNarrow={(t) => (
          <>
            <p className="flex items-center gap-2">
              <Dot color={purposeColor(t.purpose)} />
              <span className="font-semibold">{purposeLabel(t.purpose)}</span>
              {num(formatUsd(t.usd), "ml-auto")}
              {num(t.usd == null ? "-" : formatShare(t.usd, all), "w-13 text-right text-fg-muted")}
            </p>
            <p className="mt-0.5 truncate pl-4 text-[12px] text-fg-muted tabular-nums">
              {formatNumber(t.calls)}번 · {t.model} · {formatMs(t.latency)}
            </p>
          </>
        )}
      />
    </Section>
  );
}

// ---------- waiting and background work ----------

const STEPS = [
  { purpose: "rerank", color: "var(--color-chart-2)" },
  { purpose: "recall_embed", color: "var(--color-chart-1)" },
];

function Waits({ usage, days, models }: { usage: Usage; days: string[]; models: Total[] }) {
  const title = "찾을 때 기다리는 시간";
  const steps = STEPS.flatMap((s) => {
    const mine = models.filter((m) => m.purpose === s.purpose && m.latency != null);
    const calls = sum(mine.map((m) => m.calls));
    return calls ? [{ ...s, average: sum(mine.map((m) => m.calls * (m.latency ?? 0))) / calls }] : [];
  });
  if (!steps.length) return <Section title={title}><Quiet>이 기간에 잰 시간이 없습니다</Quiet></Section>;
  const labels = dayLabels(days);
  const series = steps.map((s) => ({ name: purposeLabel(s.purpose), color: s.color, values: waitPerDay(usage.usage, days, s.purpose) }));
  const all = formatMs(sum(steps.map((s) => s.average)));
  return (
    <ChartCard
      title={title}
      note={steps.length > 1 ? `평균 ${steps.map((s) => formatMs(s.average)).join(" + ")} = ${all}` : `평균 ${all}`}
      sheet={{ heads: ["날", ...series.map((s) => s.name)] as Sheet["heads"], rows: labels.map((l, i): Sheet["rows"][number] => [l, ...series.map((s) => formatMs(s.values[i]))]).reverse() }}
    >
      <LineChart height="low" title={title} labels={labels} series={series} format={{ value: formatMs }} />
    </ChartCard>
  );
}

type JobRow = ReturnType<typeof jobRows>[number];
const JOB_COLUMNS: TableColumn<JobRow>[] = [
  { key: "kind", header: "작업", minWidth: 130, renderCell: (row) => jobKindLabel(row.kind) },
  ...JOB_STATES.map((s) => ({
    key: s.key,
    header: s.label,
    width: 86,
    align: "end" as const,
    renderCell: (row: JobRow) => {
      const n = row.counts[s.key] ?? 0;
      return num(formatNumber(n), n === 0 ? "text-fg-faint" : s.key === "failed" ? "text-danger" : undefined);
    },
  })),
];

function Jobs({ jobs }: { jobs: Usage["jobs"] }) {
  if (!jobs.length) return <Quiet>작업이 없습니다</Quiet>;
  return (
    <DataTable
      isBare
      label="뒤에서 도는 일"
      rows={jobRows(jobs)}
      columns={JOB_COLUMNS}
      rowKey={(row) => row.kind}
      renderNarrow={(row) => (
        <>
          <p>{jobKindLabel(row.kind)}</p>
          <p className="mt-0.5 flex gap-x-3 text-[12px] text-fg-muted tabular-nums">
            {JOB_STATES.map((s) => (
              <span key={s.key} className={s.key === "failed" && row.counts[s.key] ? "text-danger" : undefined}>
                {s.label} {formatNumber(row.counts[s.key] ?? 0)}
              </span>
            ))}
          </p>
        </>
      )}
    />
  );
}
