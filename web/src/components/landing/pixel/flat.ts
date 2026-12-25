import { seeded, type Raster } from "./raster";

/** Flat colours with one ink line around every shape: the look of the growing tree. */
export const INK = "#2f1d14";

export type Puff = readonly [x: number, y: number, radius: number];

/** Clouds of leaves in three flat greens: light from the upper left, a line around the whole. Later puffs stand in front. */
export function leaves(to: Raster, puffs: readonly Puff[], tones: readonly [string, string, string], line: string): void {
  const edge = (side: (puff: Puff) => number) => puffs.map(side);
  const left = Math.max(0, Math.floor(Math.min(...edge(([x, , r]) => x - r))) - 3);
  const right = Math.min(to.width, Math.ceil(Math.max(...edge(([x, , r]) => x + r))) + 3);
  const top = Math.max(0, Math.floor(Math.min(...edge(([, y, r]) => y - r))) - 3);
  const bottom = Math.min(to.height, Math.ceil(Math.max(...edge(([, y, r]) => y + r))) + 3);
  const front = (x: number, y: number) => {
    for (let k = puffs.length - 1; k >= 0; k--) {
      const [cx, cy, r] = puffs[k];
      const d = Math.hypot(x - cx, y - cy);
      if (d >= r + 1.2) continue;
      // Scalloped, so a puff reads as leaves and not as a ball.
      if (d < r + Math.abs(Math.sin(Math.atan2(y - cy, x - cx) * 4 + k)) * 2.4 - 1.2) return k;
    }
    return -1;
  };
  const map = Array.from({ length: bottom - top }, (_, j) => Array.from({ length: right - left }, (_, i) => front(left + i, top + j)));
  const at = (x: number, y: number) => map[y - top]?.[x - left] ?? -1;
  for (let y = top; y < bottom; y++) {
    for (let x = left; x < right; x++) {
      const k = at(x, y);
      const near = Math.max(at(x - 1, y), at(x + 1, y), at(x, y - 1), at(x, y + 1));
      if (k < 0) {
        if (near >= 0) to.set(x, y, line);
        continue;
      }
      const [cx, cy, r] = puffs[k];
      const light = -((x - cx) * 0.55 + (y - cy) * 0.85) / r;
      to.set(x, y, near > k ? tones[2] : light > 0.42 ? tones[0] : light > -0.38 ? tones[1] : tones[2]);
    }
  }
  // A few single leaves catch the light.
  const random = seeded(12);
  for (const [cx, cy, r] of puffs) {
    for (let n = 0; n < 4; n++) {
      const x = Math.round(cx + (random() - 0.6) * r);
      const y = Math.round(cy + (random() - 0.4) * r);
      if (at(x, y) < 0) continue;
      to.set(x, y, tones[0]);
      to.set(x + 1, y, tones[0]);
      to.set(x + 1, y - 1, tones[0]);
    }
  }
}
