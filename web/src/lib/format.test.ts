import { describe, expect, test } from "vitest";

import { calendarDay, clockTime, dateLabel, dayLabel, formatCompact, formatDateTime, formatMs, formatNumber, formatRelative, formatShare, formatUsd } from "./format";

describe("formatDateTime", () => {
  test("shows Korean time", () => {
    expect(formatDateTime("2026-11-18T03:45:00Z")).toBe("2026-11-18 12:45");
  });

  test("rolls over the date in Korean time", () => {
    expect(formatDateTime("2026-11-17T15:05:00Z")).toBe("2026-11-18 00:05");
  });

  test("returns a dash for empty or invalid input", () => {
    expect(formatDateTime(null)).toBe("-");
    expect(formatDateTime("not a date")).toBe("-");
  });
});

describe("formatRelative", () => {
  const now = new Date("2026-11-18T12:00:00Z");
  const ago = (ms: number) => new Date(now.getTime() - ms).toISOString();

  test.each([
    [0, "방금"],
    [59_000, "방금"],
    [60_000, "1분 전"],
    [3 * 60_000, "3분 전"],
    [59 * 60_000, "59분 전"],
    [60 * 60_000, "1시간 전"],
    [2 * 3_600_000, "2시간 전"],
    [23 * 3_600_000, "23시간 전"],
    [24 * 3_600_000, "1일 전"],
    [5 * 86_400_000, "5일 전"],
  ])("%i ms ago is %s", (ms, text) => {
    expect(formatRelative(ago(ms), now)).toBe(text);
  });

  test("a time slightly in the future counts as just now", () => {
    expect(formatRelative(ago(-5_000), now)).toBe("방금");
  });

  test("returns a dash for empty input", () => {
    expect(formatRelative(null, now)).toBe("-");
  });
});

describe("formatNumber", () => {
  test("adds thousands separators", () => {
    expect(formatNumber(1234567)).toBe("1,234,567");
    expect(formatNumber(0)).toBe("0");
  });

  test("null is a dash", () => {
    expect(formatNumber(null)).toBe("-");
  });
});

describe("days and times", () => {
  // 14:00 on 6 December 2026 in Korea; every date below is relative to this fixed time.
  const NOW = new Date("2026-12-06T05:00:00Z");

  test("a day and a time are read in Korea, not in UTC", () => {
    expect(calendarDay("2026-12-05T16:00:00Z")).toBe("2026-12-06"); // 01:00 on the 6th in Korea
    expect(calendarDay(NOW)).toBe("2026-12-06");
    expect(clockTime("2026-12-05T16:05:00Z")).toBe("01:05");
  });

  test("days are named 오늘, 어제, then by date, with the year only for another year", () => {
    expect(dayLabel("2026-12-06", NOW)).toBe("오늘");
    expect(dayLabel("2026-12-05", NOW)).toBe("어제");
    expect(dayLabel("2026-11-30", NOW)).toBe("11월 30일");
    expect(dayLabel("2025-12-31", NOW)).toBe("2025년 12월 31일");
    expect(dateLabel("2026-12-06", NOW)).toBe("12월 6일");
  });
});

test("money, waits, shares and long numbers in as few characters as they need", () => {
  expect([73.654, 1204.4, 0, 0.004, 0.0999].map(formatUsd)).toEqual(["$73.65", "$1,204", "$0", "$0.01 미만", "$0.10"]);
  expect([formatUsd(null), formatMs(null)]).toEqual(["-", "-"]);
  expect([221.4, 1840].map(formatMs)).toEqual(["221ms", "1.8초"]);
  expect([formatShare(1, 3), formatShare(1, 1000), formatShare(0, 5), formatShare(0, 0)]).toEqual(["33%", "1% 미만", "0%", "0%"]);
  expect([150_247_130, 24_844_000, 15_995, 1_500, 42].map(formatCompact)).toEqual(["1.5억", "2,484만", "1.6만", "1,500", "42"]);
});
