import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterAll, beforeAll, describe, expect, test, vi } from "vitest";

import type { JobHost, JobLane, JobMark, JobMarkStatus, JobRun, JobTimeline, ScheduledJob } from "@/lib/api/types";
import { DEFAULT_TIMEZONE, setTimeZone } from "@/lib/time-zone";

import { JobBoard } from "./job-board";

// 2026-11-20 09:30 in Korea.
const NOW = Date.parse("2026-11-20T00:30:00Z");
const HOUR = 3_600_000;
const iso = (at: number) => new Date(at).toISOString();

function run(hoursAgo: number, extra: Partial<JobRun> = {}): JobRun {
  const started = iso(NOW - hoursAgo * HOUR);
  return {
    id: `r${hoursAgo}`, job: "mem0-backup", status: "ok", overdue: false, scheduled_for: started, started_at: started,
    finished_at: started, duration_seconds: 19, host: "oracle", attempts: 1, exit_code: 0, summary: null, error: null,
    ...extra,
  };
}

function mark(hoursFromNow: number, status: JobMarkStatus, extra: Partial<JobMark> = {}): JobMark {
  return { at: iso(NOW + hoursFromNow * HOUR), status, scheduled: true, run: null, ...extra };
}

function job(key: string, name: string, extra: Partial<ScheduledJob> = {}): ScheduledJob {
  return {
    key, name, host: "oracle", host_name: "오라클", schedule: "매일 03:15, 09:15, 15:15, 21:15",
    state: "ok", state_since: null, detail: null, running: false, next_run_at: iso(NOW + 5.75 * HOUR), last_ok_at: null,
    runs: [run(0.25)], ...extra,
  };
}

function host(key: string, name: string, extra: Partial<JobHost> = {}): JobHost {
  return {
    key, name, state: "ok", state_since: null, last_seen_at: iso(NOW - 3 * 60_000), version: 2, outdated: false,
    drift: false, ...extra,
  };
}

function timeline(lanes: JobLane[], span: JobTimeline["span"] = "day"): JobTimeline {
  const [back, ahead] = span === "day" ? [24, 6] : [168, 24];
  return { span, from: iso(NOW - back * HOUR), until: iso(NOW + ahead * HOUR), now: iso(NOW), jobs: lanes };
}

const HOSTS = [host("oracle", "오라클"), host("macmini", "맥미니")];
const JOBS = [
  job("mem0-backup", "mem0 백업"),
  job("mem0-offsite-backup", "mem0 원격 백업", { host: "macmini", host_name: "맥미니", schedule: "매시 30분" }),
  job("daily-cleanup", "하루 정리", { host: "api", host_name: "folio 서버", schedule: "매일 04:30" }),
];
const BACKUP_LANE: JobLane = {
  key: "mem0-backup",
  before: null,
  marks: [
    mark(-18.25, "none"),
    mark(-12.25, "ok", { run: run(12.25, { summary: "12MB" }) }),
    mark(-6.25, "failed", { run: run(6.25, { status: "failed", error: "disk full", exit_code: 1 }) }),
    mark(-0.25, "ok", { run: run(0.25) }),
    mark(5.75, "upcoming"),
  ],
};

type BoardProps = Parameters<typeof JobBoard>[0];

function show(props: Partial<BoardProps> = {}) {
  const onPick = vi.fn();
  const board = (more: Partial<BoardProps>) => (
    <JobBoard jobs={JOBS} hosts={HOSTS} timeline={timeline([BACKUP_LANE])} pickedKey={null} onPick={onPick} {...more} />
  );
  const { unmount, rerender } = render(board(props));
  return { onPick, unmount, redraw: (more: Partial<BoardProps>) => rerender(board(more)) };
}

/** The loud badge a state is shown in, if it is shown in one. */
const badge = (text: HTMLElement) => text.closest("[data-slot=badge]");

const lane = (name: string) => screen.getByRole("button", { name }).closest("li") as HTMLElement;
const track = (name: string) => screen.getByRole("img", { name: new RegExp(`^${name} 실행 흐름`) });
const statuses = (within_: HTMLElement) => within(within_).queryAllByTestId("job-mark").map((el) => el.dataset.status);

beforeAll(() => {
  globalThis.ResizeObserver ??= class {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
  // "3분 전", "오늘 03:15": such words follow the reader's clock. Only the clock is faked, so clicks still run.
  vi.useFakeTimers({ now: NOW, toFake: ["Date"] });
});

afterAll(() => {
  vi.useRealTimers();
});

describe("JobBoard", () => {
  test("lists the jobs under the machine they run on, and says how each machine is doing", () => {
    show({ hosts: [host("oracle", "오라클"), host("macmini", "맥미니", { state: "lost", last_seen_at: iso(NOW - 3 * HOUR) })] });
    const oracle = screen.getByRole("region", { name: "오라클에서 도는 작업" });
    expect(within(oracle).getByRole("button", { name: "mem0 백업" })).toBeInTheDocument();
    expect(within(oracle).getByText("연락됨 · 3분 전")).toBeInTheDocument();
    const macmini = screen.getByRole("region", { name: "맥미니에서 도는 작업" });
    expect(within(macmini).getByRole("button", { name: "mem0 원격 백업" })).toBeInTheDocument();
    expect(within(macmini).getByText("연락 끊김")).toBeInTheDocument();
    expect(within(macmini).getByText(/마지막 연락 3시간 전 · 이 컴퓨터의 작업은 연락이 돌아온 뒤에 판단합니다/)).toBeInTheDocument();
    const inside = screen.getByRole("region", { name: "folio 서버에서 도는 작업" });
    expect(within(inside).getByRole("button", { name: "하루 정리" })).toBeInTheDocument();
    expect(within(inside).getByText("서버 안에서 직접 돕니다")).toBeInTheDocument();
  });

  test("the clock along the top is the server's, and says so", () => {
    const { unmount } = show();
    expect(screen.getByText("서버 시간대 Asia/Seoul")).toBeInTheDocument();
    expect(screen.getByText("11/20 (금)")).toBeInTheDocument();
    unmount();
    setTimeZone("America/New_York");
    try {
      show();
      expect(screen.getByText("서버 시간대 America/New_York")).toBeInTheDocument();
      // 19:30 on the 19th there: the window holds two midnights.
      expect(screen.getByText("11/19 (목)")).toBeInTheDocument();
      expect(screen.getByText("11/20 (금)")).toBeInTheDocument();
    } finally {
      setTimeZone(DEFAULT_TIMEZONE);
    }
  });

  test("a machine that never connected is said to be so", () => {
    show({ hosts: [host("oracle", "오라클", { last_seen_at: null })] });
    expect(within(screen.getByRole("region", { name: "오라클에서 도는 작업" })).getByText("연결 전")).toBeInTheDocument();
  });

  test("each job says when it runs, when it last ran and when it runs next", () => {
    show();
    const row = lane("mem0 백업");
    expect(within(row).getByText("매일 03:15, 09:15, 15:15, 21:15")).toBeInTheDocument();
    expect(within(row).getByText("5시간 뒤")).toBeInTheDocument();
    expect(within(row).getByText("15분 전")).toBeInTheDocument();
  });

  test("a job that is fine is said quietly; one that needs a look gets a badge", () => {
    show({
      jobs: [
        job("mem0-backup", "mem0 백업", { state: "missed", detail: "09:15에 돌아야 했는데 소식이 없습니다." }),
        job("a", "돌고 있는 작업", { running: true }),
        job("b", "한 번도 안 돈 작업", { runs: [] }),
        job("d", "멀쩡한 작업"),
      ],
    });
    expect(badge(within(lane("mem0 백업")).getByText("놓침"))).toHaveAttribute("data-variant", "destructive");
    expect(within(lane("mem0 백업")).getByTitle("09:15에 돌아야 했는데 소식이 없습니다.")).toBeInTheDocument();
    expect(badge(within(lane("돌고 있는 작업")).getByText("도는 중"))).toHaveAttribute("data-variant", "info");
    expect(badge(within(lane("한 번도 안 돈 작업")).getByText("기록 없음"))).toBeNull();
    // Every job the server lists is active: there is no "off".
    expect(screen.queryByText("꺼짐")).not.toBeInTheDocument();
    expect(badge(within(lane("멀쩡한 작업")).getByText("정상"))).toBeNull();
    expect(within(lane("멀쩡한 작업")).getByTitle("마지막 예정 시각에 돌았고 잘 끝났습니다")).toBeInTheDocument();
  });

  test("a line carries one mark per slot, and a wash for how the job stood since each run", () => {
    show();
    const row = lane("mem0 백업");
    expect(statuses(row).sort()).toEqual(["failed", "none", "ok", "ok", "upcoming"]);
    expect(track("mem0 백업")).toHaveAccessibleName(
      "mem0 백업 실행 흐름: 성공 2, 실패 1, 예정 1, 기록 없음 1. 왼쪽·오른쪽 화살표로 하나씩 볼 수 있습니다",
    );
    const washes = within(row).getAllByTestId("job-stretch");
    expect(washes.map((el) => el.dataset.tone)).toEqual(["good", "bad", "good"]);
    // The failed run is six hours and a quarter back in a window of thirty: it stood failed for six hours.
    expect(Number.parseFloat(washes[1].style.left)).toBeCloseTo(((24 - 6.25) / 30) * 100, 3);
    expect(Number.parseFloat(washes[1].style.width)).toBeCloseTo(20, 3);
    // A job with nothing in the picture has an empty line.
    expect(statuses(lane("하루 정리"))).toEqual([]);
    expect(within(lane("하루 정리")).queryByTestId("job-stretch")).not.toBeInTheDocument();
  });

  test("how the job stood before the picture begins is washed in from the left edge", () => {
    show({ timeline: timeline([{ key: "daily-cleanup", before: "ok", marks: [] }]) });
    const washes = within(lane("하루 정리")).getAllByTestId("job-stretch");
    expect(washes.map((el) => [el.dataset.tone, el.style.left, el.style.width])).toEqual([["good", "0%", "80%"]]);
  });

  test("every listed job is drawn with its wash: the server's job table is the source of truth", () => {
    show({
      jobs: [job("mem0-backup", "mem0 백업")],
      timeline: timeline([{ ...BACKUP_LANE, before: "ok" }]),
    });
    expect(within(lane("mem0 백업")).getAllByTestId("job-stretch").length).toBeGreaterThan(0);
    expect(statuses(lane("mem0 백업"))).toHaveLength(5);
  });

  test("pointing near a mark says what happened there, and leaving takes it away", () => {
    show();
    const line = track("mem0 백업");
    // Unmeasured in jsdom, the line counts as 720px wide: the failed run sits at 426px.
    fireEvent.pointerMove(line, { clientX: 432 });
    const tip = screen.getByRole("status");
    // Not inside the picture: what is inside an image is not read out.
    expect(line.contains(tip)).toBe(false);
    expect(tip).toHaveTextContent("실패 · 19초");
    expect(tip).toHaveTextContent("mem0 백업");
    expect(tip).toHaveTextContent("오늘 03:15 예정");
    expect(tip).toHaveTextContent("disk full");
    fireEvent.pointerMove(line, { clientX: 300 }); // nothing within reach
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    fireEvent.pointerMove(line, { clientX: 714 });
    expect(screen.getByRole("status")).toHaveTextContent("오늘 15:15 예정 · 5시간 뒤");
    fireEvent.pointerLeave(line);
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  test("the box slides with the mark, so it never sticks out past either end of the line", () => {
    show();
    const line = track("mem0 백업");
    const placed = (clientX: number) => {
      fireEvent.pointerMove(line, { clientX });
      const { left, transform } = screen.getByRole("status").style;
      return [Number.parseFloat(left), Number.parseFloat(transform.replace("translateX(", ""))];
    };
    // The failed run, 59% of the way across: the box hangs 59% of its own width to the left of it.
    const [left, shift] = placed(432);
    expect(left).toBeCloseTo(59.1667, 3);
    expect(shift).toBeCloseTo(-59.1667, 3);
    // Far left it opens to the right, far right to the left.
    expect(placed(138)).toEqual([expect.closeTo(19.1667, 3), expect.closeTo(-19.1667, 3)]);
    expect(placed(714)).toEqual([expect.closeTo(99.1667, 3), expect.closeTo(-99.1667, 3)]);
  });

  test("on a touch screen what was tapped stays up after the finger lifts, until a tap elsewhere", () => {
    show();
    const line = track("mem0 백업");
    fireEvent.pointerDown(line, { clientX: 432, pointerType: "touch" });
    expect(screen.getByRole("status")).toHaveTextContent("disk full");
    fireEvent.pointerLeave(line, { pointerType: "touch" });
    expect(screen.getByRole("status")).toHaveTextContent("disk full");
    fireEvent.blur(line);
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  test("a newer picture lets go of the mark that was pointed at in the old one", () => {
    const { redraw } = show();
    fireEvent.pointerMove(track("mem0 백업"), { clientX: 432 });
    expect(screen.getByRole("status")).toHaveTextContent("disk full");
    // A minute later the same place may hold another mark: nothing is claimed until the pointer moves.
    const later = timeline([{ ...BACKUP_LANE, marks: BACKUP_LANE.marks.slice(1) }]);
    redraw({ timeline: { ...later, now: iso(NOW + 60_000) } });
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    fireEvent.pointerMove(track("mem0 백업"), { clientX: 432 });
    expect(screen.getByRole("status")).toHaveTextContent("disk full");
  });

  test("the arrow keys walk a line mark by mark, and Escape lets go", async () => {
    show();
    track("mem0 백업").focus();
    await userEvent.keyboard("{ArrowLeft}");
    expect(screen.getByRole("status")).toHaveTextContent("예정");
    await userEvent.keyboard("{ArrowLeft}");
    expect(screen.getByRole("status")).toHaveTextContent("성공 · 19초");
    await userEvent.keyboard("{ArrowLeft}{ArrowLeft}");
    expect(screen.getByRole("status")).toHaveTextContent("12MB");
    await userEvent.keyboard("{ArrowLeft}{ArrowLeft}{ArrowLeft}");
    expect(screen.getByRole("status")).toHaveTextContent("이 작업을 지켜보기 전의 예정 시각입니다");
    await userEvent.keyboard("{ArrowRight}");
    expect(screen.getByRole("status")).toHaveTextContent("12MB");
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  test("where slots crowd, a ring becomes a dot and a missed one stays easy to find", () => {
    const hourly = Array.from({ length: 30 }, (_, i) => mark(i - 24 + 0.5, i === 20 ? "missed" : i < 24 ? "ok" : "upcoming"));
    // Thirty slots across 720px are roomy; the same hour apart in a week of 192 hours is under 4px.
    const { unmount } = show({ timeline: timeline([{ key: "mem0-backup", before: null, marks: hourly }]) });
    const roomy = within(lane("mem0 백업")).getAllByTestId("job-mark");
    expect(roomy.find((el) => el.dataset.status === "missed")?.style.width).toBe("10px");
    expect(roomy.find((el) => el.dataset.status === "ok")?.style.width).toBe("10px");
    unmount();
    show({ timeline: timeline([{ key: "mem0-backup", before: null, marks: hourly }], "week") });
    const crowded = within(lane("mem0 백업")).getAllByTestId("job-mark");
    expect(crowded.find((el) => el.dataset.status === "missed")?.style.width).toBe("5px");
    expect(crowded.find((el) => el.dataset.status === "upcoming")?.style.width).toBe("3px");
    expect(crowded.find((el) => el.dataset.status === "ok")?.style.width).toBe("2px");
    // The missed slot is drawn last, on top of its neighbours.
    expect(crowded.at(-1)?.dataset.status).toBe("missed");
  });

  test("the legend names the rare kinds only when the picture has them", () => {
    const { unmount } = show();
    const legend = screen.getByRole("list", { name: "범례" });
    expect(within(legend).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "성공", "실패", "놓침", "도는 중", "예정", "기록 없음",
    ]);
    // Its samples are not marks of any job.
    expect(within(legend).queryByTestId("job-mark")).not.toBeInTheDocument();
    unmount();
    show({ timeline: timeline([{ key: "mem0-backup", before: null, marks: [mark(-1, "stuck", { run: run(1, { status: "running", overdue: true }) })] }]) });
    expect(within(screen.getByRole("list", { name: "범례" })).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "성공", "실패", "놓침", "도는 중", "예정", "멈춤",
    ]);
  });

  test("a job's name picks it, and the picked one is marked", async () => {
    const { onPick } = show({ pickedKey: "mem0-backup" });
    expect(screen.getByRole("button", { name: "mem0 백업" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "하루 정리" })).toHaveAttribute("aria-pressed", "false");
    await userEvent.click(screen.getByRole("button", { name: "하루 정리" }));
    expect(onPick).toHaveBeenCalledWith("daily-cleanup");
  });

  test("without the picture every job is still listed, with what the overview knows", () => {
    show({ timeline: undefined });
    expect(screen.getAllByRole("button")).toHaveLength(3);
    expect(screen.queryByTestId("job-mark")).not.toBeInTheDocument();
    expect(screen.queryByText("지금")).not.toBeInTheDocument();
    expect(within(lane("mem0 백업")).getByText("정상")).toBeInTheDocument();
    // Nothing is said about a time nobody has heard about yet.
    expect(track("mem0 백업")).toHaveAccessibleName("mem0 백업 실행 흐름: 아직 받지 못했습니다");
    fireEvent.pointerMove(track("mem0 백업"), { clientX: 400 });
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });
});
