"use client";

import { useState } from "react";

import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

export type Series = { name: string; color: string; values: number[] };

const sum = (values: number[]) => values.reduce((n, v) => n + v, 0);
const COMPACT = new Intl.NumberFormat("ko-KR", { notation: "compact" });

/** Round lines for the axis, from 0 to just above `max`: at most four steps of 1, 2 or 5. */
export function axisTicks(max: number): number[] {
  if (max <= 0) return [0, 1];
  const size = 10 ** Math.floor(Math.log10(max / 4));
  const step = Math.max(1, [1, 2, 5, 10].map((n) => n * size).find((s) => max / s <= 4) ?? max);
  return Array.from({ length: Math.ceil(max / step) + 1 }, (_, i) => i * step);
}

/**
 * Bars over time, the series stacked in their fixed order (first at the bottom). Pointing at a
 * bar shows its numbers; the same numbers are a table for screen readers. With two or more
 * series a legend names each one with its total, so colour is never the only clue; `hasLegend`
 * is off when the caller lists the series beside the chart.
 */
export function BarChart({
  title,
  labels,
  series,
  unit,
  hasLegend = true,
  isLow = false,
}: {
  title: string;
  labels: string[];
  series: Series[];
  unit: string;
  hasLegend?: boolean;
  /** A lower plot, for charts that stand side by side. */
  isLow?: boolean;
}) {
  const height = isLow ? "h-36" : "h-52";
  const [at, setAt] = useState<number | null>(null);
  const totals = labels.map((_, i) => sum(series.map((s) => s.values[i] ?? 0)));
  const ticks = axisTicks(Math.max(0, ...totals));
  const top = ticks[ticks.length - 1];
  // The span may have shrunk while the pointer rests on a bar that is gone.
  const shown = at != null && at < labels.length ? at : null;
  const split = series.length > 1;
  // At most eight names under the axis, four when the chart itself is narrow (under 512px), counted back from the newest bar.
  const every = Math.ceil(labels.length / 8);
  const named = (i: number, step: number) => (labels.length - 1 - i) % step === 0;

  return (
    <div className="@container min-w-0">
      <div className="flex gap-3" onPointerLeave={() => setAt(null)}>
        <div aria-hidden className={cn("relative w-8 shrink-0 text-right text-[11px] text-fg-faint tabular-nums", height)}>
          {ticks.map((t) => (
            <span key={t} className="absolute right-0 translate-y-1/2 leading-none" style={{ bottom: `${(100 * t) / top}%` }}>
              {COMPACT.format(t)}
            </span>
          ))}
        </div>
        <div aria-hidden className={cn("relative min-w-0 flex-1", height)}>
          {ticks.map((t) => (
            <span key={t} className="absolute inset-x-0 border-t border-line" style={{ bottom: `${(100 * t) / top}%` }} />
          ))}
          <div className="absolute inset-0 flex">
            {labels.map((label, i) => (
              <div
                key={label}
                data-bar={label}
                onPointerEnter={() => setAt(i)}
                className={cn(
                  "flex min-w-0 flex-1 flex-col-reverse items-center gap-0.5 px-px",
                  shown != null && shown !== i && "opacity-40",
                )}
              >
                {series.map((s, k) => {
                  const v = s.values[i] ?? 0;
                  if (!v) return null;
                  const last = series.slice(k + 1).every((o) => !o.values[i]);
                  return (
                    <span
                      key={s.name}
                      className={cn("w-[72%] max-w-9 shrink", last && "rounded-t-sm")}
                      style={{ height: `${(100 * v) / top}%`, minHeight: 2, background: s.color }}
                    />
                  );
                })}
              </div>
            ))}
          </div>
          {shown != null ? (
            <div
              className="pointer-events-none absolute top-0 z-10 min-w-36 rounded-md border border-line-strong bg-body px-3 py-2 text-[12px]"
              // Beside the bar, on the side with more room.
              style={
                shown < labels.length / 2
                  ? { left: `calc(${(100 * (shown + 1)) / labels.length}% + 4px)` }
                  : { right: `calc(${100 - (100 * shown) / labels.length}% + 4px)` }
              }
            >
              <p className="flex justify-between gap-4 font-semibold">
                {labels[shown]}
                <span className="tabular-nums">
                  {formatNumber(totals[shown])}
                  {unit}
                </span>
              </p>
              {split
                ? series
                    .filter((s) => s.values[shown])
                    .map((s) => (
                      <p key={s.name} className="mt-0.5 flex items-center gap-1.5 whitespace-nowrap text-fg-muted">
                        <Dot color={s.color} />
                        {s.name}
                        <span className="ml-auto pl-4 text-fg tabular-nums">{formatNumber(s.values[shown])}</span>
                      </p>
                    ))
                : null}
            </div>
          ) : null}
        </div>
      </div>
      <div aria-hidden className="mt-2 ml-11 flex h-4 text-[11px] text-fg-faint">
        {labels.map((label, i) => (
          <span key={label} className="relative min-w-0 flex-1">
            {named(i, every) ? (
              <span
                className={cn(
                  "absolute left-1/2 -translate-x-1/2 whitespace-nowrap",
                  // The end names stay inside the chart when the bars are thin.
                  labels.length > 12 && i === labels.length - 1 && "right-0 left-auto translate-x-0",
                  !named(i, every * 2) && "hidden @lg:inline",
                )}
              >
                {label}
              </span>
            ) : null}
          </span>
        ))}
      </div>
      {split && hasLegend ? (
        <ul aria-label={`${title} 범례`} className="mt-3 ml-11 flex flex-wrap gap-x-5 gap-y-1.5 text-[12px] text-fg-muted">
          {series.map((s) => (
            <li key={s.name} className="flex items-center gap-1.5">
              <Dot color={s.color} />
              {s.name} <span className="text-fg tabular-nums">{formatNumber(sum(s.values))}</span>
            </li>
          ))}
        </ul>
      ) : null}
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
                  <td key={s.name}>
                    {formatNumber(s.values[i] ?? 0)}
                    {unit}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function Dot({ color }: { color: string }) {
  return <span aria-hidden className="size-2 shrink-0 rounded-full" style={{ background: color }} />;
}
