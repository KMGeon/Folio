"use client";

import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { cn } from "@/lib/utils";

import { useWidth } from "./use-width";

export type TableColumn<T> = {
  key: string;
  header: ReactNode;
  /** Fixed, in px. Left out: the column takes what is left, never less than `minWidth`. */
  width?: number;
  minWidth?: number;
  align?: "end";
  renderCell: (row: T) => ReactNode;
};

const FLEX_MIN = 120;

/**
 * Every table of the app: a 36px head, one 40px line a row, text cut short instead of wrapped.
 * When the columns do not fit it scrolls sideways inside itself, so the page never does. With
 * `renderNarrow` it turns into a list there instead, so a button at the end of a row stays in sight.
 *
 * On its own it is a card. `isBare`: inside a card already (`Section`), so no frame and no band.
 */
export function DataTable<T>({
  label,
  rows,
  columns,
  rowKey,
  onRowClick,
  isBare = false,
  renderNarrow,
}: {
  label: string;
  rows: readonly T[];
  columns: readonly TableColumn<T>[];
  rowKey: (row: T) => string | number;
  /** The pointer's way in. The keyboard's is a real link or button inside the row, so the row takes no focus. */
  onRowClick?: (row: T) => void;
  isBare?: boolean;
  /** One row of the list that takes the table's place where the columns do not fit. */
  renderNarrow?: (row: T) => ReactNode;
}) {
  const [frame, width] = useWidth<HTMLDivElement>();
  const minWidth = columns.reduce((n, c) => n + (c.width ?? c.minWidth ?? FLEX_MIN), 0);
  const cell = cn("overflow-hidden px-4 text-ellipsis", isBare && "first:pl-0 last:pr-0");
  if (renderNarrow && width > 0 && width < minWidth) {
    return (
      <div ref={frame} className={cn("min-w-0", !isBare && "rounded-lg border border-line bg-surface px-4")}>
        <ul aria-label={label} className={cn("divide-y divide-line", isBare && "border-t border-line")}>
          {rows.map((row) => (
            <li key={rowKey(row)} className="py-2.5">
              {renderNarrow(row)}
            </li>
          ))}
        </ul>
      </div>
    );
  }
  return (
    <div ref={frame} className={cn("relative max-w-full min-w-0", !isBare && "overflow-hidden rounded-lg border border-line bg-surface")}>
      <Table aria-label={label} className="table-fixed" style={{ minWidth }}>
        <colgroup>
          {columns.map((c) => (
            <col key={c.key} style={c.width ? { width: c.width } : undefined} />
          ))}
        </colgroup>
        <TableHeader className={isBare ? undefined : "bg-raised"}>
          <TableRow className="hover:bg-transparent">
            {columns.map((c) => (
              <TableHead key={c.key} scope="col" className={cn(cell, "h-9 text-[12px] text-fg-muted", c.align === "end" && "text-right")}>
                {c.header}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((row) => (
            <TableRow
              key={rowKey(row)}
              className={cn("hover:bg-raised/60", onRowClick && "cursor-pointer")}
              onClick={
                onRowClick
                  ? (e) => {
                      // Links and buttons inside the row do their own thing.
                      if (!(e.target as HTMLElement).closest("a, button, input, [role=button]")) onRowClick(row);
                    }
                  : undefined
              }
            >
              {columns.map((c) => (
                <TableCell key={c.key} className={cn(cell, "h-10 py-0", c.align === "end" && "text-right")}>
                  {c.renderCell(row)}
                </TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}

/** A column heading: a small icon, then the words. The icon is decorative. */
export function ColumnLabel({ icon: Icon, label }: { icon: LucideIcon; label: string }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <Icon aria-hidden className="size-3.5 shrink-0 text-fg-faint" />
      {label}
    </span>
  );
}
