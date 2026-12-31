import { describe, expect, test } from "vitest";

import type { JobHost, JobRun, ScheduledJob } from "@/lib/api/types";

import { hostDisplay, hostNotes, jobDisplay, problemJobs } from "./job-stats";

function run(id: string, started: string, extra: Partial<JobRun> = {}): JobRun {
  return {
    id, job: "j", status: "ok", overdue: false, scheduled_for: null, started_at: started, finished_at: null,
    duration_seconds: null, host: null, attempts: 1, exit_code: null, summary: null, error: null, ...extra,
  };
}

function job(key: string, extra: Partial<ScheduledJob> = {}): ScheduledJob {
  return {
    key, name: `이름-${key}`, host: "server1", host_name: "서버 1", schedule: "", state: "ok",
    state_since: null, detail: null, running: false, next_run_at: "2026-11-19T12:00:00Z", last_ok_at: null,
    runs: [run("r", "2026-11-19T09:00:00Z")], ...extra,
  };
}

function host(extra: Partial<JobHost> = {}): JobHost {
  return {
    key: "server1", name: "서버 1", state: "ok", state_since: null, last_seen_at: "2026-11-19T09:00:00Z",
    version: 2, outdated: false, drift: false, ...extra,
  };
}

describe("jobDisplay", () => {
  test("the server's verdict comes first, then what only the screen cares about", () => {
    expect(jobDisplay(job("a"))).toBe("ok");
    expect(jobDisplay(job("a", { running: true }))).toBe("running");
    expect(jobDisplay(job("a", { runs: [] }))).toBe("none");
    expect(jobDisplay(job("a", { state: "missed", running: true }))).toBe("missed");
    expect(jobDisplay(job("a", { state: "failed" }))).toBe("failed");
    expect(jobDisplay(job("a", { state: "stuck" }))).toBe("stuck");
  });

  test("while its machine is cut off, a job is unknown, not fine; what already went wrong stays", () => {
    const lost = host({ state: "lost" });
    expect(jobDisplay(job("a"), host())).toBe("ok");
    expect(jobDisplay(job("a"), lost)).toBe("unknown");
    expect(jobDisplay(job("a", { running: true }), lost)).toBe("unknown");
    expect(jobDisplay(job("a", { state: "failed" }), lost)).toBe("failed");
  });

  test("failed, missed and stuck need a look; the rest do not", () => {
    const jobs = [
      job("a"), job("b", { state: "missed" }), job("c", { state: "failed" }), job("d", { state: "stuck" }),
      job("e", { running: true }), job("f", { runs: [] }),
    ];
    expect(problemJobs(jobs).map((j) => j.key)).toEqual(["b", "c", "d"]);
  });
});

describe("machines", () => {
  test("a machine is connected, lost, or not connected yet", () => {
    expect(hostDisplay(host())).toBe("ok");
    expect(hostDisplay(host({ state: "lost" }))).toBe("lost");
    expect(hostDisplay(host({ last_seen_at: null }))).toBe("none");
  });

  test("hostNotes names what has to be done on the machine", () => {
    expect(hostNotes(host())).toEqual([]);
    expect(hostNotes(host({ drift: true }))[0]).toContain("설치된 예약이 작업표와 다릅니다");
    expect(hostNotes(host({ outdated: true }))[0]).toContain("보고 스크립트가 오래됐습니다");
    expect(hostNotes(host({ drift: true, outdated: true }))).toHaveLength(2);
  });
});
