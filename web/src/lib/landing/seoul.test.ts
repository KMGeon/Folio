import { describe, expect, test } from "vitest";

import { isLit, litRatio, makeSkyline, ridgeHeight, windowHash, windowOf } from "./seoul";

describe("seoul night view", () => {
  test("the skyline is the same on every visit and covers the whole span", () => {
    const a = makeSkyline(1000, 900);
    expect(a).toEqual(makeSkyline(1000, 900));
    for (const layer of [0, 1]) {
      const row = a.filter((b) => b.layer === layer);
      expect(row.at(-1)!.x + row.at(-1)!.width).toBeGreaterThan(1000);
      expect(row[0].x).toBeLessThanOrEqual(0);
    }
    expect(a.some((b) => b.beacon)).toBe(true);
  });

  test("more windows light up as the story goes on", () => {
    expect(litRatio(0)).toBeLessThan(litRatio(3));
    expect(litRatio(5)).toBe(litRatio(9));
    const hashes = Array.from({ length: 2000 }, (_, i) => windowHash(0.37, i % 40, Math.floor(i / 40)));
    const lit = (ratio: number) => hashes.filter((h) => isLit(h, ratio, 0)).length / hashes.length;
    expect(lit(litRatio(0))).toBeLessThan(lit(litRatio(5)));
    expect(Math.abs(lit(0.4) - 0.4)).toBeLessThan(0.08);
  });

  test("Namsan is the highest point around it", () => {
    const at = 500;
    expect(ridgeHeight(at, 1000, 900, at)).toBeGreaterThan(ridgeHeight(at - 200, 1000, 900, at));
  });

  test("the window sits on the right on wide screens and fills narrow ones", () => {
    const wide = windowOf({ width: 1600, height: 900, wide: true });
    expect(wide.left).toBeGreaterThan(1600 * 0.4);
    expect(wide.radius).toBeCloseTo((wide.right - wide.left) / 2);
    const narrow = windowOf({ width: 400, height: 800, wide: false });
    expect(narrow.right - narrow.left).toBeGreaterThan(400 * 0.85);
  });
});
