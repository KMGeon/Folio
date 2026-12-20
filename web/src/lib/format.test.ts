import { describe, expect, test } from "vitest";

import { DOMAIN_LABELS, domainLabel, formatBytes, formatDateTime, formatNumber, formatRelative } from "./format";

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

describe("formatBytes", () => {
  test.each([
    [0, "0 B"],
    [1023, "1023 B"],
    [1024, "1.0 KB"],
    [1536, "1.5 KB"],
    [123_456, "121 KB"],
    [10 * 1024, "10 KB"],
    [Math.round(9.96 * 1024), "10 KB"],
    [5 * 1024 * 1024, "5.0 MB"],
    [1024 * 1024 * 1024 - 1, "1.0 GB"],
    [3.25 * 1024 ** 3, "3.3 GB"],
  ])("%d bytes is %s", (bytes, text) => {
    expect(formatBytes(bytes)).toBe(text);
  });

  test("null, negative and non-numbers are a dash", () => {
    expect(formatBytes(null)).toBe("-");
    expect(formatBytes(undefined)).toBe("-");
    expect(formatBytes(-1)).toBe("-");
    expect(formatBytes(Number.NaN)).toBe("-");
  });
});

describe("domainLabel", () => {
  test("maps known domains", () => {
    expect(DOMAIN_LABELS["personal-dev"]).toBe("개인 개발");
    expect(domainLabel("company")).toBe("회사");
    expect(domainLabel("unknown")).toBe("미분류");
  });

  test("keeps an unfamiliar value as is", () => {
    expect(domainLabel("hobby")).toBe("hobby");
    expect(domainLabel("toString")).toBe("toString");
  });
});
