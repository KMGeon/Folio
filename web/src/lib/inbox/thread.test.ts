import { describe, expect, test } from "vitest";

import type { InboxMessage } from "@/lib/api/inbox";

import { FOLD_CHARS, FOLD_LINES, isLong, isMine, threadDays } from "./thread";

function letter(id: number, created_at: string, over: Partial<InboxMessage> = {}): InboxMessage {
  return { id, from_agent: "research-bot", to_agent: "me", body: "편지", payload: {}, created_at, read_at: null, read_via: null, ...over };
}

describe("threadDays", () => {
  const newestFirst = [
    letter(4, "2026-12-06T04:00:00Z", { read_at: "2026-12-06T04:10:00Z" }),
    letter(3, "2026-12-05T16:00:00Z"), // the 6th in Korea
    letter(2, "2026-12-05T14:00:00Z", { read_at: "2026-12-05T14:30:00Z" }), // 23:00 on the 5th in Korea
    letter(1, "2026-12-05T01:00:00Z"),
  ];

  test("turns the list over (oldest first) and splits it by Korean day", () => {
    expect(threadDays(newestFirst).map((d) => [d.day, d.letters.map((m) => m.id)])).toEqual([
      ["2026-12-05", [1, 2]],
      ["2026-12-06", [3, 4]],
    ]);
  });

  test("can keep only the unread letters, dropping days left empty", () => {
    expect(threadDays(newestFirst, true).map((d) => [d.day, d.letters.map((m) => m.id)])).toEqual([
      ["2026-12-05", [1]],
      ["2026-12-06", [3]],
    ]);
    expect(threadDays([newestFirst[0]], true)).toEqual([]);
  });

  test("does not change the list it was given", () => {
    const copy = [...newestFirst];
    threadDays(newestFirst);
    expect(newestFirst).toEqual(copy);
  });
});

describe("letters", () => {
  test("only the user's own letters sit on the right", () => {
    expect(isMine({ from_agent: "me" })).toBe(true);
    expect(isMine({ from_agent: "research-bot" })).toBe(false);
  });

  test("a letter is folded past a number of lines or characters", () => {
    expect(isLong("짧은 편지")).toBe(false);
    expect(isLong(Array.from({ length: FOLD_LINES }, () => "줄").join("\n"))).toBe(false);
    expect(isLong(Array.from({ length: FOLD_LINES + 1 }, () => "줄").join("\n"))).toBe(true);
    expect(isLong("가".repeat(FOLD_CHARS))).toBe(false);
    expect(isLong("가".repeat(FOLD_CHARS + 1))).toBe(true);
  });
});
