"use client";

import { ChevronRight, Pin } from "lucide-react";
import Link from "next/link";
import { useId, useState } from "react";

import { errorMessage } from "@/components/app/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useDreamPageEdits, useDreamPages, type DreamPage, type DreamPageEdit, type DreamPagesDay } from "@/lib/api/dream";
import { clockTime, formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

import { pageHref, pageTypeLabel, profileLabel } from "../labels";
import { PinButton } from "../pin-button";
import { DayList, Rows, ROW_TIME, TEXT_LINK } from "./day-list";
import { LineDiff } from "./line-diff";

const PAGES_SHOWN = 10;
const EDITS_SHOWN = 5;

/** Day by day, one line a page however often it was edited; the edits themselves open under it. */
export function EditedPages() {
  const days = useDreamPages();
  return (
    <DayList
      query={days}
      empty={{ title: "드림이 고친 페이지가 없습니다", description: "노트가 쌓이면 드림이 페이지를 만들고 고칩니다. 고친 것은 여기에 나옵니다." }}
      note={(d) => `페이지 ${formatNumber(d.changed)}장`}
    >
      {(day) => <Day day={day} />}
    </DayList>
  );
}

function Day({ day }: { day: DreamPagesDay }) {
  const [all, setAll] = useState(false);
  const shown = all ? day.pages : day.pages.slice(0, PAGES_SHOWN);
  const more = day.pages.length - shown.length;
  return (
    <>
      <Rows label={`${day.day}에 고친 페이지`}>
        {shown.map((p) => (
          <Row key={p.id} page={p} day={day.day} />
        ))}
      </Rows>
      {more ? (
        <Button variant="ghost" size="sm" className="mt-1.5" onClick={() => setAll(true)}>
          이날 고친 페이지 {formatNumber(more)}장 더 보기
        </Button>
      ) : null}
    </>
  );
}

function Row({ page, day }: { page: DreamPage; day: string }) {
  const [open, setOpen] = useState(false);
  const bodyId = useId();
  return (
    <li>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={bodyId}
        onClick={() => setOpen(!open)}
        className="grid min-h-[39px] w-full cursor-pointer grid-cols-[14px_auto_minmax(0,1fr)_40px] items-center gap-x-2.5 px-4 py-1.5 text-left text-[13px] outline-none transition-colors hover:bg-raised/60 focus-visible:ring-2 focus-visible:ring-fg focus-visible:ring-inset @2xl:grid-cols-[14px_68px_minmax(0,1fr)_minmax(0,1.35fr)_40px]"
      >
        <ChevronRight aria-hidden className={cn("size-3.5 text-fg-faint transition-transform", open && "rotate-90")} />
        <Badge variant={page.created ? "success" : "default"}>{page.created ? "새 페이지" : `${formatNumber(page.edits)}번 고침`}</Badge>
        <span className="truncate font-semibold">
          {page.pinned ? <Pin aria-label="고정됨" className="mr-1 inline size-3.5 align-[-2px] text-brand" /> : null}
          {page.title}
        </span>
        <span className="col-start-2 col-end-4 row-start-2 truncate text-fg-muted @2xl:col-start-auto @2xl:col-end-auto @2xl:row-start-auto">{page.change}</span>
        <time dateTime={page.at} className={cn(ROW_TIME, "col-start-4 row-start-1 @2xl:col-start-auto @2xl:row-start-auto")}>
          {clockTime(page.at)}
        </time>
      </button>
      {/* Read again each time it opens: the day may have moved on. */}
      <div id={bodyId} hidden={!open} className="px-4 pt-1 pb-4 @2xl:pl-10">
        {open ? <Edits page={page} day={day} /> : null}
      </div>
    </li>
  );
}

function Edits({ page, day }: { page: DreamPage; day: string }) {
  const edits = useDreamPageEdits(page.id, day);
  const [all, setAll] = useState(false);
  if (edits.isPending) return <p role="status" className="text-[13px] text-fg-muted">불러오는 중입니다</p>;
  if (edits.isError) {
    return (
      <p role="alert" className="flex flex-wrap items-center gap-2 text-[13px] text-danger">
        {errorMessage(edits.error)}
        <Button variant="outline" size="sm" onClick={() => void edits.refetch()}>
          다시 시도
        </Button>
      </p>
    );
  }
  const shown = all ? edits.data : edits.data.slice(0, EDITS_SHOWN);
  const more = edits.data.length - shown.length;
  return (
    <div className="grid gap-x-5 gap-y-4 @4xl:grid-cols-[minmax(0,1fr)_260px]">
      <div className="flex min-w-0 flex-col items-start gap-3">
        {shown.map((e) => (
          <Edit key={e.version} edit={e} />
        ))}
        {more ? (
          <Button variant="outline" size="sm" onClick={() => setAll(true)}>
            이날 고침 {formatNumber(more)}번 더 보기
          </Button>
        ) : null}
      </div>
      <aside className="flex min-w-0 flex-col gap-3">
        <Evidence edits={shown} />
        <div className="flex flex-wrap items-center gap-2">
          <Button asChild variant="outline" size="sm">
            <Link href={pageHref(page.type, page.slug, page.profile)}>페이지 열기</Link>
          </Button>
          <PinButton page={page} />
          <span className="text-[12px] text-fg-faint">
            {pageTypeLabel(page.type)} · {profileLabel(page.profile)}
          </span>
        </div>
      </aside>
    </div>
  );
}

function Edit({ edit }: { edit: DreamPageEdit }) {
  const time = clockTime(edit.at);
  return (
    <section aria-label={`${time} ${edit.change}`} className="w-full min-w-0 text-[13px] not-first:border-t not-first:border-line not-first:pt-3">
      <header className="flex items-baseline gap-2.5">
        <time dateTime={edit.at} className="shrink-0 text-fg-faint tabular-nums">
          {time}
        </time>
        {edit.by === "review" ? <Badge>돌아보기</Badge> : null}
        <p className="min-w-0 wrap-anywhere">{edit.change}</p>
      </header>
      {edit.lines.length ? <LineDiff lines={edit.lines} /> : null}
    </section>
  );
}

/** The notes behind the edits on the left, each with the time of its edit. */
function Evidence({ edits }: { edits: DreamPageEdit[] }) {
  const titleId = useId();
  const notes = edits.flatMap((e) => e.notes.map((n) => ({ ...n, edited: e.at })));
  return (
    <div>
      <h3 id={titleId} className="mb-1.5 text-[12px] font-semibold text-fg-muted">
        근거 노트
      </h3>
      {notes.length ? (
        <ul aria-labelledby={titleId} className="flex flex-col divide-y divide-line text-[13px]">
          {notes.map((n) => (
            <li key={n.id} className="py-2 first:pt-0">
              <Link href={`/memories?id=${n.id}`} className={cn(TEXT_LINK, "line-clamp-4 wrap-anywhere")}>
                {n.body}
              </Link>
              <span className="text-[12px] text-fg-faint">{clockTime(n.edited)} 고침</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-[13px] text-fg-muted">
          {edits.some((e) => e.by === "review") ? "돌아보기가 페이지끼리 견줘 고쳤습니다. 새로 읽은 노트는 없습니다." : "이어진 노트가 없습니다"}
        </p>
      )}
    </div>
  );
}
