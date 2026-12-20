"use client";

import { Badge } from "@astryxdesign/core/Badge";
import { Server } from "lucide-react";
import { useState, type KeyboardEvent, type PointerEvent } from "react";

import { useWidth } from "@/components/app/use-width";
import { formatUntil } from "@/lib/format";
import type { JobHost, JobLane, JobMark, JobMarkStatus, JobTimeline, ScheduledJob } from "@/lib/api/types";
import { formatDateTime, formatRelative } from "@/lib/format";

import { HOST_STATUS, hostDisplay, JOB_STATUS, jobDisplay } from "./job-stats";
import {
  across,
  barWidth,
  describeLane,
  describeMark,
  DRAW_ORDER,
  MARK_LOOK,
  type MarkTone,
  nearest,
  pitch,
  stretches,
  type Tick,
  ticks,
  type TimeWindow,
  windowOf,
} from "./job-timeline";

/**
 * One row of the board. Wide: name, line, times side by side. Narrower: the line
 * goes under the name, so it keeps the whole width. Side by side starts at `lg`,
 * not `md`: at `md` the side menu appears and would leave the line a sliver.
 */
const ROW =
  "grid grid-cols-[minmax(0,1fr)_auto] [grid-template-areas:'label_next'_'track_track'] " +
  "lg:grid-cols-[15rem_minmax(0,1fr)_9.5rem] lg:[grid-template-areas:'label_track_next']";

const FILL: Record<MarkTone, string> = {
  good: "bg-brand",
  bad: "bg-danger",
  slow: "bg-caution",
  busy: "bg-notice",
  quiet: "bg-fg-faint",
};
const EDGE: Record<MarkTone, string> = {
  good: "border-brand",
  bad: "border-danger",
  slow: "border-caution",
  busy: "border-notice",
  quiet: "border-fg-faint",
};

/** The ground under a job's line while it stood that way: a quiet wash, never a block of color. */
const WASH: Record<MarkTone, string> = {
  good: "bg-brand/10",
  bad: "bg-danger/15",
  slow: "bg-caution/15",
  busy: "bg-notice/15",
  quiet: "",
};

const BAR = 15; // px a bar rises above or hangs below the line
const RING = 10;
const FALLBACK_WIDTH = 720; // before the first measurement

/**
 * One slot, or one run outside the schedule, on a job's line.
 * `left`: where along the line (a CSS length). `wide`: the bar width this lane affords.
 * `sample`: a small still copy for the legend and the tooltip.
 */
function Mark({ mark, left, wide, sample = false }: { mark: JobMark; left: string; wide: number; sample?: boolean }) {
  const { shape, tone } = MARK_LOOK[mark.status];
  const at = { left };
  const [tall, ring] = sample ? [7, 8] : [BAR, RING];
  const common = sample ? {} : { "data-testid": "job-mark", "data-status": mark.status };
  if (shape === "speck") {
    return <span {...common} className="absolute top-1/2 size-[3px] -translate-1/2 rounded-full bg-line-strong" style={at} />;
  }
  if (shape === "ring") {
    // Too crowded for a ring: a dot of the same color keeps the place. A missed slot stays easy to find.
    if (wide < 6) {
      const dot = Math.max(wide, tone === "bad" ? 5 : 3);
      return (
        <span
          {...common}
          className={`absolute top-1/2 -translate-1/2 rounded-full ${FILL[tone]}`}
          style={{ ...at, width: dot, height: dot }}
        />
      );
    }
    return (
      <span
        {...common}
        className={`absolute top-1/2 -translate-1/2 rounded-full border-[1.5px] bg-surface ${
          mark.status === "waiting" ? "border-fg-muted" : EDGE[tone]
        }`}
        style={{ ...at, width: ring, height: ring }}
      />
    );
  }
  // A run outside the schedule is drawn thinner than the slots around it.
  const width = mark.scheduled ? wide : Math.max(2, Math.round(wide / 2));
  return (
    <span
      {...common}
      className={`absolute -translate-x-1/2 ${shape === "up" ? "bottom-1/2 rounded-t-[3px]" : "top-1/2 rounded-b-[3px]"} ${
        FILL[tone]
      } ${mark.status === "running" && !sample ? "animate-pulse motion-reduce:animate-none" : ""}`}
      style={{ ...at, width, height: tall }}
    />
  );
}

/** A mark the size of a letter, for the legend and the tooltip. */
function Swatch({ status }: { status: JobMarkStatus }) {
  return (
    <span aria-hidden className="relative inline-block h-4 w-3.5 shrink-0">
      <span className="absolute inset-x-0 top-1/2 h-px bg-line-strong" />
      <Mark sample mark={{ at: "", status, scheduled: true, run: null }} left="50%" wide={6} />
    </span>
  );
}

function Legend({ present }: { present: ReadonlySet<JobMarkStatus> }) {
  // The everyday ones always; the rare ones only when the picture has them.
  const shown: JobMarkStatus[] = [
    "ok",
    "failed",
    "missed",
    "running",
    "upcoming",
    ...(["stuck", "none"] as const).filter((status) => present.has(status)),
  ];
  return (
    <ul aria-label="범례" className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-fg-muted">
      {shown.map((status) => (
        <li key={status} className="flex items-center gap-1.5">
          <Swatch status={status} />
          {MARK_LOOK[status].label}
        </li>
      ))}
    </ul>
  );
}

/**
 * `across`: where the mark sits along the line, 0 to 1. The box slides by the same share
 * of its own width, so it stays within the line: on a phone it would otherwise be cut off.
 */
function Tip({ mark, jobName, across: where }: { mark: JobMark; jobName: string; across: number }) {
  const said = describeMark(mark);
  return (
    <div
      role="status"
      className="pointer-events-none absolute bottom-full z-20 mb-1 w-max max-w-64 rounded-lg border border-line bg-raised/95 px-3 py-2 text-xs shadow-xl backdrop-blur"
      style={{ left: `${where * 100}%`, transform: `translateX(-${where * 100}%)` }}
    >
      <div className="flex items-center gap-1.5 font-semibold text-fg">
        <Swatch status={mark.status} />
        {said.title}
      </div>
      <div className="mt-0.5 text-fg-muted">{jobName}</div>
      <div className="text-fg-muted tabular-nums">{said.when}</div>
      {said.note ? <div className="mt-1 line-clamp-3 break-words text-fg">{said.note}</div> : null}
    </div>
  );
}

/** A job's state beside its name. Only a state that needs a look gets a loud badge. */
function StateTag({ job }: { job: ScheduledJob }) {
  const display = jobDisplay(job);
  const { label, variant, hint } = JOB_STATUS[display];
  const why = (job.state === "ok" ? null : job.detail) ?? hint;
  if (display === "ok") {
    return (
      <span title={why} className="inline-flex shrink-0 items-center gap-1.5 text-xs text-fg-muted">
        <span aria-hidden className="size-1.5 rounded-full bg-brand" />
        {label}
      </span>
    );
  }
  if (display === "none") {
    return (
      <span title={why} className="shrink-0 text-xs text-fg-faint">
        {label}
      </span>
    );
  }
  return (
    <span title={why} className="shrink-0">
      <Badge label={label} variant={variant} />
    </span>
  );
}

function Lane({
  job,
  lane,
  win,
  width,
  grid,
  active,
  onActive,
  picked,
  onPick,
}: {
  job: ScheduledJob;
  /** Undefined while the picture loads: the row still says what the overview knows. */
  lane: JobLane | undefined;
  win: TimeWindow | null;
  width: number;
  grid: Tick[];
  /** Index of the mark being pointed at in this lane. */
  active: number | null;
  onActive: (index: number | null) => void;
  picked: boolean;
  onPick: () => void;
}) {
  const last = job.runs[0];
  const marks = lane?.marks ?? [];
  const wide = win ? barWidth(pitch(marks, win, width)) : 10;
  // Places are shares of the line, so they hold while the width is still being measured.
  const share = (at: number) => (win ? across(at, win) : 0);
  const pct = (at: number) => `${share(at) * 100}%`;
  const leftOf = (mark: JobMark) => pct(Date.parse(mark.at));
  const nowLeft = win ? pct(win.now) : null;
  const stood = win && lane ? stretches(marks, lane.before, win) : [];
  const drawn = marks
    .map((mark, index) => ({ mark, index }))
    .sort((a, b) => DRAW_ORDER.indexOf(a.mark.status) - DRAW_ORDER.indexOf(b.mark.status));
  const pointed = active != null ? marks[active] : undefined;

  function point(e: PointerEvent<HTMLDivElement>) {
    if (!win) return;
    const box = e.currentTarget.getBoundingClientRect();
    onActive(nearest(marks, e.clientX - box.left, win, box.width || width));
  }

  function onKey(e: KeyboardEvent<HTMLDivElement>) {
    if (e.key === "Escape") return onActive(null);
    if ((e.key !== "ArrowLeft" && e.key !== "ArrowRight") || !marks.length) return;
    e.preventDefault();
    const from = active ?? (e.key === "ArrowLeft" ? marks.length : -1);
    onActive(Math.max(0, Math.min(marks.length - 1, from + (e.key === "ArrowRight" ? 1 : -1))));
  }

  return (
    <li className={`${ROW} items-center border-t border-line`}>
      <div className="flex min-w-0 flex-col gap-0.5 px-4 pt-2.5 [grid-area:label] lg:py-2.5">
        <div className="flex min-w-0 items-center gap-2">
          <button
            type="button"
            aria-pressed={picked}
            className={`min-w-0 truncate rounded-sm text-left font-medium outline-none hover:underline focus-visible:ring-2 focus-visible:ring-brand ${
              picked ? "text-brand" : "text-fg"
            }`}
            onClick={onPick}
          >
            {job.name}
          </button>
          <StateTag job={job} />
        </div>
        <span className="truncate text-xs text-fg-muted" title={job.schedule}>
          {job.schedule}
        </span>
      </div>

      <div className="relative mx-4 mb-2 h-12 [grid-area:track] lg:mx-0 lg:mb-0">
        <div
          role="img"
          tabIndex={0}
          aria-label={
            lane
              ? `${job.name} 실행 흐름: ${describeLane(marks)}. 왼쪽·오른쪽 화살표로 하나씩 볼 수 있습니다`
              : `${job.name} 실행 흐름: 아직 받지 못했습니다`
          }
          className="absolute inset-0 rounded-sm outline-none focus-visible:ring-2 focus-visible:ring-brand"
          onPointerMove={point}
          onPointerDown={point}
          // A finger "leaves" the moment it lifts: what it pointed at stays up until a tap elsewhere.
          onPointerLeave={(e) => {
            if (e.pointerType !== "touch") onActive(null);
          }}
          onBlur={() => onActive(null)}
          onKeyDown={onKey}
        >
          {/* What is still ahead sits on a slightly lifted ground. */}
          {nowLeft != null ? <span aria-hidden className="absolute inset-y-0 right-0 bg-raised/50" style={{ left: nowLeft }} /> : null}
          {stood.map((stretch) => (
            <span
              key={stretch.from}
              aria-hidden
              data-testid="job-stretch"
              data-tone={stretch.tone}
              className={`absolute inset-y-1.5 ${WASH[stretch.tone]}`}
              style={{ left: pct(stretch.from), width: `${(share(stretch.until) - share(stretch.from)) * 100}%` }}
            />
          ))}
          {grid.map((tick) => (
            <span
              key={tick.at}
              aria-hidden
              className={`absolute inset-y-0 w-px ${tick.midnight ? "bg-line-strong" : "bg-line"}`}
              style={{ left: `${tick.left * 100}%` }}
            />
          ))}
          {/* The line every slot sits on. */}
          <span aria-hidden className="absolute inset-x-0 top-1/2 h-px bg-line-strong" />
          {nowLeft != null ? <span aria-hidden className="absolute inset-y-0 w-px bg-fg-muted" style={{ left: nowLeft }} /> : null}
          {pointed ? (
            <span aria-hidden className="absolute inset-y-1 w-5 -translate-x-1/2 rounded bg-fg/10" style={{ left: leftOf(pointed) }} />
          ) : null}
          {drawn.map(({ mark, index }) => (
            <Mark key={`${mark.at}-${index}`} mark={mark} left={leftOf(mark)} wide={wide} />
          ))}
        </div>
        {/* Outside the picture, so a screen reader hears it: what is inside an image is not read out. */}
        {pointed && win ? (
          <Tip mark={pointed} jobName={job.name} across={share(Date.parse(pointed.at))} />
        ) : null}
      </div>

      <dl className="grid grid-cols-[auto_minmax(0,1fr)] content-center gap-x-3 px-4 pt-2.5 text-xs tabular-nums [grid-area:next] lg:py-2.5">
        <dt className="text-fg-faint">다음</dt>
        <dd className="text-right text-fg" title={job.next_run_at ? formatDateTime(job.next_run_at) : undefined}>
          {job.next_run_at ? formatUntil(job.next_run_at) : "-"}
        </dd>
        <dt className="text-fg-faint">마지막</dt>
        <dd className="text-right text-fg-muted" title={last ? formatDateTime(last.started_at) : undefined}>
          {last ? formatRelative(last.started_at) : "-"}
        </dd>
      </dl>
    </li>
  );
}

/** The band above a machine's jobs: is it there, and when did it last say so. */
function HostBand({ host, name }: { host: JobHost | null; name: string }) {
  const display = host ? hostDisplay(host) : null;
  return (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 border-t border-line bg-raised/60 px-4 py-1.5 text-xs">
      {display === "ok" ? (
        <span aria-hidden className="relative flex size-2">
          <span className="absolute inline-flex size-full animate-ping rounded-full bg-brand opacity-60 motion-reduce:hidden" />
          <span className="relative inline-flex size-2 rounded-full bg-brand" />
        </span>
      ) : display === "lost" ? (
        <span aria-hidden className="size-2 rounded-full bg-danger" />
      ) : display === "none" ? (
        <span aria-hidden className="size-2 rounded-full border border-fg-faint" />
      ) : (
        <Server aria-hidden className="size-3.5 text-fg-faint" />
      )}
      <span className="font-medium text-fg">{name}</span>
      {host && display === "lost" ? (
        <>
          <Badge label={HOST_STATUS.lost.label} variant={HOST_STATUS.lost.variant} />
          <span className="text-fg-muted">
            마지막 연락 {formatRelative(host.last_seen_at)} · 이 컴퓨터의 작업은 연락이 돌아온 뒤에 판단합니다
          </span>
        </>
      ) : host && display ? (
        <span className="text-fg-muted" title={host.last_seen_at ? formatDateTime(host.last_seen_at) : undefined}>
          {HOST_STATUS[display].label}
          {host.last_seen_at ? ` · ${formatRelative(host.last_seen_at)}` : ""}
        </span>
      ) : (
        <span className="text-fg-muted">서버 안에서 직접 돕니다</span>
      )}
    </div>
  );
}

/**
 * Every job as a line through time, grouped by the machine it runs on: what ran,
 * what did not, and what comes next, on one shared clock.
 */
export function JobBoard({
  jobs,
  hosts,
  timeline,
  stale = false,
  pickedKey,
  onPick,
}: {
  jobs: ScheduledJob[];
  hosts: JobHost[];
  /** Undefined while it loads, or when it could not be read: every job is still listed. */
  timeline: JobTimeline | undefined;
  /** The picture still belongs to the span shown before; the new one is on its way. */
  stale?: boolean;
  pickedKey: string | null;
  onPick: (key: string) => void;
}) {
  const [plotRef, measured] = useWidth<HTMLDivElement>();
  // `of`: the picture the mark was pointed at in. A newer picture may hold another mark at that place.
  const [pointed, setPointed] = useState<{ key: string; index: number; of: string } | null>(null);
  const active = pointed && pointed.of === timeline?.now ? pointed : null;
  const width = measured || FALLBACK_WIDTH;
  const win = timeline ? windowOf(timeline) : null;
  const grid = win && timeline ? ticks(win, timeline.span, width) : [];
  const lanes = new Map(timeline?.jobs.map((lane) => [lane.key, lane]));
  const present = new Set(timeline?.jobs.flatMap((lane) => lane.marks.map((mark) => mark.status)));
  const groups = [
    ...hosts.map((host) => ({ key: host.key, host: host as JobHost | null, name: host.name })),
    { key: "api", host: null, name: "folio 서버" },
  ]
    .map((group) => ({
      ...group,
      jobs: jobs.filter((job) => (group.host ? job.host === group.key : !hosts.some((host) => host.key === job.host))),
    }))
    .filter((group) => group.host || group.jobs.length > 0);

  return (
    <div className="rounded-lg border border-line bg-surface">
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 py-3">
        <Legend present={present} />
        <span className="text-xs text-fg-faint">한국 시간</span>
      </div>

      <div className={`${ROW} items-end border-t border-line`}>
        <span className="px-4 py-1.5 text-xs text-fg-muted [grid-area:label]">작업</span>
        <div ref={plotRef} aria-hidden className="relative mx-4 h-7 text-[11px] text-fg-muted tabular-nums [grid-area:track] lg:mx-0">
          {grid.map((tick) =>
            tick.labeled ? (
              <span
                key={tick.at}
                className="absolute bottom-1.5 -translate-x-1/2 whitespace-nowrap"
                style={{ left: `${tick.left * 100}%` }}
              >
                {tick.label}
              </span>
            ) : null,
          )}
          {win ? (
            <span
              className="absolute bottom-1 -translate-x-1/2 rounded-sm bg-fg px-1 text-[10px] leading-4 font-semibold text-body"
              style={{ left: `${across(win.now, win) * 100}%` }}
            >
              지금
            </span>
          ) : null}
        </div>
        <span className="px-4 py-1.5 text-xs text-fg-muted [grid-area:next]">언제</span>
      </div>

      <div className={`transition-opacity ${stale ? "opacity-50" : ""}`}>
        {groups.map((group) => (
          <section key={group.key} aria-label={`${group.name}에서 도는 작업`}>
            <HostBand host={group.host} name={group.name} />
            <ul>
              {group.jobs.map((job) => (
                <Lane
                  key={job.key}
                  job={job}
                  lane={lanes.get(job.key)}
                  win={win}
                  width={width}
                  grid={grid}
                  active={active?.key === job.key ? active.index : null}
                  onActive={(index) =>
                    setPointed(index == null || !timeline ? null : { key: job.key, index, of: timeline.now })
                  }
                  picked={pickedKey === job.key}
                  onPick={() => onPick(job.key)}
                />
              ))}
            </ul>
          </section>
        ))}
      </div>
    </div>
  );
}
