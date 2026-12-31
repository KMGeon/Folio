import { expect, test } from "vitest";

import { wordDiff, type Piece } from "./word-diff";

/** The line with its changed parts in brackets. */
const marked = (pieces: Piece[]) => pieces.map((p) => (p.changed ? `[${p.text}]` : p.text)).join("");

test.each([
  ["배포는 화요일에 한다", "배포는 목요일에 한다", "배포는 [화요일에] 한다", "배포는 [목요일에] 한다"],
  ["배포는 한다", "배포는 목요일에 한다", "배포는 한다", "배포는 [목요일에] 한다"],
  ["PR #112 병합 전", "PR #112 병합됨", "PR #112 [병합] [전]", "PR #112 [병합됨]"],
  ["같다", "같다", "같다", "같다"],
])("%s → %s", (before, after, left, right) => {
  const diff = wordDiff(before, after);
  expect(marked(diff.before)).toBe(left);
  expect(marked(diff.after)).toBe(right);
});
