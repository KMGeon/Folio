"use client";

import { Bar, BarChart as Bars, CartesianGrid, XAxis, YAxis, type BarShapeProps } from "recharts";

import { ChartContainer, ChartTooltip, type ChartConfig } from "@/components/ui/chart";
import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

import { useWidth } from "./use-width";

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

/** Room one name needs under the axis, in px. */
const NAME_WIDTH = 72;

/** The names that fit under the axis, evenly apart and counted back from the newest bar: eight at most. */
export function axisNames(labels: string[], width: number): string[] {
  const room = Math.max(2, Math.min(8, Math.floor(width / NAME_WIDTH)));
  const step = Math.ceil(labels.length / room);
  return labels.filter((_, i) => (labels.length - 1 - i) % step === 0);
}

const AXIS_WIDTH = 36;
const AXIS_TEXT = { fill: "var(--color-text-disabled)", fontSize: 11 };
/** Between two parts of one bar, and the least a part is drawn with, in px. */
const GAP = 2;

/** One row of the chart: the bar's name and one value per series, by place (`s0`, `s1`, …). */
type Row = { label: string } & Record<`s${number}`, number>;

/** The step cut out of the top corners of a bar, in px: pixel art has no round ones. */
const STEP = 4;

/** A part of a bar. Only the top one has its corners cut; the others leave a gap to the one above. */
function part(place: number, count: number) {
  return function Part({ x, y, width, height, fill, payload }: BarShapeProps) {
    const row = payload as Row;
    if (!height) return <g />;
    const isTop = Array.from({ length: count - place - 1 }, (_, i) => row[`s${place + 1 + i}`]).every((v) => !v);
    const cut = isTop ? 0 : Math.min(GAP, Math.max(0, height - 1));
    const top = y + cut;
    const tall = height - cut;
    const [left, right, foot] = [Math.round(x), Math.round(x + width), y + height];
    // Thin bars have no room for a step.
    const step = isTop && right - left > STEP * 3 ? Math.min(STEP, tall / 2) : 0;
    return (
      <path
        fill={fill}
        d={`M${left},${foot}V${top + step}h${step}v${-step}H${right - step}v${step}h${step}V${foot}Z`}
      />
    );
  };
}

/**
 * Bars over time, the series stacked in their fixed order (first at the bottom). Pointing at a
 * bar, or the arrow keys, shows its numbers; the same numbers are a table for screen readers. With
 * two or more series a legend names each one with its total, so colour is never the only clue;
 * `hasLegend` is off when the caller lists the series beside the chart.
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
  const [ref, measured] = useWidth<HTMLDivElement>();
  const plot = (measured || 560) - AXIS_WIDTH;
  const rows = labels.map((label, i) => {
    const row: Row = { label };
    series.forEach((s, k) => (row[`s${k}`] = s.values[i] ?? 0));
    return row;
  });
  const totals = labels.map((_, i) => sum(series.map((s) => s.values[i] ?? 0)));
  const ticks = axisTicks(Math.max(0, ...totals));
  const config: ChartConfig = Object.fromEntries(series.map((s, k) => [`s${k}`, { label: s.name, color: s.color }]));

  return (
    <div className="min-w-0">
      <div ref={ref} className="relative min-w-0">
        <ChartContainer config={config} className={cn("aspect-auto w-full", isLow ? "h-44" : "h-60")}>
          <Bars data={rows} margin={{ top: 8, right: 0, bottom: 0, left: 0 }} title={title}>
            <CartesianGrid vertical={false} />
            <XAxis
              dataKey="label"
              ticks={axisNames(labels, plot)}
              interval={0}
              tick={AXIS_TEXT}
              tickLine={false}
              axisLine={false}
              height={24}
              tickMargin={8}
              // Thin bars at the edge have no room for a centred name.
              padding={labels.length > 12 ? { right: 12 } : undefined}
            />
            <YAxis
              width={AXIS_WIDTH}
              domain={[0, ticks[ticks.length - 1]]}
              ticks={ticks}
              interval={0}
              tickFormatter={(v: number) => COMPACT.format(v)}
              tick={AXIS_TEXT}
              tickLine={false}
              axisLine={false}
              tickMargin={8}
            />
            <ChartTooltip
              isAnimationActive={false}
              content={({ active, label }) => {
                const at = active ? labels.indexOf(String(label)) : -1;
                return at < 0 ? null : <Numbers name={labels[at]} at={at} series={series} total={totals[at]} unit={unit} />;
              }}
            />
            {series.map((s, k) => (
              <Bar
                key={s.name}
                dataKey={`s${k}`}
                name={s.name}
                stackId="all"
                fill={`var(--color-s${k})`}
                maxBarSize={36}
                minPointSize={(v) => (v ? GAP : 0)}
                shape={part(k, series.length)}
                isAnimationActive={false}
              />
            ))}
          </Bars>
        </ChartContainer>
        {totals.every((n) => !n) ? (
          <p className="pointer-events-none absolute inset-x-9 top-1/3 text-center text-[13px] text-fg-muted">이 기간에는 기록이 없습니다</p>
        ) : null}
      </div>
      {series.length > 1 && hasLegend ? (
        <ul aria-label={`${title} 범례`} className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5 pl-9 text-[12px] text-fg-muted">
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

/** The numbers of the bar pointed at. */
function Numbers({ name, at, series, total, unit }: { name: string; at: number; series: Series[]; total: number; unit: string }) {
  return (
    <div className="min-w-36 rounded-md border border-line-strong bg-popover px-3 py-2 text-[12px] shadow-md">
      <p className="flex justify-between gap-4 font-semibold text-fg">
        {name}
        <span className="tabular-nums">
          {formatNumber(total)}
          {unit}
        </span>
      </p>
      {series.length > 1
        ? series
            .filter((s) => s.values[at])
            .map((s) => (
              <p key={s.name} className="mt-0.5 flex items-center gap-1.5 whitespace-nowrap text-fg-muted">
                <Dot color={s.color} />
                {s.name}
                <span className="ml-auto pl-4 text-fg tabular-nums">{formatNumber(s.values[at])}</span>
              </p>
            ))
        : null}
    </div>
  );
}

export function Dot({ color }: { color: string }) {
  return <span aria-hidden className="size-2 shrink-0 rounded-full" style={{ background: color }} />;
}
