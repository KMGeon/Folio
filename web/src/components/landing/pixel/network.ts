import { acorn, squirrel } from "./cast";
import { INK, leaves, type Puff } from "./flat";
import { Raster, seeded, type Frame, type Spot } from "./raster";

/** A round room of the network: an agent's, or without an id an empty one that fills the wood. */
export type Cell = Spot & { r: number; id?: string };
type Layout = { width: number; height: number; cells: readonly Cell[] };

/** Where the rooms are, in art pixels. Wide from 1024px; stacked in two columns below that. */
export const WIDE: Layout = {
  width: 482,
  height: 300,
  cells: [
    { x: 42, y: 150, r: 42 }, { x: 244, y: 72, r: 38 }, { x: 227, y: 232, r: 44 }, { x: 440, y: 172, r: 42 },
    { id: "codex", x: 149, y: 108, r: 58 }, { id: "claude", x: 339, y: 190, r: 59 }, { id: "antigravity", x: 116, y: 226, r: 44 }, { id: "mcp", x: 384, y: 82, r: 44 },
    { x: 244, y: 150, r: 24 }, { x: 302, y: 108, r: 17 }, { x: 192, y: 180, r: 15 }, { x: 54, y: 82, r: 18 }, { x: 36, y: 232, r: 20 },
    { x: 289, y: 268, r: 14 }, { x: 424, y: 240, r: 20 }, { x: 446, y: 96, r: 18 }, { x: 206, y: 26, r: 13 }, { x: 314, y: 46, r: 14 },
  ],
};
export const NARROW: Layout = {
  width: 171,
  height: 362,
  cells: [
    { x: 44, y: 46, r: 41 }, { x: 127, y: 142, r: 41 }, { x: 44, y: 222, r: 41 }, { x: 126, y: 314, r: 41 },
    { id: "codex", x: 126, y: 58, r: 38 }, { id: "claude", x: 44, y: 134, r: 40 }, { id: "antigravity", x: 127, y: 226, r: 38 }, { id: "mcp", x: 46, y: 308, r: 38 },
  ],
};

export type Stage = "grow" | "scatter" | "formed";
/** A memory: the agent that left it, and the one that used it since. */
export type Trip = { by: string; reader: string };
/** Where a memory hangs, on the rim of the room it was left in, and the way it takes from there. */
export type Knot = Spot & { angle: number; way: readonly [Spot, Spot, Spot] };
/** From the place at 1× to the place on the canvas now. */
export type View = (spot: Spot) => Spot;

/** Seconds: an acorn falls, a tree grows and stands, its pixels fly off, and the network is there. */
const FALL = 0.35;
const GROWN = 1.5;
const SCATTER = 1.9;
const FLIGHT = 0.9;
const FORMED = 3.5;
const GROWTH_STEPS = 16;
/** Seconds for the squirrel to take a memory to its reader, and how long it stands there. */
const RUN = 1.4;
const REST = 0.5;
/** Other memories on their way at the same time. */
const OTHERS = 3;
/** How fast the camera closes in: the share of the way it covers in a second. */
const CLOSING = 8;

const RINGS = 9;
const STRANDS = ["#b0733c", "#c98d52", "#e6b877", "#8fb7a5", "#82b83a"].map(ink);
const LIT_STRANDS = ["#82dc28", "#c4f27a", "#82dc28", "#f8cf86"].map(ink);
const GROUND = { room: ink("#173f43"), empty: ink("#12343a"), lit: ink("#24563a"), grain: ink("#1f4e49"), litGrain: ink("#2f6a3f") };

/** A colour as one number, in the byte order of image data. */
function ink(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  return ((255 << 24) | (b << 16) | (g << 8) | r) >>> 0;
}

/** The pixels of one moment, written as numbers: tens of thousands of them, every frame. */
class Sheet {
  readonly image: ImageData;
  readonly data: Uint32Array;

  constructor(
    readonly width: number,
    readonly height: number,
  ) {
    this.image = new ImageData(width, height);
    this.data = new Uint32Array(this.image.data.buffer);
  }

  set(x: number, y: number, color: number): void {
    const [px, py] = [Math.floor(x), Math.floor(y)];
    if (px >= 0 && py >= 0 && px < this.width && py < this.height) this.data[py * this.width + px] = color;
  }

  /** A strand from `a` to `b`, drawn towards `c` on its way. */
  strand(a: Spot, c: Spot, b: Spot, color: number): void {
    const steps = Math.ceil(Math.hypot(c.x - a.x, c.y - a.y) + Math.hypot(b.x - c.x, b.y - c.y));
    for (let i = 0; i <= steps; i++) {
      const at = bend(a, c, b, i / steps);
      this.set(at.x, at.y, color);
    }
  }
}

function bend(a: Spot, c: Spot, b: Spot, u: number): Spot {
  const v = 1 - u;
  return { x: v * v * a.x + 2 * v * u * c.x + u * u * b.x, y: v * v * a.y + 2 * v * u * c.y + u * u * b.y };
}

const around = ({ x, y }: Spot, angle: number, r: number): Spot => ({ x: x + Math.cos(angle) * r, y: y + Math.sin(angle) * r });
const clamp = (v: number) => Math.max(0, Math.min(1, v));
const soft = (u: number) => u * u * (3 - 2 * u);

const gap = (a: Spot, b: Spot) => Math.hypot(a.x - b.x, a.y - b.y);

/** The least bent way from a knot to a room that keeps out of the other agents' rooms. */
function route(from: Spot, start: Cell, to: Cell, { width, height, cells }: Layout): Knot["way"] {
  const others = cells.filter((cell) => cell.id && cell !== to && cell !== start);
  const middle = { x: (from.x + to.x) / 2, y: (from.y + to.y) / 2 };
  const across = Math.atan2(to.y - from.y, to.x - from.x) + Math.PI / 2;
  // A little bent is best: straight, it looks like a ruler laid across the wood.
  const bends = [30, 44, 16, 58, 72, 0, 90, 110, 130, 160, 190].flatMap((by) => [by, -by]);
  const ways = bends.map((by): Knot["way"] => {
    const c = around(middle, across, by);
    return [from, c, around(to, Math.atan2(c.y - to.y, c.x - to.x), to.r)];
  });
  const free = (way: Knot["way"]) =>
    Array.from({ length: 24 }, (_, i) => bend(...way, i / 23)).every(
      (spot) => spot.x > 3 && spot.y > 3 && spot.x < width - 3 && spot.y < height - 3 && others.every((cell) => gap(cell, spot) > cell.r + 3),
    );
  return ways.find(free) ?? ways[0];
}

const APART = 0.62;

/** Hangs every memory on its room, on the side of its reader, with room between neighbours for their names. */
export function hang(layout: Layout, trips: readonly Trip[]): Knot[] {
  const room = (id: string) => layout.cells.find((cell) => cell.id === id)!;
  const angles = trips.map(({ by, reader }) => Math.atan2(room(reader).y - room(by).y, room(reader).x - room(by).x));
  for (let round = 0; round < 40; round++) {
    trips.forEach((a, i) => {
      trips.forEach((b, j) => {
        if (j <= i || a.by !== b.by) return;
        const apart = Math.atan2(Math.sin(angles[j] - angles[i]), Math.cos(angles[j] - angles[i]));
        const push = (APART - Math.abs(apart)) / 2;
        if (push <= 0) return;
        angles[i] -= Math.sign(apart || 1) * push;
        angles[j] += Math.sign(apart || 1) * push;
      });
    });
  }
  return trips.map(({ by, reader }, i) => {
    const spot = around(room(by), angles[i], room(by).r);
    return { ...spot, angle: angles[i], way: route(spot, room(by), room(reader), layout) };
  });
}

type Options = {
  clock: { at: number };
  trips: readonly Trip[];
  /** The memory on show, and how close to look at it. At 1 the whole network is in view. */
  shown: () => number;
  zoom: () => number;
  /** For visitors who asked for less motion: the camera is simply there. */
  calm: boolean;
  ready: () => boolean;
  onStage: (stage: Stage) => void;
  /** Every frame, so the words on the page can follow the picture. */
  onView: (view: View, scale: number) => void;
  onArrive: () => void;
};

/**
 * A tree of memory: an acorn grows into a tree, the tree comes apart, and its pixels settle as the
 * rooms of one network, ringed like wood, where squirrels keep carrying memories from agent to agent.
 * `clock` holds the seconds played, so a new size does not start the story again.
 */
export function networkScene(width: number, height: number, { clock, trips, shown, zoom, calm, ready, onStage, onView, onArrive }: Options): Frame {
  const layout = width >= WIDE.width ? WIDE : NARROW;
  const knots = hang(layout, trips);
  const middle = { x: layout.width / 2, y: height / 2 };
  const sheet = new Sheet(width, height);
  const ground = height - 24;
  const weave = weaver(layout, trips, knots);
  const camera = { ...middle, z: 1 };
  const view: View = ({ x, y }) => ({ x: (x - camera.x) * camera.z + width / 2, y: (y - camera.y) * camera.z + height / 2 });

  let tree: { step: number; canvas: HTMLCanvasElement } | null = null;
  const grown = (step: number) => {
    if (tree?.step !== step) tree = { step, canvas: paintTree(width, height, ground, step / GROWTH_STEPS, layout === WIDE ? 1.02 : 0.7) };
    return tree.canvas;
  };
  let flight: ReturnType<typeof flock> | null = null;
  let told: Stage | null = null;
  const foot = width / 2 - 62;
  const trip = { of: -1, since: 0, arrived: false };

  return (ctx, t, step) => {
    if (ready()) clock.at += step;
    const at = clock.at;
    const stage: Stage = at < SCATTER ? "grow" : at < FORMED ? "scatter" : "formed";
    if (stage !== told) {
      told = stage;
      onStage(stage);
    }
    ctx.clearRect(0, 0, width, height);

    if (stage === "grow") {
      Object.assign(camera, middle, { z: 1 });
      trip.of = -1;
      const size = soft(clamp((at - FALL) / (GROWN - FALL)));
      ctx.drawImage(grown(Math.round(size * GROWTH_STEPS)), 0, 0);
      if (at < FALL) acorn(ctx, Math.floor(width / 2) - 4, (ground - 8) * (at / FALL) ** 2);
      squirrel(ctx, foot, ground + 2, { eyesShut: t % 3 < 0.13, load: at > GROWN ? "acorn" : undefined });
      return;
    }
    sheet.data.fill(0);
    if (stage === "scatter") {
      if (!flight) {
        weave(sheet, view, 1, 0, null);
        flight = flock(grown(GROWTH_STEPS), sheet);
        sheet.data.fill(0);
      }
      flight(sheet, at - SCATTER);
      ctx.putImageData(sheet.image, 0, 0);
      squirrel(ctx, foot, ground + 2, { load: "acorn" });
      return;
    }

    flight = null;
    const now = shown();
    if (trip.of !== now) Object.assign(trip, { of: now, since: at, arrived: false });
    const close = calm ? 1 : 1 - Math.exp(-CLOSING * step);
    const goal = zoom() > 1 ? knots[now] : middle;
    camera.z += (zoom() - camera.z) * close;
    camera.x += (goal.x - camera.x) * close;
    camera.y += (goal.y - camera.y) * close;

    weave(sheet, view, camera.z, at - FORMED, now);
    ctx.putImageData(sheet.image, 0, 0);
    onView(view, camera.z);

    knots.forEach((knot, i) => {
      const spot = view(knot);
      if (i === now) {
        ctx.fillStyle = "#17302a";
        ctx.fillRect(Math.trunc(spot.x) - 8, Math.trunc(spot.y) - 8, 17, 17);
        ctx.fillStyle = "#f8cf86";
        ctx.fillRect(Math.trunc(spot.x) - 7, Math.trunc(spot.y) - 7, 15, 15);
      }
      acorn(ctx, spot.x - 4, spot.y - 5);
    });
    if (!calm) {
      for (let n = 0; n < OTHERS; n++) {
        const turn = at / 2 + n / OTHERS;
        const i = (Math.floor(turn) * 5 + n * 4 + 1) % knots.length;
        if (i === now) continue;
        const spot = view(bend(...knots[i].way, soft(turn % 1)));
        acorn(ctx, spot.x - 4, spot.y - 5);
      }
    }
    const u = calm ? 1 : clamp(((at - trip.since) % (RUN + REST)) / RUN);
    if (u >= 1 && !trip.arrived) onArrive();
    trip.arrived = u >= 1;
    const [start, , end] = knots[now].way;
    const spot = view(bend(...knots[now].way, soft(u)));
    squirrel(ctx, spot.x - 10, spot.y + 4, { load: u < 1 ? "acorn" : "brief", running: u < 1 ? t : undefined, flip: end.x < start.x });
  };
}

/** The clock that shows the network at once. */
export const SETTLED = FORMED;

type Root = { cell: Cell; angle: number; tip: Spot; sway: number };

/** Strands that reach out of the network like roots, each ending in a bud. */
function paintRoots({ cells, width, height }: Layout): Root[] {
  const random = seeded(21);
  const wide = width === WIDE.width;
  const count = wide ? 34 : 14;
  // The wide board leaves a margin beside the network; the narrow one is filled to its edges.
  const margin = wide ? 50 : -4;
  return Array.from({ length: count }, (_, i) => {
    const angle = (i / count) * Math.PI * 2 + random() * 0.1;
    const reach = (cell: Cell) => cell.x * Math.cos(angle) + cell.y * Math.sin(angle) + cell.r;
    const cell = cells.reduce((far, next) => (reach(next) > reach(far) ? next : far));
    const lean = angle + (random() - 0.5) * 0.9;
    const tip = around(cell, lean, cell.r + 14 + random() * 30);
    const into = (v: number, low: number, high: number) => Math.max(low, Math.min(high, v));
    return { cell, angle: lean, tip: { x: into(tip.x, -margin, width + margin), y: into(tip.y, 4, height - 5) }, sway: random() * 6 };
  });
}

/** Draws the network as the camera sees it: strands keep their width, and part as it comes closer. */
function weaver(layout: Layout, trips: readonly Trip[], knots: readonly Knot[]) {
  const { cells } = layout;
  const roots = paintRoots(layout);
  const links = cells.flatMap((a, i) => cells.slice(i + 1).filter((b) => gap(a, b) - a.r - b.r < 34).map((b) => [a, b] as const));

  return (to: Sheet, view: View, z: number, phase: number, lit: number | null) => {
    const strand = (a: Spot, c: Spot, b: Spot, color: number) => to.strand(view(a), view(c), view(b), color);
    roots.forEach(({ cell, angle, tip, sway }, n) => {
      const end = { x: tip.x + Math.sin(phase * 0.9 + sway) * 2, y: tip.y + Math.cos(phase * 0.7 + sway) * 2 };
      for (let s = 0; s < 5; s++) {
        const off = (s - 2) * 0.17;
        strand(around(cell, angle + off, cell.r - 1), around(cell, angle + off * 0.3, cell.r + 8), end, STRANDS[(n + s) % STRANDS.length]);
      }
      const bud = view(end);
      for (const [dx, dy] of [[0, 0], [1, 0], [0, 1], [1, 1]]) to.set(bud.x + dx, bud.y + dy, n % 3 ? LIT_STRANDS[1] : LIT_STRANDS[3]);
    });
    // Coming closer shows strands that were too fine to see.
    const fine = Math.max(1, Math.round(z));
    links.forEach(([a, b], n) => {
      const angle = Math.atan2(b.y - a.y, b.x - a.x);
      const middle = { x: (a.x * b.r + b.x * a.r) / (a.r + b.r), y: (a.y * b.r + b.y * a.r) / (a.r + b.r) };
      for (let k = -4 * fine; k <= 4 * fine; k++) {
        const s = k / fine;
        const off = s * 0.2 + Math.sin(phase * 0.8 + n + s) * 0.04;
        strand(around(a, angle + off, a.r - 1), around(middle, angle + Math.PI / 2, s * 1.1), around(b, angle + Math.PI - off, b.r - 1), STRANDS[(n + k + 60) % STRANDS.length]);
      }
    });
    const trip = lit === null ? null : trips[lit];
    cells.forEach((cell, n) => paintRoom(to, { ...cell, ...view(cell), r: cell.r * z }, n, phase, z, Boolean(trip && cell.id && (cell.id === trip.by || cell.id === trip.reader))));
    if (lit === null) return;
    // The way on show lies on top: it keeps out of the other agents' rooms.
    const [a, c, b] = knots[lit].way.map(view);
    for (let s = -2; s <= 2; s++) {
      const wave = s * 2 + Math.sin(phase * 1.6 + s) * 1.5;
      for (const thick of [0, 1]) to.strand({ x: a.x, y: a.y + s + thick }, { x: c.x + wave, y: c.y + wave + thick }, { x: b.x, y: b.y + s + thick }, LIT_STRANDS[(s + 4) % LIT_STRANDS.length]);
    }
  };
}

function paintRoom(to: Sheet, cell: Cell, n: number, phase: number, z: number, lit: boolean): void {
  const { x, y, r } = cell;
  if (x + r < -8 || y + r < -8 || x - r > to.width + 8 || y - r > to.height + 8) return;
  const floor = lit ? GROUND.lit : cell.id ? GROUND.room : GROUND.empty;
  for (let py = Math.max(0, Math.floor(y - r)); py <= Math.min(to.height - 1, y + r); py++) {
    const half = Math.sqrt(Math.max(0, (r - 1) ** 2 - (py - y) ** 2));
    for (let px = Math.max(0, Math.floor(x - half)); px <= Math.min(to.width - 1, x + half); px++) to.set(px, py, floor);
  }
  // Fainter rings further in, as in a cut trunk.
  for (let k = 1; k < (cell.id ? 4 : 2); k++) ring(to, cell, r * (1 - k * 0.24), n + k, phase * 0.4, z, lit ? GROUND.litGrain : GROUND.grain);
  const colors = lit ? LIT_STRANDS : STRANDS;
  const fine = Math.max(1, Math.round(z));
  for (let k = (cell.id ? RINGS : 6) * fine - 1; k >= 0; k--) ring(to, cell, r - (k / fine) * 0.8 * z, n * 3 + k * 1.3, phase, z, colors[(k + n) % colors.length]);
}

/** One strand all the way round, never quite a circle. */
function ring(to: Sheet, cell: Cell, r: number, seed: number, phase: number, z: number, color: number): void {
  const steps = Math.ceil(r * 6.6);
  for (let i = 0; i < steps; i++) {
    const a = (i / steps) * Math.PI * 2;
    const off = (Math.sin(a * 3 + seed + phase * 0.7) * 1.5 + Math.sin(a * 5 - seed * 1.7 - phase * 0.5) * 0.9) * z;
    to.set(cell.x + Math.cos(a) * (r + off), cell.y + Math.sin(a) * (r + off), color);
  }
}

/** Every pixel of the tree finds a place in the network. The top of the tree leaves first. */
function flock(tree: HTMLCanvasElement, network: Sheet): (to: Sheet, seconds: number) => void {
  const { width, height } = network;
  const pixels = (data: Uint32Array) => {
    const found: number[] = [];
    data.forEach((color, i) => {
      if (color) found.push(i);
    });
    return found;
  };
  const before = new Uint32Array(tree.getContext("2d")!.getImageData(0, 0, width, height).data.buffer);
  const after = network.data.slice();
  const [starts, ends] = [pixels(before), pixels(after)];
  const count = Math.max(starts.length, ends.length);
  const random = seeded(7);
  const wild = Float32Array.from({ length: count * 3 }, () => random());

  return (to, seconds) => {
    for (let n = 0; n < count; n++) {
      const a = starts[Math.floor((n * starts.length) / count)];
      const b = ends[Math.floor((n * ends.length) / count)];
      const [ax, ay] = [a % width, Math.floor(a / width)];
      const u = clamp((seconds - (ay / height) * 0.45 - wild[n * 3] * 0.2) / FLIGHT);
      const go = soft(u);
      const loose = Math.sin(u * Math.PI);
      const x = ax + ((b % width) - ax) * go + loose * ((wild[n * 3 + 1] - 0.5) * 90 + Math.sin(u * 5 + ay * 0.05) * 12);
      const y = ay + (Math.floor(b / width) - ay) * go + loose * ((wild[n * 3 + 2] - 0.5) * 70 - 14);
      to.set(x, y, u < 0.6 ? before[a] : after[b]);
    }
  };
}

/** Puffs of leaves on a trunk of length 1, from the back to the front. */
const CROWN: readonly Puff[] = [
  [-84, -128, 27], [90, -124, 26], [-62, -152, 33], [70, -148, 32], [-28, -172, 35], [44, -168, 35], [8, -180, 37], [-46, -130, 30], [44, -128, 30], [0, -138, 36],
];

/** The tree in flat colours, `grown` from 0 (bare ground) to 1. */
function paintTree(width: number, height: number, ground: number, grown: number, size: number): HTMLCanvasElement {
  const to = new Raster(width, height);
  const middle = Math.floor(width / 2);
  const reach = Math.min(width * 0.44, 190);
  for (let x = Math.floor(middle - reach); x <= middle + reach; x++) {
    const edge = ((x - middle) / reach) ** 2;
    const depth = Math.floor(15 * Math.sqrt(1 - Math.min(1, edge)));
    for (let j = 0; j < depth; j++) to.set(x, ground + j - 1, j === depth - 1 ? "#2f7a2c" : j < 5 ? "#8bd63a" : "#58a728");
    if (x % 17 === 3) for (const [dx, dy] of [[0, 1], [0, 2], [2, 1], [2, 2], [2, 3]]) to.set(x + dx, ground - dy, "#58a728");
  }
  if (grown <= 0) return to.finish();
  const s = size * (0.12 + grown * 0.88);
  const tall = Math.round(128 * s);
  for (let j = 0; j < tall; j++) {
    const u = 1 - j / tall;
    const half = Math.max(1, s * (9 + u * 5 + (u > 0.84 ? ((u - 0.84) / 0.16) ** 2 * 16 : 0)));
    const [left, right] = [Math.round(middle - half), Math.round(middle + half)];
    for (let x = left; x <= right; x++) {
      const groove = (x * 7 + (j >> 3) * 5) % 13 === 0;
      to.set(x, ground - j, x === left || x === right ? INK : x < left + 3 ? "#d9a05f" : x > right - half * 0.5 || groove ? "#8a5529" : "#b0733c");
    }
  }
  const crown = CROWN.map(([x, y, r]): Puff => [middle + x * s, ground + y * s, Math.max(2, r * s * (0.55 + grown * 0.45))]);
  leaves(to, crown, ["#c4f27a", "#8bd63a", "#58a728"], "#1f4a26");
  return to.finish();
}
