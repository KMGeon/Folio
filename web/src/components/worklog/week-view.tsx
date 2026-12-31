"use client";

import Link from "next/link";

import type { WorklogWeek } from "@/lib/api/memory";
import { formatNumber } from "@/lib/format";
import { spell, weekday } from "@/lib/worklog-text";

import { Making, NO_WORK, Summary } from "./day-view";
import { LeftAndDecided } from "./left-and-decided";
import { TimeAxis, TimeTrack, repoColor, wholeDay } from "./time-track";
import { RepoName, RepoNames, Small, WorkTable, type WorkRow } from "./work-table";

type Day = WorklogWeek["days"][number];
type Project = WorklogWeek["projects"][number];

/** One week: a row for every day so far, a row for every project, and what is left and decided. */
export function WeekView({
  data,
  open,
  onOpen,
  hrefOf,
}: {
  data: WorklogWeek;
  /** The open project, by its repository; "" is work outside any. */
  open: string | null;
  onOpen: (key: string | null) => void;
  /** The address of a day, with one piece of its work open. */
  hrefOf: (day: string, key?: string) => string;
}) {
  const { days, projects, colors, timezone } = data;
  const isThisWeek = days.some((d) => d.day === data.today);
  const now = new Date().getTime();
  const longest = Math.max(1, ...projects.map((p) => p.minutes));

  const dayRow = (d: Day): WorkRow => ({
    key: d.day,
    href: hrefOf(d.day),
    lead: (
      <>
        {Number(d.day.slice(8))}일 {weekday(d.day, "short")}
        {d.day === data.today ? <Small>오늘</Small> : null}
      </>
    ),
    title: d.is_made ? (d.count ? d.summary.join(" · ") : NO_WORK) : d.conversations ? "아직 정리하지 않았습니다" : "대화가 없습니다",
    isQuiet: !d.count,
    about: d.repos.length ? <RepoNames repos={d.repos} colors={colors} /> : null,
    out: d.count ? (
      <>
        {spell(d.minutes)}
        <Small isBeside>한 일 {formatNumber(d.count)}개</Small>
      </>
    ) : null,
    track: (
      <TimeTrack
        bars={d.bars.map((b) => ({ ...b, color: repoColor(b.repo, colors) }))}
        range={wholeDay(d)}
        now={d.day === data.today ? now : undefined}
      />
    ),
  });

  const projectRow = (p: Project): WorkRow => ({
    key: p.repo ?? "",
    lead: <RepoName repo={p.repo} colors={colors} lines={open === (p.repo ?? "") ? undefined : 2} />,
    // Without a sentence yet, or for work outside any project, the work speaks for itself.
    title: p.text || p.entries.map((e) => e.title).join(" · "),
    about: `한 일 ${formatNumber(p.entries.length)}개`,
    out: spell(p.minutes),
    track: (
      <span aria-hidden className="relative block min-h-5">
        <span
          className="absolute top-1/2 h-3 min-w-1 -translate-y-1/2 rounded-sm"
          style={{ width: `${((p.minutes / longest) * 100).toFixed(2)}%`, backgroundColor: repoColor(p.repo, colors) }}
        />
      </span>
    ),
    more: () => (
      <ul className="text-[13px]">
        {p.entries.map((e) => (
          <li key={e.key}>
            <Link href={hrefOf(e.day, e.key)} className="flex gap-3 rounded-sm py-[5px] outline-none hover:text-brand focus-visible:ring-2 focus-visible:ring-fg">
              <span className="shrink-0 text-fg-faint">{weekday(e.day, "short")}</span>
              <span className="min-w-0 wrap-anywhere">{e.title}</span>
            </Link>
          </li>
        ))}
      </ul>
    ),
  });

  const meta = [`활동 ${spell(data.minutes)}`, `한 일 ${formatNumber(data.count)}개`, isThisWeek ? `${weekday(data.today)}까지` : null].filter(Boolean).join(" · ");
  return (
    <div className="flex flex-col gap-3">
      {data.count || data.making ? <Summary lines={data.summary} meta={data.count ? meta : undefined} status={data.making ? <Making /> : null} /> : null}
      <WorkTable
        label="날"
        head={["날", "그날 한 일", "활동 시간"]}
        axis={days.length ? <TimeAxis range={wholeDay(days[0])} zone={timezone} /> : null}
        rows={days.map(dayRow)}
      />
      {data.count ? (
        <>
          <WorkTable label="프로젝트" head={["프로젝트", "이번 주에 한 일", "쓴 시간"]} rows={projects.map(projectRow)} open={open} onOpen={onOpen} />
          <LeftAndDecided todos={data.todos} decisions={data.decisions} way={(point) => ({ href: hrefOf(point.day, point.key) })} />
        </>
      ) : null}
    </div>
  );
}
