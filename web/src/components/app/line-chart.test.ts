import { expect, test } from "vitest";

import { spread } from "./line-chart";

test("names at the end of the lines never lie on each other nor leave the chart", () => {
  expect(spread([100, 20, 60], 16, 8, 216)).toEqual([100, 20, 60]);
  expect(spread([100, 102, 98], 16, 8, 216)).toEqual([114, 130, 98]);
  expect(spread([216, 216, 216], 16, 8, 216)).toEqual([184, 200, 216]);
  expect(spread([], 16, 8, 216)).toEqual([]);
});
