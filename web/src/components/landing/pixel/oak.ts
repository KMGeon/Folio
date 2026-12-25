import { pick, seeded, type Ramp, type Raster } from "./raster";

/** The tree of the memory story: leaves drawn sprig by sprig, on limbs and a trunk with ridged bark. */
const LEAVES: Ramp = ["#12302a", "#1c4a33", "#2a6a30", "#439226", "#6cba2c", "#9adf45", "#c4f27a", "#eefab0"];
const BARK: Ramp = ["#24170f", "#3d2717", "#5e3c20", "#84552c", "#ab733d", "#cf9a5c", "#e6bf85"];
const TURF: Ramp = ["#17402c", "#23602c", "#37822a", "#58a728", "#8bd63a", "#b5ec62"];

/** A cloud of leaves, in pixels from the foot of a full-size tree. Those behind the limbs lie in their shade. */
type Puff = readonly [x: number, y: number, radius: number];
const BEHIND: readonly Puff[] = [
  [-70, -140, 27], [74, -138, 27], [-34, -132, 26], [36, -134, 27], [0, -150, 34], [-52, -166, 30], [54, -166, 30], [4, -190, 28],
];
const BEFORE: readonly Puff[] = [
  [-92, -124, 19], [96, -122, 18], [-74, -152, 24], [80, -150, 23], [-50, -181, 23], [56, -180, 23], [2, -199, 25], [-23, -190, 22], [31, -192, 21],
  [-61, -120, 21], [65, -118, 20], [-33, -154, 25], [38, -152, 26], [2, -168, 28], [-15, -128, 18], [22, -126, 17],
];
/** A piece of limb, thick to thin: from, towards, to, and how thick at the start. */
type Limb = readonly [x0: number, y0: number, cx: number, cy: number, x1: number, y1: number, half: number];
/** Limbs that leave the trunk behind its bark. */
const SIDE_LIMBS: readonly Limb[] = [
  [-3, -74, -26, -96, -64, -122, 5.5], [3, -72, 30, -92, 68, -120, 5.5], [-30, -98, -44, -100, -56, -98, 2], [34, -96, 48, -96, 60, -100, 2],
];
/** The top of the trunk, parted in three. */
const FORK: readonly Limb[] = [[-4, -86, -13, -112, -32, -142, 5], [5, -86, 16, -112, 34, -144, 5], [0, -86, 2, -118, 0, -160, 6]];
/** Roots that show above the grass. */
const ROOTS: readonly Limb[] = [
  [-8, -9, -20, -4, -37, 3, 4.5], [8, -9, 22, -3, 40, 3, 4.5], [-4, -5, -10, 1, -18, 6, 4], [5, -5, 11, 2, 21, 6, 4],
];

const TRUNK = 90;
const HOLLOW = { x: 2, y: -46, rx: 4.2, ry: 6.5 };

export function oak(to: Raster, ground: number, s: number): void {
  const middle = Math.floor(to.width / 2);
  turf(to, middle, ground);
  const place = (puffs: readonly Puff[]) => puffs.map(([x, y, r]): Puff => [middle + x * s, ground + y * s, Math.max(2, r * s)]);
  const thick = (limbs: readonly Limb[]) => limbs.forEach((limb) => bough(to, middle, ground, s, limb));
  place(BEHIND).forEach((puff, n) => foliage(to, puff, n, -0.2));
  thick(SIDE_LIMBS);
  trunk(to, middle, ground, s);
  thick(FORK);
  thick(ROOTS);
  place(BEFORE).forEach((puff, n) => foliage(to, puff, n + 20, ((middle - puff[0]) * 0.0011 + (ground - 150 * s - puff[1]) * 0.0022) / s));
  meadow(to, middle, ground);
}

/** One cloud of leaves: sprigs from the bottom up, so that each hangs over the one below. */
function foliage(to: Raster, [cx, cy, r]: Puff, seed: number, light: number): void {
  const random = seeded(seed * 97 + 5);
  // The dark inside, seen between the sprigs.
  for (let j = -r; j <= r; j++) {
    for (let i = -r; i <= r; i++) {
      if (Math.hypot(i, j) < r * 0.84) to.set(cx + i, cy + j, pick(LEAVES, 0.16 + light * 0.5, Math.trunc(cx + i), Math.trunc(cy + j)));
    }
  }
  const sprigs = Array.from({ length: Math.ceil(r * r * 0.17) + 4 }, () => {
    const [angle, far] = [random() * Math.PI * 2, Math.sqrt(random())];
    return { x: Math.cos(angle) * far, y: Math.sin(angle) * far * 0.92, size: 2.4 + random() * 2.2, turn: random() * 6, tint: random() - 0.5 };
  }).sort((a, b) => b.y - a.y);
  for (const { x, y, size, turn, tint } of sprigs) {
    const half = Math.min(size, r * 0.6);
    const lit = 0.47 + light - x * 0.17 - y * 0.27 + tint * 0.15;
    const [left, top] = [Math.round(cx + x * r), Math.round(cy + y * r)];
    for (let j = -5; j <= 5; j++) {
      for (let i = -5; i <= 5; i++) {
        const d = Math.hypot(i, j * 1.2) / (half * (0.72 + 0.42 * Math.abs(Math.sin(Math.atan2(j, i) * 2.5 + turn))));
        if (d > 1) continue;
        const edge = d > 0.55 ? (i + j > 0 ? -0.2 : 0.1) : 0;
        to.set(left + i, top + j, pick(LEAVES, lit + edge, left + i, top + j));
      }
    }
  }
}

function bark(across: number, along: number, light: number, x: number, y: number): string {
  // Ridges run up the wood and lean into each other.
  const ridge = Math.sin(across * 9 + Math.sin(along * 0.16) * 1.3 + Math.sin(along * 0.07 + across * 3) * 1.6);
  const broken = Math.sin(along * 0.55 + Math.floor(across * 3) * 2.1) > 0.82 ? 0.16 : 0;
  return pick(BARK, light - across * 0.27 - across * across * 0.16 + (ridge > 0.72 ? 0.1 : ridge < -0.55 ? -0.2 : 0) - broken, x, y);
}

function bough(to: Raster, middle: number, ground: number, s: number, [x0, y0, cx, cy, x1, y1, half]: Limb): void {
  const steps = Math.ceil(Math.hypot(x1 - x0, y1 - y0) * s * 1.5) + 1;
  for (let i = 0; i <= steps; i++) {
    const u = i / steps;
    const v = 1 - u;
    const x = middle + (v * v * x0 + 2 * v * u * cx + u * u * x1) * s;
    const y = ground + (v * v * y0 + 2 * v * u * cy + u * u * y1) * s;
    const w = Math.max(0.6, half * s * (1 - u * 0.7));
    for (let j = -w; j <= w; j += 0.5) {
      for (let k = -w; k <= w; k += 0.5) {
        if (j * j + k * k > w * w) continue;
        const across = (k * 0.6 + j) / w / 1.2;
        to.set(x + k, y + j, pick(BARK, 0.5 - across * 0.34 + (Math.sin(i * 0.5 + across * 5) > 0.75 ? -0.14 : 0), Math.trunc(x + k), Math.trunc(y + j)));
      }
    }
  }
}

function trunk(to: Raster, middle: number, ground: number, s: number): void {
  const tall = Math.round(TRUNK * s);
  for (let j = 0; j < tall; j++) {
    const u = j / tall;
    const flare = Math.max(0, 1 - u / 0.2) ** 2 * 13;
    const half = Math.max(1, s * (12.5 - u * 4 + flare));
    const center = middle + Math.sin(u * 2.6) * 2 * s;
    for (let x = Math.round(center - half); x <= center + half; x++) {
      const across = (x - center) / half;
      const y = ground - j;
      // The crown throws its shade on the top of the trunk.
      const light = 0.62 - Math.max(0, u - 0.6) * 0.75;
      const dx = ((x - middle) / s - HOLLOW.x) / HOLLOW.rx;
      const dy = (-j / s - HOLLOW.y) / HOLLOW.ry;
      const hollow = Math.hypot(dx, dy);
      const moss = u < 0.3 && across + 0.25 + u * 2.4 + Math.sin(j * 0.55 + Math.floor(across * 7) * 1.9) * 0.32 < 0;
      if (s > 0.5 && hollow < 1) to.set(x, y, pick(BARK, 0.04 + Math.max(0, dy) * 0.16, x, y));
      else if (s > 0.5 && hollow < 1.45) to.set(x, y, pick(BARK, 0.62 - dx * 0.16 + dy * 0.2, x, y));
      else if (s > 0.5 && moss) to.set(x, y, pick(TURF, 0.3 - across * 0.3, x, y));
      else to.set(x, y, bark(across, j / s, light, x, y));
    }
  }
}

function turf(to: Raster, middle: number, ground: number): void {
  const reach = Math.min(to.width * 0.46, 200);
  for (let x = Math.floor(middle - reach); x <= middle + reach; x++) {
    const far = (x - middle) / reach;
    const depth = 19 * Math.sqrt(Math.max(0, 1 - far * far)) + Math.sin(x * 0.35) * 0.8 + Math.sin(x * 0.9) * 0.7;
    // The crown's shade lies on the grass, a little to the right.
    const shade = Math.max(0, 1 - Math.abs((x - middle - 14) / (reach * 0.56)) ** 3) * 0.26;
    for (let j = 0; j < depth; j++) {
      const under = j > depth - 4;
      const color = under ? pick(BARK, 0.34 - (j - depth + 4) * 0.07 - far * 0.1, x, ground + j) : pick(TURF, 0.86 - j * 0.045 - (j > 1 ? shade : 0) - far * 0.08 + Math.sin(x * 0.21 + j * 1.3) * 0.05, x, ground + j);
      to.set(x, ground + j - 1, color);
    }
  }
}

const FLOWERS = ["#fffaf0", "#f8cf86", "#f08a70"];

/** Blades, flowers, toadstools and stones, in front of the foot of the tree. */
function meadow(to: Raster, middle: number, ground: number): void {
  const reach = Math.min(to.width * 0.46, 200);
  const random = seeded(31);
  for (let n = 0; n < reach * 1.5; n++) {
    const far = random() * 2 - 1;
    const x = Math.round(middle + far * reach * 0.97);
    const deep = random() * 11 * Math.sqrt(1 - far * far);
    const tall = 2 + Math.floor(random() * 4);
    const lean = random() < 0.5 ? -1 : 1;
    for (let i = 0; i < tall; i++) to.set(x + (i > 2 ? lean : 0), ground + deep - i, TURF[Math.min(5, 2 + Math.floor((i / tall) * 3 + random()))]);
    if (n % 11 !== 4 || Math.abs(far) < 0.14) continue;
    const top = Math.round(ground + deep - tall);
    for (const [dx, dy] of [[-1, 0], [1, 0], [0, -1], [0, 1]]) to.set(x + dx, top + dy, FLOWERS[(n / 11) % 3 | 0]);
    to.set(x, top, "#f0a860");
  }
  for (const [dx, dy, r] of [[45, 5, 4], [53, 7, 2], [-84, 6, 3]]) {
    const x = middle + Math.round((dx * reach) / 200);
    for (let j = 0; j <= r; j++) {
      const half = Math.sqrt(r * r - (r - j) ** 2) * 1.2;
      for (let i = Math.ceil(-half); i <= half; i++) to.set(x + i, ground + dy - r + j, pick(["#2c4a48", "#4d6f69", "#8fb7a5", "#cfe0cf"], 0.75 - i / r / 4 - j / r / 2, x + i, j));
    }
  }
  for (const [dx, dy, r] of [[27, 3, 3], [33, 6, 2]]) {
    const x = middle + dx;
    for (let j = 0; j < r + 1; j++) for (let i = 0; i < 2; i++) to.set(x + i, ground + dy - j, i ? "#d9c79b" : "#fffaf0");
    for (let j = 0; j < r; j++) for (let i = -r + (j === r - 1 ? 1 : 0); i <= r + 1 - (j === r - 1 ? 1 : 0); i++) to.set(x + i, ground + dy - r - 1 - j, (i + j * 2 + r) % 4 === 1 && j ? "#fffaf0" : i > r / 2 ? "#a93527" : "#e0563f");
  }
}
