import type { Benchmark } from "@/lib/site/benchmark";
import { cn } from "@/lib/utils";

const oneDecimal = (n: number) => n.toFixed(1);

/** `full` is the value of a whole bar; without it, the largest one in the column. */
const METRICS = [
  { key: "accuracy", name: "정답률", hint: "높을수록 좋음", unit: "%", format: oneDecimal, full: 100 },
  { key: "tokens", name: "질문당 토큰", hint: "적을수록 좋음", unit: "", format: (n: number) => n.toLocaleString("ko-KR"), full: null },
  { key: "seconds", name: "검색 시간 중앙값", hint: "짧을수록 좋음", unit: "초", format: oneDecimal, full: null },
] as const;

const ROW = "grid grid-cols-3 gap-x-4 gap-y-1 px-4 @2xl:grid-cols-[208px_repeat(3,minmax(0,1fr))] @2xl:gap-x-5";

/** Every system on one line, a bar for each number. On a narrow page the name sits above its bars. */
export function BenchmarkChart({ benchmark: { title, rows } }: { benchmark: Benchmark }) {
  return (
    <div className="@container bg-surface py-3 shadow-[inset_0_0_0_2px_#35624f]">
      <div role="table" aria-label={title}>
        <div role="row" className={cn(ROW, "pb-2")}>
          <span role="columnheader" className="sr-only @2xl:not-sr-only">
            시스템
          </span>
          {METRICS.map((m) => (
            <span key={m.key} role="columnheader" className="leading-6">
              <span className="block font-bold">{m.name}</span>
              <span className="block text-fg-muted">{m.hint}</span>
            </span>
          ))}
        </div>
        {rows.map((row) => {
          const ours = row.system.startsWith("Folio");
          return (
            <div key={row.system} role="row" className={cn(ROW, "items-center border-t border-line py-2.5 hover:bg-moss")}>
              <span role="rowheader" className={cn("col-span-3 @2xl:col-span-1", ours && "font-bold")}>
                {row.system}
              </span>
              {METRICS.map((m) => {
                const full = m.full ?? Math.max(...rows.map((r) => r[m.key]));
                return (
                  <span key={m.key} role="cell">
                    <span className="block leading-6 tabular-nums">
                      {m.format(row[m.key])}
                      {m.unit}
                    </span>
                    <span aria-hidden className="block h-3 bg-[#1f4e49]">
                      <span
                        className={cn("block h-full min-w-0.5", ours ? "bg-olive" : "bg-[#7fa896]")}
                        style={{ width: `${(100 * row[m.key]) / full}%` }}
                      />
                    </span>
                  </span>
                );
              })}
            </div>
          );
        })}
      </div>
    </div>
  );
}
