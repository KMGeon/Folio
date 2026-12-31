"use client";

import { LoaderCircle } from "lucide-react";
import Link from "next/link";
import { useId, type ReactNode } from "react";

import { Notice } from "@/components/app/notice";
import { PixelPicture } from "@/components/app/pixel-picture";
import { EmptyState, ErrorState, MessageCard } from "@/components/app/states";
import { Button } from "@/components/ui/button";
import type { WorkEntry, WorklogDay } from "@/lib/api/memory";
import { formatNumber } from "@/lib/format";
import { NOT_FINISHED, spell, timeIn, timeSpan } from "@/lib/worklog-text";
import { cn } from "@/lib/utils";

import { LeftAndDecided } from "./left-and-decided";
import { TimeAxis, TimeTrack, rangeAround, repoColor } from "./time-track";
import { RepoName, Small, WorkTable, rowId, type WorkRow } from "./work-table";

const SIX_HOURS = 6 * 3_600_000;
const NO_WORK = "한 일로 적을 만한 대화가 없었습니다";

/**
 * One day: what it came to in a sentence, every piece of work in a row, and what is left and decided.
 * What it says about making the day comes from the server's `state` alone; `problem` is why asking for it failed.
 */
export function DayView({
  data,
  open,
  onOpen,
  problem,
  isAsking,
  onMake,
}: {
  data: WorklogDay;
  open: string | null;
  onOpen: (key: string | null) => void;
  problem: string | null;
  isAsking: boolean;
  onMake: () => void;
}) {
  const { state, entries } = data;
  const isMade = state.generated_at !== null;
  const make = (label: string) => (
    <Button variant="outline" size="sm" disabled={isAsking} onClick={onMake}>
      {label}
    </Button>
  );
  const status = state.making ? (
    <Making />
  ) : state.failed ? (
    <>
      <span className="text-danger">정리하지 못했습니다</span>
      {make("다시 정리하기")}
    </>
  ) : isMade && state.unread > 0 ? (
    make(`새 대화 ${formatNumber(state.unread)}개도 정리하기`)
  ) : null;

  const pick = (key: string) => {
    onOpen(key);
    document.getElementById(rowId(key))?.focus();
  };

  return (
    <div className="flex flex-col gap-3">
      {problem ? <Notice isAlert tone="destructive" title="정리를 시작하지 못했습니다" description={problem} /> : null}
      {entries.length > 0 ? (
        <>
          <Summary lines={data.summary} meta={metaOf(data)} status={status} />
          <WorkTable {...tableOf(data, open)} open={open} onOpen={onOpen} />
          <LeftAndDecided todos={data.todos} decisions={data.decisions} way={(point) => ({ onClick: () => pick(point.key) })} />
        </>
      ) : state.making ? (
        <div role="status">
          <MessageCard
            icon={<PixelPicture name="loading" className="h-12 w-20" />}
            title="대화를 읽고 정리하는 중입니다"
            description="끝나면 여기에 저절로 나옵니다."
          />
        </div>
      ) : state.failed ? (
        <ErrorState
          title="정리하지 못했습니다"
          error="읽은 데까지는 남아 있습니다. 다시 누르면 이어서 정리합니다."
          retryLabel="다시 정리하기"
          onRetry={onMake}
        />
      ) : isMade ? (
        <>
          {status ? <Summary status={status} /> : null}
          <EmptyState title={NO_WORK} />
        </>
      ) : state.conversations > 0 ? (
        <MessageCard
          icon={<PixelPicture name="empty" className="h-12 w-24" />}
          title="아직 정리하지 않았습니다"
          description={`이 날의 대화 ${formatNumber(state.conversations)}개를 AI가 읽고 한 일을 적습니다.`}
          action={make("이 날 정리하기")}
        />
      ) : (
        <EmptyState title="이 날은 대화가 없습니다" />
      )}
    </div>
  );
}

export { NO_WORK };

/** Shown while the AI reads; the table it had stays under it. */
export function Making() {
  return (
    <span role="status" className="inline-flex items-center gap-1.5 text-fg-muted">
      <LoaderCircle aria-hidden className="size-3.5 motion-safe:animate-spin" />
      대화를 읽고 정리하는 중입니다
    </span>
  );
}

/** What the day or the week came to: a line for every profile, then the numbers. `status` is at the end of the row. */
export function Summary({ lines = [], meta, status }: { lines?: string[]; meta?: string; status?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2 py-1 text-[13px]">
      <div className="min-w-0">
        {lines.map((line, i) => (
          <p key={i} className="text-[18px] leading-[26px] font-semibold text-balance wrap-anywhere">
            {line}
          </p>
        ))}
        {meta ? <p className="mt-0.5 text-fg-muted tabular-nums">{meta}</p> : null}
      </div>
      {status ? <div className="flex min-h-7 flex-wrap items-center gap-2">{status}</div> : null}
    </div>
  );
}

function metaOf({ minutes, entries, state, starts_at, day, today, timezone }: WorklogDay): string {
  const unfinished = entries.filter((e) => !e.is_done).length;
  const first = entries[0].start;
  return [
    `활동 ${spell(minutes)}`,
    `한 일 ${formatNumber(entries.length)}개`,
    unfinished ? `안 끝난 일 ${formatNumber(unfinished)}개` : null,
    Date.parse(first) - Date.parse(starts_at) > SIX_HOURS ? `${timeIn(first, timezone)} 전에는 기록 없음` : null,
    // Today goes on: this is how far it has been written down.
    day === today && state.generated_at ? `${timeIn(state.generated_at, timezone)}까지` : null,
  ]
    .filter(Boolean)
    .join(" · ");
}

function tableOf({ entries, colors, starts_at, ends_at, day, today, timezone }: WorklogDay, open: string | null) {
  const time = new Date().getTime();
  // A screen left open into the next day still shows this one, which is over by then.
  const now = day === today && time < Date.parse(ends_at) ? time : undefined;
  const range = rangeAround(starts_at, [...entries.flatMap((e) => [Date.parse(e.start), Date.parse(e.end)]), ...(now ? [now] : [])]);
  const rows = entries.map((e): WorkRow => {
    const color = repoColor(e.repo, colors);
    const isOpen = e.key === open;
    return {
      key: e.key,
      lead: (
        <>
          {timeSpan(e, timezone)}
          <Small>{spell(e.minutes)}</Small>
        </>
      ),
      title: e.title,
      about: (
        <>
          <RepoName repo={e.repo} colors={colors} lines={isOpen ? undefined : 1} />
          {/* Open, it is written in full right below. */}
          {isOpen || !e.detail ? null : (
            <span title={e.detail} className="min-w-0 flex-1 truncate">
              {e.detail}
            </span>
          )}
        </>
      ),
      out: <CameOut entry={e} isOpen={isOpen} />,
      track: <TimeTrack bars={e.blocks.map((b) => ({ ...b, color }))} range={range} now={now} />,
      more: () => <More entry={e} zone={timezone} />,
    };
  });
  return { label: "한 일", head: ["시각", "한 일", "나온 것"] as const, axis: <TimeAxis range={range} zone={timezone} />, rows };
}

/** What the work left behind. Work still open is in the warning colour, and says so. */
function CameOut({ entry, isOpen }: { entry: WorkEntry; isOpen: boolean }) {
  const came = entry.outputs.join(", ");
  const title = isOpen ? undefined : came;
  if (entry.is_done)
    return came ? (
      <span title={title} className={cn("wrap-anywhere", !isOpen && "line-clamp-2")}>
        {came}
      </span>
    ) : null;
  return (
    <span className="text-caution">
      {came ? (
        <span title={title} className={cn("wrap-anywhere min-[761px]:block", !isOpen && "min-[761px]:truncate")}>
          {came}
        </span>
      ) : null}
      {came ? <Small isBeside className="text-caution">{NOT_FINISHED}</Small> : NOT_FINISHED}
    </span>
  );
}

const TOOL: Record<string, string> = { "claude-code": "Claude Code", codex: "Codex", antigravity: "Antigravity", hermes: "Hermes", kimi: "Kimi" };

/** Everything the row had no room for. A part with nothing in it is left out. */
function More({ entry, zone }: { entry: WorkEntry; zone: string }) {
  const who = entry.sources
    .map(({ tool, agent }) => [tool && Object.hasOwn(TOOL, tool) ? TOOL[tool] : tool, agent].filter(Boolean).join(" · "))
    .filter(Boolean)
    .join(", ");
  return (
    <div className="text-[13px]">
      {entry.detail ? <p className="max-w-[72ch] wrap-anywhere">{entry.detail}</p> : null}
      {who ? <p className="mt-0.5 text-[12px] text-fg-muted">{who}</p> : null}
      {entry.steps.length || entry.notes.length ? (
        <div className="mt-3 grid grid-cols-[repeat(auto-fit,minmax(min(260px,100%),1fr))] gap-x-8 gap-y-3">
          <Part title="언제">
            {entry.steps.map((s, i) => (
              <li key={i} className="flex gap-3 py-[5px]">
                <time dateTime={s.at} className="shrink-0 text-fg-muted tabular-nums">
                  {timeIn(s.at, zone)}
                </time>
                <span className="min-w-0 wrap-anywhere">{s.text}</span>
              </li>
            ))}
          </Part>
          <Part title="남은 기억">
            {entry.notes.map((n) => (
              <li key={n.id} className="py-[5px]">
                <Link href={`/memories?id=${n.id}`} className="rounded-sm wrap-anywhere underline-offset-4 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-fg">
                  {n.body}
                </Link>
              </li>
            ))}
          </Part>
        </div>
      ) : null}
    </div>
  );
}

function Part({ title, children }: { title: string; children: ReactNode[] }) {
  const id = useId();
  if (children.length === 0) return null;
  return (
    <div className="min-w-0">
      <h3 id={id} className="border-b border-line pb-1 text-[12px] font-medium text-fg-faint">
        {title}
      </h3>
      <ul aria-labelledby={id}>{children}</ul>
    </div>
  );
}
