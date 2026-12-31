import { formatUntil, wallClock } from "@/lib/format";
import type { JobMark, JobMarkStatus, JobTimeline, JobTimelineSpan } from "@/lib/api/types";

import { formatDuration, runNote } from "./job-stats";

/**
 * How a slot is drawn on a job's line. A bar above the line: it ran and went well.
 * A bar below: it ran and did not. A ring on the line: nothing ran there (yet).
 * A speck: nobody was watching then. Above, below and ring stay apart without
 * color, which the theme's red and green alone do not for every reader.
 */
export type MarkShape = "up" | "down" | "ring" | "speck";
export type MarkTone = "good" | "bad" | "slow" | "busy" | "quiet";

export const MARK_LOOK: Record<JobMarkStatus, { label: string; shape: MarkShape; tone: MarkTone }> = {
  ok: { label: "성공", shape: "up", tone: "good" },
  running: { label: "도는 중", shape: "up", tone: "busy" },
  failed: { label: "실패", shape: "down", tone: "bad" },
  stuck: { label: "멈춤", shape: "down", tone: "slow" },
  missed: { label: "놓침", shape: "ring", tone: "bad" },
  waiting: { label: "기다리는 중", shape: "ring", tone: "quiet" },
  upcoming: { label: "예정", shape: "ring", tone: "quiet" },
  none: { label: "기록 없음", shape: "speck", tone: "quiet" },
};

/** Later in this list is drawn on top, so a problem is never hidden where marks crowd. */
export const DRAW_ORDER: JobMarkStatus[] = ["none", "upcoming", "waiting", "ok", "running", "stuck", "failed", "missed"];

export interface TimeWindow {
  from: number;
  until: number;
  now: number;
}

export function windowOf(timeline: Pick<JobTimeline, "from" | "until" | "now">): TimeWindow {
  return { from: Date.parse(timeline.from), until: Date.parse(timeline.until), now: Date.parse(timeline.now) };
}

/** Where a moment sits across the window: 0 at its start, 1 at its end. */
export function across(at: number, win: TimeWindow): number {
  const length = win.until - win.from;
  return length > 0 ? Math.min(1, Math.max(0, (at - win.from) / length)) : 0;
}

const HOUR = 3_600_000;
const DAY = 24 * HOUR;
const WEEKDAYS = "일월화수목금토";

/** Month, day and time of a moment already read off the server's clock (`wallClock`). */
function clockParts(wall: number) {
  const date = new Date(wall);
  return {
    month: date.getUTCMonth() + 1,
    day: date.getUTCDate(),
    weekday: WEEKDAYS[date.getUTCDay()],
    hour: date.getUTCHours(),
    minute: date.getUTCMinutes(),
  };
}

/**
 * When the server's clock shows `wall`: the first time where it shows it twice (clocks going back),
 * and the moment the clock jumps where it skips it (in some zones the day starts at 01:00 once a year).
 */
function momentOf(wall: number): number {
  const [before, after] = [wall - DAY, wall + DAY].map((near) => wallClock(near) - near);
  const shown = [wall - before, wall - after].filter((at) => wallClock(at) === wall);
  return shown.length ? Math.min(...shown) : wall - before;
}

const two = (n: number) => String(n).padStart(2, "0");

/** "오늘 15:15", "내일 04:30", "어제 21:15", otherwise "11/23 (월) 04:00"; on the server's clock. */
export function formatSlot(iso: string | null | undefined, now: number = Date.now()): string {
  const at = iso ? Date.parse(iso) : Number.NaN;
  if (Number.isNaN(at)) return "-";
  const wall = wallClock(at);
  const clock = clockParts(wall);
  const days = Math.floor(wall / DAY) - Math.floor(wallClock(now) / DAY);
  const day =
    days === 0 ? "오늘" : days === 1 ? "내일" : days === -1 ? "어제" : `${clock.month}/${clock.day} (${clock.weekday})`;
  return `${day} ${two(clock.hour)}:${two(clock.minute)}`;
}

export interface Tick {
  at: number;
  /** Where it sits across the picture, 0 to 1. */
  left: number;
  label: string;
  /** Midnight on the server's clock: the day changes here. */
  midnight: boolean;
  /** False when its words would run off an edge or into the "지금" label. */
  labeled: boolean;
}

const NOW_LABEL = 30; // px the "지금" label takes

/** Clock marks along the top, on the server's clock: hours for a day, days for a week; fewer where it is narrow. */
export function ticks(win: TimeWindow, span: JobTimelineSpan, width: number): Tick[] {
  const narrow = width < 560;
  const step = (span === "week" ? (narrow ? 48 : 24) : narrow ? 6 : 3) * HOUR;
  const nowX = across(win.now, win) * width;
  const out: Tick[] = [];
  // Whole steps of the clock on the wall: a day is 23 or 25 hours long when the clocks change.
  for (let wall = Math.floor(wallClock(win.from) / step) * step; ; wall += step) {
    const at = momentOf(wall);
    if (at > win.until) break;
    if (at < win.from) continue;
    const clock = clockParts(wall);
    const midnight = clock.hour === 0;
    const dated = midnight || span === "week";
    const half = (dated ? 66 : 28) / 2;
    const left = across(at, win);
    const x = left * width;
    out.push({
      at,
      left,
      midnight,
      label: dated ? `${clock.month}/${clock.day} (${clock.weekday})` : `${clock.hour}시`,
      labeled: x - half >= 0 && x + half <= width && Math.abs(x - nowX) >= half + NOW_LABEL / 2 + 4,
    });
  }
  return out;
}

/** The narrowest gap between two neighbouring slots of a lane, in px; Infinity with fewer than two slots. */
export function pitch(marks: JobMark[], win: TimeWindow, width: number): number {
  let narrowest = Infinity;
  let last: number | null = null;
  for (const mark of marks) {
    if (!mark.scheduled) continue; // a run outside the schedule may sit anywhere
    const at = Date.parse(mark.at);
    if (last != null && at > last) narrowest = Math.min(narrowest, at - last);
    last = at;
  }
  const length = win.until - win.from;
  return Number.isFinite(narrowest) && length > 0 ? (narrowest / length) * width : Infinity;
}

/** How wide a bar may be so that neighbours keep a gap: a little over half the pitch, 2px to 10px. */
export function barWidth(pitchPx: number): number {
  return Math.max(2, Math.min(10, Math.floor(pitchPx * 0.55)));
}

/** The mark nearest to `x` px along a lane, or null when none is within reach. */
export function nearest(marks: JobMark[], x: number, win: TimeWindow, width: number, reach = 14): number | null {
  let best: number | null = null;
  let gap = reach;
  marks.forEach((mark, i) => {
    const d = Math.abs(across(Date.parse(mark.at), win) * width - x);
    if (d <= gap) {
      best = i;
      gap = d;
    }
  });
  return best;
}

export interface Stretch {
  from: number;
  until: number;
  tone: MarkTone;
}

const DECIDES: ReadonlySet<JobMarkStatus> = new Set(["ok", "failed", "missed", "stuck", "running"]);

/**
 * How a job stood over the part of the window behind us: each run (or missed slot)
 * decides until the next one. `before`: how it stood when the window begins.
 * Neighbours that say the same are one stretch.
 */
export function stretches(marks: JobMark[], before: JobMarkStatus | null, win: TimeWindow): Stretch[] {
  const out: Stretch[] = [];
  let tone = before && DECIDES.has(before) ? MARK_LOOK[before].tone : null;
  let since = win.from;
  for (const mark of marks) {
    const at = Date.parse(mark.at);
    if (at > win.now || !DECIDES.has(mark.status)) continue;
    const next = MARK_LOOK[mark.status].tone;
    if (next === tone) continue;
    if (tone && at > since) out.push({ from: since, until: at, tone });
    tone = next;
    since = Math.max(at, win.from);
  }
  if (tone && win.now > since) out.push({ from: since, until: win.now, tone });
  return out;
}

export interface Tally {
  ok: number;
  failed: number;
  missed: number;
}

/** What the slots and runs behind us came to. A run that never reported its end counts as failed. */
export function tally(marks: JobMark[]): Tally {
  const out: Tally = { ok: 0, failed: 0, missed: 0 };
  for (const mark of marks) {
    if (mark.status === "ok") out.ok += 1;
    else if (mark.status === "failed" || mark.status === "stuck") out.failed += 1;
    else if (mark.status === "missed") out.missed += 1;
  }
  return out;
}

const SAID_IN_ORDER: JobMarkStatus[] = ["ok", "failed", "missed", "stuck", "running", "waiting", "upcoming", "none"];

/** A lane in words, for readers who cannot see it: "성공 4, 놓침 1, 예정 1". */
export function describeLane(marks: JobMark[]): string {
  const counts = new Map<JobMarkStatus, number>();
  for (const mark of marks) counts.set(mark.status, (counts.get(mark.status) ?? 0) + 1);
  const parts = SAID_IN_ORDER.flatMap((status) =>
    counts.has(status) ? [`${MARK_LOOK[status].label} ${counts.get(status)}`] : [],
  );
  return parts.length ? parts.join(", ") : "이 기간에 예정이 없습니다";
}

/** What a mark says when it is pointed at: the headline, when it was, and what the run said. */
export function describeMark(
  mark: JobMark,
  now: number = Date.now(),
): { title: string; when: string; note: string | null } {
  const { label } = MARK_LOOK[mark.status];
  const run = mark.run;
  const took = run && run.duration_seconds != null ? ` · ${formatDuration(run.duration_seconds)}` : "";
  if (run && !mark.scheduled) {
    return { title: `${label}${took}`, when: `예정 밖 실행 · ${formatSlot(run.started_at, now)} 시작`, note: runNote(run) };
  }
  const slot = `${formatSlot(mark.at, now)} 예정`;
  if (run) return { title: `${label}${took}`, when: slot, note: runNote(run) };
  if (mark.status === "upcoming") return { title: label, when: `${slot} · ${formatUntil(mark.at, now)}`, note: null };
  if (mark.status === "waiting") return { title: label, when: slot, note: "아직 시작했다는 소식이 없습니다" };
  return { title: label, when: slot, note: "이 작업을 지켜보기 전의 예정 시각입니다" };
}
