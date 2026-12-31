"use client";

import type { ReactNode } from "react";

import { Badge, type BadgeVariant } from "@/components/ui/badge";
import { Notice } from "@/components/app/notice";
import { PageHeader } from "@/components/app/page-header";
import { Section } from "@/components/app/section";
import { StaleNotice } from "@/components/app/stale-notice";
import { ErrorState, LoadingState } from "@/components/app/states";
import { useMemoryHealth, useServerHealth } from "@/lib/api/health";
import { useJobs } from "@/lib/api/jobs";
import type { JobHost, JobsOverview, ScheduledJob } from "@/lib/api/types";
import { formatDateTime, formatNumber, formatRelative, formatUntil } from "@/lib/format";
import { timeZone } from "@/lib/time-zone";
import { cn } from "@/lib/utils";

import { HOST_STATUS, hostDisplay, hostNotes, JOB_STATUS, jobDisplay } from "./job-stats";

type Status = { label: string; variant: BadgeVariant };

const ANSWERS = {
  ok: { label: "정상", variant: "success" },
  bad: { label: "답 없음", variant: "destructive" },
  unknown: { label: "모름", variant: "default" },
  asking: { label: "확인 중", variant: "default" },
} as const satisfies Record<string, Status>;

/** How a thing stands. Only a state that needs a look gets a loud badge. */
function StatusTag({ label, variant }: Status) {
  if (variant !== "success" && variant !== "default") return <Badge variant={variant}>{label}</Badge>;
  return (
    <span className="inline-flex items-center gap-1.5 text-xs whitespace-nowrap text-fg-muted">
      <span aria-hidden className={cn("size-1.5 rounded-full", variant === "success" ? "bg-brand" : "border border-fg-faint")} />
      {label}
    </span>
  );
}

/** One thing that is checked: a job or a server. On a phone what it is goes under its name. */
function CheckRow({
  name,
  status,
  about,
  when,
  whenTitle,
  why,
}: {
  name: string;
  status: Status;
  about: ReactNode;
  when?: ReactNode;
  whenTitle?: string;
  /** What is wrong, or what has to be done, on a line of its own. */
  why?: string | null;
}) {
  return (
    <li
      className={
        "grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 border-t border-line px-4 py-2.5 text-[13px] " +
        "[grid-template-areas:'name_status'_'about_when'_'why_why'] " +
        "lg:grid-cols-[13rem_5.5rem_minmax(0,1fr)_auto] lg:[grid-template-areas:'name_status_about_when'_'why_why_why_why']"
      }
    >
      <span className="truncate font-medium text-fg [grid-area:name]" title={name}>
        {name}
      </span>
      <span className="flex h-5 items-center justify-self-end [grid-area:status] lg:justify-self-start">
        <StatusTag {...status} />
      </span>
      <span className="min-w-0 break-keep text-fg-muted [grid-area:about]">{about}</span>
      <span className="text-right whitespace-nowrap text-fg-muted tabular-nums [grid-area:when]" title={whenTitle}>
        {when}
      </span>
      {why ? (
        <span
          className={cn(
            "mt-1 line-clamp-3 break-words whitespace-pre-line [grid-area:why]",
            status.variant === "destructive" ? "text-danger" : status.variant === "default" ? "text-fg-muted" : "text-caution",
          )}
          title={why}
        >
          {why}
        </span>
      ) : null}
    </li>
  );
}

function JobRow({ job, host }: { job: ScheduledJob; host: JobHost | undefined }) {
  const display = jobDisplay(job, host);
  const { hint, ...status } = JOB_STATUS[display];
  const isFine = display === "ok" || display === "running" || display === "none";
  return (
    <CheckRow
      name={job.name}
      status={status}
      about={`${job.schedule} · ${job.host_name}`}
      when={`다음 실행 ${formatUntil(job.next_run_at)}`}
      whenTitle={formatDateTime(job.next_run_at)}
      why={isFine ? null : display === "unknown" ? hint : (job.detail ?? hint)}
    />
  );
}

function HostRow({ host, jobs }: { host: JobHost; jobs: number }) {
  const display = hostDisplay(host);
  return (
    <CheckRow
      name={host.name}
      status={HOST_STATUS[display]}
      about={`예약 작업 ${formatNumber(jobs)}개`}
      when={host.last_seen_at ? `마지막 연락 ${formatRelative(host.last_seen_at)}` : null}
      whenTitle={host.last_seen_at ? formatDateTime(host.last_seen_at) : undefined}
      why={hostNotes(host).join("\n")}
    />
  );
}

/** What stands in the way of trusting this screen, most serious first. */
function Notices({ data, onRetry, error }: { data: JobsOverview; onRetry: () => void; error: unknown }) {
  return (
    <>
      {error ? <StaleNotice error={error} onRetry={onRetry} /> : null}
      {data.judging === "stale" ? (
        <Notice
          isAlert
          tone="destructive"
          title="서버가 작업을 살펴보고 있지 않습니다"
          description={`1분마다 해야 할 판단이 멈췄습니다. 마지막 확인: ${data.judged_at ? formatRelative(data.judged_at) : "없음"}. 이 동안에는 놓친 작업을 알아채지 못합니다.`}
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
    </>
  );
}

function Scheduler({ data }: { data: JobsOverview }) {
  const hosts = new Map(data.hosts.map((host) => [host.key, host]));
  const looked = data.judged_at ? `마지막 확인 ${formatRelative(data.judged_at)}` : "서버가 방금 시작했습니다";
  return (
    <Section title="스케줄러" note={data.judging === "stale" ? undefined : `${looked} · 서버 시간대 ${timeZone()}`} isFlush>
      <ul>
        {data.jobs.map((job) => (
          <JobRow key={job.key} job={job} host={hosts.get(job.host)} />
        ))}
      </ul>
    </Section>
  );
}

/** Asked apart from the jobs, so it still answers when they cannot be read. The machines are known only with them. */
function Servers({ data }: { data: JobsOverview | undefined }) {
  const server = useServerHealth();
  const memory = useMemoryHealth();
  const serverIs = server.isPending ? "asking" : server.isError ? "bad" : "ok";
  // The memory engine is reached through the server.
  const memoryIs = memory.isPending ? "asking" : serverIs === "bad" ? "unknown" : memory.isError || !memory.data?.ok ? "bad" : "ok";
  return (
    <Section title="서버" isFlush>
      <ul>
        <CheckRow
          name="folio 서버"
          status={ANSWERS[serverIs]}
          about="로그인, 토큰, 우편함, 예약 작업을 맡습니다"
          when={server.data ? `버전 ${server.data.version}` : null}
        />
        <CheckRow name="기억 엔진" status={ANSWERS[memoryIs]} about="기억을 저장하고 찾고 정리합니다" />
        {data?.hosts.map((host) => (
          <HostRow key={host.key} host={host} jobs={data.jobs.filter((job) => job.host === host.key).length} />
        ))}
      </ul>
    </Section>
  );
}

/** Two checks and nothing else: does every scheduled job run when it should, and does every server answer. */
export function JobsView() {
  const jobs = useJobs();
  const data = jobs.data;
  const retry = () => void jobs.refetch();

  return (
    <>
      <PageHeader
        title="예약 작업"
        description="작업이 제때 도는지, 서버가 살아 있는지 봅니다. 작업에 문제가 생기거나 컴퓨터와 연락이 끊기면 메일을 보냅니다."
      />
      <div className="flex flex-col gap-3">
        {data ? <Notices data={data} error={jobs.isError ? jobs.error : null} onRetry={retry} /> : null}
        {data ? <Scheduler data={data} /> : jobs.isPending ? <LoadingState /> : <ErrorState error={jobs.error} onRetry={retry} />}
        <Servers data={data} />
      </div>
    </>
  );
}
