import { describe, expect, test } from "vitest";

import { decorStars } from "./decor";
import { GALAXY_TINTS, hexToRgb } from "./palette";

describe("decorStars", () => {
  test("decorStars is deterministic per seed and differs across seeds", () => {
    const a = decorStars(500, 7);
    const b = decorStars(500, 7);
    const c = decorStars(500, 8);
    expect(Array.from(a.positions)).toEqual(Array.from(b.positions));
    expect(Array.from(a.colors)).toEqual(Array.from(b.colors));
    expect(Array.from(a.sizes)).toEqual(Array.from(b.sizes));
    expect(Array.from(a.positions)).not.toEqual(Array.from(c.positions));
  });

  test("array lengths follow the count", () => {
    const cloud = decorStars(300, 1);
    expect(cloud.positions.length).toBe(900);
    expect(cloud.colors.length).toBe(900);
    expect(cloud.sizes.length).toBe(300);
    expect(decorStars(0, 1).positions.length).toBe(0);
    expect(decorStars(-5, 1).sizes.length).toBe(0);
    expect(decorStars(Number.NaN, 1).sizes.length).toBe(0);
  });

  test("mixes all four domain colours and nothing else", () => {
    const palette = GALAXY_TINTS.map((hex) => hexToRgb(hex).map(Math.fround));
    const { colors } = decorStars(400, 3);
    const used = new Set<number>();
    for (let i = 0; i < 400; i++) {
      const rgb = Array.from(colors.subarray(i * 3, i * 3 + 3));
      const k = palette.findIndex((p) => p.every((v, c) => v === rgb[c]));
      expect(k).toBeGreaterThanOrEqual(0);
      used.add(k);
    }
    expect(used.size).toBe(4);
  });

  test("spreads into a flat disc", () => {
    const { positions, sizes } = decorStars(4000, 11);
    let maxRadial = 0;
    let sumY = 0;
    let sumRadial = 0;
    for (let i = 0; i < 4000; i++) {
      const radial = Math.hypot(positions[i * 3], positions[i * 3 + 2]);
      maxRadial = Math.max(maxRadial, radial);
      sumRadial += radial;
      sumY += Math.abs(positions[i * 3 + 1]);
    }
    expect(sumY / 4000).toBeLessThan((sumRadial / 4000) * 0.15);
    expect(maxRadial).toBeGreaterThan(50);
    for (const v of positions) expect(Number.isFinite(v)).toBe(true);
    for (const s of sizes) expect(s).toBeGreaterThan(0);
  });
});
