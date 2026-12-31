/** What every chart of the app shares: how its axis is cut, what it says when pointed at, its legend and its table. */

import { cn } from "@/lib/utils";

/** How a chart writes its numbers. */
export type ChartFormat = {
  value: (n: number) => string;
  /** Shorter, for the axis. Left out: the same words as `value`. */
  axis?: (n: number) => string;
  /** The smallest step of the axis; 1 for things that are counted. */
  least?: number;
};

/** One line or one colour of a chart. `null`: nothing to say about that day. */
export type ChartSeries = { name: string; color: string; values: readonly (number | null)[] };

/** Round lines for the axis, from 0 to just above `max`: at most four steps of 1, 2 or 5, never under `least`. */
export function axisTicks(max: number, least = 1): number[] {
  if (max <= 0) return [0, least];
  const size = 10 ** Math.floor(Math.log10(max / 4));
  const step = Math.max(least, [1, 2, 5, 10].map((n) => n * size).find((s) => max / s <= 4) ?? max);
  // 3 steps of 0.1 are 0.30000000000000004, which would ask for a fourth.
  return Array.from({ length: Math.ceil(max / step - 1e-9) + 1 }, (_, i) => Number((i * step).toPrecision(12)));
}

/** Room one name needs under the axis, in px. */
const NAME_WIDTH = 72;

/** The names that fit under the axis, evenly apart and counted back from the newest one: eight at most. */
export function axisNames(labels: string[], width: number): string[] {
  const room = Math.max(2, Math.min(8, Math.floor(width / NAME_WIDTH)));
  const step = Math.ceil(labels.length / room);
  return labels.filter((_, i) => (labels.length - 1 - i) % step === 0);
}

export const AXIS_TEXT = { fill: "var(--color-text-disabled)", fontSize: 11 };

/** The text colour that reads on a filled part of a chart. */
export function inkOn(color: string): string {
  return color === "var(--color-chart-2)" ? "var(--color-on-chart-2)" : "var(--color-on-chart)";
}

export function Dot({ color }: { color: string }) {
  return <span aria-hidden className="size-2 shrink-0 rounded-full" style={{ background: color }} />;
}

/** The box beside the pointer: what is pointed at, its number, and its parts. */
export function ChartNumbers({ name, total, parts = [] }: { name: string; total?: string; parts?: { name: string; color: string; text: string }[] }) {
  return (
    <div className="min-w-36 rounded-md border border-line-strong bg-popover px-3 py-2 text-[12px] shadow-md">
      <p className="flex justify-between gap-4 font-semibold text-fg">
        {name}
        <span className="tabular-nums">{total}</span>
      </p>
      {parts.map((p) => (
        <p key={p.name} className="mt-0.5 flex items-center gap-1.5 whitespace-nowrap text-fg-muted">
          <Dot color={p.color} />
          {p.name}
          <span className="ml-auto pl-4 text-fg tabular-nums">{p.text}</span>
        </p>
      ))}
    </div>
  );
}

/** Names the colours, so colour is never the only clue. */
export function ChartLegend({ label, items, className }: { label: string; items: { name: string; color: string; text?: string }[]; className?: string }) {
  return (
    <ul aria-label={`${label} 범례`} className={cn("mt-3 flex flex-wrap gap-x-5 gap-y-1.5 text-[12px] text-fg-muted", className)}>
      {items.map((i) => (
        <li key={i.name} className="flex items-center gap-1.5">
          <Dot color={i.color} />
          {/* The space is for screen readers; the gap does it on screen. */}
          {i.text ? `${i.name} ` : i.name}
          {i.text ? <span className="text-fg tabular-nums">{i.text}</span> : null}
        </li>
      ))}
    </ul>
  );
}

/** The same numbers as a table, for screen readers. */
export function HiddenTable({ title, labels, series, text }: { title: string; labels: string[]; series: ChartSeries[]; text: (n: number) => string }) {
  return (
    <div className="sr-only">
      <table>
        <caption>{title}</caption>
        <thead>
          <tr>
            <th scope="col">때</th>
            {series.map((s) => (
              <th key={s.name} scope="col">
                {s.name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {labels.map((label, i) => (
            <tr key={label}>
              <th scope="row">{label}</th>
              {series.map((s) => (
                <td key={s.name}>{s.values[i] == null ? "-" : text(s.values[i])}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function NothingDrawn() {
  return <p className="pointer-events-none absolute inset-x-9 top-1/3 text-center text-[13px] text-fg-muted">이 기간에는 기록이 없습니다</p>;
}
