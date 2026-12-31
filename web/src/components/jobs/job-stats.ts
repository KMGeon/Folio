import type { BadgeVariant } from "@/components/ui/badge";

import type { JobHost, ScheduledJob } from "@/lib/api/types";

/** What the screen says about a job: the server's verdict, plus what only matters on screen. */
export type JobDisplay = "ok" | "running" | "failed" | "missed" | "stuck" | "none" | "unknown";

export const JOB_STATUS: Record<JobDisplay, { label: string; variant: BadgeVariant; hint: string }> = {
  ok: { label: "정상", variant: "success", hint: "마지막 예정 시각에 돌았고 잘 끝났습니다" },
  running: { label: "도는 중", variant: "info", hint: "지금 돌고 있습니다" },
  failed: { label: "실패", variant: "destructive", hint: "마지막 실행이 실패했습니다" },
  missed: { label: "놓침", variant: "destructive", hint: "돌아야 할 시각이 지났는데 소식이 없습니다" },
  stuck: { label: "멈춤", variant: "warning", hint: "너무 오래 끝나지 않고 있습니다" },
  none: { label: "기록 없음", variant: "default", hint: "아직 한 번도 돌지 않았습니다" },
  unknown: { label: "모름", variant: "default", hint: "도는 컴퓨터와 연락이 끊겨, 연락이 돌아온 뒤에 판단합니다" },
};

/**
 * Every job the server lists is active: the job table on the server is the one source of truth.
 * `host`: the machine it runs on. The server judges nothing there while it is cut off, so "ok" is only the last it knew.
 */
export function jobDisplay(job: ScheduledJob, host?: JobHost): JobDisplay {
  if (job.state !== "ok") return job.state;
  if (host && hostDisplay(host) === "lost") return "unknown";
  if (job.running) return "running";
  return job.runs.length === 0 ? "none" : "ok";
}

export type HostDisplay = "ok" | "lost" | "none";

export const HOST_STATUS: Record<HostDisplay, { label: string; variant: BadgeVariant }> = {
  ok: { label: "연락됨", variant: "success" },
  lost: { label: "연락 끊김", variant: "destructive" },
  none: { label: "연결 전", variant: "default" },
};

export function hostDisplay(host: JobHost): HostDisplay {
  if (host.last_seen_at === null) return "none";
  return host.state === "lost" ? "lost" : "ok";
}

/** What needs doing on a machine, in words; empty when nothing does. */
export function hostNotes(host: JobHost): string[] {
  const notes: string[] = [];
  if (host.drift) notes.push("설치된 예약이 작업표와 다릅니다. server/host/apply-jobs.sh 를 다시 실행하세요");
  if (host.outdated) notes.push("보고 스크립트가 오래됐습니다. server/host/apply-jobs.sh 를 다시 실행하세요");
  return notes;
}

const PROBLEMS: ReadonlySet<JobDisplay> = new Set(["failed", "missed", "stuck"]);

/** The jobs that need a look: failed, missed or stuck. */
export function problemJobs(jobs: ScheduledJob[]): ScheduledJob[] {
  return jobs.filter((job) => PROBLEMS.has(jobDisplay(job)));
}
