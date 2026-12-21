import { mulberry32 } from "./random";

/**
 * Geometry of the landing background, "a library at night, looking out over
 * Seoul": a tall arched window on the right, the city inside it, bookshelves
 * around it. Pure maths only (no DOM), so it can be tested; the drawing is in
 * `night-library.tsx`. Everything is made up and the same on every visit.
 */

export type Frame = { width: number; height: number; wide: boolean };

/** The arched window: its sides, the top of its arch, the sill, and the arch radius. */
export type Window = { left: number; right: number; top: number; sill: number; radius: number };

export function windowOf({ width, height, wide }: Frame): Window {
  const left = wide ? width * 0.44 : width * 0.05;
  const right = wide ? width * 0.97 : width * 0.95;
  return { left, right, top: height * 0.07, sill: height * 0.93, radius: (right - left) / 2 };
}

/** Where the city meets the river, inside the window. */
export function horizonOf(frame: Frame): number {
  return frame.height * 0.72;
}

export type Building = {
  x: number;
  width: number;
  height: number;
  /** 0 = far (small, dim), 1 = near (tall, lit windows). */
  layer: 0 | 1;
  cols: number;
  rows: number;
  /** A red light on the roof that blinks. */
  beacon: boolean;
  /** Fixed random number for this building's windows. */
  seed: number;
};

/** Window cell size of near buildings (px) and the gap around each window. */
export const CELL = { w: 3, h: 5, gap: 3 };

/**
 * Buildings along `span` px (wider than the window, for parallax), far layer
 * first. Heights are a share of `height`.
 */
export function makeSkyline(span: number, height: number, seed = 20261221): Building[] {
  const random = mulberry32(seed);
  const buildings: Building[] = [];
  for (const layer of [0, 1] as const) {
    let x = -20;
    while (x < span + 20) {
      const width = layer === 0 ? 16 + random() * 30 : 24 + random() * 46;
      const tall = random() > 0.86;
      const share = layer === 0 ? 0.06 + random() * 0.12 : 0.08 + random() * (tall ? 0.3 : 0.16);
      const h = share * height;
      buildings.push({
        x,
        width,
        height: h,
        layer,
        cols: Math.max(1, Math.floor((width - CELL.gap) / (CELL.w + CELL.gap))),
        rows: Math.max(1, Math.floor((h - CELL.gap * 2) / (CELL.h + CELL.gap))),
        beacon: layer === 1 && tall,
        seed: random(),
      });
      x += width + (layer === 0 ? -6 + random() * 8 : 4 + random() * 22);
    }
  }
  return buildings;
}

/** Fixed 0..1 number for one window, so the same windows light first on every visit. */
export function windowHash(seed: number, col: number, row: number): number {
  const n = Math.sin(seed * 9301 + col * 49.297 + row * 233.1) * 43758.5453;
  return n - Math.floor(n);
}

/**
 * Whether a window is lit: about `ratio` of all windows are, and a few switch
 * on and off over `time` seconds, as people come and go.
 */
export function isLit(hash: number, ratio: number, time: number): boolean {
  const flicker = 0.06 * Math.sin(time * (0.15 + hash * 0.5) + hash * 50);
  return hash < ratio + flicker;
}

/** Height of the mountain ridge (Bukhansan behind, Namsan in front of it) at `x`, from the horizon up. */
export function ridgeHeight(x: number, span: number, height: number, namsanAt: number): number {
  const t = x / span;
  const far = height * (0.09 + 0.03 * Math.sin(t * 7.1 + 1.3) + 0.02 * Math.sin(t * 17.3) + 0.012 * Math.sin(t * 41));
  const namsan = height * 0.17 * Math.exp(-(((x - namsanAt) / (span * 0.09)) ** 2));
  return Math.max(far, namsan);
}

/** Share of city windows lit for a story position `stage` (0 → 5): the city fills up with memories. */
export function litRatio(stage: number): number {
  return 0.22 + 0.4 * Math.min(1, Math.max(0, stage / 5));
}
