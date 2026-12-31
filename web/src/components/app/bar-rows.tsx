import { cn } from "@/lib/utils";

import { inkOn } from "./chart-parts";
import { tip } from "./hover-tips";

export type BarPart = {
  name: string;
  value: number;
  color: string;
  /** The number in words. */
  text: string;
  /** Written on the part itself where it fits. */
  share?: string;
};
export type BarRow = { name: string; parts: BarPart[]; total: string; /** Said in place of a bar when there is nothing to draw. */ none?: string; isBack?: boolean };

/**
 * Lying bars, one a row: its name, its parts and its total. `isWhole`: every bar is as long as the
 * card, so the parts are compared and not the totals. Put it inside a `HoverTips`.
 */
export function BarRows({ label, rows, isWhole = false }: { label: string; rows: BarRow[]; isWhole?: boolean }) {
  const sums = rows.map((r) => r.parts.reduce((n, p) => n + p.value, 0));
  const max = Math.max(0, ...sums);
  const isTall = rows.some((r) => r.parts.some((p) => p.share));
  return (
    <ul aria-label={label} className="grid grid-cols-[fit-content(7.5rem)_minmax(0,1fr)_max-content] items-center gap-x-2.5 gap-y-2.5">
      {rows.map((r, i) => (
        <li key={r.name} className={cn("col-span-3 grid grid-cols-subgrid items-center", r.isBack && "opacity-30")}>
          <span className="truncate" title={r.name}>
            {r.name}
          </span>
          <span className="min-w-0">
            {sums[i] > 0 ? (
              <span className={cn("flex gap-0.5", isTall ? "h-7" : "h-4.5")} style={{ width: `${isWhole ? 100 : (100 * sums[i]) / max}%` }}>
                {r.parts
                  .filter((p) => p.value > 0)
                  .map((p) => (
                    <span
                      key={p.name}
                      {...tip(p.name === r.name ? r.name : `${r.name} · ${p.name}`, p.text)}
                      className="@container flex min-w-0.5 items-center overflow-hidden text-[11px] font-semibold whitespace-nowrap"
                      style={{ flex: `${p.value / sums[i]} 1 0`, background: p.color, color: inkOn(p.color) }}
                    >
                      {p.share ? (
                        <span aria-hidden className="hidden pl-1.5 @min-[40px]:inline">
                          {p.share}
                        </span>
                      ) : null}
                      <span className="sr-only">
                        {p.name} {p.text}
                      </span>
                    </span>
                  ))}
              </span>
            ) : (
              <span className="text-[12px] text-fg-muted">{r.none ?? "없음"}</span>
            )}
          </span>
          <span className="text-right tabular-nums">{r.total}</span>
        </li>
      ))}
    </ul>
  );
}
