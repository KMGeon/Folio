"use client";

import { useState, type ReactNode } from "react";

import { DataTable, type TableColumn } from "./data-table";
import { HoverTips } from "./hover-tips";
import { Section } from "./section";

/** The numbers of a picture: a name and then one number a column. */
export type Sheet = { heads: [string, ...string[]]; rows: [string, ...string[]][] };

export function SheetTable({ label, sheet }: { label: string; sheet: Sheet }) {
  const columns: TableColumn<Sheet["rows"][number]>[] = sheet.heads.map((head, i) => ({
    key: head,
    header: head,
    ...(i ? { width: 104, align: "end" as const } : { minWidth: 112 }),
    renderCell: (row) => <span className="tabular-nums">{row[i]}</span>,
  }));
  return <DataTable isBare label={label} rows={sheet.rows} columns={columns} rowKey={(row) => row[0]} />;
}

/** Turns a picture into its table and back. */
export function TableSwitch({ title, isTable, onChange }: { title: string; isTable: boolean; onChange: (isTable: boolean) => void }) {
  const text = isTable ? "그래프로 보기" : "표로 보기";
  return (
    <button
      type="button"
      aria-label={`${title}, ${text}`}
      onClick={() => onChange(!isTable)}
      className="ml-auto shrink-0 cursor-pointer rounded-sm text-[12px] text-fg-muted underline-offset-4 outline-none hover:text-fg hover:underline focus-visible:ring-2 focus-visible:ring-fg"
    >
      {text}
    </button>
  );
}

/** A card with one picture. Every picture can be read as a table too (`sheet`). */
export function ChartCard({ title, note, sheet, className, children }: { title: string; note?: ReactNode; sheet?: Sheet; className?: string; children: ReactNode }) {
  const [isTable, setTable] = useState(false);
  return (
    <Section title={title} note={note} className={className} action={sheet ? <TableSwitch title={title} isTable={isTable} onChange={setTable} /> : undefined}>
      {isTable && sheet ? <SheetTable label={title} sheet={sheet} /> : <HoverTips>{children}</HoverTips>}
    </Section>
  );
}
