"use client";

import type { ReactNode } from "react";

import { EmptyState, ErrorState, LoadingState } from "@/components/app/states";
import { Button } from "@/components/ui/button";
import type { DaysQuery } from "@/lib/api/dream";
import { dateLabel, dayLabel } from "@/lib/format";
import { cn } from "@/lib/utils";

/** The days of one list, newest first, each a heading and a card; a button asks for the days before. */
export function DayList<D extends { day: string }>({
  query,
  empty,
  note,
  children,
}: {
  query: DaysQuery<D>;
  empty: { title: string; description: string };
  /** After the date in the heading. */
  note?: (day: D) => string;
  children: (day: D) => ReactNode;
}) {
  if (query.isPending) return <LoadingState />;
  if (query.isError) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  if (query.data.length === 0) return <EmptyState {...empty} />;
  const now = new Date();
  return (
    <div className="flex flex-col gap-4">
      {query.data.map((d) => {
        const [name, date] = [dayLabel(d.day, now), dateLabel(d.day, now)];
        const rest = [name === date ? null : date, note?.(d)].filter(Boolean).join(" · ");
        return (
          <section key={d.day}>
            <h2 className="mb-1.5 flex items-baseline gap-2.5 text-base font-semibold">
              {name}
              {rest ? <span className="text-[12px] font-normal text-fg-muted">{rest}</span> : null}
            </h2>
            {children(d)}
          </section>
        );
      })}
      <More query={query} label="더 앞의 날 보기" />
    </div>
  );
}

/** Asks for the next part of a list; nothing when there is none. */
export function More({ query, label }: { query: { hasNextPage: boolean; isFetchingNextPage: boolean; fetchNextPage: () => unknown }; label: string }) {
  if (!query.hasNextPage) return null;
  return (
    <Button variant="outline" size="sm" className="self-center" disabled={query.isFetchingNextPage} onClick={() => void query.fetchNextPage()}>
      {query.isFetchingNextPage ? "불러오는 중" : label}
    </Button>
  );
}

/** The card a list sits in. It measures itself: a narrow one folds each row in two lines. */
export function Rows({ label, className, children }: { label: string; className?: string; children: ReactNode }) {
  return (
    <ul aria-label={label} className={cn("@container divide-y divide-line overflow-hidden rounded-lg border border-line bg-surface", className)}>
      {children}
    </ul>
  );
}

/** The time at the end of a row. */
export const ROW_TIME = "text-right text-[12px] text-fg-faint tabular-nums";
export const TEXT_LINK = "rounded-sm underline-offset-4 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-fg";
