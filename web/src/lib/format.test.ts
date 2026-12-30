import { describe, expect, test } from "vitest";

import { formatDateTime, formatNumber, formatRelative } from "./format";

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
