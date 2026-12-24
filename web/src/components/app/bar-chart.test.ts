import { expect, test } from "vitest";

import { axisTicks } from "./bar-chart";

test("the axis has at most four round steps and always reaches the tallest bar", () => {
  expect(axisTicks(46)).toEqual([0, 20, 40, 60]);
  expect(axisTicks(3)).toEqual([0, 1, 2, 3]);
  expect(axisTicks(0)).toEqual([0, 1]);
  for (const max of [1, 7, 90, 230, 175_276]) {
    const ticks = axisTicks(max);
    expect(ticks.length).toBeLessThanOrEqual(5);
    expect(ticks[ticks.length - 1]).toBeGreaterThanOrEqual(max);
    expect(ticks.every(Number.isInteger)).toBe(true);
  }
});
