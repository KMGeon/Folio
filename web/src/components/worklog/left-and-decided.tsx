import Link from "next/link";

import type { WorkPoint } from "@/lib/api/memory";
import { formatNumber } from "@/lib/format";

const LINE = "block w-full cursor-pointer rounded-sm py-1.5 text-left wrap-anywhere outline-none hover:text-brand focus-visible:ring-2 focus-visible:ring-fg";

/** Where pressing a line goes: to the work it came from, here or on its own day. */
type Way = { href: string } | { onClick: () => void };

/** What is left to do and what was decided, side by side. */
export function LeftAndDecided({ todos, decisions, way }: { todos: WorkPoint[]; decisions: WorkPoint[]; way: (point: WorkPoint) => Way }) {
  return (
    <div className="grid overflow-hidden rounded-lg border border-line bg-surface sm:grid-cols-2">
      <Points title="남은 일" none="남은 일이 없습니다" points={todos} way={way} />
      <Points title="정한 것" none="정한 것이 없습니다" points={decisions} way={way} />
    </div>
  );
}

function Points({ title, none, points, way }: { title: string; none: string; points: WorkPoint[]; way: (point: WorkPoint) => Way }) {
  return (
    <section aria-label={title} className="min-w-0 border-line px-4 py-3 text-[13px] not-first:border-t sm:not-first:border-t-0 sm:not-first:border-l">
      <h2 className="mb-1 text-base font-semibold">
        {title}
        <span className="ml-2 font-normal text-fg-faint tabular-nums">{formatNumber(points.length)}</span>
      </h2>
      {points.length ? (
        <ul>
          {points.map((point, i) => {
            const to = way(point);
            return (
              <li key={i}>
                {"href" in to ? (
                  <Link href={to.href} className={LINE}>
                    {point.text}
                  </Link>
                ) : (
                  <button type="button" onClick={to.onClick} className={LINE}>
                    {point.text}
                  </button>
                )}
              </li>
            );
          })}
        </ul>
      ) : (
        <p className="py-1.5 text-fg-faint">{none}</p>
      )}
    </section>
  );
}
