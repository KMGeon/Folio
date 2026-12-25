"use client";

import { Activity, CalendarClock, CircleCheck, Clock, Eye, Timer, TriangleAlert, Workflow } from "lucide-react";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ColumnLabel, DataTable, type TableColumn } from "@/components/app/data-table";
import { Notice } from "@/components/app/notice";
import { PageHeader } from "@/components/app/page-header";
import { Quiet, Section } from "@/components/app/section";
import { Segmented } from "@/components/app/segmented";
import { StaleNotice } from "@/components/app/stale-notice";
import { StatCard } from "@/components/app/stat-card";
import { errorMessage, ErrorState, LoadingState } from "@/components/app/states";
import { formatUntil } from "@/lib/format";
import { useJobs, useJobTimeline } from "@/lib/api/jobs";
import type { JobsOverview, JobTimeline, JobTimelineSpan, ScheduledJob } from "@/lib/api/types";
import { formatDateTime, formatNumber, formatRelative } from "@/lib/format";

import { JobBoard } from "./job-board";
import {
  formatDuration,
  hostDisplay,
  hostNotes,
  JOB_STATUS,
  jobDisplay,
  mergedRuns,
  problemJobs,
  RUN_STATUS,
  type RunDisplay,
  runDisplay,
  runNote,
} from "./job-stats";
import { formatSlot, tally } from "./job-timeline";

/** A row of the runs table. A type alias, not an interface: the table wants an index signature. */
type RunRow = {
  id: string;
  jobName: string;
  status: RunDisplay;
  startedAt: string;
  duration: number | null;
  host: string | null;
  note: string | null;
};

const SPAN_WORDS: Record<JobTimelineSpan, string> = { day: "24시간", week: "7일" };

/** What stands in the way of trusting this screen, most serious first. */
function Notices({ data, onRetry, error }: { data: JobsOverview; onRetry: () => void; error: unknown }) {
  const problems = problemJobs(data.jobs);
  const lost = data.hosts.filter((host) => hostDisplay(host) === "lost");
  const todo = data.hosts.flatMap((host) => hostNotes(host).map((note) => `${host.name}: ${note}`));
  return (
    <>
      {error ? <StaleNotice error={error} onRetry={onRetry} /> : null}
      {data.judging === "stale" ? (
        <Notice isAlert tone="destructive"
            title="서버가 작업을 살펴보고 있지 않습니다"
            description={`1분마다 해야 할 판단이 멈췄습니다. 마지막 확인: ${data.judged_at ? formatRelative(data.judged_at) : "없음"}. 이 동안에는 놓친 작업을 알아채지 못합니다.`}
          />
      ) : null}
      {problems.length + lost.length > 0 ? (
        <Notice isAlert tone="destructive"
            title={`살펴볼 것이 ${formatNumber(problems.length + lost.length)}개 있습니다`}
            description={[
              ...lost.map((host) => `${host.name}: 연락이 끊겼습니다`),
              ...problems.map((job) => `${job.name}: ${JOB_STATUS[jobDisplay(job)].hint}`),
            ].join(" · ")}
          />
      ) : null}
      {!data.alerts.enabled ? (
        <Notice
          tone="warning"
          title="알림 메일이 꺼져 있습니다"
          description="서버에 보내는 계정이 설정되지 않아, 문제가 생겨도 이 화면에서만 알 수 있습니다."
        />
      ) : data.alerts.unsent > 0 ? (
        <Notice
          tone="warning"
          title={`아직 보내지 못한 알림 메일이 ${formatNumber(data.alerts.unsent)}통 있습니다`}
          description="1분마다 다시 보냅니다. 계속 남아 있으면 보내는 계정의 비밀번호를 확인하세요."
        />
      ) : null}
      {todo.length > 0 ? <Notice tone="info" title="컴퓨터에서 할 일이 있습니다" description={todo.join(" · ")} /> : null}
    </>
  );
}

/** The four answers a visitor comes for: is anything wrong, how did it go lately, what is next, is anyone looking. */
function Tiles({
  data,
  timeline,
  span,
}: {
  data: JobsOverview;
  /** Undefined while it loads, or when it could not be read. */
  timeline: JobTimeline | undefined;
  /** The span that was asked for; the picture on screen may still be the other one. */
  span: JobTimelineSpan;
}) {
  const connected = data.hosts.filter((host) => hostDisplay(host) === "ok").length;
  const wrong = problemJobs(data.jobs).length + data.hosts.filter((host) => hostDisplay(host) === "lost").length;
  const went = timeline ? tally(timeline.jobs.flatMap((lane) => lane.marks)) : null;
  const judged = went ? went.ok + went.failed + went.missed : 0;
  const next = [...data.jobs].sort((a, b) => Date.parse(a.next_run_at) - Date.parse(b.next_run_at))[0];

  return (
    <section aria-label="예약 작업 요약" className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <StatCard
        label="지금 상태"
        icon={wrong ? TriangleAlert : CircleCheck}
        isBad={wrong > 0}
        value={wrong ? `살펴볼 것 ${formatNumber(wrong)}개` : "모두 정상"}
        note={`작업 ${formatNumber(data.jobs.length)}개 · 컴퓨터 ${formatNumber(data.hosts.length)}대 중 ${formatNumber(connected)}대 연락됨`}
      />
      <StatCard
        label={`지난 ${SPAN_WORDS[timeline?.span ?? span]} 성공률`}
        icon={Activity}
        value={went && judged ? `${Math.floor((went.ok / judged) * 100)}%` : "-"}
        note={
          !went
            ? "실행 흐름을 아직 받지 못했습니다"
            : judged
              ? `성공 ${formatNumber(went.ok)} · 실패 ${formatNumber(went.failed)} · 놓침 ${formatNumber(went.missed)}`
              : "아직 기록된 실행이 없습니다"
        }
      >
        {/* The numbers stand right under it, so the bar carries no words of its own. */}
        <span aria-hidden className="my-1 flex h-1 gap-0.5 overflow-hidden rounded-full bg-raised">
          {went && went.ok ? <span className="rounded-full bg-olive" style={{ flexGrow: went.ok }} /> : null}
          {went && went.failed + went.missed ? (
            <span className="rounded-full bg-danger" style={{ flexGrow: went.failed + went.missed }} />
          ) : null}
        </span>
      </StatCard>
      <StatCard
        label="다음 실행"
        icon={CalendarClock}
        value={next ? formatUntil(next.next_run_at) : "-"}
        note={next ? `${next.name} · ${formatSlot(next.next_run_at)}` : "켜진 작업이 없습니다"}
      />
      <StatCard
        label="마지막 확인"
        icon={Eye}
        value={data.judged_at ? formatRelative(data.judged_at) : "아직 없음"}
        note={data.judging === "starting" ? "서버가 방금 시작했습니다" : "서버가 1분마다 살펴봅니다"}
      />
    </section>
  );
}

function RunsTable({ jobs, picked, onClear }: { jobs: ScheduledJob[]; picked: ScheduledJob | null; onClear: () => void }) {
  const columns: TableColumn<RunRow>[] = [
    {
      key: "jobName",
      header: <ColumnLabel icon={Workflow} label="작업" />,
      width: 170,
      renderCell: (row) => <span className="block truncate text-fg">{row.jobName}</span>,
    },
    {
      key: "status",
      header: <ColumnLabel icon={Activity} label="결과" />,
      minWidth: 280,
      renderCell: (row) => {
        const bad = row.status === "failed" || row.status === "missed" || row.status === "overdue";
        return (
          <span className="flex min-w-0 items-center gap-2">
            <Badge variant={RUN_STATUS[row.status].variant}>{RUN_STATUS[row.status].label}</Badge>
            {row.note ? (
              <span className={`min-w-0 truncate text-[13px] ${bad ? "text-danger" : "text-fg-muted"}`} title={row.note}>
                {row.note}
              </span>
            ) : null}
          </span>
        );
      },
    },
    {
      key: "duration",
      header: <ColumnLabel icon={Timer} label="걸린 시간" />,
      align: "end",
      width: 120,
      renderCell: (row) => <span className="whitespace-nowrap tabular-nums">{formatDuration(row.duration)}</span>,
    },
    {
      key: "startedAt",
      // For a missed slot this is the time it should have started.
      header: <ColumnLabel icon={Clock} label="시작한 때" />,
      width: 170,
      renderCell: (row) => (
        <span className="whitespace-nowrap text-fg-muted tabular-nums" title={row.host ? `실행한 곳: ${row.host}` : undefined}>
          {formatDateTime(row.startedAt)}
        </span>
      ),
    },
  ];

  const rows: RunRow[] = mergedRuns(picked ? [picked] : jobs).map((run) => ({
    id: run.id,
    jobName: run.jobName,
    status: runDisplay(run),
    startedAt: run.started_at,
    duration: run.duration_seconds,
    host: run.host,
    note: runNote(run),
  }));

  return (
    <Section
      title={picked ? `최근 실행 · ${picked.name}` : "최근 실행"}
      action={
        picked ? (
          <Button variant="outline" size="sm" onClick={onClear}>
            전체 보기
          </Button>
        ) : null
      }
    >
      {rows.length === 0 ? (
        <Quiet>아직 기록된 실행이 없습니다. 작업이 돌면 시작과 끝이, 돌아야 할 때 돌지 않으면 &lsquo;놓침&rsquo;이 여기에 남습니다.</Quiet>
      ) : (
        <DataTable isBare label="최근 실행 목록" rows={rows} columns={columns} rowKey={(row) => row.id} />
      )}
    </Section>
  );
}

/** Scheduled jobs: whether each one ran when it should have, and how its runs went. */
export function JobsView() {
  const [span, setSpan] = useState<JobTimelineSpan>("day");
  const [pickedKey, setPickedKey] = useState<string | null>(null);
  const jobs = useJobs();
  const timeline = useJobTimeline(span);

  const data = jobs.data;
  const list = data?.jobs ?? [];
  const picked = list.find((job) => job.key === pickedKey) ?? null;

  return (
    <>
      <PageHeader
        title="예약 작업"
        description="정해진 때에 도는 작업이 제때 돌았는지 봅니다. 예정 시각이 지나도 소식이 없으면 '놓침'으로 남기고 메일을 보냅니다."
        actions={
          <Segmented<JobTimelineSpan>
            label="기간"
            value={span}
            onChange={setSpan}
            options={[
              { value: "day", label: SPAN_WORDS.day },
              { value: "week", label: SPAN_WORDS.week },
            ]}
          />
        }
      />

      {jobs.isPending ? (
        <LoadingState />
      ) : !data ? (
        <ErrorState error={jobs.error} onRetry={() => void jobs.refetch()} />
      ) : (
        <div className="flex flex-col gap-3">
            <Notices data={data} error={jobs.isError ? jobs.error : null} onRetry={() => void jobs.refetch()} />
            <Tiles data={data} timeline={timeline.data} span={span} />

          <Section title="실행 흐름" isFlush>
            {timeline.isError && timeline.data ? (
              <StaleNotice error={timeline.error} onRetry={() => void timeline.refetch()} />
            ) : timeline.isError ? (
              // Nothing to draw: the rows below still say how each job stands right now.
              <Notice isAlert tone="destructive"
                  title="실행 흐름을 불러오지 못했습니다"
                  description={errorMessage(timeline.error)}
                  action={<Button variant="outline" size="sm" onClick={() => void timeline.refetch()}>
                    다시 시도
                  </Button>}
                />
            ) : null}
            <JobBoard
              jobs={list}
              hosts={data.hosts}
              timeline={timeline.data}
              stale={timeline.isPlaceholderData}
              pickedKey={pickedKey}
              onPick={(key) => setPickedKey((now) => (now === key ? null : key))}
            />
            <p className="border-t border-line px-4 py-2.5 text-xs text-fg-muted">
              줄 위로 솟은 막대는 잘 끝난 실행, 아래로 내려간 막대는 실패, 빈 고리는 아무것도 돌지 않은 자리입니다. 표시에 마우스를 올리면
              내용이 보이고, 작업 이름을 누르면 아래에 그 작업의 실행만 남습니다. 컴퓨터는 5분마다 살아 있다고 알리고, 연락이 끊긴 동안에는
              놓쳤다고 단정하지 않습니다.
            </p>
          </Section>

          <RunsTable jobs={list} picked={picked} onClear={() => setPickedKey(null)} />
        </div>
      )}
    </>
  );
}
