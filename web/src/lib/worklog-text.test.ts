import { describe, expect, test } from "vitest";

import type { WorkEntry, WorklogDay } from "@/lib/api/memory";

import { dayText, dayTitle, spell, timeIn, timeSpan, weekTitle } from "./worklog-text";

const entry = (over: Partial<WorkEntry>): WorkEntry => ({
  key: "personal-1", profile: "personal", title: "배포 문서를 고쳤다", detail: "", repo: "folio", sources: [],
  start: "2026-12-30T10:02:00+09:00", end: "2026-12-30T11:20:00+09:00", minutes: 78, blocks: [], outputs: [], is_done: true, steps: [], notes: [], ...over,
});

const day = (over: Partial<WorklogDay>): WorklogDay => ({
  day: "2026-12-30", today: "2026-12-31", timezone: "Asia/Seoul", starts_at: "2026-12-30T04:00:00+09:00", ends_at: "2026-12-31T04:00:00+09:00",
  state: { making: false, failed: false, is_due: false, unread: 0, conversations: 3, generated_at: "2026-12-31T04:05:00+09:00" },
  summary: ["문서를 고치고 서버를 냈다"], minutes: 90, entries: [entry({})], todos: [], decisions: [], colors: ["folio"], ...over,
});

const point = (text: string) => ({ text, day: "2026-12-30", key: "personal-1" });

describe("dayText", () => {
  test("holds the day, the summary, the work, what is left and what was decided", () => {
    const text = dayText(
      day({
        entries: [
          entry({ outputs: ["PR #12 병합", "0.2.0 냄"] }),
          entry({ title: "출고 이슈를 살폈다", repo: null, start: "2026-12-31T00:40:00+09:00", end: "2026-12-31T01:05:00+09:00", is_done: false, outputs: ["PR #13 엶"] }),
        ],
        todos: [point("PR #13 병합")],
        decisions: [point("배포는 목요일에 한다"), point("이름은 짧게 짓는다")],
      }),
    );
    expect(text).toBe(
      [
        "12월 30일 수요일",
        "문서를 고치고 서버를 냈다",
        "",
        "한 일",
        "- 10:02–11:20 [folio] 배포 문서를 고쳤다 (PR #12 병합, 0.2.0 냄)",
        "- 00:40–01:05 출고 이슈를 살폈다 (PR #13 엶, 안 끝남)",
        "",
        "남은 일",
        "- PR #13 병합",
        "",
        "정한 것",
        "- 배포는 목요일에 한다",
        "- 이름은 짧게 짓는다",
      ].join("\n"),
    );
  });

  test("leaves out the parts that hold nothing", () => {
    expect(dayText(day({}))).toBe("12월 30일 수요일\n문서를 고치고 서버를 냈다\n\n한 일\n- 10:02–11:20 [folio] 배포 문서를 고쳤다");
    expect(dayText(day({ summary: [], entries: [] }))).toBe("12월 30일 수요일");
  });

  test("a summary of every profile has a line of its own", () => {
    expect(dayText(day({ summary: ["집 일", "회사 일"], entries: [] }))).toBe("12월 30일 수요일\n집 일\n회사 일");
  });
});

describe("the names of days, weeks and times", () => {
  test("a day carries its year only when it is another one", () => {
    expect(dayTitle("2026-12-31", "2026-12-31")).toBe("12월 31일 목요일");
    expect(dayTitle("2025-01-01", "2026-12-31")).toBe("2025년 1월 1일 수요일");
  });

  test("a week runs from its Monday to its Sunday, over the turn of the year too", () => {
    expect(weekTitle("2026-12-28", "2026-12-31")).toBe("12월 28일 – 1월 3일");
    expect(weekTitle("2025-12-29", "2026-12-31")).toBe("2025년 12월 29일 – 1월 4일");
  });

  test("times are read in the zone of the answer, whatever zone they were written in", () => {
    expect(timeIn("2026-12-30T15:05:00Z", "Asia/Seoul")).toBe("00:05");
    expect(timeIn("2026-12-30T15:05:00Z", "America/New_York")).toBe("10:05");
    // A moment, not a stretch.
    expect(timeSpan({ start: "2026-12-30T01:02:10Z", end: "2026-12-30T01:02:50Z" }, "Asia/Seoul")).toBe("10:02");
  });

  test("minutes are spelled in hours and minutes", () => {
    expect([0, 1, 60, 80, 1440].map(spell)).toEqual(["0분", "1분", "1시간", "1시간 20분", "24시간"]);
  });
});
