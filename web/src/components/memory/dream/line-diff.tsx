"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import type { LineChange } from "@/lib/api/dream";
import { cn } from "@/lib/utils";
import { wordDiff, type Piece } from "@/lib/word-diff";

const SHOWN = 8;

/** Changed lines of a page: 전 and 후 with the words that differ painted, or 뺌 or 더함. A long change is cut until asked. */
export function LineDiff({ lines }: { lines: LineChange[] }) {
  const [all, setAll] = useState(false);
  const shown = all ? lines : lines.slice(0, SHOWN);
  return (
    <div className="mt-2 flex flex-col items-start gap-1">
      <div className="flex w-full flex-col gap-0.5 overflow-hidden rounded-md">
        {shown.map((line, i) => (
          <ChangedLine key={i} line={line} />
        ))}
      </div>
      {shown.length < lines.length ? (
        <Button variant="ghost" size="sm" onClick={() => setAll(true)}>
          바뀐 줄 {lines.length - shown.length}개 더 보기
        </Button>
      ) : null}
    </div>
  );
}

function ChangedLine({ line }: { line: LineChange }) {
  const { before, after } = linePieces(line);
  return (
    <>
      {before ? <Side tag={after ? "전" : "뺌"} pieces={before} isOld /> : null}
      {after ? <Side tag={before ? "후" : "더함"} pieces={after} /> : null}
    </>
  );
}

function Side({ tag, pieces, isOld = false }: { tag: string; pieces: Piece[]; isOld?: boolean }) {
  return (
    <div className="grid grid-cols-[34px_minmax(0,1fr)] items-baseline bg-raised px-2.5 py-1.5 text-[13px] leading-5 text-fg-muted">
      <span className={cn("text-[11px] font-semibold", isOld ? "text-danger" : "text-brand")}>{tag}</span>
      <Painted pieces={pieces} isOld={isOld} />
    </div>
  );
}

/** A line with its changed words on red (what was) or green (what is). */
export function Painted({ pieces, isOld = false }: { pieces: Piece[]; isOld?: boolean }) {
  return (
    <span className="min-w-0 wrap-anywhere whitespace-pre-wrap">
      {pieces.map((p, i) =>
        p.changed ? (
          <mark key={i} className={cn("rounded-sm py-px text-fg", isOld ? "bg-danger-muted" : "bg-brand-muted")}>
            {p.text}
          </mark>
        ) : (
          p.text
        ),
      )}
    </span>
  );
}

/** Both sides of a changed line without their list marks. A line that is all new or all gone has nothing to paint. */
export function linePieces({ before, after }: LineChange): { before: Piece[] | null; after: Piece[] | null } {
  if (before !== null && after !== null) return wordDiff(plain(before), plain(after));
  const whole = (text: string | null) => (text === null ? null : [{ text: plain(text), changed: false }]);
  return { before: whole(before), after: whole(after) };
}

const plain = (line: string) => line.replace(/^\s*[-*+]\s+/, "");
