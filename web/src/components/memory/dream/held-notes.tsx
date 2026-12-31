"use client";

import Link from "next/link";

import { EmptyState, ErrorState, LoadingState } from "@/components/app/states";
import { useHeldNotes, type HeldNote } from "@/lib/api/dream";
import { formatUntil } from "@/lib/format";
import { cn } from "@/lib/utils";

import { heldReasonLabel, pageHref } from "../labels";
import { More, Rows, TEXT_LINK } from "./day-list";

/** Notes the dream read but could not put on a page: why, and when it reads them again. */
export function HeldNotes() {
  const held = useHeldNotes();
  if (held.isPending) return <LoadingState />;
  if (held.isError) return <ErrorState error={held.error} onRetry={() => void held.refetch()} />;
  const notes = held.data.pages.flatMap((p) => p.notes);
  const limit = held.data.pages[0].limit;
  if (!notes.length) return <EmptyState title="못 넣은 노트가 없습니다" description="드림이 읽은 노트는 모두 페이지에 들어갔거나, 한 번뿐인 기록이라 노트로만 남았습니다." />;
  return (
    <div className="flex flex-col gap-3">
      <Rows label="못 넣은 노트">
        {notes.map((n) => (
          <Row key={n.id} note={n} limit={limit} />
        ))}
      </Rows>
      <More query={held} label="더 불러오기" />
      <p className="text-[12px] text-fg-muted">
        {limit}번 읽어도 못 넣은 노트는 더 읽지 않습니다. 지워지지 않고 검색에는 그대로 나옵니다. 다른 곳에서 옮겨 온 기억은 드림이 읽지 않으므로 여기에 없습니다.
      </p>
    </div>
  );
}

function Row({ note, limit }: { note: HeldNote; limit: number }) {
  return (
    <li className="grid min-h-10 grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3.5 gap-y-1 px-4 py-2 text-[13px] @2xl:grid-cols-[minmax(0,1fr)_240px_130px]">
      <Link href={`/memories?id=${note.id}`} className={cn(TEXT_LINK, "col-span-2 line-clamp-3 wrap-anywhere @2xl:col-span-1")}>
        {note.body}
      </Link>
      <span className="line-clamp-3 min-w-0 text-fg-muted wrap-anywhere">
        {heldReasonLabel(note.reason)}
        {note.page ? (
          <>
            {" · "}
            <Link href={pageHref(note.page.type, note.page.slug, note.page.profile)} className={cn(TEXT_LINK, "underline")}>
              {note.page.title ?? note.page.slug}
            </Link>
          </>
        ) : null}
      </span>
      <span className="text-right text-[12px] text-fg-faint tabular-nums">
        {whenAgain(note)} · {note.tries}/{limit}번
      </span>
    </li>
  );
}

/** When the dream reads it again. A day that has already passed means the very next dream. */
function whenAgain(note: HeldNote): string {
  if (note.reread === "never") return "더 읽지 않음";
  return note.reread_at && Date.parse(note.reread_at) > Date.now() ? formatUntil(note.reread_at) : "다음 드림";
}
