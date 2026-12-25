import type { BadgeVariant } from "@/components/ui/badge";

import type { JobHost, JobRun, JobRunStatus, ScheduledJob } from "@/lib/api/types";

/** What the screen says about a job: the server's verdict, plus what only matters on screen. */
export type JobDisplay = "ok" | "running" | "failed" | "missed" | "stuck" | "none";

export const JOB_STATUS: Record<JobDisplay, { label: string; variant: BadgeVariant; hint: string }> = {
  ok: { label: "정상", variant: "success", hint: "마지막 예정 시각에 돌았고 잘 끝났습니다" },
  running: { label: "도는 중", variant: "info", hint: "지금 돌고 있습니다" },
  failed: { label: "실패", variant: "destructive", hint: "마지막 실행이 실패했습니다" },
  missed: { label: "놓침", variant: "destructive", hint: "돌아야 할 시각이 지났는데 소식이 없습니다" },
  stuck: { label: "멈춤", variant: "warning", hint: "너무 오래 끝나지 않고 있습니다" },
  none: { label: "기록 없음", variant: "default", hint: "아직 한 번도 돌지 않았습니다" },
};

/** Every job the server lists is active: the job table on the server is the one source of truth. */
export function jobDisplay(job: ScheduledJob): JobDisplay {
  if (job.state !== "ok") return job.state;
  if (job.running) return "running";
  return job.runs.length === 0 ? "none" : "ok";
}

export type RunDisplay = JobRunStatus | "overdue";

export const RUN_STATUS: Record<RunDisplay, { label: string; variant: BadgeVariant }> = {
  ok: { label: "성공", variant: "success" },
  failed: { label: "실패", variant: "destructive" },
  running: { label: "도는 중", variant: "info" },
  missed: { label: "놓침", variant: "destructive" },
  overdue: { label: "멈춤", variant: "warning" },
};

export function runDisplay(run: JobRun): RunDisplay {
  return run.overdue ? "overdue" : run.status;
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

/** "12초", "3분 5초", "1시간 4분"; "-" when unknown. Under a second is "1초 미만". */
export function formatDuration(seconds: number | null | undefined): string {
  if (seconds == null || !Number.isFinite(seconds) || seconds < 0) return "-";
  if (seconds < 1) return "1초 미만";
  const s = Math.round(seconds);
  if (s < 60) return `${s}초`;
  const minutes = Math.floor(s / 60);
  if (minutes < 60) return s % 60 ? `${minutes}분 ${s % 60}초` : `${minutes}분`;
  const hours = Math.floor(minutes / 60);
  return minutes % 60 ? `${hours}시간 ${minutes % 60}분` : `${hours}시간`;
}

export type RunWithJob = JobRun & { jobName: string };

/** Every job's runs in one list, newest first. */
export function mergedRuns(jobs: ScheduledJob[], limit = 40): RunWithJob[] {
  return jobs
    .flatMap((job) => job.runs.map((run) => ({ ...run, jobName: job.name })))
    .sort((a, b) => Date.parse(b.started_at) - Date.parse(a.started_at))
    .slice(0, limit);
}

/** What a run said: why it counts as missed or failed, otherwise its summary. */
export function runNote(run: JobRun): string | null {
  if (run.status === "missed") return "예정 시각이 지나도록 시작했다는 소식이 없었습니다";
  if (run.overdue) return "끝났다는 소식이 오지 않았습니다";
  if (run.status === "failed") return run.error ?? run.summary ?? `종료 코드 ${run.exit_code ?? "-"}`;
  if (run.status === "ok" && run.attempts > 1) {
    return `${run.summary ? `${run.summary} · ` : ""}${run.attempts}번째 시도에 성공`;
  }
  return run.summary;
}
