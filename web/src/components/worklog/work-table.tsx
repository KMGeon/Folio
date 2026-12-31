"use client";

import { ChevronDown, ChevronRight } from "lucide-react";
import Link from "next/link";
import { Fragment, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";

import { cn } from "@/lib/utils";

import { repoColor } from "./time-track";

/** The row's button in the document, to hand the keyboard over to it. */
export const rowId = (key: string) => `work-${key}`;

export type WorkRow = {
  key: string;
  /** The first column: a time, a day, a project. */
  lead: ReactNode;
  title: string;
  /** The title only says that there is nothing to say. */
  isQuiet?: boolean;
  /** Under the title, one line. */
  about?: ReactNode;
  out?: ReactNode;
  track: ReactNode;
  /** Where the row goes. Without it the row opens `more` under itself. */
  href?: string;
  more?: () => ReactNode;
};

/** The same columns for the head and every row. The bars need a wide window; a phone stacks the row instead. */
const COLUMNS =
  "grid grid-cols-[92px_minmax(0,1fr)_12px] items-center gap-x-[18px] px-4 min-[761px]:grid-cols-[92px_minmax(0,1fr)_150px_12px] min-[1101px]:grid-cols-[92px_minmax(0,1fr)_150px_minmax(180px,27%)_12px]";
const ROW =
  "w-full cursor-pointer gap-y-1 py-3 text-left text-[13px] outline-none focus-visible:ring-2 focus-visible:ring-fg focus-visible:ring-inset min-[761px]:py-0";

/**
 * The table of the 한 일 screen, for a day, the days of a week and its projects alike: every closed row is
 * 60px high whatever it holds, and one row at a time opens right under itself, showing its words in full.
 */
export function WorkTable({
  label,
  head,
  axis,
  rows,
  open,
  onOpen,
}: {
  label: string;
  /** The names of the first three columns. */
  head: readonly [string, string, string];
  /** The scale over the bars. */
  axis?: ReactNode;
  rows: readonly WorkRow[];
  /** The key of the open row. */
  open?: string | null;
  onOpen?: (key: string | null) => void;
}) {
  return (
    <div className="overflow-hidden rounded-lg border border-line bg-surface">
      {/* A row says all of it in its own words, so the names of the columns are for the eye. */}
      <div aria-hidden className={cn(COLUMNS, "hidden h-9 bg-raised text-[12px] font-medium text-fg-muted min-[761px]:grid")}>
        {head.map((name) => (
          <span key={name}>{name}</span>
        ))}
        <span className="hidden min-[1101px]:block">{axis}</span>
      </div>
      <ul aria-label={label}>
        {rows.map((row) => (
          <Row key={row.key} row={row} isOpen={open === row.key} onOpen={onOpen} />
        ))}
      </ul>
    </div>
  );
}

function Row({ row, isOpen, onOpen }: { row: WorkRow; isOpen: boolean; onOpen?: (key: string | null) => void }) {
  const ref = useRef<HTMLLIElement>(null);
  // Opened from a list below or from another screen, it may be out of sight.
  useEffect(() => {
    if (isOpen) ref.current?.scrollIntoView({ block: "nearest" });
  }, [isOpen]);

  const Chevron = row.href ? ChevronRight : ChevronDown;
  const cells = (
    <>
      <span className="col-start-1 row-start-1 min-w-0 font-medium tabular-nums">{row.lead}</span>
      <span className={cn("col-span-3 row-start-2 min-w-0 min-[761px]:col-span-1 min-[761px]:col-start-2 min-[761px]:row-start-1", isOpen && "min-[761px]:py-2")}>
        <span
          title={isOpen ? undefined : row.title}
          className={cn("block text-base font-semibold", row.isQuiet && "font-normal text-fg-faint", !isOpen && "min-[761px]:truncate")}
        >
          {row.title}
        </span>
        {row.about ? <span className="flex min-w-0 gap-2.5 overflow-hidden text-fg-muted">{row.about}</span> : null}
      </span>
      <span className="col-span-3 row-start-3 min-w-0 text-fg-muted tabular-nums empty:hidden min-[761px]:col-span-1 min-[761px]:col-start-3 min-[761px]:row-start-1">
        {row.out}
      </span>
      <span className="col-start-2 row-start-1 grid self-stretch min-[761px]:hidden min-[1101px]:col-start-4 min-[1101px]:grid">{row.track}</span>
      <Chevron
        aria-hidden
        className={cn("col-start-3 row-start-1 size-3 text-fg-faint min-[761px]:col-start-4 min-[1101px]:col-start-5", isOpen && "rotate-180")}
      />
    </>
  );

  return (
    <li ref={ref} className={cn("scroll-mt-14 scroll-mb-20 border-line not-first:border-t min-[761px]:border-t", isOpen && "bg-brand-muted/50 shadow-[inset_4px_0_var(--olive)]")}>
      {row.href ? (
        <Link href={row.href} data-row className={cn(COLUMNS, ROW, "hover:bg-raised min-[761px]:h-[60px]")}>
          {cells}
        </Link>
      ) : (
        <button
          id={rowId(row.key)}
          type="button"
          data-row
          aria-expanded={isOpen}
          onClick={() => onOpen?.(isOpen ? null : row.key)}
          className={cn(COLUMNS, ROW, isOpen ? "min-[761px]:min-h-[60px]" : "hover:bg-raised min-[761px]:h-[60px]")}
        >
          {cells}
        </button>
      )}
      {isOpen && row.more ? <div className="px-4 pb-4 min-[761px]:pt-0.5 min-[761px]:pl-[126px]">{row.more()}</div> : null}
    </li>
  );
}

/** The small second line of a cell. Where a phone stacks the row, that of the outcome stays beside the first. */
export function Small({ isBeside, className, children }: { isBeside?: boolean; className?: string; children: ReactNode }) {
  return (
    <span className={cn("text-[12px] leading-4 font-normal text-fg-faint", isBeside ? "ml-2 min-[761px]:ml-0 min-[761px]:block" : "block", className)}>
      {children}
    </span>
  );
}

/** The colour and the name of a repository. Work outside any goes by "그 밖". */
export function RepoName({
  repo,
  colors,
  lines,
  className,
}: {
  repo: string | null;
  colors: readonly string[];
  /** The lines it may take before it is cut. Without it the name is written whole. */
  lines?: 1 | 2;
  className?: string;
}) {
  const name = repo ?? "그 밖";
  return (
    <span title={lines ? name : undefined} className={cn("inline-flex max-w-full min-w-0 items-start gap-1.5 text-[12px] text-fg", className)}>
      <span aria-hidden data-dot className="mt-[5px] size-2 shrink-0 rounded-sm" style={{ backgroundColor: repoColor(repo, colors) }} />
      <span className={cn("min-w-0", lines === 1 ? "truncate" : "wrap-anywhere", lines === 2 && "line-clamp-2")}>
        {/* Long names begin alike and end apart (shop_admin_front, shop_admin_back), so a line ends after a mark, not inside a word. */}
        {lines === 1
          ? name
          : name.split(/(?<=[-_./])/).map((part, i) => (
              <Fragment key={i}>
                {i ? <wbr /> : null}
                {part}
              </Fragment>
            ))}
      </span>
    </span>
  );
}

/** Between two names, and what "외 10개" takes, in px. */
const GAP = 10;
const MORE = 40;

/** How many names of these widths go whole into `room`, with the count of the others behind them. The first always does. */
function howManyFit(widths: readonly number[], room: number): number {
  let end = -GAP;
  let fit = 1;
  for (const [i, width] of widths.entries()) {
    end += GAP + width;
    if (end + (i < widths.length - 1 ? GAP + MORE : 0) <= room) fit = i + 1;
  }
  return fit;
}

/** The repositories of a day on one line: as many as can be read whole, then how many more there are. */
export function RepoNames({ repos, colors }: { repos: readonly string[]; colors: readonly string[] }) {
  const ref = useRef<HTMLSpanElement>(null);
  const [fit, setFit] = useState(repos.length);
  useLayoutEffect(() => {
    const line = ref.current;
    if (!line) return;
    const names = [...line.querySelectorAll<HTMLElement>("[title]:not([data-more])")];
    // The words are the last part of a name; cut or not, `scrollWidth` is all of them.
    const whole = (name: HTMLElement) => name.offsetWidth - name.lastElementChild!.clientWidth + name.lastElementChild!.scrollWidth;
    // It also speaks up once at the start, and when the font arrives, before anything is painted.
    const watch = new ResizeObserver(() => setFit(howManyFit(names.map(whole), line.clientWidth)));
    for (const e of [line, ...names]) watch.observe(e);
    return () => watch.disconnect();
  }, [repos]);

  const rest = repos.slice(fit);
  return (
    <span ref={ref} className="relative flex w-full min-w-0 gap-2.5">
      {repos.map((repo, i) => (
        // One without room stays to be measured, unseen.
        <RepoName key={repo} repo={repo} colors={colors} lines={1} className={i >= fit ? "invisible absolute" : fit > 1 ? "shrink-0" : undefined} />
      ))}
      {rest.length ? (
        <span data-more title={rest.join(", ")} className="shrink-0 text-[12px] text-fg-faint">
          외 {rest.length}개
        </span>
      ) : null}
    </span>
  );
}
