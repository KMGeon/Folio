import { acorn, leaf, squirrel, type Fur, type LeafColor } from "./cast";
import { RAMPS, foliage, grass, hill, pines, sky, stars, sun, twinkle, wave, type Blob } from "./nature";
import { Raster, pick, seeded, threshold, type Frame, type Line } from "./raster";

/** Narrower than this many art pixels is a phone. */
const NARROW = 200;
/** Rows drawn below the picture's edge, so a hill that swells leaves no gap under it. */
const SPARE = 24;
const GRAVITY = 140;
/** With nothing on the ground, the tree drops an acorn of its own this often (seconds). */
const DROP_EVERY = 5;
const MOST_ACORNS = 14;

type Point = { x: number; y: number };
type Acorn = Point & { speed: number; state: "falling" | "lying" | "carried"; taker?: Keeper };
type Keeper = { x: number; fur: Fur; home: number; flip: boolean; job?: Acorn; inside: number };
/** A hill, and how far it swells under the pointer: how high, and how wide. */
type Layer = { canvas: HTMLCanvasElement; swell: number; reach: number; ripple: number };

export type Forest = {
  frame: Frame;
  /** The pointer, in art pixels, or null when it left. */
  point: (at: Point | null) => void;
  /** Drops an acorn from here. A squirrel will come for it. */
  drop: (at: Point) => void;
};

/**
 * Evening in front of the library tree. The hills swell under the pointer, leaves drift away
 * from it, and squirrels carry every fallen acorn through the door: `onStored` hears each one.
 */
export function createForest(w: number, h: number, onStored: () => void): Forest {
  const narrow = w < NARROW;
  const horizon = h * 0.86;
  const near = wave(horizon, h * 0.012, 0.012, 0.6, 1.2, 0.05, 1);
  const trunkX = Math.trunc(w * (narrow ? 0.8 : 0.79));
  const foot = Math.trunc(near(trunkX)) + 4;
  const size = narrow ? h * 0.165 : Math.min(h * 0.36, w * 0.2);
  const door = narrow ? 6 : 8;

  const backdrop = paintSky(w, h, horizon, narrow);
  const layers = paintHills(w, h, near);
  const tree = paintLibrary(w, h, { x: trunkX, foot, size, door, half: narrow ? 11 : 17, windows: !narrow });
  // Below the menu and clear of the headline: a star between letters reads as a dot in the text.
  const night = stars(w * 0.16, 9, 0, w, h * 0.36).filter(({ x, y }) => y > 19 && (narrow ? y < 26 : x < w * 0.07 || x > w * 0.52));

  const random = seeded(21);
  const colors: readonly LeafColor[] = ["green", "green", "gold", "red"];
  const leaves = Array.from({ length: narrow ? 9 : 18 }, () => ({
    x: trunkX + (random() - 0.5) * size * 2.1,
    top: foot - size * (0.8 + random() * 0.5),
    speed: 5 + random() * 5,
    phase: random() * 60,
    color: colors[Math.floor(random() * colors.length)],
    pushed: { x: 0, y: 0 },
  }));

  const doorstep = trunkX - door;
  const keeper = (fur: Fur, away: number): Keeper => ({ x: doorstep - away, home: doorstep - away, fur, flip: false, inside: 0 });
  const keepers = narrow ? [keeper("brown", 26)] : [keeper("brown", 34), keeper("grey", 74)];
  let acorns: Acorn[] = [];
  let untilDrop = 2;

  let pointer: Point | null = null;
  /** Where the swell is (it trails the pointer) and how strong, 0 to 1. */
  let swellX = w / 2;
  let stir = 0;

  /** The ground stays level at the tree, so its roots never float. */
  const levelAtTree = (x: number) => Math.min(1, Math.abs(x - trunkX) / 40);
  const swellAt = (x: number, layer: Layer) => stir * layer.swell * Math.exp(-(((x - swellX) / layer.reach) ** 2));
  const front = layers[layers.length - 1];
  const groundAt = (x: number) => Math.round(near(x) - swellAt(x, front) * levelAtTree(x));

  function point(at: Point | null) {
    pointer = at;
    if (at) stir = Math.min(1, stir + 0.12);
  }

  function drop({ x, y }: Point) {
    if (acorns.length >= MOST_ACORNS) return;
    // Never on the doorstep, where a squirrel could not walk up to it.
    const clear = Math.max(12, Math.min(doorstep - 14, x));
    acorns.push({ x: clear, y: Math.min(y, near(clear) - 10), speed: 0, state: "falling" });
  }

  function moveAcorn(a: Acorn, step: number) {
    const rest = groundAt(a.x) - 6;
    if (a.state === "lying") a.y = rest;
    if (a.state !== "falling") return;
    a.speed += GRAVITY * step;
    a.y += a.speed * step;
    if (a.y <= rest) return;
    a.y = rest;
    if (a.speed > 30) a.speed *= -0.35;
    else a.state = "lying";
  }

  /** Walks one squirrel: to its acorn, to the door with it, or home. Returns whether it is running. */
  function moveKeeper(k: Keeper, step: number): boolean {
    if (!k.job) {
      const [next] = acorns
        .filter((a) => a.state === "lying" && !a.taker)
        .sort((a, b) => Math.abs(a.x - k.x) - Math.abs(b.x - k.x));
      if (next) {
        next.taker = k;
        k.job = next;
      }
    }
    const goal = !k.job ? k.home : k.job.state === "carried" ? trunkX - 10 : k.job.x - 10;
    const left = goal - k.x;
    if (Math.abs(left) > 1.5) {
      k.x += Math.sign(left) * Math.min(Math.abs(left), (k.job ? 46 : 26) * step);
      k.flip = left < 0;
      return true;
    }
    if (k.job?.state === "lying") k.job.state = "carried";
    else if (k.job) {
      acorns = acorns.filter((a) => a !== k.job);
      k.job = undefined;
      k.inside = 0.9;
      onStored();
    } else if (pointer) k.flip = pointer.x < k.x + 10;
    return false;
  }

  const frame: Frame = (ctx, t, step) => {
    if (pointer) swellX += (pointer.x - swellX) * 0.16;
    stir = Math.max(pointer ? 0.35 : 0, stir - 0.35 * step);

    ctx.drawImage(backdrop, 0, 0);
    twinkle(ctx, night, t, "#8fb7a5");
    layers.forEach((layer, i) => {
      for (let x = 0; x < w; x++) {
        const ripple = Math.sin(x * 0.05 + t * (0.5 + i * 0.2)) * layer.ripple * stir;
        const up = (swellAt(x, layer) + ripple) * (layer === front ? levelAtTree(x) : 1);
        ctx.drawImage(layer.canvas, x, 0, 1, h + SPARE, x, -Math.round(up), 1, h + SPARE);
      }
    });
    ctx.drawImage(tree, 0, 0);
    lightDoor(ctx, trunkX, foot, door, keepers.some((k) => k.inside > 0));

    for (const l of leaves) {
      const fallen = ((t + l.phase) * l.speed) % (foot - l.top);
      const x = l.x - fallen * 0.55 + Math.sin(t * 1.1 + l.phase) * 4;
      const y = l.top + fallen;
      if (pointer) {
        const dx = x + l.pushed.x - pointer.x;
        const dy = y + l.pushed.y - pointer.y;
        const away = Math.hypot(dx, dy);
        if (away < 26) {
          l.pushed.x += (dx / (away + 1)) * 96 * step;
          l.pushed.y += (dy / (away + 1)) * 66 * step;
        }
      }
      l.pushed.x *= 0.94;
      l.pushed.y *= 0.94;
      leaf(ctx, x + l.pushed.x, y + l.pushed.y, t * 2.2 + l.phase, l.color);
    }

    untilDrop -= step;
    if (untilDrop < 0 && acorns.length < 2) {
      untilDrop = DROP_EVERY;
      drop({ x: trunkX - size * (0.55 + Math.random() * 0.5), y: foot - size * 1.1 });
    }
    for (const a of acorns) {
      moveAcorn(a, step);
      if (a.state !== "carried") acorn(ctx, a.x - 4, a.y - 2);
    }
    keepers.forEach((k, i) => {
      if (k.inside > 0) {
        k.inside -= step;
        if (k.inside <= 0) k.x = trunkX - 12;
        return;
      }
      const running = moveKeeper(k, step);
      if (k.inside > 0) return;
      squirrel(ctx, k.x, groundAt(k.x + 10) + 1, {
        fur: k.fur,
        running: running ? t : undefined,
        flip: k.flip,
        load: k.job?.state === "carried" ? "acorn" : undefined,
        eyesShut: (t + i) % 3 < 0.13,
      });
    });
  };

  return { frame, point, drop };
}

function paintSky(w: number, h: number, horizon: number, narrow: boolean): HTMLCanvasElement {
  const to = new Raster(w, h);
  sky(to, RAMPS.dusk, horizon);
  sun(to, {
    x: Math.trunc(w * (narrow ? 0.2 : 0.36)), y: Math.trunc(h * 0.72), radius: Math.trunc(Math.max(9, h * 0.075)),
    core: "#fdeeb8", glow: "#f8cf86",
  });
  return to.finish();
}

function paintHills(w: number, h: number, near: Line): Layer[] {
  const layer = (paint: (to: Raster) => void, swell: number, reach: number, ripple: number): Layer => {
    const to = new Raster(w, h + SPARE);
    paint(to);
    return { canvas: to.finish(), swell, reach, ripple };
  };
  const mid = wave(h * 0.79, h * 0.03, 0.022, 3.4, h * 0.01, 0.07);
  return [
    layer((to) => hill(to, wave(h * 0.72, h * 0.04, 0.018, 1, h * 0.014, 0.06, 2), RAMPS.far, h * 0.14), 16, 58, 0.9),
    layer((to) => {
      hill(to, mid, RAMPS.mid, h * 0.16);
      pines(to, { line: mid, count: w / 8, seed: 5, min: 7, spread: 14, ramp: RAMPS.mid.slice(0, 4) });
    }, 12, 46, 0.9),
    layer((to) => {
      hill(to, near, RAMPS.near, h * 0.15);
      grass(to, near, ["#3d7d3c", "#82b83a", "#24563a"], 3, 0.7);
    }, 6, 30, 0),
  ];
}

/** The library's crown, in trunk lengths from the foot: wider than an ordinary tree's. */
const CROWN: readonly Blob[] = [
  [-0.78, 1.16, 0.36], [0.8, 1.1, 0.36], [-0.42, 1, 0.26], [0.46, 0.98, 0.26], [0, 1.5, 0.54], [-0.5, 1.44, 0.42],
  [0.54, 1.42, 0.44], [0.2, 1.74, 0.3], [1.02, 1.28, 0.24], [-1.02, 1.26, 0.24], [-1.14, 1.1, 0.14], [-0.76, 1.62, 0.18],
  [-0.24, 1.82, 0.2], [0.5, 1.88, 0.17], [0.88, 1.58, 0.19], [-0.36, 1.24, 0.2], [0.22, 1.28, 0.2], [0.66, 1.2, 0.18],
];

/** The tree with a door in its trunk and lit windows. */
export function paintLibrary(
  w: number,
  h: number,
  { x: cx, foot, size, door, half, windows }: { x: number; foot: number; size: number; door: number; half: number; windows: boolean },
): HTMLCanvasElement {
  const to = new Raster(w, h);
  const top = foot - size * 1.1;
  for (let y = Math.trunc(top); y <= foot; y++) {
    const u = (y - top) / (size * 1.1);
    const reach = half * (0.86 + u * 0.2) + (u > 0.86 ? (u - 0.86) * half * 4 : 0);
    for (let x = Math.round(cx - reach); x <= cx + reach; x++) {
      const groove = (x * 5 + (y >> 2) * 3) % 7 === 0 ? 0.24 : 0;
      to.set(x, y, pick(RAMPS.bark, 0.78 - ((x - cx) / reach) * 0.42 - groove, x, y));
    }
  }
  foliage(to, CROWN.map(([dx, dy, r]): Blob => [cx + dx * size, foot - dy * size, r * size]), RAMPS.crown);

  // The door: a round arch in a dark frame.
  const spring = -door * 0.8;
  for (let j = -Math.trunc(door * 1.7); j <= 0; j++) {
    for (let i = -door; i <= door; i++) {
      if (j <= spring && Math.hypot(i, j - spring) > door) continue;
      const frame = Math.abs(i) > door - 2 || (j < spring && Math.hypot(i, j - spring) > door - 2);
      to.set(cx + i, foot - 2 + j, frame ? "#3b2716" : "#1a0f0a");
    }
  }
  if (windows) {
    for (const [dx, up, r] of [[-7, 0.52, 3], [7, 0.62, 3], [-size * 0.52, 1.3, 4], [size * 0.46, 1.42, 4], [2, 1.7, 4]]) {
      roundWindow(to, Math.trunc(cx + dx), Math.trunc(foot - size * up), r);
    }
  }
  return to.finish();
}

function roundWindow(to: Raster, cx: number, cy: number, r: number): void {
  for (let j = -r - 1; j <= r + 1; j++) {
    for (let i = -r - 1; i <= r + 1; i++) {
      const d = Math.hypot(i, j);
      if (d > r + 1) continue;
      const pane = i === 0 || j === 0 ? "#8a5a2c" : threshold(i + 9, j + 9) > 0.5 ? "#fdeeb8" : "#f8cf86";
      to.set(cx + i, cy + j, d > r - 0.2 ? "#3b2716" : pane);
    }
  }
}

/** Light inside the door, brighter while somebody is in. */
function lightDoor(ctx: CanvasRenderingContext2D, x: number, foot: number, door: number, busy: boolean): void {
  ctx.fillStyle = busy ? "#f8cf86" : "#6b431f";
  for (let i = -door + 3; i <= door - 3; i++) {
    for (let j = 0; j < door; j++) {
      if (threshold(i + 20, j + 20) > (busy ? 0.25 : 0.72)) ctx.fillRect(x + i, foot - 3 - j, 1, 1);
    }
  }
}
