import { afterEach, expect, test } from "vitest";

import { formatDateTime } from "./format";
import { calendarDay } from "./inbox/thread";
import { DEFAULT_TIMEZONE, setTimeZone, timeZone } from "./time-zone";

afterEach(() => setTimeZone(DEFAULT_TIMEZONE));

test("times follow the server's zone", () => {
  expect(formatDateTime("2026-01-01T02:00:00Z")).toBe("2026-01-01 11:00");
  setTimeZone("America/New_York");
  expect(formatDateTime("2026-01-01T02:00:00Z")).toBe("2025-12-31 21:00");
  expect(calendarDay("2026-01-01T02:00:00Z")).toBe("2025-12-31");
});

test.each(["Mars/Olympus", "", null, undefined])("a zone the browser does not know, or none (%s), changes nothing", (zone) => {
  setTimeZone(zone);
  expect(timeZone()).toBe(DEFAULT_TIMEZONE);
});
