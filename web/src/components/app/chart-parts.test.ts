import { expect, test } from "vitest";

import { axisNames, axisTicks } from "./chart-parts";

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

test("money has steps under one, without the dust of adding decimals", () => {
  expect(axisTicks(0.28, 0.01)).toEqual([0, 0.1, 0.2, 0.3]);
  expect(axisTicks(0.3, 0.01)).toEqual([0, 0.1, 0.2, 0.3]);
  expect(axisTicks(0.004, 0.01)).toEqual([0, 0.01]);
  expect(axisTicks(0, 0.01)).toEqual([0, 0.01]);
  expect(axisTicks(13.4, 0.01)).toEqual([0, 5, 10, 15]);
});

test("the names under the axis are as many as fit, evenly apart, and always end at the newest bar", () => {
  const days = Array.from({ length: 30 }, (_, i) => `${i + 1}일`);
  expect(axisNames(days, 1000)).toEqual(["2일", "6일", "10일", "14일", "18일", "22일", "26일", "30일"]);
  expect(axisNames(days, 300)).toEqual(["6일", "14일", "22일", "30일"]);
  expect(axisNames(["어제", "오늘"], 1000)).toEqual(["어제", "오늘"]);
  expect(axisNames(["오늘"], 100)).toEqual(["오늘"]);
});
