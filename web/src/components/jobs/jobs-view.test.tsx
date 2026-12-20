import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterAll, beforeAll, beforeEach, describe, expect, test, vi } from "vitest";

import type { JobHost, JobMark, JobRun, JobsOverview, JobTimeline, JobTimelineSpan, ScheduledJob } from "@/lib/api/types";

type QueryState<T> = { isPending: boolean; isError: boolean; error: unknown; data: T | undefined; refetch: () => void };
type TimelineState = QueryState<JobTimeline> & { isPlaceholderData: boolean };

const state = vi.hoisted(() => ({
  jobs: {} as QueryState<JobsOverview>,
  /** What the timeline query answers for the span it is asked for. */
  timeline: (() => ({})) as unknown as (span: JobTimelineSpan) => TimelineState,
}));

vi.mock("@/lib/api/jobs", () => ({
  useJobs: () => state.jobs,
  useJobTimeline: (span: JobTimelineSpan) => state.timeline(span),
  jobsQueryKey: ["jobs"],
}));

import { JobsView } from "./jobs-view";

function run(id: string, job: string, started: string, extra: Partial<JobRun> = {}): JobRun {
  return {
    id, job, status: "ok", overdue: false, scheduled_for: started, started_at: started, finished_at: started,
    duration_seconds: 42, host: "oracle", attempts: 1, exit_code: 0, summary: null, error: null, ...extra,
  };
}

function job(key: string, name: string, extra: Partial<ScheduledJob> = {}): ScheduledJob {
  return {
    key, name, host: "oracle", host_name: "오라클", schedule: "매일 12:00, 18:00", state: "ok",
    state_since: "2026-11-19T00:00:00Z", detail: null, running: false, next_run_at: "2026-11-20T03:00:00Z",
    last_ok_at: null, runs: [], ...extra,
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
  hosts: [host("oracle", "오라클"), host("macmini", "맥미니", { last_seen_at: null })],
  jobs: [
    job("mem0-consolidate", "비슷한 기억 합치기", {
      runs: [run("c1", "mem0-consolidate", "2026-11-19T09:00:00Z", { summary: "deleted=188 rewritten=93" })],
    }),
    job("mem0-backup", "mem0 백업", {
      state: "missed",
      detail: "11-19 18:15에 돌아야 했는데 시작했다는 소식이 없습니다.",
      runs: [
        run("b2", "mem0-backup", "2026-11-19T09:15:00Z", { status: "missed", duration_seconds: null, host: null }),
        run("b1", "mem0-backup", "2026-11-19T03:15:00Z", { status: "failed", error: "disk full", exit_code: 1 }),
      ],
    }),
    job("dream-weekly", "드림 주간 분석", { host: "api", host_name: "folio 서버" }),
  ],
};

function loaded(data: JobsOverview | undefined, extra: Partial<QueryState<JobsOverview>> = {}) {
  state.jobs = { isPending: false, isError: false, error: null, data, refetch: vi.fn(), ...extra };
}

const mark = (at: string, status: JobMark["status"]): JobMark => ({ at, status, scheduled: true, run: null });

/** The last day: the backup failed once, missed once and went well twice; one slot is ahead. */
const day: JobTimeline = {
  span: "day",
  from: "2026-11-18T10:00:00Z",
  until: "2026-11-19T16:00:00Z",
  now: "2026-11-19T10:00:00Z",
  jobs: [
    {
      key: "mem0-backup",
      before: "ok",
      marks: [
        mark("2026-11-18T15:15:00Z", "ok"),
        mark("2026-11-18T21:15:00Z", "ok"),
        mark("2026-11-19T03:15:00Z", "failed"),
        mark("2026-11-19T09:15:00Z", "missed"),
        mark("2026-11-19T15:15:00Z", "upcoming"),
      ],
    },
    { key: "mem0-consolidate", before: null, marks: [mark("2026-11-19T09:00:00Z", "ok")] },
  ],
};
const week: JobTimeline = { ...day, span: "week", from: "2026-11-12T10:00:00Z", until: "2026-11-20T10:00:00Z", jobs: [] };

function pictured(extra: Partial<TimelineState> = {}) {
  state.timeline = (span) => ({
    isPending: false, isError: false, error: null, data: span === "day" ? day : week, refetch: vi.fn(),
    isPlaceholderData: false, ...extra,
  });
}

beforeAll(() => {
  // jsdom has no ResizeObserver; the picture measures its own width with one.
  globalThis.ResizeObserver ??= class {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
  // "17시간 뒤", "방금": such words follow the reader's clock. Only the clock is faked, so clicks still run.
  vi.useFakeTimers({ now: Date.parse(overview.checked_at), toFake: ["Date"] });
});

afterAll(() => {
  vi.useRealTimers();
});

beforeEach(() => {
  loaded(overview);
  pictured();
});

const tile = (name: string) => screen.getByRole("group", { name });

describe("JobsView", () => {
  test("draws every job with its state and calls out the ones that need a look", () => {
    render(<JobsView />);
    const board = screen.getByRole("region", { name: "실행 흐름" });
    expect(within(board).getByRole("button", { name: "비슷한 기억 합치기" })).toBeInTheDocument();
    expect(within(board).getByText("정상")).toBeInTheDocument();
    expect(within(board).getAllByText("놓침")).toHaveLength(2); // the job's state, and the legend
    expect(within(board).queryByText("꺼짐")).not.toBeInTheDocument();
    expect(within(board).getByText("기록 없음")).toBeInTheDocument();
    expect(within(board).getByRole("region", { name: "folio 서버에서 도는 작업" })).toBeInTheDocument();
    expect(within(board).getAllByTestId("job-mark")).toHaveLength(6);
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("살펴볼 것이 1개 있습니다");
    expect(alert).toHaveTextContent("mem0 백업: 돌아야 할 시각이 지났는데 소식이 없습니다");
  });

  test("the tiles answer: is anything wrong, how did it go, what is next, is anyone looking", () => {
    render(<JobsView />);
    expect(tile("지금 상태")).toHaveTextContent("살펴볼 것 1개");
    expect(tile("지금 상태")).toHaveTextContent("작업 3개 · 컴퓨터 2대 중 1대 연락됨");
    // Three of the five slots behind us went well.
    expect(tile("지난 24시간 성공률")).toHaveTextContent("60%");
    expect(tile("지난 24시간 성공률")).toHaveTextContent("성공 3 · 실패 1 · 놓침 1");
    expect(tile("다음 실행")).toHaveTextContent("17시간 뒤");
    expect(tile("다음 실행")).toHaveTextContent("비슷한 기억 합치기 · 내일 12:00");
    expect(tile("마지막 확인")).toHaveTextContent("방금");
    expect(tile("마지막 확인")).toHaveTextContent("서버가 1분마다 살펴봅니다");
  });

  test("the success rate is never rounded up to a number it did not reach", () => {
    const lane = { key: "mem0-backup", before: null, marks: [mark("2026-11-18T15:15:00Z", "ok"), mark("2026-11-18T21:15:00Z", "ok"), mark("2026-11-19T03:15:00Z", "missed")] };
    pictured({ data: { ...day, jobs: [lane] } });
    render(<JobsView />);
    expect(tile("지난 24시간 성공률")).toHaveTextContent("66%");
  });

  test("the span picks what the picture and the success rate cover", async () => {
    const asked: JobTimelineSpan[] = [];
    const answer = state.timeline;
    state.timeline = (span) => {
      asked.push(span);
      return answer(span);
    };
    render(<JobsView />);
    expect(screen.getByRole("radio", { name: "24시간" })).toBeChecked();
    expect(asked.at(-1)).toBe("day");
    await userEvent.click(screen.getByRole("radio", { name: "7일" }));
    expect(asked.at(-1)).toBe("week");
    // Nothing ran in this week's answer: no rate is claimed.
    expect(tile("지난 7일 성공률")).toHaveTextContent("-");
    expect(tile("지난 7일 성공률")).toHaveTextContent("아직 기록된 실행이 없습니다");
    expect(screen.queryByTestId("job-mark")).not.toBeInTheDocument();
  });

  test("while the other span loads, the picture on screen stays, dimmed", () => {
    pictured({ isPlaceholderData: true });
    render(<JobsView />);
    const lanes = screen.getByRole("region", { name: "오라클에서 도는 작업" }).parentElement as HTMLElement;
    expect(lanes).toHaveClass("opacity-50");
    expect(screen.getAllByTestId("job-mark")).toHaveLength(6);
  });

  test("when the picture cannot be read, every job is still listed and a retry is offered", async () => {
    const refetch = vi.fn();
    pictured({ data: undefined, isError: true, error: new Error("down"), refetch });
    render(<JobsView />);
    expect(screen.getByRole("button", { name: "mem0 백업" })).toBeInTheDocument();
    expect(screen.queryByTestId("job-mark")).not.toBeInTheDocument();
    expect(tile("지난 24시간 성공률")).toHaveTextContent("-");
    // Not "nothing ran": nobody knows yet.
    expect(tile("지난 24시간 성공률")).toHaveTextContent("실행 흐름을 아직 받지 못했습니다");
    expect(screen.getByText("실행 흐름을 불러오지 못했습니다")).toBeInTheDocument();
    expect(screen.queryByText("마지막으로 성공한 자료를 보여 주고 있습니다")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "다시 시도" }));
    expect(refetch).toHaveBeenCalled();
    // The tile names the span that was asked for, not the one it last had an answer for.
    await userEvent.click(screen.getByRole("radio", { name: "7일" }));
    expect(tile("지난 7일 성공률")).toHaveTextContent("실행 흐름을 아직 받지 못했습니다");
  });

  test("when a refresh of the picture fails, the last one stays and is said to be old", async () => {
    const refetch = vi.fn();
    loaded({ ...overview, jobs: [overview.jobs[0]] }); // nothing else to call out
    pictured({ isError: true, error: new Error("down"), refetch });
    render(<JobsView />);
    expect(screen.getAllByTestId("job-mark")).toHaveLength(1);
    expect(screen.getByRole("alert")).toHaveTextContent("마지막으로 성공한 자료를 보여 주고 있습니다");
    await userEvent.click(screen.getByRole("button", { name: "다시 시도" }));
    expect(refetch).toHaveBeenCalled();
  });

  test("recent runs show summaries, failures, and the slots nobody showed up for", () => {
    render(<JobsView />);
    const runs = screen.getByRole("table", { name: "최근 실행 목록" });
    expect(within(runs).getByText("deleted=188 rewritten=93")).toBeInTheDocument();
    expect(within(runs).getByText("disk full")).toBeInTheDocument();
    expect(within(runs).getByText("예정 시각이 지나도록 시작했다는 소식이 없었습니다")).toBeInTheDocument();
    expect(within(runs).getAllByText("42초")).toHaveLength(2);
  });

  test("picking a job shows only its runs until 전체 보기", async () => {
    render(<JobsView />);
    await userEvent.click(screen.getByRole("button", { name: "mem0 백업" }));
    expect(screen.getByRole("heading", { name: "최근 실행 · mem0 백업" })).toBeInTheDocument();
    const runs = screen.getByRole("table", { name: "최근 실행 목록" });
    expect(within(runs).queryByText("deleted=188 rewritten=93")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "전체 보기" }));
    expect(screen.getByRole("heading", { name: "최근 실행" })).toBeInTheDocument();
  });

  test("machines show whether they are connected and what has to be done on them", () => {
    loaded({
      ...overview,
      hosts: [host("oracle", "오라클", { drift: true }), host("macmini", "맥미니", { state: "lost" })],
    });
    render(<JobsView />);
    const board = screen.getByRole("region", { name: "실행 흐름" });
    expect(within(board).getByText(/^연락됨/)).toBeInTheDocument();
    expect(within(board).getByText("연락 끊김")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("맥미니: 연락이 끊겼습니다");
    expect(screen.getByText("컴퓨터에서 할 일이 있습니다")).toBeInTheDocument();
    expect(screen.getByText(/오라클: 설치된 예약이 작업표와 다릅니다/)).toBeInTheDocument();
    expect(tile("지금 상태")).toHaveTextContent("살펴볼 것 2개");
  });

  test("a machine that never connected is not a problem", () => {
    loaded({ ...overview, jobs: [overview.jobs[0]] });
    render(<JobsView />);
    expect(screen.getByText("연결 전")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(tile("지금 상태")).toHaveTextContent("모두 정상");
  });

  test("says so when the server has stopped looking at the jobs", () => {
    loaded({ ...overview, jobs: [overview.jobs[0]], judging: "stale" });
    render(<JobsView />);
    expect(screen.getByRole("alert")).toHaveTextContent("서버가 작업을 살펴보고 있지 않습니다");
  });

  test("says so when alert mail is off, or when some could not be sent", () => {
    loaded({ ...overview, alerts: { enabled: false, unsent: 2 } });
    const { unmount } = render(<JobsView />);
    expect(screen.getByText("알림 메일이 꺼져 있습니다")).toBeInTheDocument();
    unmount();
    loaded({ ...overview, alerts: { enabled: true, unsent: 2 } });
    render(<JobsView />);
    expect(screen.getByText("아직 보내지 못한 알림 메일이 2통 있습니다")).toBeInTheDocument();
  });

  test("a server that just started is not called stale", () => {
    loaded({ ...overview, judged_at: null, judging: "starting", jobs: [overview.jobs[0]] });
    render(<JobsView />);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.getByText("서버가 방금 시작했습니다")).toBeInTheDocument();
  });

  test("an error with nothing loaded offers a retry", async () => {
    const refetch = vi.fn();
    loaded(undefined, { isError: true, error: new Error("down"), refetch });
    render(<JobsView />);
    await userEvent.click(screen.getByRole("button", { name: "다시 시도" }));
    expect(refetch).toHaveBeenCalled();
  });
});
