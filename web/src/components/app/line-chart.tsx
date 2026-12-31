"use client";

import { Area, CartesianGrid, ComposedChart, Line, XAxis, YAxis } from "recharts";

import { ChartContainer, ChartTooltip, type ChartConfig } from "@/components/ui/chart";
import { cn } from "@/lib/utils";

import { AXIS_TEXT, ChartLegend, ChartNumbers, Dot, HiddenTable, NothingDrawn, axisNames, axisTicks, type ChartFormat, type ChartSeries } from "./chart-parts";
import { useWidth } from "./use-width";

const HEIGHT = { low: 200, normal: 240, tall: 300 };
const TOP = 8;
const FOOT = 24;
const AXIS_WIDTH = 48;
const EDGE = 8;
/** Half a date under the last point, where no name of a line leaves room for it. */
const HALF_NAME = 26;
/** Room for the names at the end of the lines, and the width from which there is any. */
const ENDS = 112;
const ENDS_FROM = 560;
const MARK = 8;

/** Puts names that would lie on each other `gap` apart, in their own order, between `low` and `high`. */
export function spread(at: number[], gap: number, low: number, high: number): number[] {
  const order = at.map((_, i) => i).sort((a, b) => at[a] - at[b]);
  const out = [...at];
  order.forEach((i, k) => (out[i] = Math.max(low, at[i], k ? out[order[k - 1]] + gap : low)));
  order.reverse().forEach((i, k) => (out[i] = Math.min(out[i], k ? out[order[k - 1]] - gap : high)));
  return out;
}

type Point = { cx?: number; cy?: number; index?: number; value?: unknown };

/** The square at the last point of a line, or at the one pointed at. */
function mark(color: string, at?: number) {
  return function Mark({ cx, cy, index }: Point) {
    if (cx == null || cy == null || (at != null && index !== at)) return <g key={index} />;
    return <rect key={index} x={cx - MARK / 2} y={cy - MARK / 2} width={MARK} height={MARK} fill={color} stroke="var(--color-surface)" strokeWidth={2} paintOrder="stroke" />;
  };
}

/** The last place with a number, or -1. */
const lastOf = (values: ChartSeries["values"]) => values.findLastIndex((v) => v != null);

/**
 * Lines over time. Each line carries its name at its end; where there is no room, a legend says it.
 * Pointing at a day, or the arrow keys, shows the numbers of that day, the largest first; the same
 * numbers are a table for screen readers.
 */
export function LineChart({
  title,
  labels,
  series,
  format,
  picked,
  isFilled = false,
  guessFrom,
  height = "normal",
}: {
  title: string;
  labels: string[];
  series: ChartSeries[];
  format: ChartFormat;
  /** The one line that matters now: the others step back. */
  picked?: string;
  /** Colours the ground under the line. For one series. */
  isFilled?: boolean;
  /** From this place on the numbers are a guess, drawn dashed and grey. For one series. */
  guessFrom?: number;
  height?: keyof typeof HEIGHT;
}) {
  const [ref, measured] = useWidth<HTMLDivElement>();
  const width = measured || 640;
  const tall = HEIGHT[height];
  const hasEnds = series.length > 1 && width >= ENDS_FROM;
  const right = hasEnds ? ENDS : 0;
  const ticks = axisTicks(Math.max(0, ...series.flatMap((s) => s.values.map((v) => v ?? 0))), format.least);
  const top = ticks[ticks.length - 1];
  const isGuess = (i: number) => guessFrom != null && i >= guessFrom;

  const rows = labels.map((label, i) => {
    const row: Record<string, string | number | null> = { label };
    series.forEach((s, k) => {
      row[`s${k}`] = isGuess(i) ? null : (s.values[i] ?? null);
      // The guess starts at the last real number, so the line does not break.
      row[`g${k}`] = guessFrom != null && i >= guessFrom - 1 ? (s.values[i] ?? null) : null;
    });
    return row;
  });
  const config: ChartConfig = Object.fromEntries(series.map((s, k) => [`s${k}`, { label: s.name, color: s.color }]));
  const isBack = (name: string) => picked != null && name !== picked;
  // The picked line is drawn over the others.
  const order = series.map((s, k) => ({ s, k })).sort((a, b) => Number(!isBack(a.s.name)) - Number(!isBack(b.s.name)));

  const named = hasEnds ? series.filter((s) => lastOf(s.values) >= 0) : [];
  const ends = spread(
    named.map((s) => TOP + (tall - TOP - FOOT) * (1 - (s.values[lastOf(s.values)] ?? 0) / top)),
    16,
    TOP,
    tall - FOOT,
  );

  return (
    <div className="min-w-0">
      <div ref={ref} className="relative min-w-0">
        <ChartContainer config={config} className="aspect-auto w-full" style={{ height: tall }}>
          <ComposedChart data={rows} margin={{ top: TOP, right, bottom: 0, left: 0 }} title={title}>
            <CartesianGrid vertical={false} />
            <XAxis
              dataKey="label"
              ticks={axisNames(labels, width - AXIS_WIDTH - right)}
              interval={0}
              tick={AXIS_TEXT}
              tickLine={false}
              axisLine={false}
              height={FOOT}
              tickMargin={8}
              scale="point"
              padding={{ left: EDGE, right: hasEnds ? EDGE : HALF_NAME }}
            />
            <YAxis
              width={AXIS_WIDTH}
              domain={[0, top]}
              ticks={ticks}
              interval={0}
              tickFormatter={format.axis ?? format.value}
              tick={AXIS_TEXT}
              tickLine={false}
              axisLine={false}
              tickMargin={8}
            />
            <ChartTooltip
              isAnimationActive={false}
              content={({ active, label }) => {
                const at = active ? labels.indexOf(String(label)) : -1;
                if (at < 0) return null;
                const name = isGuess(at) ? `${labels[at]} (어림)` : labels[at];
                const seen = series.flatMap((s) => (s.values[at] == null ? [] : [{ name: s.name, color: s.color, value: s.values[at] }]));
                if (series.length === 1) return <ChartNumbers name={name} total={seen.length ? format.value(seen[0].value) : "-"} />;
                return (
                  <ChartNumbers name={name} parts={seen.sort((a, b) => b.value - a.value).map((s) => ({ name: s.name, color: s.color, text: format.value(s.value) }))} />
                );
              }}
            />
            {order.map(({ s, k }) => {
              const color = `var(--color-s${k})`;
              const last = guessFrom == null ? lastOf(s.values) : guessFrom - 1;
              const line = {
                dataKey: `s${k}`,
                name: s.name,
                stroke: color,
                strokeWidth: 2,
                strokeOpacity: isBack(s.name) ? 0.28 : 1,
                dot: isBack(s.name) ? false : mark(color, last),
                activeDot: isBack(s.name) ? false : mark(color),
                connectNulls: true,
                isAnimationActive: false,
                type: "linear" as const,
              };
              return isFilled ? <Area key={s.name} {...line} fill={color} fillOpacity={0.12} /> : <Line key={s.name} {...line} />;
            })}
            {guessFrom != null && guessFrom < labels.length
              ? series.map((s, k) => (
                  <Line
                    key={`${s.name} 어림`}
                    dataKey={`g${k}`}
                    stroke="var(--color-fg-muted)"
                    strokeWidth={2}
                    strokeDasharray="6 4"
                    dot={mark("var(--color-fg-muted)", labels.length - 1)}
                    activeDot={false}
                    isAnimationActive={false}
                    type="linear"
                  />
                ))
              : null}
          </ComposedChart>
        </ChartContainer>
        <ul aria-hidden>
          {named.map((s, i) => (
            <li
              key={s.name}
              className={cn("pointer-events-none absolute right-0 flex -translate-y-1/2 items-center gap-1.5 text-[12px] leading-4", isBack(s.name) && "opacity-40")}
              style={{ top: ends[i], width: ENDS - EDGE }}
            >
              <Dot color={s.color} />
              <span className="truncate">{s.name}</span>
            </li>
          ))}
        </ul>
        {series.every((s) => s.values.every((v) => !v)) ? <NothingDrawn /> : null}
      </div>
      {series.length > 1 && !hasEnds ? <ChartLegend label={title} items={series} /> : null}
      <HiddenTable title={title} labels={labels} series={series} text={format.value} />
    </div>
  );
}

const SPARK = { width: 96, height: 24 };

/** A line without an axis, for a cell of a table. Decorative: the numbers are in the cells beside it. */
export function Sparkline({ values, color }: { values: readonly number[]; color: string }) {
  const max = Math.max(1, ...values);
  const points = values.map((v, i) => [3 + ((SPARK.width - 8) * i) / Math.max(1, values.length - 1), SPARK.height - 4 - ((SPARK.height - 8) * v) / max]);
  const end = points.at(-1);
  return (
    <svg aria-hidden width={SPARK.width} height={SPARK.height} viewBox={`0 0 ${SPARK.width} ${SPARK.height}`} className="block">
      <polyline points={points.map((p) => p.map((n) => n.toFixed(1)).join()).join(" ")} fill="none" stroke={color} strokeWidth={2} strokeLinejoin="round" />
      {end ? <rect x={end[0] - 3} y={end[1] - 3} width={6} height={6} fill={color} /> : null}
    </svg>
  );
}
