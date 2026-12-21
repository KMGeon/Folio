"use client";

import { useTableSortable, type TablePlugin } from "@astryxdesign/core/Table";
import type { LucideIcon } from "lucide-react";
import { useEffect, useMemo, useRef, type ReactNode } from "react";

import { cn } from "@/lib/utils";

export type SortDir = "asc" | "desc";
export type Sort<K extends string> = { key: K; dir: SortDir };

/**
 * Props every data table shares: 16px cell padding (`spacious`; globals.css fixes
 * rows at one 44px line), hairline row lines and a quiet hover. Spread onto `<Table>`.
 */
export const TABLE_LOOK = { density: "spacious", dividers: "rows", hasHover: true } as const;

/**
 * The card around a table. It scrolls sideways inside itself when the columns
 * do not fit, so the page never does (`relative` keeps screen-reader-only text in
 * header cells inside that scroll). `.data-table` (globals.css) styles the header.
 */
export function TableFrame({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div className={cn("data-table relative max-w-full overflow-x-auto border border-line bg-surface", className)}>
      {children}
    </div>
  );
}

/** A column heading: a small icon, then the words. The icon is decorative. */
export function ColumnLabel({ icon: Icon, label }: { icon: LucideIcon; label: string }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <Icon aria-hidden />
      {label}
    </span>
  );
}

/**
 * Astryx's sortable plugin with folio's one sort rule on every table: the first
 * click on a column sorts it ascending, the next click descending, and so on.
 * The table is never left unsorted. Callers reset their page in `onSort`.
 */
export function useSortPlugin<T extends Record<string, unknown>, K extends string>(
  sort: Sort<K>,
  onSort: (next: Sort<K>) => void,
): TablePlugin<T> {
  return useTableSortable<T>({
    sort: [{ sortKey: sort.key, direction: sort.dir === "asc" ? "ascending" : "descending" }],
    allowUnsortedState: false,
    onSortChange: (next) => {
      const first = next[0];
      if (first) onSort({ key: first.sortKey as K, dir: first.direction === "ascending" ? "asc" : "desc" });
    },
  });
}

/**
 * Makes a whole body row clickable (the pointer path). Keyboard users reach the same
 * action through a real button inside the row, so the row itself takes no focus.
 */
export function useRowClick<T extends Record<string, unknown>>(onClick: (item: T) => void): TablePlugin<T> {
  const latest = useRef(onClick);
  useEffect(() => {
    latest.current = onClick;
  });
  return useMemo<TablePlugin<T>>(
    () => ({
      transformBodyRow: (props, item) => ({
        ...props,
        htmlProps: {
          ...props.htmlProps,
          className: cn(props.htmlProps.className, "cursor-pointer"),
          onClick: (e) => {
            props.htmlProps.onClick?.(e);
            // Clicks on links and buttons inside the row do their own thing.
            if (!(e.target as HTMLElement).closest("a, button, input, [role=button]")) latest.current(item);
          },
        },
      }),
    }),
    [],
  );
}

/**
 * Compares numbers as numbers, anything else as text, in the given direction.
 * Empty values always go last, whichever way the column is sorted.
 */
export function compareValues(
  a: string | number | null | undefined,
  b: string | number | null | undefined,
  dir: SortDir = "asc",
): number {
  if (a == null && b == null) return 0;
  if (a == null) return 1;
  if (b == null) return -1;
  const order = typeof a === "number" && typeof b === "number" ? a - b : String(a).localeCompare(String(b), "ko");
  return dir === "asc" ? order : -order;
}
