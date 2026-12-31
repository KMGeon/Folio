"use client";

import { Bar, BarChart as Bars, CartesianGrid, XAxis, YAxis, type BarShapeProps } from "recharts";

import { ChartContainer, ChartTooltip, type ChartConfig } from "@/components/ui/chart";
import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

import { AXIS_TEXT, ChartLegend, ChartNumbers, HiddenTable, NothingDrawn, axisNames, axisTicks, type ChartFormat } from "./chart-parts";
import { useWidth } from "./use-width";

export type Series = { name: string; color: string; values: number[] };

const sum = (values: number[]) => values.reduce((n, v) => n + v, 0);
const COMPACT = new Intl.NumberFormat("ko-KR", { notation: "compact" });

const AXIS_WIDTH = 36;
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
  unit = "",
  format,
  hasLegend = true,
  isLow = false,
}: {
  title: string;
  labels: string[];
  series: Series[];
  /** What is counted ("번", "개"), written after the numbers. */
  unit?: string;
  /** For numbers that are not a plain count, such as money. */
  format?: ChartFormat;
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
  const ticks = axisTicks(Math.max(0, ...totals), format?.least);
  const bare = format?.value ?? formatNumber;
  const full = format?.value ?? ((n: number) => `${formatNumber(n)}${unit}`);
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
              tickFormatter={format?.axis ?? format?.value ?? ((v: number) => COMPACT.format(v))}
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
                const parts = series.length > 1 ? series.filter((s) => s.values[at]) : [];
                return (
                  <ChartNumbers
                    name={labels[at]}
                    total={full(totals[at])}
                    parts={parts.map((s) => ({ name: s.name, color: s.color, text: bare(s.values[at]) }))}
                  />
                );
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
        {totals.every((n) => !n) ? <NothingDrawn /> : null}
      </div>
      {series.length > 1 && hasLegend ? (
        <ChartLegend label={title} className="pl-9" items={series.map((s) => ({ name: s.name, color: s.color, text: bare(sum(s.values)) }))} />
      ) : null}
      <HiddenTable title={title} labels={labels} series={series} text={full} />
    </div>
  );
}
