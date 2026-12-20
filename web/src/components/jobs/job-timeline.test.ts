import { describe, expect, test } from "vitest";

import type { JobMark, JobMarkStatus, JobRun } from "@/lib/api/types";

import {
  across,
  barWidth,
  describeLane,
  describeMark,
  formatSlot,
  nearest,
  pitch,
  stretches,
  tally,
  ticks,
  windowOf,
} from "./job-timeline";

// 2026-11-20 09:30 in Korea. The day view: a day back, six hours ahead.
const NOW = Date.parse("2026-11-20T00:30:00Z");
const HOUR = 3_600_000;
const DAY_VIEW = { from: NOW - 24 * HOUR, until: NOW + 6 * HOUR, now: NOW };
const WEEK_VIEW = { from: NOW - 168 * HOUR, until: NOW + 24 * HOUR, now: NOW };

const iso = (at: number) => new Date(at).toISOString();

function mark(hoursFromNow: number, status: JobMarkStatus, extra: Partial<JobMark> = {}): JobMark {
  return { at: iso(NOW + hoursFromNow * HOUR), status, scheduled: true, run: null, ...extra };
}

function run(extra: Partial<JobRun> = {}): JobRun {
  return {
    id: "r", job: "j", status: "ok", overdue: false, scheduled_for: null, started_at: iso(NOW - HOUR),
    finished_at: iso(NOW - HOUR + 19_000), duration_seconds: 19, host: "oracle", attempts: 1, exit_code: 0,
    summary: null, error: null, ...extra,
  };
}

describe("the window", () => {
  test("reads its three moments from the server's answer", () => {
    expect(windowOf({ from: iso(DAY_VIEW.from), until: iso(DAY_VIEW.until), now: iso(NOW) })).toEqual(DAY_VIEW);
  });

  test("a moment sits a share of the way across, and never outside", () => {
    expect(across(DAY_VIEW.from, DAY_VIEW)).toBe(0);
    expect(across(NOW, DAY_VIEW)).toBe(0.8);
    expect(across(DAY_VIEW.until + HOUR, DAY_VIEW)).toBe(1);
    expect(across(DAY_VIEW.from - HOUR, DAY_VIEW)).toBe(0);
    expect(across(NOW, { from: NOW, until: NOW, now: NOW })).toBe(0);
  });
});

describe("formatSlot", () => {
  test.each([
    ["2026-11-20T06:15:00Z", "오늘 15:15"],
    ["2026-11-19T15:00:00Z", "오늘 00:00"], // midnight in Korea belongs to the day it starts
    ["2026-11-20T19:30:00Z", "내일 04:30"],
    ["2026-11-19T12:15:00Z", "어제 21:15"],
    ["2026-11-22T19:00:00Z", "11/23 (월) 04:00"],
    ["2026-11-17T03:00:00Z", "11/17 (화) 12:00"],
  ])("%s reads %s", (at, words) => {
    expect(formatSlot(at, NOW)).toBe(words);
  });

  test("nothing to say reads as a dash", () => {
    expect(formatSlot(null, NOW)).toBe("-");
    expect(formatSlot("not a time", NOW)).toBe("-");
  });
});

describe("ticks", () => {
  test("a day is marked every three hours of the Korean clock, with the date at midnight", () => {
    const all = ticks(DAY_VIEW, "day", 1200);
    expect(all.map((tick) => tick.label)).toEqual(["12시", "15시", "18시", "21시", "11/20 (금)", "3시", "6시", "9시", "12시", "15시"]);
    expect(all.filter((tick) => tick.midnight).map((tick) => tick.label)).toEqual(["11/20 (금)"]);
    // 12:00 on the 19th is two and a half hours into a thirty-hour window.
    expect(all[0].left).toBeCloseTo(2.5 / 30);
  });

  test("words that would run into the 지금 label, or off an edge, are left out; the lines stay", () => {
    const all = ticks(DAY_VIEW, "day", 1200);
    // 09:00 is half an hour before now: 20px apart at this width.
    expect(all.find((tick) => tick.label === "9시")?.labeled).toBe(false);
    expect(all.find((tick) => tick.label === "6시")?.labeled).toBe(true);
    const narrow = ticks(DAY_VIEW, "day", 330);
    expect(narrow.map((tick) => tick.label)).toEqual(["12시", "18시", "11/20 (금)", "6시", "12시"]);
    expect(narrow[0].labeled).toBe(true);
    // 12:00 is two and a half hours after now: 27px from the 지금 label at this width.
    expect(narrow.at(-1)?.labeled).toBe(false);
    // A window that begins six minutes before 12:00: that tick is a pixel from the left edge.
    const early = ticks({ ...DAY_VIEW, from: NOW - 21.6 * HOUR }, "day", 330)[0];
    expect([early.label, early.labeled]).toEqual(["12시", false]);
  });

  test("a week is marked every midnight, every other one where it is narrow", () => {
    const wide = ticks(WEEK_VIEW, "week", 1200);
    expect(wide.map((tick) => tick.label)).toEqual([
      "11/14 (토)", "11/15 (일)", "11/16 (월)", "11/17 (화)", "11/18 (수)", "11/19 (목)", "11/20 (금)", "11/21 (토)",
    ]);
    expect(wide.every((tick) => tick.midnight)).toBe(true);
    expect(ticks(WEEK_VIEW, "week", 330)).toHaveLength(4);
  });
});

describe("how wide a bar may be", () => {
  test("the pitch is the narrowest gap between two slots, runs outside the schedule aside", () => {
    const hourly = [mark(-3, "ok"), mark(-2, "ok"), mark(-1.5, "ok", { scheduled: false }), mark(-1, "ok")];
    expect(pitch(hourly, DAY_VIEW, 900)).toBeCloseTo(30);
    expect(pitch([mark(-1, "ok")], DAY_VIEW, 900)).toBe(Infinity);
    expect(pitch([], DAY_VIEW, 900)).toBe(Infinity);
  });

  test.each([
    [Infinity, 10],
    [30, 10],
    [12, 6],
    [4.7, 2],
    [1.5, 2],
  ])("a pitch of %spx gives a bar of %spx", (gap, wide) => {
    expect(barWidth(gap)).toBe(wide);
  });
});

describe("nearest", () => {
  const lane = [mark(-6, "ok"), mark(-3, "failed"), mark(3, "upcoming")];

  test("the pointer only has to be closest, within reach", () => {
    // At 900px a three-hour step is 90px; now is at 720px.
    expect(nearest(lane, 540, DAY_VIEW, 900)).toBe(0);
    expect(nearest(lane, 620, DAY_VIEW, 900)).toBe(1);
    expect(nearest(lane, 644, DAY_VIEW, 900)).toBe(1);
    expect(nearest(lane, 646, DAY_VIEW, 900)).toBeNull();
    expect(nearest(lane, 800, DAY_VIEW, 900)).toBe(2);
    expect(nearest([], 100, DAY_VIEW, 900)).toBeNull();
  });
});

describe("stretches", () => {
  test("each run decides how the job stood until the next one", () => {
    const lane = [mark(-20, "ok"), mark(-14, "failed"), mark(-8, "ok"), mark(-2, "missed"), mark(4, "upcoming")];
    expect(stretches(lane, null, DAY_VIEW)).toEqual([
      { from: NOW - 20 * HOUR, until: NOW - 14 * HOUR, tone: "good" },
      { from: NOW - 14 * HOUR, until: NOW - 8 * HOUR, tone: "bad" },
      { from: NOW - 8 * HOUR, until: NOW - 2 * HOUR, tone: "good" },
      { from: NOW - 2 * HOUR, until: NOW, tone: "bad" },
    ]);
  });

  test("runs that say the same are one stretch, and nothing is claimed before the first", () => {
    const lane = [mark(-20, "none"), mark(-9, "ok"), mark(-6, "ok"), mark(-3, "ok"), mark(-1, "waiting")];
    expect(stretches(lane, null, DAY_VIEW)).toEqual([{ from: NOW - 9 * HOUR, until: NOW, tone: "good" }]);
    expect(stretches([mark(-5, "none"), mark(2, "upcoming")], null, DAY_VIEW)).toEqual([]);
  });

  test("how the job stood before the window carries in from its left edge", () => {
    expect(stretches([], "ok", DAY_VIEW)).toEqual([{ from: DAY_VIEW.from, until: NOW, tone: "good" }]);
    expect(stretches([mark(-4, "ok")], "failed", DAY_VIEW)).toEqual([
      { from: DAY_VIEW.from, until: NOW - 4 * HOUR, tone: "bad" },
      { from: NOW - 4 * HOUR, until: NOW, tone: "good" },
    ]);
    expect(stretches([], "none", DAY_VIEW)).toEqual([]);
  });

  test("a run in progress and one that never ended have their own tones", () => {
    expect(stretches([mark(-9, "stuck"), mark(-1, "running")], null, DAY_VIEW).map((s) => s.tone)).toEqual(["slow", "busy"]);
  });

  test("a run that started just ahead of now does not reach back", () => {
    expect(stretches([mark(0.01, "running")], "ok", DAY_VIEW)).toEqual([{ from: DAY_VIEW.from, until: NOW, tone: "good" }]);
  });
});

describe("in words", () => {
  test("tally counts what is behind us; a run that never ended counts as failed", () => {
    const lane = [mark(-5, "ok"), mark(-4, "ok"), mark(-3, "failed"), mark(-2, "stuck"), mark(-1, "missed"), mark(-0.5, "running"), mark(1, "upcoming"), mark(-9, "none")];
    expect(tally(lane)).toEqual({ ok: 2, failed: 2, missed: 1 });
    expect(tally([])).toEqual({ ok: 0, failed: 0, missed: 0 });
  });

  test("a lane is read out by kind, the outcomes first", () => {
    expect(describeLane([mark(-9, "none"), mark(-3, "ok"), mark(-2, "missed"), mark(-1, "ok"), mark(1, "upcoming")])).toBe(
      "성공 2, 놓침 1, 예정 1, 기록 없음 1",
    );
    expect(describeLane([])).toBe("이 기간에 예정이 없습니다");
  });

  test("a run says how it went, how long it took and what it reported", () => {
    const ok = mark(-1, "ok", { run: run({ summary: "12MB" }) });
    expect(describeMark(ok, NOW)).toEqual({ title: "성공 · 19초", when: "오늘 08:30 예정", note: "12MB" });
    const failed = mark(-1, "failed", { run: run({ status: "failed", error: "disk full", exit_code: 1 }) });
    expect(describeMark(failed, NOW)).toEqual({ title: "실패 · 19초", when: "오늘 08:30 예정", note: "disk full" });
    const going = mark(-1, "running", { run: run({ status: "running", finished_at: null, duration_seconds: null }) });
    expect(describeMark(going, NOW)).toEqual({ title: "도는 중", when: "오늘 08:30 예정", note: null });
  });

  test("a run outside the schedule says so, with the time it started", () => {
    const extra = mark(-1, "ok", { scheduled: false, run: run() });
    expect(describeMark(extra, NOW)).toEqual({ title: "성공 · 19초", when: "예정 밖 실행 · 오늘 08:30 시작", note: null });
  });

  test("a slot with no run says why it is empty", () => {
    const missed = mark(-1, "missed", { run: run({ status: "missed", duration_seconds: null, finished_at: null }) });
    expect(describeMark(missed, NOW).note).toBe("예정 시각이 지나도록 시작했다는 소식이 없었습니다");
    expect(describeMark(mark(5.75, "upcoming"), NOW)).toEqual({ title: "예정", when: "오늘 15:15 예정 · 5시간 뒤", note: null });
    expect(describeMark(mark(-0.1, "waiting"), NOW).note).toBe("아직 시작했다는 소식이 없습니다");
    expect(describeMark(mark(-12, "none"), NOW).note).toBe("이 작업을 지켜보기 전의 예정 시각입니다");
  });
});
