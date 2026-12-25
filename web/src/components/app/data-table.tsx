"use client";

import type { TablePlugin } from "@astryxdesign/core/Table";
import type { LucideIcon } from "lucide-react";
import { useEffect, useMemo, useRef, type ReactNode } from "react";

import { cn } from "@/lib/utils";

/**
 * Props every data table shares: 16px cell padding (`spacious`; globals.css fixes
 * rows at one 40px line), hairline row lines and a quiet hover. Spread onto `<Table>`.
 */
export const TABLE_LOOK = { density: "spacious", dividers: "rows", hasHover: true } as const;

/**
 * The card around a table. It scrolls sideways inside itself when the columns
 * do not fit, so the page never does (`relative` keeps screen-reader-only text in
 * header cells inside that scroll). `.data-table` (globals.css) styles the header.
 */
export function TableFrame({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div className={cn("data-table relative max-w-full overflow-x-auto rounded-xl border border-line bg-surface", className)}>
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
