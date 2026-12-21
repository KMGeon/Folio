"use client";

import { ArrowRight } from "lucide-react";
import Link from "next/link";
import type { CSSProperties } from "react";

import { useActivity, type Activity } from "@/lib/api/memory";
import { formatNumber } from "@/lib/format";

/** Row colours, in order of how many memories the agent left today; the rest share the last. */
const COLORS = ["var(--color-olive)", "var(--color-notice)", "var(--color-study)", "var(--color-caution)", "var(--color-fg-faint)"];
const color = (i: number) => COLORS[Math.min(i, COLORS.length - 1)];
const HOURS = Array.from({ length: 24 }, (_, h) => h);

/** "오전 9시", "오후 1시". */
function hourLabel(h: number): string {
  return `${h < 12 ? "오전" : "오후"} ${h % 12 === 0 ? 12 : h % 12}시`;
}

/** 0 when nothing came in, else 0.3 for one memory up to 1 for the busiest hour of the day. */
function strength(n: number, max: number): number {
  return n === 0 || max === 0 ? 0 : 0.3 + 0.7 * (n / max);
}

/**
 * 오늘 활동 시간표: one row per agent, one cell per hour (Seoul time); the more memories it left in
 * that hour, the darker the cell. Below, today's total per agent.
 */
export function ActivityPanel({ day }: { day: string }) {
  const activity = useActivity(day);
  const a = activity.data;
  return (
    <section aria-label="오늘 활동 시간표" className="flex min-w-0 flex-col overflow-hidden rounded-xl border border-line bg-surface">
      <header className="flex items-center justify-between gap-3 px-5 pt-5 pb-3">
        <h2 className="text-[15px] font-semibold">오늘 활동 시간표</h2>
        <span className="text-[12px] text-fg-muted">칸 = 1시간 · 진할수록 기억이 많이 쌓임</span>
      </header>
      {activity.isError ? (
        <p className="px-5 pb-5 text-[13px] text-fg-muted">활동을 불러오지 못했습니다</p>
      ) : !a ? (
        <p className="px-5 pb-5 text-[13px] text-fg-muted">불러오는 중입니다</p>
      ) : a.agents.length === 0 ? (
        <p className="px-5 pb-5 text-[13px] text-fg-muted">오늘은 아직 쌓인 기억이 없습니다</p>
      ) : (
        <>
          <Heatmap activity={a} />
          <p
            aria-label="오늘 현재까지 합계"
            className="mt-auto flex flex-wrap gap-x-4 gap-y-1 border-t border-line bg-raised px-5 py-3 text-[13px]"
          >
            <span className="text-fg-muted">오늘 현재까지 합계</span>
            {a.agents.map((row, i) => (
              <span key={row.agent}>
                {row.agent}{" "}
                <b className="tabular-nums" style={{ color: color(i) }}>
                  {formatNumber(row.total)}
                </b>
              </span>
            ))}
          </p>
        </>
      )}
    </section>
  );
}

function Heatmap({ activity }: { activity: Activity }) {
  const max = Math.max(0, ...activity.agents.flatMap((r) => r.hours));
  const grid: CSSProperties = { gridTemplateColumns: "minmax(72px,auto) repeat(24, minmax(10px, 1fr))" };
  return (
    <div className="overflow-x-auto px-5 pb-4">
      <div role="table" aria-label="에이전트별 시간대 기억 수" className="grid min-w-[480px] items-center gap-[3px]" style={grid}>
        {activity.agents.map((row, i) => (
          <div role="row" key={row.agent} className="contents">
            <span role="rowheader" className="truncate pr-2 text-right text-[12px] text-fg-muted">
              {row.agent}
            </span>
            {row.hours.map((n, h) => (
              <span
                role="cell"
                key={h}
                title={`${row.agent} · ${hourLabel(h)} · 기억 ${n}개`}
                aria-label={`${hourLabel(h)} ${n}`}
                className="relative h-4 overflow-hidden rounded-[2px] bg-raised"
              >
                {n ? (
                  <span aria-hidden className="absolute inset-0" style={{ background: color(i), opacity: strength(n, max) }} />
                ) : null}
              </span>
            ))}
          </div>
        ))}
        <span aria-hidden />
        {HOURS.map((h) => (
          <span key={h} aria-hidden className="text-[10px] text-fg-faint tabular-nums">
            {h % 3 === 0 ? h : ""}
          </span>
        ))}
      </div>
    </div>
  );
}

/** 에이전트별 오늘 기억: one bar split by agent, then each agent and its count. */
export function AgentSharePanel({ day }: { day: string }) {
  const activity = useActivity(day);
  const a = activity.data;
  return (
    <section aria-label="에이전트별 오늘 기억" className="flex min-w-0 flex-col gap-3 rounded-xl border border-line bg-surface p-5">
      <header className="flex items-center justify-between gap-3">
        <h2 className="text-[15px] font-semibold">에이전트별 오늘 기억</h2>
        <Link href="/memories" className="inline-flex shrink-0 items-center gap-1 text-[13px] text-fg-muted hover:text-fg">
          기억 보기
          <ArrowRight aria-hidden className="size-3.5" />
        </Link>
      </header>
      {activity.isError ? (
        <p className="text-[13px] text-fg-muted">불러오지 못했습니다</p>
      ) : !a ? (
        <p className="text-[13px] text-fg-muted">불러오는 중입니다</p>
      ) : a.total === 0 ? (
        <p className="text-[13px] text-fg-muted">오늘은 아직 쌓인 기억이 없습니다</p>
      ) : (
        <>
          <div aria-hidden className="flex h-2.5 overflow-hidden rounded-full bg-raised">
            {a.agents.map((row, i) => (
              <span key={row.agent} style={{ flexGrow: row.total, background: color(i) }} />
            ))}
          </div>
          <ul aria-label="에이전트별 오늘 기억 수" className="flex flex-col gap-1.5 text-sm">
            {a.agents.map((row, i) => (
              <li key={row.agent} className="flex items-center gap-2">
                <span aria-hidden className="size-2.5 shrink-0 rounded-sm" style={{ background: color(i) }} />
                <span className="min-w-0 flex-1 truncate">{row.agent}</span>
                <span className="font-semibold tabular-nums">{formatNumber(row.total)}</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
