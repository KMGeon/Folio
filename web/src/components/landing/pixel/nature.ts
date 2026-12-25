import { blend, pick, seeded, threshold, type Line, type Ramp, type Raster } from "./raster";

/** Every ramp runs from dark to light, except the skies, which run from top to horizon. */
export const RAMPS = {
  bark: ["#1d1a1a", "#33291f", "#574029", "#8a6238", "#c08b4c"],
  crown: ["#12302a", "#1c4a33", "#2f6a34", "#4b9a1c", "#82dc28", "#c4f27a", "#f4e9a0"],
  near: ["#0b1a18", "#10261f", "#173a2a", "#24563a", "#3d7d3c", "#82b83a"],
  mid: ["#173a35", "#1f5045", "#2f6a50", "#4f8a57", "#8fae62"],
  far: ["#3a6a60", "#4f8069", "#7a9a70", "#b3ab72"],
  dusk: ["#0f2a30", "#15393b", "#1f4e49", "#3a6a58", "#6d8a62", "#b79a64", "#f0a860", "#f8cf86"],
  night: ["#081320", "#0a1a2a", "#0d2435", "#123040", "#1c4350"],
  daybreak: ["#1c4350", "#3f7f82", "#8cc4ae", "#f9efca"],
  dawn: ["#5fa7a0", "#8cc4ae", "#bcdcb4", "#e4ecc0", "#f9efca", "#fbdca0"],
} satisfies Record<string, Ramp>;

/** A rolling line: two waves added up. */
export function wave(base: number, a1: number, f1: number, p1: number, a2 = 0, f2 = 0, p2 = 0): Line {
  return (x) => base + Math.sin(x * f1 + p1) * a1 + Math.sin(x * f2 + p2) * a2;
}

export function sky(to: Raster, ramp: Ramp, height: number): void {
  for (let y = 0; y < height; y++) for (let x = 0; x < to.width; x++) to.set(x, y, pick(ramp, y / height, x, y));
}

/** Which two neighbours of `count` columns pixel `x` lies between, and how far along. */
function between(x: number, width: number, count: number): [number, number] {
  const at = (x / width) * (count - 1);
  const left = Math.min(count - 2, Math.floor(at));
  return [left, at - left];
}

/** A sky whose time of day changes from left to right. */
export function skyAcross(to: Raster, skies: readonly Ramp[], height: number): void {
  for (let x = 0; x < to.width; x++) {
    const [i, t] = between(x, to.width, skies.length);
    const eased = t * t * (3 - 2 * t);
    for (let y = 0; y < height; y++) {
      to.set(x, y, blend(pick(skies[i], y / height, x, y), pick(skies[i + 1], y / height, x, y), eased, x, y));
    }
  }
}

export function hill(to: Raster, line: Line, ramp: Ramp, depth: number): void {
  for (let x = 0; x < to.width; x++) {
    const top = Math.round(line(x));
    const slope = line(x + 3) - line(x - 3);
    for (let y = top; y < to.height; y++) {
      const edge = y - top < 2 ? 0.25 : 0;
      const light = 1 - ((y - top) / depth) * 0.95 + slope * 0.03 + Math.sin(x * 0.05 + y * 0.12) * 0.06 + edge;
      to.set(x, y, pick(ramp, light, x, y));
    }
  }
}

/** A hill lit by the sky above it, for `skyAcross`. */
export function hillAcross(to: Raster, line: Line, ramps: readonly Ramp[], depth: number): void {
  for (let x = 0; x < to.width; x++) {
    const [i, t] = between(x, to.width, ramps.length);
    for (let y = Math.round(line(x)); y < to.height; y++) {
      const light = 1.05 - (y - line(x)) / depth;
      to.set(x, y, blend(pick(ramps[i], light, x, y), pick(ramps[i + 1], light, x, y), t, x, y));
    }
  }
}

export function grass(to: Raster, line: Line, colors: Ramp, seed: number, share: number): void {
  const random = seeded(seed);
  for (let x = 0; x < to.width; x++) {
    if (random() >= share) continue;
    const blade = Math.floor(1 + random() * 3);
    for (let i = 0; i < blade; i++) to.set(x, Math.trunc(line(x)) - i, colors[Math.floor(random() * colors.length)]);
  }
}

export function pine(to: Raster, x: number, base: number, height: number, ramp: Ramp): void {
  for (let i = 0; i < height; i++) {
    const row = i % 7;
    const half = i * 0.3 * (0.62 + 0.38 * (row / 7)) + 0.5;
    for (let k = -half; k <= half; k++) {
      const px = Math.trunc(x + k);
      to.set(px, base - height + i, pick(ramp, 0.55 - (k / half) * 0.35 + (row < 2 ? 0.2 : 0), px, i));
    }
  }
  to.set(x, base, ramp[0]);
  to.set(x, base + 1, ramp[0]);
}

/** Pines scattered along a line. `rampAt` gets how far across (0..1) the pine stands. */
export function pines(
  to: Raster,
  { line, count, seed, min, spread, rampAt }: {
    line: Line; count: number; seed: number; min: number; spread: number; rampAt: (across: number) => Ramp;
  },
): void {
  const random = seeded(seed);
  for (let i = 0; i < count; i++) {
    const x = Math.floor(random() * to.width);
    pine(to, x, Math.trunc(line(x) + 3), min + Math.floor(random() * spread), rampAt(x / to.width));
  }
}

/** The sun with its dithered glow. `above` hides it behind a hill. */
export function sun(
  to: Raster,
  { x, y, radius, core, glow, above }: { x: number; y: number; radius: number; core: string; glow: string; above?: Line },
): void {
  for (let j = -radius * 2; j <= radius * 2; j++) {
    for (let i = -radius * 2; i <= radius * 2; i++) {
      if (above && y + j >= above(x + i)) continue;
      const d = Math.hypot(i, j) / radius;
      if (d < 1) to.set(x + i, y + j, core);
      else if (d < 2 && (2 - d) * 0.57 > threshold(x + i, y + j)) to.set(x + i, y + j, glow);
    }
  }
}

export function moon(to: Raster, x: number, y: number): void {
  for (let j = -9; j <= 9; j++) {
    for (let i = -9; i <= 9; i++) {
      if (i * i + j * j < 78 && (i + 4) ** 2 + (j + 3) ** 2 > 58) to.set(x + i, y + j, "#fdeeb8");
    }
  }
}

type Blob = readonly [x: number, y: number, radius: number];
/** The crown, in trunk lengths from the foot of the tree. */
const CROWN: readonly Blob[] = [
  [-0.62, 1.12, 0.36], [0.66, 1.06, 0.36], [-0.3, 1, 0.3], [0.34, 0.98, 0.28], [0, 1.5, 0.52], [-0.46, 1.42, 0.4],
  [0.5, 1.4, 0.42], [-0.14, 1.22, 0.36], [0.2, 1.72, 0.3], [0.86, 1.25, 0.24], [-0.86, 1.24, 0.22], [-1, 1.08, 0.13],
  [1.04, 1.1, 0.14], [-0.72, 1.6, 0.17], [-0.22, 1.8, 0.2], [0.46, 1.86, 0.16], [0.8, 1.56, 0.18], [-0.12, 0.92, 0.16],
  [0.62, 0.86, 0.15], [-0.52, 0.88, 0.15], [-0.36, 1.24, 0.2], [0.2, 1.28, 0.2], [0.02, 1.72, 0.2], [0.62, 1.24, 0.18],
];

function foliage(to: Raster, blobs: readonly Blob[], ramp: Ramp): void {
  const random = seeded(7);
  const noise = Array.from({ length: 512 }, random);
  const pad = 3;
  const left = Math.trunc(Math.min(...blobs.map(([x, , r]) => x - r)) - pad);
  const right = Math.max(...blobs.map(([x, , r]) => x + r)) + pad;
  const top = Math.trunc(Math.min(...blobs.map(([, y, r]) => y - r)) - pad);
  const bottom = Math.max(...blobs.map(([, y, r]) => y + r)) + pad;
  for (let y = top; y < bottom; y++) {
    for (let x = left; x < right; x++) {
      let front = -1;
      let light = 0;
      blobs.forEach(([cx, cy, r], k) => {
        // Rough edges: each clump of 2×2 pixels sticks out or in a little.
        const size = r + noise[((x >> 1) * 7 + (y >> 1) * 31 + k * 13) & 511] * 3 - 1.5;
        const dx = (x - cx) / size;
        const dy = (y - cy) / (size * 0.86);
        const d = dx * dx + dy * dy;
        if (d >= 1) return;
        const height = Math.sqrt(1 - d) + k * 0.012;
        if (height <= front) return;
        front = height;
        light = 0.42 - (dx + dy) * 0.35 + height * 0.12;
      });
      if (front < 0) continue;
      const clump = noise[((x >> 1) * 3 + (y >> 1) * 17) & 511];
      to.set(x, y, pick(ramp, light + (clump - 0.5) * 0.3, x, y));
    }
  }
}

function limb(to: Raster, x0: number, y0: number, x1: number, y1: number, width: number): void {
  const length = Math.trunc(Math.hypot(x1 - x0, y1 - y0));
  for (let i = 0; i <= length; i++) {
    const u = i / length;
    const x = x0 + (x1 - x0) * u;
    const y = y0 + (y1 - y0) * u - Math.sin(u * Math.PI) * 3;
    const half = Math.max(1, width * (1 - u * 0.6));
    for (let k = -half; k <= half; k++) {
      to.set(x + k * 0.6, y + k * 0.7, pick(RAMPS.bark, 0.5 - (k / half) * 0.3, Math.trunc(x), Math.trunc(y + k)));
    }
  }
}

function trunk(to: Raster, cx: number, top: number, base: number, width: number): void {
  for (let y = Math.trunc(top); y <= base; y++) {
    const u = (y - top) / (base - top);
    const half = width * (0.38 + u * 0.22) + (u > 0.82 ? (u - 0.82) * width * 3.2 : 0);
    const center = cx + Math.sin(u * 3) * width * 0.18;
    for (let x = Math.round(center - half); x <= center + half; x++) {
      const groove = (x * 5 + (y >> 2) * 3) % 7 === 0 ? 0.25 : 0;
      to.set(x, y, pick(RAMPS.bark, 0.75 - ((x - center) / half) * 0.45 - 0.35 * (1 - u) - groove, x, y));
    }
  }
}

/** The memory tree. `size` is the length of its trunk. */
export function tree(to: Raster, x: number, base: number, size: number): void {
  trunk(to, x, base - size * 1.05, base, size * 0.17);
  limb(to, x, base - size * 0.72, x - size * 0.55, base - size * 1.15, size * 0.06);
  limb(to, x, base - size * 0.66, x + size * 0.6, base - size * 1.05, size * 0.06);
  foliage(to, CROWN.map(([dx, dy, r]): Blob => [x + dx * size, base - dy * size, r * size]), RAMPS.crown);
}

export type Star = { x: number; y: number; k: number };

export function stars(count: number, seed: number, left: number, right: number, height: number): Star[] {
  const random = seeded(seed);
  return Array.from({ length: Math.floor(count) }, () => ({
    x: Math.trunc(left + random() * (right - left)),
    y: Math.trunc(random() * height),
    k: random(),
  }));
}

export function twinkle(ctx: CanvasRenderingContext2D, sky: readonly Star[], t: number, dim: string): void {
  for (const star of sky) {
    if (Math.sin(t * 1.4 + star.k * 45) <= -0.45) continue;
    ctx.fillStyle = star.k > 0.8 ? "#fdeeb8" : dim;
    ctx.fillRect(star.x, star.y, 1, 1);
  }
}
