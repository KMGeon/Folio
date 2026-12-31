"use client";

import type { UseQueryResult } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { BarChart } from "@/components/app/bar-chart";
import { BarRows } from "@/components/app/bar-rows";
import { ChartCard, SheetTable, TableSwitch, type Sheet } from "@/components/app/chart-card";
import { ChartLegend, Dot } from "@/components/app/chart-parts";
import { LineChart } from "@/components/app/line-chart";
import { MetricPanel } from "@/components/app/metric-panel";
import { Quiet, Section } from "@/components/app/section";
import { EmptyState } from "@/components/app/states";
import type { AgentsUsage, Usage } from "@/lib/api/memory";
import { formatCompact, formatNumber, formatShare, formatUsd } from "@/lib/format";

import { agentRows, flagOf, unnamed, type AgentRow } from "./agent-stats";
import { FORMAT, TIMES, dayLabels, hasPrices, jobsIn, pace, searchesPerDay, sum, totalOf, totalsByModel, workSeries, type Measure, type WorkSeries } from "./usage-stats";

type Metric = Measure | "searches";

/** 한눈에: three findings, the numbers over time, and the same work measured three ways. */
export function OverviewTab({ usage, days, agents, pathname }: { usage: Usage; days: string[]; agents: UseQueryResult<AgentsUsage>; pathname: string }) {
  const rows = usage.usage;
  const cost = workSeries(rows, days, "cost");
  const calls = workSeries(rows, days, "calls");
  const people = agents.data ? agentRows(agents.data) : null;

  return (
    <>
      <Findings usage={usage} cost={cost} calls={calls} people={people} pathname={pathname} />
      {calls.length ? <Numbers usage={usage} days={days} people={people} data={agents.data} /> : <EmptyState title="이 기간에 AI 호출이 없습니다" />}
      <div className="grid gap-3 lg:grid-cols-2">
        {calls.length ? <ThreeWays cost={cost} calls={calls} tokens={workSeries(rows, days, "tokens")} /> : null}
        <Activity people={people} isError={agents.isError} />
      </div>
    </>
  );
}

// ---------- the three findings ----------

function Findings({ usage, cost, calls, people, pathname }: { usage: Usage; cost: WorkSeries[]; calls: WorkSeries[]; people: AgentRow[] | null; pathname: string }) {
  const items = [
    { about: "돈", href: `${pathname}?tab=cost`, ...moneyFinding(usage, cost, calls) },
    { about: "에이전트", href: `${pathname}?tab=agents`, ...agentFinding(people) },
    { about: "상태", href: `${pathname}?tab=cost`, ...stateFinding(usage) },
  ];
  return (
    <section aria-label="요점" className="grid overflow-hidden rounded-lg border border-line bg-surface max-sm:divide-y max-sm:divide-line sm:grid-cols-3 sm:divide-x sm:divide-line">
      {items.map((i) => (
        <Link key={i.about} href={i.href} className="min-w-0 px-4 py-3 outline-none hover:bg-raised focus-visible:ring-2 focus-visible:ring-fg focus-visible:ring-inset">
          <span className="block text-[12px] text-fg-muted">{i.about}</span>
          <span className="my-0.5 block text-lg font-semibold break-keep wrap-anywhere text-balance">{i.text}</span>
          <span className="block text-[12px] text-fg-muted">{i.note}</span>
        </Link>
      ))}
    </section>
  );
}

function moneyFinding(usage: Usage, cost: WorkSeries[], calls: WorkSeries[]) {
  if (!usage.usage.length) return { text: "쓴 돈이 없습니다", note: "이 기간에 AI를 부르지 않았습니다" };
  const top = [...cost].sort((a, b) => (b.total ?? 0) - (a.total ?? 0))[0];
  if (!hasPrices(usage.usage) || !top?.total) return { text: "비용을 어림할 수 없습니다", note: "쓰는 모델의 공개 단가를 모릅니다" };
  const share = (series: WorkSeries[]) => formatShare(series.find((s) => s.key === top.key)?.total ?? 0, totalOf(series));
  return { text: `가장 비싼 일은 ${top.name}`, note: `비용의 ${share(cost)}, 호출로는 ${share(calls)}입니다` };
}

function agentFinding(people: AgentRow[] | null) {
  if (!people) return { text: "에이전트별 기록을 읽는 중입니다", note: "" };
  const finds = sum(people.map((p) => p.total.recalls));
  const by = finds ? ("recalls" as const) : ("saved" as const);
  const top = [...people].sort((a, b) => b.total[by] - a.total[by])[0];
  if (!top?.total[by]) return { text: "아직 에이전트가 쓴 기록이 없습니다", note: "시작하기에서 에이전트를 연결하면 쌓입니다" };
  const odd = people.find((p) => flagOf(p).isOdd);
  const share = formatShare(top.total[by], sum(people.map((p) => p.total[by])));
  return {
    text: `가장 많이 ${finds ? "찾은" : "남긴"} 에이전트는 ${top.agent}`,
    note: `이름 있는 ${finds ? "찾기" : "기억"}의 ${share}${odd ? ` · 살펴볼 곳: ${odd.agent} (${flagOf(odd).text})` : ""}`,
  };
}

function stateFinding(usage: Usage) {
  const failed = jobsIn(usage.jobs, "failed");
  const waiting = jobsIn(usage.jobs, "queued");
  const limited = sum(totalsByModel(usage.usage).map((t) => t.limited));
  return {
    text: failed ? `실패한 일이 ${formatNumber(failed)}개 있습니다` : "실패한 일이 없습니다",
    note: `뒤에서 기다리는 일 ${formatNumber(waiting)}개 · 속도 제한 ${formatNumber(limited)}번`,
  };
}

// ---------- the numbers over time ----------

const CHART: Record<Metric, string> = { cost: "하루 비용", searches: "하루에 기억을 찾은 횟수", calls: "하루 AI 호출", tokens: "하루 토큰" };

function Numbers({ usage, days, people, data }: { usage: Usage; days: string[]; people: AgentRow[] | null; data: AgentsUsage | undefined }) {
  const isPriced = hasPrices(usage.usage);
  const [picked, setPicked] = useState<Metric>(isPriced ? "cost" : "calls");
  const [isTable, setTable] = useState(false);
  const rows = usage.usage;
  const labels = dayLabels(days);
  const totals = totalsByModel(rows);
  const add = (pick: (t: (typeof totals)[number]) => number) => sum(totals.map(pick));
  const money = pace(workSeries(rows, days, "cost").reduce((all, s) => all.map((v, i) => v + s.values[i]), days.map(() => 0)));
  const searches = searchesPerDay(rows, days);
  const perDay = (n: number) => `하루 평균 ${formatNumber(Math.round(n / days.length))}번`;

  const series = picked === "searches" ? [{ name: "기억 찾기", color: "var(--color-chart-1)", values: searches }] : workSeries(rows, days, picked);
  const format = picked === "searches" ? TIMES : FORMAT[picked];
  const sheet: Sheet = {
    heads: ["날", ...series.map((s) => s.name)],
    rows: labels.map((l, i): Sheet["rows"][number] => [l, ...series.map((s) => format.value(s.values[i]))]).reverse(),
  };

  return (
    <MetricPanel<Metric>
      label="사용량"
      picked={picked}
      onPick={setPicked}
      action={<TableSwitch title={CHART[picked]} isTable={isTable} onChange={setTable} />}
      metrics={[
        { key: "cost", label: "비용 (어림)", value: isPriced ? formatUsd(money.total) : null, unit: "", note: isPriced ? `이대로면 30일에 ${formatUsd(money.month)}` : "단가를 모릅니다" },
        { key: "searches", label: "기억 찾기", value: formatNumber(sum(searches)), unit: "번", note: perDay(sum(searches)) },
        { key: "calls", label: "AI 호출", value: formatNumber(add((t) => t.calls)), unit: "번", note: perDay(add((t) => t.calls)) },
        {
          key: "tokens",
          label: "토큰",
          value: formatCompact(add((t) => t.input + t.output)),
          unit: "",
          note: `읽기 ${formatCompact(add((t) => t.input))}, 쓰기 ${formatCompact(add((t) => t.output))}`,
        },
      ]}
    >
      {isTable ? (
        <SheetTable label={CHART[picked]} sheet={sheet} />
      ) : (
        <div className="grid gap-x-8 gap-y-4 xl:grid-cols-[minmax(0,1fr)_300px]">
          {picked === "searches" ? (
            <LineChart title={CHART.searches} labels={labels} series={series} format={format} isFilled />
          ) : (
            <BarChart title={CHART[picked]} labels={labels} series={workSeries(rows, days, picked)} format={format} hasLegend={false} />
          )}
          {picked === "searches" ? <WhoSearched total={sum(searches)} people={people} data={data} /> : <WorkList series={workSeries(rows, days, picked)} format={format.value} />}
        </div>
      )}
    </MetricPanel>
  );
}

const LIST = "grid content-start gap-x-8 gap-y-3 sm:grid-cols-2 xl:grid-cols-1";

function ListRow({ color, name, text, share, about }: { color: string; name: string; text: string; share: string; about?: string }) {
  return (
    <li className="min-w-0">
      <p className="flex items-center gap-2">
        <Dot color={color} />
        <span className="truncate font-semibold">{name}</span>
        <span className="ml-auto whitespace-nowrap tabular-nums">{text}</span>
        <span className="w-13 shrink-0 text-right whitespace-nowrap text-fg-muted tabular-nums">{share}</span>
      </p>
      {about ? <p className="mt-0.5 pl-4 text-[12px] text-fg-muted">{about}</p> : null}
    </li>
  );
}

/** What the AI was used for: the chart's legend, with what each kind of work is and its share. */
function WorkList({ series, format }: { series: WorkSeries[]; format: (n: number) => string }) {
  const all = totalOf(series);
  const text = (n: number | null) => (n == null ? { text: "단가 모름", share: "-" } : { text: format(n), share: formatShare(n, all) });
  return (
    <ul aria-label="하는 일별" className={LIST}>
      {[...series]
        .sort((a, b) => (b.total ?? -1) - (a.total ?? -1))
        .map((s) => (
          <ListRow key={s.key} color={s.color} name={s.name} about={s.about} {...text(s.total)} />
        ))}
    </ul>
  );
}

const NO_NAME = "var(--color-line-strong)";

/** Whose searches they were. Searches from before the name was kept are said to be so, not shared out. */
function WhoSearched({ total, people, data }: { total: number; people: AgentRow[] | null; data: AgentsUsage | undefined }) {
  if (!people || !data) return <Quiet>에이전트별 기록이 아직 없습니다</Quiet>;
  const nameless = sum(unnamed(data)?.recalls ?? []);
  const named = people.filter((p) => p.total.recalls).sort((a, b) => b.total.recalls - a.total.recalls);
  const before = Math.max(0, total - nameless - sum(named.map((p) => p.total.recalls)));
  const all = Math.max(total, nameless + sum(named.map((p) => p.total.recalls)));
  const row = (name: string, n: number, color: string, about?: string) =>
    n ? <ListRow key={name} color={color} name={name} text={TIMES.value(n)} share={formatShare(n, all)} about={about} /> : null;
  return (
    <ul aria-label="에이전트별" className={LIST}>
      {named.map((p) => row(p.agent, p.total.recalls, p.color))}
      {row("이름 없음", nameless, NO_NAME, "이 웹 화면에서 찾은 것과, 이름을 밝히지 않은 요청입니다")}
      {row("누구인지 모름", before, NO_NAME, "누가 찾았는지 적기 전의 기록입니다")}
    </ul>
  );
}

// ---------- the same work, three ways ----------

const written = (measure: Measure, n: number | null) => (n == null ? "-" : FORMAT[measure].value(n));

function ThreeWays({ cost, calls, tokens }: { cost: WorkSeries[]; calls: WorkSeries[]; tokens: WorkSeries[] }) {
  const ways = [
    { name: "AI 호출", series: calls, measure: "calls" as const },
    { name: "토큰", series: tokens, measure: "tokens" as const },
    { name: "비용", series: cost, measure: "cost" as const },
  ];
  return (
    <ChartCard
      title="같은 일을 세 가지로 재면"
      note="무엇으로 재느냐에 따라 주인공이 바뀝니다"
      sheet={{
        heads: ["하는 일", ...ways.map((w) => w.name)] as Sheet["heads"],
        rows: calls.map((c, i): Sheet["rows"][number] => [c.name, ...ways.map((w) => written(w.measure, w.series[i].total))]),
      }}
    >
      <BarRows
        isWhole
        label="같은 일을 세 가지로 재면"
        rows={ways.map((w) => {
          const all = totalOf(w.series);
          return {
            name: w.name,
            total: all ? written(w.measure, all) : "-",
            none: "단가를 모릅니다",
            parts: w.series.map((s) => {
              const share = formatShare(s.total ?? 0, all);
              return { name: s.name, value: s.total ?? 0, color: s.color, text: `${written(w.measure, s.total)} (${share})`, share };
            }),
          };
        })}
      />
      <ChartLegend label="하는 일" items={calls.map(({ name, color }) => ({ name, color }))} />
    </ChartCard>
  );
}

// ---------- who is busy ----------

const ACTS = [
  { key: "recalls" as const, name: "찾기", color: "var(--color-chart-1)" },
  { key: "saved" as const, name: "남기기", color: "var(--color-chart-2)" },
];

function Activity({ people, isError }: { people: AgentRow[] | null; isError: boolean }) {
  const title = "에이전트별 활동";
  if (!people) return <Section title={title}><Quiet>{isError ? "에이전트별 기록을 불러오지 못했습니다" : "불러오는 중입니다"}</Quiet></Section>;
  const busy = people.filter((p) => p.total.recalls + p.total.saved);
  if (!busy.length) return <Section title={title}><Quiet>이 기간에 에이전트가 찾거나 남긴 기억이 없습니다</Quiet></Section>;
  return (
    <ChartCard
      title={title}
      note="찾기와 남기기를 더한 횟수"
      sheet={{ heads: ["에이전트", ...ACTS.map((a) => a.name)] as Sheet["heads"], rows: busy.map((p): Sheet["rows"][number] => [p.agent, ...ACTS.map((a) => formatNumber(p.total[a.key]))]) }}
    >
      <BarRows
        label={title}
        rows={busy.map((p) => ({
          name: p.agent,
          total: formatNumber(p.total.recalls + p.total.saved),
          parts: ACTS.map((a) => ({ name: a.name, value: p.total[a.key], color: a.color, text: TIMES.value(p.total[a.key]) })),
        }))}
      />
      <ChartLegend label="하는 일" items={ACTS} />
    </ChartCard>
  );
}
