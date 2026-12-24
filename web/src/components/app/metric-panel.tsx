"use client";

import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

export type Metric<K extends string> = {
  key: K;
  label: string;
  /** null: not known yet. */
  value: string | null;
  unit: string;
  note?: string;
};

/**
 * The one surface of a dashboard. Large numbers on top are the switch: the picked one is lit and
 * its chart is drawn below, so a number and its picture are never two separate boxes.
 */
export function MetricPanel<K extends string>({
  label,
  metrics,
  picked,
  onPick,
  action,
  children,
}: {
  label: string;
  metrics: Metric<K>[];
  picked: K;
  onPick: (key: K) => void;
  /** A choice about how the chart is drawn, at the top right. */
  action?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section aria-label={label} className="min-w-0 rounded-xl bg-panel p-5 md:p-6">
      <div className="mb-6 flex flex-wrap items-start justify-between gap-x-10 gap-y-4">
        <div role="group" aria-label="그래프로 볼 숫자" className="flex flex-wrap gap-x-10 gap-y-4">
          {metrics.map((m) => {
            const on = m.key === picked;
            return (
              <button
                key={m.key}
                type="button"
                aria-pressed={on}
                onClick={() => onPick(m.key)}
                className="group cursor-pointer rounded-md text-left outline-none focus-visible:ring-2 focus-visible:ring-fg focus-visible:ring-offset-4 focus-visible:ring-offset-panel"
              >
                <span
                  className={cn(
                    "inline-block border-b-2 pb-1 text-[13px]",
                    on ? "border-olive font-semibold text-fg" : "border-transparent text-fg-muted group-hover:text-fg",
                  )}
                >
                  {m.label}
                </span>
                <span
                  className={cn(
                    "mt-2 block text-[34px] leading-none font-bold tracking-[-0.03em] tabular-nums md:text-[40px]",
                    on ? "text-fg" : "text-fg-faint group-hover:text-fg-muted",
                  )}
                >
                  {m.value ?? "-"}
                  <span className="ml-1 text-[15px] font-medium tracking-normal">{m.unit}</span>
                </span>
                {/* The line is kept while the note loads, so nothing jumps. */}
                <span className="mt-2 block min-h-[18px] text-[12px] text-fg-muted">{m.note}</span>
              </button>
            );
          })}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}
