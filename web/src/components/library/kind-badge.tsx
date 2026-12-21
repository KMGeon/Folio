"use client";

import { Badge, type BadgeVariant } from "@astryxdesign/core/Badge";

import { KIND_LABELS, type LibraryKind } from "@/lib/api/library";
import { highlightParts } from "@/lib/library/search";

const KIND_VARIANT: Record<LibraryKind, BadgeVariant> = {
  skill: "blue",
  guide: "purple",
  note: "neutral",
};

export function KindBadge({ kind }: { kind: LibraryKind }) {
  return <Badge variant={KIND_VARIANT[kind]} label={KIND_LABELS[kind]} />;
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
