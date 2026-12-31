import { timeIn } from "@/lib/worklog-text";
import { cn } from "@/lib/utils";

const HOUR = 3_600_000;
/** The four colours of a week's busiest repositories, in the order the server names them. The others are grey. */
const COLORS = ["var(--color-chart-1)", "var(--color-chart-2)", "var(--color-chart-3)", "var(--color-chart-4)"];
export const repoColor = (repo: string | null, colors: readonly string[]) => (repo && COLORS[colors.indexOf(repo)]) || "var(--color-chart-rest)";

/** A stretch of a day in ms, cut into steps of the same length. */
export type Range = { from: number; to: number; step: number };

/** The whole day, a mark every four hours. */
export const wholeDay = (day: { starts_at: string; ends_at: string }): Range => ({
  from: Date.parse(day.starts_at),
  to: Date.parse(day.ends_at),
  step: 4 * HOUR,
});

/** Only the part of a day that holds something, in steps of two hours, or of four past fourteen hours: more names than seven would touch where the font is wide. */
export function rangeAround(startsAt: string, times: readonly number[]): Range {
  const day = Date.parse(startsAt);
  const cut = (step: number): Range => {
    const from = day + Math.floor((Math.min(...times) - day) / step) * step;
    return { from, to: Math.max(from + step, day + Math.ceil((Math.max(...times) - day) / step) * step), step };
  };
  const fine = cut(2 * HOUR);
  return fine.to - fine.from > 14 * HOUR ? cut(4 * HOUR) : fine;
}

const share = (at: number, { from, to }: Range) => `${(((at - from) / (to - from)) * 100).toFixed(2)}%`;

/** The hours over a column of tracks: "04시" … "24시", "02시". */
export function TimeAxis({ range, zone }: { range: Range; zone: string }) {
  const marks = Array.from({ length: Math.ceil((range.to - range.from) / range.step) }, (_, i) => range.from + i * range.step);
  return (
    <span className="relative block h-4 text-[11px] leading-4 tabular-nums">
      {marks.map((at) => (
        <span key={at} className="absolute pl-1 whitespace-nowrap" style={{ left: share(at, range) }}>
          {timeIn(at, zone).slice(0, 2).replace("00", "24")}시
        </span>
      ))}
    </span>
  );
}

export type Bar = { start: string; end: string; color: string };

/** Bars that overlap go under one another, each in the first lane that is free. */
function lanes(bars: readonly Bar[]) {
  const ends: number[] = [];
  const placed = bars.map((bar) => {
    const [start, end] = [Date.parse(bar.start), Date.parse(bar.end)];
    const free = ends.findIndex((e) => e <= start);
    const lane = free < 0 ? ends.length : free;
    ends[lane] = end;
    return { start, end, lane, color: bar.color };
  });
  return { placed, count: ends.length };
}

const GAP = 2;
const ROOM = 52;

/** When it happened, as bars on the scale of `TimeAxis`. A picture of what the row already says in words. `now`: a line at this moment. */
export function TimeTrack({ bars, range, now, className }: { bars: readonly Bar[]; range: Range; now?: number; className?: string }) {
  const { placed, count } = lanes(bars);
  // Twelve px a bar; thinner when more run at once than a row has room for.
  const height = Math.min(12, (ROOM - GAP * (count - 1)) / count);
  const all = count * (height + GAP) - GAP;
  return (
    <span
      aria-hidden
      className={cn("relative block self-stretch border-r border-line bg-[linear-gradient(to_right,var(--color-border)_1px,transparent_1px)]", className)}
      style={{ backgroundSize: `calc(100% * ${range.step / (range.to - range.from)}) 100%`, minHeight: Math.max(20, all) }}
    >
      {placed.map((b, i) => (
        <span
          key={i}
          className="absolute min-w-1 rounded-sm"
          style={{
            left: share(b.start, range),
            width: `${(((b.end - b.start) / (range.to - range.from)) * 100).toFixed(2)}%`,
            top: `calc(50% - ${all / 2 - b.lane * (height + GAP)}px)`,
            height,
            backgroundColor: b.color,
          }}
        />
      ))}
      {now != null && now >= range.from && now <= range.to ? <span className="absolute inset-y-0 w-0.5 bg-fg" style={{ left: share(now, range) }} /> : null}
    </span>
  );
}
