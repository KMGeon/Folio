"use client";

import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { useDreamBriefs, type DreamBrief, type LineChange } from "@/lib/api/dream";
import { SHARED_SCOPE } from "@/lib/api/memory";
import { clockTime } from "@/lib/format";
import { cn } from "@/lib/utils";

import { DayList, Rows, ROW_TIME, TEXT_LINK } from "./day-list";
import { linePieces, Painted } from "./line-diff";

/** Lines the dream added to, reworded in and took out of the profile and the agents' briefs. */
export function BriefChanges() {
  const days = useDreamBriefs();
  return (
    <>
      <DayList
        query={days}
        empty={{ title: "드림이 고친 브리프가 없습니다", description: "나 프로필(공용 칸)이나 에이전트 칸에서 더하고 뺀 줄이 여기에 나옵니다." }}
        note={() => "에이전트가 세션마다 읽는 글에서 바뀐 줄"}
      >
        {(day) => (
          <Rows label={`${day.day}에 고친 브리프`}>
            {day.briefs.flatMap((b) =>
              b.lines.length
                ? b.lines.map((line, i) => <Row key={`${b.id}-${i}`} brief={b} line={line} />)
                : [<Row key={b.id} brief={b} line={null} />],
            )}
          </Rows>
        )}
      </DayList>
      <p className="mt-3 text-[12px] text-fg-muted">
        틀린 줄은{" "}
        <Link href="/brief" className={cn(TEXT_LINK, "underline")}>
          브리프 화면
        </Link>
        에서 고칩니다. 공용 칸에서 지운 줄은 내가 다시 말해야 돌아옵니다.
      </p>
    </>
  );
}

function Row({ brief, line }: { brief: DreamBrief; line: LineChange | null }) {
  const { before, after } = line ? linePieces(line) : { before: null, after: null };
  const tag = before && after ? "고침" : before ? "뺌" : after ? "더함" : "차례";
  return (
    <li className="grid min-h-10 grid-cols-[44px_minmax(0,1fr)_40px] items-center gap-x-2.5 gap-y-1 px-4 py-2 text-[13px] @2xl:grid-cols-[44px_minmax(0,1fr)_120px_40px]">
      <Badge variant={before && after ? "info" : before ? "destructive" : after ? "success" : "default"}>{tag}</Badge>
      <span className="flex min-w-0 flex-col">
        {before ? <span className={cn(after ? "text-fg-muted" : null)}>{<Painted pieces={before} isOld />}</span> : null}
        {after ? <Painted pieces={after} /> : null}
        {line ? null : "글은 그대로이고 줄의 차례만 바뀌었습니다"}
      </span>
      <Link
        href={`/brief?scope=${encodeURIComponent(brief.scope)}`}
        className={cn(TEXT_LINK, "col-start-2 row-start-2 justify-self-start text-[12px] text-fg-muted @2xl:col-start-auto @2xl:row-start-auto @2xl:justify-self-end")}
      >
        {brief.scope === SHARED_SCOPE ? "공용" : brief.scope}
      </Link>
      <time dateTime={brief.at} className={cn(ROW_TIME, "col-start-3 row-start-1 @2xl:col-start-auto @2xl:row-start-auto")}>
        {clockTime(brief.at)}
      </time>
    </li>
  );
}
