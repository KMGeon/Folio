"use client";

import { Badge, type BadgeVariant } from "@astryxdesign/core/Badge";

import { KIND_LABELS, READING_LABELS, type LibraryKind, type ReadingStatus } from "@/lib/api/library";
import { highlightParts } from "@/lib/library/search";

const KIND_VARIANT: Record<LibraryKind, BadgeVariant> = {
  skill: "blue",
  guide: "purple",
  note: "neutral",
  book: "teal",
  principle: "orange",
};

export function KindBadge({ kind }: { kind: LibraryKind }) {
  return <Badge variant={KIND_VARIANT[kind]} label={KIND_LABELS[kind]} />;
}

/** The words carry the state; the color only helps the eye find the ones in progress. */
const READING_VARIANT: Record<ReadingStatus, BadgeVariant> = {
  todo: "neutral",
  reading: "info",
  done: "success",
};

export function ReadingBadge({ status }: { status: ReadingStatus }) {
  return <Badge variant={READING_VARIANT[status]} label={READING_LABELS[status]} />;
}

/** Text with the query words marked. */
export function Highlight({ text, q }: { text: string; q: string }) {
  return (
    <>
      {highlightParts(text, q).map((part, i) =>
        part.hit ? (
          <mark key={i} className="rounded-sm bg-brand-muted text-fg">
            {part.text}
          </mark>
        ) : (
          <span key={i}>{part.text}</span>
        ),
      )}
    </>
  );
}
