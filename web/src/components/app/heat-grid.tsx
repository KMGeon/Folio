import { cn } from "@/lib/utils";

import { tip } from "./hover-tips";

export type HeatRow = { name: string; cells: { value: number; /** What the cell says when pointed at. */ name: string; text: string }[]; isBack?: boolean };

/** Olive over the card, the more the stronger. Under a number it stays pale or deep enough to read. */
function shade(value: number, max: number, hasNumbers: boolean): string {
  if (value <= 0) return "var(--color-raised)";
  const share = Math.min(1, value / max);
  const part = hasNumbers ? 10 + 35 * share : 16 + 84 * share;
  return `color-mix(in oklab, var(--color-olive) ${Math.round(part)}%, var(--color-surface))`;
}

const STEPS = [0, 0.25, 0.5, 0.75, 1];

/**
 * A table drawn as cells: the stronger the green, the more. `heads` names the columns; one that is
 * left empty on screen (`isQuiet`) is still read out. Put it inside a `HoverTips`.
 */
export function HeatGrid({
  label,
  heads,
  rows,
  hasNumbers = false,
}: {
  label: string;
  heads: { name: string; isQuiet?: boolean }[];
  rows: HeatRow[];
  /** Writes the number into each cell. */
  hasNumbers?: boolean;
}) {
  const max = Math.max(1, ...rows.flatMap((r) => r.cells.map((c) => c.value)));
  return (
    <>
      <table aria-label={label} className="w-full table-fixed border-separate border-spacing-0.5">
        <thead>
          <tr>
            <th className="w-24" />
            {heads.map((h) => (
              <th key={h.name} scope="col" title={hasNumbers ? h.name : undefined} className={cn("p-0 pb-0.5 text-[11px] font-normal text-fg-faint", hasNumbers ? "truncate" : "text-left whitespace-nowrap")}>
                <span className={h.isQuiet ? "sr-only" : undefined}>{h.name}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.name} className={r.isBack ? "opacity-30" : undefined}>
              <th scope="row" title={r.name} className="truncate p-0 pr-2 text-left text-[12px] font-normal">
                {r.name}
              </th>
              {r.cells.map((c) => (
                <td
                  key={c.name}
                  {...tip(c.name, c.text)}
                  className={cn("p-0 text-center text-[11px] tabular-nums", hasNumbers ? "h-7" : "h-5.5")}
                  style={{ background: shade(c.value, max, hasNumbers) }}
                >
                  {hasNumbers && c.value > 0 ? c.text : <span className="sr-only">{c.text}</span>}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {hasNumbers ? null : (
        <p aria-hidden className="mt-2 flex items-center gap-1.5 text-[11px] text-fg-faint">
          적음
          {STEPS.map((s) => (
            <span key={s} className="h-2 w-4.5" style={{ background: shade(s, 1, false) }} />
          ))}
          많음
        </p>
      )}
    </>
  );
}
