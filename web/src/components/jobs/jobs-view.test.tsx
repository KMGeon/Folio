import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterAll, beforeAll, beforeEach, describe, expect, test, vi } from "vitest";

import type { JobHost, JobRun, JobsOverview, ScheduledJob } from "@/lib/api/types";

type QueryState<T> = { isPending: boolean; isError: boolean; error: unknown; data: T | undefined; refetch: () => void };

const state = vi.hoisted(() => ({
  jobs: {} as QueryState<JobsOverview>,
  server: {} as QueryState<{ version: string }>,
  memory: {} as QueryState<{ ok: boolean }>,
}));

vi.mock("@/lib/api/jobs", () => ({ useJobs: () => state.jobs }));
vi.mock("@/lib/api/health", () => ({ useServerHealth: () => state.server, useMemoryHealth: () => state.memory }));

import { JobsView } from "./jobs-view";

const RUN: JobRun = {
  id: "r1", job: "j", status: "ok", overdue: false, scheduled_for: null, started_at: "2026-11-19T09:00:00Z", finished_at: null,
  duration_seconds: 42, host: "server1", attempts: 1, exit_code: 0, summary: "deleted=188 rewritten=93", error: null,
};

function job(key: string, name: string, extra: Partial<ScheduledJob> = {}): ScheduledJob {
  return {
    key, name, host: "server1", host_name: "서버 1", schedule: "매일 12:00, 18:00", state: "ok",
    state_since: "2026-11-19T00:00:00Z", detail: null, running: false, next_run_at: "2026-11-20T03:00:00Z",
    last_ok_at: null, runs: [RUN], ...extra,
  };
}

function host(key: string, name: string, extra: Partial<JobHost> = {}): JobHost {
  return {
    key, name, state: "ok", state_since: null, last_seen_at: "2026-11-19T09:58:00Z", version: 2,
    outdated: false, drift: false, ...extra,
  };
}

const overview: JobsOverview = {
  checked_at: "2026-11-19T10:00:00Z",
  judged_at: "2026-11-19T09:59:30Z",
  judging: "ok",
  alerts: { enabled: true, unsent: 0 },
  hosts: [host("server1", "서버 1"), host("mac1", "맥 1")],
  jobs: [
    job("disk-check", "디스크 점검"),
    job("folio-backup", "DB 백업", { host: "mac1", host_name: "맥 1" }),
    job("daily", "하루 정리", { host: "api", host_name: "folio 서버", schedule: "매일 04:30" }),
  ],
};

function answer<T>(data: T | undefined, extra: Partial<QueryState<T>> = {}): QueryState<T> {
  return { isPending: false, isError: false, error: null, data, refetch: vi.fn(), ...extra };
}
const down = { isError: true, error: new Error("down") };

beforeAll(() => {
  // "17시간 뒤", "방금": such words follow the reader's clock. Only the clock is faked, so clicks still run.
  vi.useFakeTimers({ now: Date.parse(overview.checked_at), toFake: ["Date"] });
});

afterAll(() => {
  vi.useRealTimers();
});

beforeEach(() => {
  state.jobs = answer(overview);
  state.server = answer({ version: "1.2.3" });
  state.memory = answer({ ok: true });
});

const card = (name: string) => within(screen.getByRole("region", { name }));
const row = (section: string, name: string) => card(section).getByText(name).closest("li") as HTMLElement;

describe("the scheduler", () => {
  test("lists every job: how it stands, when and where it runs, and when it is next", () => {
    render(<JobsView />);
    expect(card("스케줄러").getAllByRole("listitem")).toHaveLength(3);
    expect(row("스케줄러", "디스크 점검")).toHaveTextContent("정상");
    expect(row("스케줄러", "디스크 점검")).toHaveTextContent("매일 12:00, 18:00 · 서버 1");
    expect(row("스케줄러", "디스크 점검")).toHaveTextContent("다음 실행 17시간 뒤");
    expect(row("스케줄러", "하루 정리")).toHaveTextContent("매일 04:30 · folio 서버");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  test("keeps no record of past runs on the screen", () => {
    render(<JobsView />);
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    expect(screen.queryByText(/deleted=188/)).not.toBeInTheDocument();
  });

  test("a job that went wrong says why, since no list of runs does", () => {
    const [first, ...rest] = overview.jobs;
    state.jobs = answer({
      ...overview,
      jobs: [
        { ...first, state: "failed", detail: "11-19 18:00에 시작한 실행이 실패했습니다.\ndisk full" },
        { ...rest[0], state: "missed" },
        rest[1],
      ],
    });
    render(<JobsView />);
    expect(row("스케줄러", "디스크 점검")).toHaveTextContent("실패");
    expect(row("스케줄러", "디스크 점검")).toHaveTextContent("disk full");
    expect(row("스케줄러", "DB 백업")).toHaveTextContent("돌아야 할 시각이 지났는데 소식이 없습니다");
  });

  test("a job on a machine that is cut off is not called fine", () => {
    state.jobs = answer({ ...overview, hosts: [overview.hosts[0], host("mac1", "맥 1", { state: "lost" })] });
    render(<JobsView />);
    expect(row("스케줄러", "DB 백업")).toHaveTextContent("모름");
    expect(row("스케줄러", "DB 백업")).not.toHaveTextContent("정상");
    expect(row("스케줄러", "디스크 점검")).toHaveTextContent("정상");
  });

  test("says when the server last looked, and says so loudly when it has stopped looking", () => {
    const { unmount } = render(<JobsView />);
    expect(screen.getByText(/마지막 확인 방금/)).toBeInTheDocument();
    unmount();
    state.jobs = answer({ ...overview, judging: "stale" });
    render(<JobsView />);
    expect(screen.getByRole("alert")).toHaveTextContent("서버가 작업을 살펴보고 있지 않습니다");
  });

  test("a server that just started is not called stale", () => {
    state.jobs = answer({ ...overview, judged_at: null, judging: "starting" });
    render(<JobsView />);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.getByText(/서버가 방금 시작했습니다/)).toBeInTheDocument();
  });

  test("says so when alert mail is off, or when some could not be sent", () => {
    state.jobs = answer({ ...overview, alerts: { enabled: false, unsent: 2 } });
    const { unmount } = render(<JobsView />);
    expect(screen.getByText("알림 메일이 꺼져 있습니다")).toBeInTheDocument();
    unmount();
    state.jobs = answer({ ...overview, alerts: { enabled: true, unsent: 2 } });
    render(<JobsView />);
    expect(screen.getByText("아직 보내지 못한 알림 메일이 2통 있습니다")).toBeInTheDocument();
  });
});

describe("the servers", () => {
  test("lists folio itself, the memory engine and every machine", () => {
    render(<JobsView />);
    expect(card("서버").getAllByRole("listitem")).toHaveLength(4);
    expect(row("서버", "folio 서버")).toHaveTextContent("정상");
    expect(row("서버", "folio 서버")).toHaveTextContent("버전 1.2.3");
    expect(row("서버", "기억 엔진")).toHaveTextContent("정상");
    expect(row("서버", "맥 1")).toHaveTextContent("연락됨");
    expect(row("서버", "맥 1")).toHaveTextContent("예약 작업 1개");
    expect(row("서버", "맥 1")).toHaveTextContent("마지막 연락 2분 전");
  });

  test("a machine says when it is cut off, not connected yet, or has something to be done on it", () => {
    state.jobs = answer({
      ...overview,
      hosts: [
        host("server1", "서버 1", { drift: true }),
        host("mac1", "맥 1", { state: "lost", last_seen_at: "2026-11-19T07:00:00Z" }),
        host("mac2", "맥 2", { last_seen_at: null }),
      ],
    });
    render(<JobsView />);
    expect(row("서버", "서버 1")).toHaveTextContent("설치된 예약이 작업표와 다릅니다");
    expect(row("서버", "맥 1")).toHaveTextContent("연락 끊김");
    expect(row("서버", "맥 1")).toHaveTextContent("마지막 연락 3시간 전");
    expect(row("서버", "맥 2")).toHaveTextContent("연결 전");
    expect(row("서버", "맥 2")).not.toHaveTextContent("마지막 연락");
  });

  test("the memory engine is down", () => {
    state.memory = answer<{ ok: boolean }>(undefined, down);
    render(<JobsView />);
    expect(row("서버", "folio 서버")).toHaveTextContent("정상");
    expect(row("서버", "기억 엔진")).toHaveTextContent("답 없음");
  });

  test("folio itself is down: the memory engine behind it is unknown, not broken", () => {
    state.server = answer<{ version: string }>(undefined, down);
    state.memory = answer<{ ok: boolean }>(undefined, down);
    render(<JobsView />);
    expect(row("서버", "folio 서버")).toHaveTextContent("답 없음");
    expect(row("서버", "기억 엔진")).toHaveTextContent("모름");
  });

  test("the servers are still checked when the jobs cannot be read", async () => {
    const refetch = vi.fn();
    state.jobs = answer<JobsOverview>(undefined, { ...down, refetch });
    render(<JobsView />);
    expect(row("서버", "folio 서버")).toHaveTextContent("정상");
    expect(screen.queryByRole("region", { name: "스케줄러" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "다시 시도" }));
    expect(refetch).toHaveBeenCalled();
  });

  test("when a refresh fails, the last answer stays and is said to be old", () => {
    state.jobs = answer(overview, down);
    render(<JobsView />);
    expect(card("스케줄러").getAllByRole("listitem")).toHaveLength(3);
    expect(screen.getByRole("alert")).toHaveTextContent("마지막으로 성공한 자료를 보여 주고 있습니다");
  });
});
