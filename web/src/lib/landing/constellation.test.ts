import { describe, expect, test } from "vitest";

import { linkAlpha, makeDots, PHASES, restingPlace, stageCentre, target } from "./constellation";

const frame = { width: 1600, height: 900, wide: true };

describe("constellation", () => {
  test("the dots are the same on every visit", () => {
    expect(makeDots(40)).toEqual(makeDots(40));
    expect(new Set(makeDots(40).map((d) => d.tone))).toEqual(new Set([0, 1, 2, 3]));
  });

  test("the brief scene puts every dot on one ring around the picture centre", () => {
    const [cx, cy] = stageCentre(frame);
    const radii = makeDots(80).map((dot, i) => {
      const [x, y] = restingPlace(dot, i, 3, frame);
      return Math.hypot(x - cx, y - cy);
    });
    expect(Math.min(...radii)).toBeGreaterThan(900 * 0.1);
    expect(Math.max(...radii)).toBeLessThan(900 * 0.22);
  });

  test("the inbox scene splits the dots into two hubs", () => {
    const [cx] = stageCentre(frame);
    const dots = makeDots(40);
    dots.forEach((dot, i) => {
      const [x] = restingPlace(dot, i, 4, frame);
      expect(Math.sign(x - cx)).toBe(i % 2 === 0 ? -1 : 1);
    });
  });

  test("between scenes a dot moves from one place to the next", () => {
    const [dot] = makeDots(1);
    const at = (stage: number) => target(dot, 0, stage, frame, 0);
    const [ax, ay] = at(2);
    const [bx, by] = at(3);
    const [mx, my] = at(2.5);
    expect(Math.hypot(mx - (ax + bx) / 2, my - (ay + by) / 2)).toBeLessThan(25);
    expect(at(PHASES + 3)).toEqual(at(PHASES - 1));
  });

  test("links fade with distance", () => {
    expect(linkAlpha(0, 100)).toBe(1);
    expect(linkAlpha(50, 100)).toBeCloseTo(0.25);
    expect(linkAlpha(100, 100)).toBe(0);
  });
});
