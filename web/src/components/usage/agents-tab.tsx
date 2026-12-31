"use client";

import { useState } from "react";

import { BarRows } from "@/components/app/bar-rows";
import { ChartCard, SheetTable, TableSwitch, type Sheet } from "@/components/app/chart-card";
import { ChartLegend, Dot } from "@/components/app/chart-parts";
import { DataTable, type TableColumn } from "@/components/app/data-table";
import { FilterChip } from "@/components/app/filter-chip";
import { HeatGrid } from "@/components/app/heat-grid";
import { LineChart, Sparkline } from "@/components/app/line-chart";
import { MetricPanel } from "@/components/app/metric-panel";
import { Quiet, Section } from "@/components/app/section";
import { EmptyState } from "@/components/app/states";
import { AgentAvatar } from "@/components/inbox/agent-avatar";
import type { AgentsUsage } from "@/lib/api/memory";
import { formatNumber, formatRelative, formatShare } from "@/lib/format";
import { assignTones } from "@/lib/inbox/colors";
import { cn } from "@/lib/utils";

import { agentLines, agentRows, flagOf, letterGrid, lineOf, repoTotals, unnamed, type AgentMeasure, type AgentRow } from "./agent-stats";
import { dayLabels, shortDay, sum } from "./usage-stats";

const MEASURES: { key: AgentMeasure; label: string; unit: string; note: string; chart: string }[] = [
  { key: "recalls", label: "찾기", unit: "번", note: "기억을 찾은 횟수", chart: "에이전트별 하루 찾기" },
  { key: "saved", label: "남기기", unit: "개", note: "새로 남긴 기억", chart: "에이전트별 하루 남기기" },
  { key: "sessions", label: "대화", unit: "개", note: "기억이 오간 대화", chart: "에이전트별 하루 대화" },
  { key: "letters", label: "편지", unit: "통", note: "다른 에이전트에게 보냄", chart: "에이전트별 하루 편지" },
];

/** 에이전트: who uses the memory, when, for what, and what became of what they left. */
export function AgentsTab({ data }: { data: AgentsUsage }) {
  const [asked, setAsked] = useState<string | null>(null);
  const rows = agentRows(data);
  if (!rows.length) return <EmptyState title="아직 에이전트가 없습니다" description="시작하기에서 에이전트를 연결하면 여기에 하는 일이 쌓입니다" />;
  // An agent picked in one span may not be in the next.
  const picked = rows.some((r) => r.agent === asked) ? asked : null;
  const isBack = (agent: string) => picked != null && agent !== picked;
  return (
    <>
      <div role="group" aria-label="에이전트 고르기" className="flex flex-wrap gap-1.5">
        <FilterChip label="모두" active={!picked} onClick={() => setAsked(null)} />
        {rows.map((r) => (
          <FilterChip key={r.agent} label={r.agent} icon={<Dot color={r.color} />} active={picked === r.agent} onClick={() => setAsked(picked === r.agent ? null : r.agent)} />
        ))}
      </div>
      <Trend data={data} rows={rows} picked={picked} />
      <Roster rows={rows} isBack={isBack} />
      <div className="grid gap-3 lg:grid-cols-2">
        <Ways rows={rows} isBack={isBack} />
        <Hours rows={rows} isBack={isBack} />
        <Fates rows={rows} isBack={isBack} />
        <Hits rows={rows} isBack={isBack} since={data.recalls_since} />
        <Letters data={data} picked={picked} />
        <Repos rows={rows} picked={picked} />
      </div>
    </>
  );
}

type Part = { rows: AgentRow[]; isBack: (agent: string) => boolean };

// ---------- over time ----------

function Trend({ data, rows, picked }: { data: AgentsUsage; rows: AgentRow[]; picked: string | null }) {
  // Searches are kept only since the name was added to them: until there is a line to draw, show what was saved.
  const [measure, setMeasure] = useState<AgentMeasure>(() => (data.recalls_since && data.days.at(-1)! > data.recalls_since ? "recalls" : "saved"));
  const [isTable, setTable] = useState(false);
  const m = MEASURES.find((x) => x.key === measure)!;
  const labels = dayLabels(data.days);
  const kept = data.recalls_since ? data.days.findIndex((d) => d >= data.recalls_since!) : data.days.length;
  const lines = agentLines(rows, measure, measure === "recalls" ? kept : 0);
  const counted = picked ? rows.filter((r) => r.agent === picked) : rows;
  const format = { value: (n: number) => `${formatNumber(n)}${m.unit}`, axis: (n: number) => formatNumber(n) };
  const sheet: Sheet = {
    heads: ["날", ...lines.map((l) => l.name)],
    rows: labels.map((label, i): Sheet["rows"][number] => [label, ...lines.map((l) => formatNumber(l.values[i]))]).reverse(),
  };
  const nameless = sum(unnamed(data)?.recalls ?? []);

  return (
    <MetricPanel<AgentMeasure>
      label="에이전트별 활동"
      picked={measure}
      onPick={setMeasure}
      action={<TableSwitch title={m.chart} isTable={isTable} onChange={setTable} />}
      metrics={MEASURES.map((x) => ({ key: x.key, label: x.label, unit: x.unit, note: x.note, value: formatNumber(sum(counted.map((r) => r.total[x.key]))) }))}
    >
      {isTable ? (
        <SheetTable label={m.chart} sheet={sheet} />
      ) : (
        <LineChart title={m.chart} labels={labels} series={lines} format={format} picked={lineOf(rows, picked)} />
      )}
      {measure === "recalls" ? (
        <p className="mt-2 text-[12px] text-fg-muted">
          {data.recalls_since ? `누가 찾았는지는 ${shortDay(data.recalls_since)}부터 적었습니다.` : "누가 찾았는지 적은 기록이 아직 없습니다."}
          {nameless ? ` 이 웹 화면에서 찾았거나 이름을 밝히지 않은 ${formatNumber(nameless)}번은 뺐습니다.` : null}
        </p>
      ) : null}
    </MetricPanel>
  );
}

// ---------- one line per agent ----------

const count = (n: number) => <span className={cn("tabular-nums", !n && "text-fg-faint")}>{formatNumber(n)}</span>;

function FlagTag({ row }: { row: AgentRow }) {
  const flag = flagOf(row);
  return <span className={cn("rounded-xs px-1.5 text-[11px] leading-4 whitespace-nowrap", flag.isOdd ? "bg-caution-muted text-caution" : "bg-raised text-fg-muted")}>{flag.text}</span>;
}

function Roster({ rows, isBack }: Part) {
  const tones = assignTones(rows.map((r) => r.agent));
  const tools = (r: AgentRow) => (r.tools.length ? r.tools : r.tool ? [r.tool] : ["-"]).join(", ");
  const faded = (r: AgentRow, node: React.ReactNode) => <span className={cn("block truncate", isBack(r.agent) && "opacity-40")}>{node}</span>;
  const number = (key: AgentMeasure, header: string): TableColumn<AgentRow> => ({ key, header, width: 84, align: "end", renderCell: (r) => faded(r, count(r.total[key])) });
  const columns: TableColumn<AgentRow>[] = [
    {
      key: "agent",
      header: "에이전트",
      minWidth: 190,
      renderCell: (r) => (
        <span className={cn("flex items-center gap-2 font-semibold", isBack(r.agent) && "opacity-40")}>
          <AgentAvatar name={r.agent} tone={tones.get(r.agent)} />
          <span className="truncate">{r.agent}</span>
          {r.retired ? <span className="text-[12px] font-normal text-fg-muted">꺼짐</span> : null}
        </span>
      ),
    },
    { key: "tools", header: "도구", width: 170, renderCell: (r) => faded(r, <span className="text-fg-muted">{tools(r)}</span>) },
    number("recalls", "찾기"),
    number("saved", "남기기"),
    number("sessions", "대화"),
    number("letters", "편지"),
    { key: "flow", header: "흐름", width: 128, renderCell: (r) => faded(r, <Sparkline color={r.color} values={r.recalls.map((n, i) => n + r.saved[i])} />) },
    { key: "seen", header: "마지막 접속", width: 110, renderCell: (r) => faded(r, <span className="text-fg-muted">{formatRelative(r.last_seen_at)}</span>) },
    { key: "flag", header: "살펴볼 것", width: 150, renderCell: (r) => faded(r, <FlagTag row={r} />) },
  ];
  return (
    <Section title="누가 무엇을 하나" note="흐름은 찾기와 남기기를 더한 날마다의 모습이고, 살펴볼 것은 정해 둔 규칙이 고릅니다">
      <DataTable
        isBare
        label="누가 무엇을 하나"
        rows={rows}
        columns={columns}
        rowKey={(r) => r.agent}
        renderNarrow={(r) => (
          <div className={cn("flex items-center gap-3", isBack(r.agent) && "opacity-40")}>
            <AgentAvatar name={r.agent} tone={tones.get(r.agent)} />
            <div className="min-w-0 flex-1">
              <p className="flex items-center gap-2">
                <span className="truncate font-semibold">{r.agent}</span>
                <span className="ml-auto text-[12px] whitespace-nowrap text-fg-muted">{r.retired ? "꺼짐" : formatRelative(r.last_seen_at)}</span>
              </p>
              <p className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px] text-fg-muted tabular-nums">
                {MEASURES.map((m) => (
                  <span key={m.key}>
                    {m.label} {formatNumber(r.total[m.key])}
                  </span>
                ))}
                <FlagTag row={r} />
              </p>
            </div>
          </div>
        )}
      />
    </Section>
  );
}

// ---------- how they work ----------

const [GREEN, BLUE, PINK, AMBER, GREY] = ["1", "2", "3", "4", "rest"].map((n) => `var(--color-chart-${n})`);

/** Rows of parts and the same numbers as a table. */
function split(rows: AgentRow[], kinds: { name: string; color: string; of: (r: AgentRow) => number }[], unit: string) {
  return {
    parts: (r: AgentRow) => kinds.map((k) => ({ name: k.name, color: k.color, value: k.of(r), text: `${formatNumber(k.of(r))}${unit}` })),
    sheet: { heads: ["에이전트", ...kinds.map((k) => k.name)] as Sheet["heads"], rows: rows.map((r): Sheet["rows"][number] => [r.agent, ...kinds.map((k) => formatNumber(k.of(r)))]) },
  };
}

const WAYS = [
  { name: "저절로 찾기", color: GREEN, of: (r: AgentRow) => r.recalls_auto },
  { name: "직접 찾기", color: BLUE, of: (r: AgentRow) => r.total.recalls - r.recalls_auto },
  { name: "남기기", color: PINK, of: (r: AgentRow) => r.total.saved },
  { name: "편지", color: AMBER, of: (r: AgentRow) => r.total.letters },
];

function Ways({ rows, isBack }: Part) {
  const { parts, sheet } = split(rows, WAYS, "번");
  return (
    <ChartCard title="일하는 방식" note="저절로 찾기는 말을 걸 때마다 플러그인이 하는 것입니다" sheet={sheet}>
      <BarRows label="일하는 방식" rows={rows.map((r) => ({ name: r.agent, isBack: isBack(r.agent), parts: parts(r), total: formatNumber(sum(WAYS.map((w) => w.of(r)))) }))} />
      <ChartLegend label="일하는 방식" items={WAYS} />
    </ChartCard>
  );
}

const DAY = Array.from({ length: 24 }, (_, h) => h);
const QUARTERS = [0, 3, 6, 9, 12, 15, 18, 21];

function Hours({ rows, isBack }: Part) {
  return (
    <ChartCard
      title="언제 일하나"
      note="하루 중 기억을 찾거나 남긴 때"
      sheet={{
        heads: ["에이전트", ...QUARTERS.map((h) => `${h}~${h + 3}시`)] as Sheet["heads"],
        rows: rows.map((r): Sheet["rows"][number] => [r.agent, ...QUARTERS.map((h) => formatNumber(sum(r.hours.slice(h, h + 3))))]),
      }}
    >
      <HeatGrid
        label="언제 일하나"
        heads={DAY.map((h) => ({ name: `${h}시`, isQuiet: h % 6 !== 0 }))}
        rows={rows.map((r) => ({ name: r.agent, isBack: isBack(r.agent), cells: r.hours.map((n, h) => ({ value: n, name: `${r.agent} · ${h}시`, text: `${formatNumber(n)}번` })) }))}
      />
    </ChartCard>
  );
}

const FATES = [
  { name: "페이지가 됨", color: GREEN, of: (r: AgentRow) => r.notes.used },
  { name: "한 번 쓰고 둠", color: BLUE, of: (r: AgentRow) => r.notes.kept },
  { name: "보류", color: AMBER, of: (r: AgentRow) => r.notes.held },
  { name: "아직 안 읽음", color: GREY, of: (r: AgentRow) => r.notes.unread },
];

function Fates({ rows, isBack }: Part) {
  const { parts, sheet } = split(rows, FATES, "개");
  return (
    <ChartCard title="남긴 기억은 어디로 갔나" note="드림이 읽고 정한 것. 오른쪽은 페이지가 된 비율입니다" sheet={sheet}>
      <BarRows
        isWhole
        label="남긴 기억은 어디로 갔나"
        rows={rows.map((r) => {
          const all = sum(FATES.map((f) => f.of(r)));
          return { name: r.agent, isBack: isBack(r.agent), parts: parts(r), none: "남긴 기억이 없습니다", total: all ? formatShare(r.notes.used, all) : "-" };
        })}
      />
      <ChartLegend label="드림이 정한 것" items={FATES} />
    </ChartCard>
  );
}

const HITS = [
  { name: "나옴", color: GREEN, of: (r: AgentRow) => r.recalls_found },
  { name: "빈손", color: `color-mix(in oklab, ${GREEN} 32%, var(--color-surface))`, of: (r: AgentRow) => r.total.recalls - r.recalls_found },
];

function Hits({ rows, isBack, since }: Part & { since: string | null }) {
  const { parts, sheet } = split(rows, HITS, "번");
  if (!since) {
    return (
      <Section title="찾으면 나오나">
        <Quiet>찾은 기록이 아직 없습니다. 에이전트가 기억을 찾으면 그때부터 적습니다</Quiet>
      </Section>
    );
  }
  return (
    <ChartCard title="찾으면 나오나" note="찾기 가운데 쓸 기억이 하나라도 나온 비율" sheet={sheet}>
      <BarRows
        isWhole
        label="찾으면 나오나"
        rows={rows.map((r) => ({ name: r.agent, isBack: isBack(r.agent), parts: parts(r), none: "찾은 기록이 없습니다", total: r.total.recalls ? formatShare(r.recalls_found, r.total.recalls) : "-" }))}
      />
      <ChartLegend label="찾은 결과" items={HITS} />
      <p className="mt-2 text-[12px] text-fg-muted">낮으면 남긴 기억이 적거나, 묻는 말과 적힌 말이 다른 것입니다. 저절로 찾기는 꼭 맞는 기억만 꺼내서 더 자주 빈손입니다.</p>
    </ChartCard>
  );
}

// ---------- letters and repositories ----------

function Letters({ data, picked }: { data: AgentsUsage; picked: string | null }) {
  const grid = letterGrid(data);
  const title = "누가 누구에게 편지를 쓰나";
  if (!grid.names.length) return <Section title={title}><Quiet>이 기간에 오간 편지가 없습니다</Quiet></Section>;
  const labels = grid.rows.map((r) => r.label);
  return (
    <ChartCard
      title={title}
      note={`줄은 보낸 이, 칸은 받는 이${grid.left ? `. 편지가 적은 ${grid.left}명은 뺐습니다` : ""}`}
      sheet={{ heads: ["보낸 이", ...labels.map((l) => `${l}에게`)] as Sheet["heads"], rows: grid.rows.map((r): Sheet["rows"][number] => [r.label, ...r.counts.map((n) => formatNumber(n))]) }}
    >
      <HeatGrid
        hasNumbers
        label={title}
        heads={labels.map((name) => ({ name }))}
        rows={grid.rows.map((r) => ({
          name: r.label,
          isBack: picked != null && r.from !== picked,
          cells: r.counts.map((n, i) => ({ value: n, name: `${r.label} → ${labels[i]}`, text: `${formatNumber(n)}` })),
        }))}
      />
    </ChartCard>
  );
}

function Repos({ rows, picked }: { rows: AgentRow[]; picked: string | null }) {
  const repos = repoTotals(rows, picked);
  const title = "어느 일에 쓰나";
  const note = picked ? `${picked}의 기억에 적힌 저장소` : "남긴 기억에 적힌 저장소";
  if (!repos.length) return <Section title={title} note={note}><Quiet>저장소가 적힌 기억이 없습니다</Quiet></Section>;
  return (
    <ChartCard title={title} note={note} sheet={{ heads: ["저장소", "기억"], rows: repos.map((r): Sheet["rows"][number] => [r.repo, formatNumber(r.n)]) }}>
      <BarRows label={title} rows={repos.map((r) => ({ name: r.repo, total: formatNumber(r.n), parts: [{ name: r.repo, value: r.n, color: GREEN, text: `${formatNumber(r.n)}개` }] }))} />
    </ChartCard>
  );
}
