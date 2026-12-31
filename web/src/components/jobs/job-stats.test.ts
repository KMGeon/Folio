import { describe, expect, test } from "vitest";

import type { JobHost, JobRun, ScheduledJob } from "@/lib/api/types";

import {
  formatDuration,
  hostDisplay,
  hostNotes,
  jobDisplay,
  mergedRuns,
  problemJobs,
  runDisplay,
  runNote,
} from "./job-stats";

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

describe("formatDuration", () => {
  test.each([
    [null, "-"],
    [-1, "-"],
    [0.4, "1초 미만"],
    [12.4, "12초"],
    [60, "1분"],
    [185, "3분 5초"],
    [3600, "1시간"],
    [3840, "1시간 4분"],
  ])("%s seconds is %s", (seconds, text) => {
    expect(formatDuration(seconds)).toBe(text);
  });
});

describe("jobDisplay", () => {
  test("the server's verdict comes first, then what only the screen cares about", () => {
    expect(jobDisplay(job("a"))).toBe("ok");
    expect(jobDisplay(job("a", { running: true }))).toBe("running");
    expect(jobDisplay(job("a", { runs: [] }))).toBe("none");
    expect(jobDisplay(job("a", { state: "missed", running: true }))).toBe("missed");
    expect(jobDisplay(job("a", { state: "failed" }))).toBe("failed");
    expect(jobDisplay(job("a", { state: "stuck" }))).toBe("stuck");
  });

  test("failed, missed and stuck need a look; the rest do not", () => {
    const jobs = [
      job("a"), job("b", { state: "missed" }), job("c", { state: "failed" }), job("d", { state: "stuck" }),
      job("e", { running: true }), job("f", { runs: [] }),
    ];
    expect(problemJobs(jobs).map((j) => j.key)).toEqual(["b", "c", "d"]);
  });
});

describe("runs", () => {
  test("mergedRuns puts every job's runs in one list, newest first, with the job's name", () => {
    const jobs = [
      job("a", { runs: [run("a2", "2026-11-19T09:00:00Z"), run("a1", "2026-11-19T03:00:00Z")] }),
      job("b", { runs: [run("b1", "2026-11-19T06:15:00Z")] }),
    ];
    const merged = mergedRuns(jobs);
    expect(merged.map((r) => r.id)).toEqual(["a2", "b1", "a1"]);
    expect(merged[1].jobName).toBe("이름-b");
    expect(mergedRuns(jobs, 1).map((r) => r.id)).toEqual(["a2"]);
  });

  test("a run that never reported its end shows as stuck, whatever its status says", () => {
    expect(runDisplay(run("x", "", { status: "running", overdue: true }))).toBe("overdue");
    expect(runDisplay(run("x", "", { status: "running" }))).toBe("running");
    expect(runDisplay(run("x", "", { status: "missed" }))).toBe("missed");
  });

  test("runNote says why a run counts as it does", () => {
    expect(runNote(run("x", "", { status: "failed", error: "boom", summary: "s" }))).toBe("boom");
    expect(runNote(run("x", "", { status: "failed", summary: "s" }))).toBe("s");
    expect(runNote(run("x", "", { status: "failed", exit_code: 7 }))).toBe("종료 코드 7");
    expect(runNote(run("x", "", { summary: "deleted=3" }))).toBe("deleted=3");
    expect(runNote(run("x", "", { summary: "12MB", attempts: 3 }))).toBe("12MB · 3번째 시도에 성공");
    expect(runNote(run("x", "", { attempts: 2 }))).toBe("2번째 시도에 성공");
    expect(runNote(run("x", "", { status: "missed" }))).toBe("예정 시각이 지나도록 시작했다는 소식이 없었습니다");
    expect(runNote(run("x", "", { status: "running", overdue: true }))).toBe("끝났다는 소식이 오지 않았습니다");
    expect(runNote(run("x", "", { status: "running" }))).toBeNull();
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
