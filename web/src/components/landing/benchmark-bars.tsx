import type { LandingText } from "@/lib/i18n/landing";
import { cn } from "@/lib/utils";

import { PixelScene } from "./pixel-scene";

/** LoCoMo: Folio 0.13.0 on 2026-12-28, the others on 2026-12-21. The numbers and how they were made: docs/guide/benchmark.md. */
const RESULTS = [
  { system: "Hindsight", accuracy: 88.4, tokens: "45,312" },
  { system: "Folio", accuracy: 83.6, tokens: "8,930" },
  { system: "mem0", accuracy: 61.0, tokens: "2,885" },
];

/** One bar per system in 16px blocks, with a squirrel running along ours. */
export function BenchmarkBars({ tokens }: { tokens: LandingText["benchmark"]["tokens"] }) {
  return (
    <ul className="mt-8 grid gap-6 max-md:bg-[#12343a] max-md:p-5 max-md:shadow-[inset_0_0_0_2px_#35624f] md:mt-12">
      {RESULTS.map(({ system, accuracy, tokens: count }) => {
        const ours = system === "Folio";
        const width = `${accuracy}%`;
        return (
          <li
            key={system}
            className={cn(
              "grid grid-cols-[1fr_auto] items-center gap-x-5 gap-y-2 text-[15px] md:grid-cols-[130px_1fr_92px_190px]",
              ours && "font-bold md:mt-8",
            )}
          >
            <span>{system}</span>
            <span aria-hidden className="pixel-blocks relative col-span-2 row-start-2 h-6 text-[#1f4e49] md:col-span-1 md:row-start-auto">
              <span className={cn("pixel-blocks absolute inset-y-0 left-0", ours ? "text-olive" : "text-[#7fa896]")} style={{ width }} />
              {ours ? (
                <span className="absolute bottom-[18px] -ml-[54px] hidden h-11 w-[54px] md:block" style={{ left: width }}>
                  <PixelScene name="runner" scale={2} className="size-full" />
                </span>
              ) : null}
            </span>
            <span className="text-right font-pixel text-2xl font-bold tabular-nums">{accuracy.toFixed(1)}%</span>
            <span className="col-span-2 text-base font-normal text-[#c5d6cb] md:col-span-1">{tokens(count)}</span>
          </li>
        );
      })}
    </ul>
  );
}
