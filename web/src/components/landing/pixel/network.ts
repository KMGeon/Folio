import { burst, IMPACT } from "./burst";
import { acorn, squirrel } from "./cast";
import { flutter } from "./paper";
import { seeded, type Frame, type Spot } from "./raster";
import { bend, ink, Sheet, smooth, soft } from "./sheet";

/** A round room of the network: an agent's, or without an id an empty one that fills the wood. */
export type Cell = Spot & { r: number; id?: string };
type Layout = { width: number; height: number; cells: readonly Cell[] };

/** Where the rooms are, in art pixels. Wide from 1024px; stacked in two columns below that, low enough for a phone to show all eight at once. */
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
  width: 152,
  height: 304,
  cells: [
    { x: 39, y: 39, r: 30 }, { x: 113, y: 119, r: 30 }, { x: 39, y: 187, r: 30 }, { x: 113, y: 263, r: 30 },
    { id: "codex", x: 113, y: 48, r: 30 }, { id: "claude", x: 39, y: 113, r: 31 }, { id: "antigravity", x: 113, y: 190, r: 30 }, { id: "mcp", x: 39, y: 259, r: 30 },
  ],
};

export type Stage = "grow" | "scatter" | "reveal" | "formed";
/** A memory: the agent that left it, and the one that used it since. */
export type Trip = { by: string; reader: string };
/** Where a memory hangs, on the rim of the room it was left in, and the way it takes from there. */
export type Knot = Spot & { angle: number; way: readonly [Spot, Spot, Spot] };
/** From the place at 1× to the place on the canvas now. */
export type View = (spot: Spot) => Spot;

const LIGHT = ink("#fffdeb");
/** Other memories on their way at the same time. */
const OTHERS = 3;
/** How fast the camera closes in: the share of the way it covers in a second. */
const CLOSING = 8;

const RINGS = 9;
const STRANDS = ["#b0733c", "#c98d52", "#e6b877", "#8fb7a5", "#82b83a"].map(ink);
const LIT_STRANDS = ["#82dc28", "#c4f27a", "#82dc28", "#f8cf86"].map(ink);
const GROUND = { room: ink("#173f43"), empty: ink("#12343a"), lit: ink("#24563a"), grain: ink("#1f4e49"), litGrain: ink("#2f6a3f") };

const around = ({ x, y }: Spot, angle: number, r: number): Spot => ({ x: x + Math.cos(angle) * r, y: y + Math.sin(angle) * r });
const gap = (a: Spot, b: Spot) => Math.hypot(a.x - b.x, a.y - b.y);

/** The least bent way from a knot to a room that keeps out of the other agents' rooms. */
function route(from: Spot, start: Cell, to: Cell, { width, height, cells }: Layout): Knot["way"] {
  const others = cells.filter((cell, i) => (cell.id || i < 4) && cell !== to && cell !== start);
  const middle = { x: (from.x + to.x) / 2, y: (from.y + to.y) / 2 };
  const across = Math.atan2(to.y - from.y, to.x - from.x) + Math.PI / 2;
  // A little bent is best: straight, it looks like a ruler laid across the wood.
  const bends = [30, 44, 16, 58, 72, 0, 90, 110, 130, 160, 190].flatMap((by) => [by, -by]);
  const ways = bends.map((by): Knot["way"] => {
    const c = around(middle, across, by);
    return [from, c, around(to, Math.atan2(c.y - to.y, c.x - to.x), to.r)];
  });
  const free = (way: Knot["way"], margin: number) =>
    Array.from({ length: 24 }, (_, i) => bend(...way, i / 23)).every(
      (spot) => spot.x > 3 && spot.y > 3 && spot.x < width - 3 && spot.y < height - 3 && others.every((cell) => gap(cell, spot) > cell.r + margin),
    );
  // In the narrow layout the path may skim the outer rings, but avoid the labels.
  for (const margin of [3, -4, -10, -14]) {
    const way = ways.find((way) => free(way, margin));
    if (way) return way;
  }
  return ways[0];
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
  calm: () => boolean;
  ready: () => boolean;
  onStage: (stage: Stage) => void;
  /** Every frame, so the words on the page can follow the picture. */
  onView: (view: View, scale: number, cells: readonly Cell[]) => void;
  onArrive: () => void;
};

/** The intro and the interactive view share the same projected rings. Seconds below are
 * animation time. Changing SPEED also changes the squirrel and the interval between turns. */
export const SPEED = 1.2;
export const SETTLED = 6;
export const TURN_MS = Math.round(4000 / SPEED);

export function stageAt(at: number): Stage {
  return at < IMPACT ? "grow" : at < 4.35 ? "scatter" : at < SETTLED ? "reveal" : "formed";
}

export function networkScene(width: number, height: number, { clock, trips, shown, zoom, calm, ready, onStage, onView, onArrive }: Options): Frame {
  const layout = height === WIDE.height ? WIDE : NARROW;
  const knots = hang(layout, trips);
  const middle = { x: layout.width / 2, y: height / 2 };
  const sheet = new Sheet(width, height);
  const cells = layout.cells.map((cell) => ({ ...cell }));
  const weave = weaver({ ...layout, cells }, trips, knots);
  const camera = { ...middle, z: 1 };
  const view: View = ({ x, y }) => ({ x: (x - camera.x) * camera.z + width / 2, y: (y - camera.y) * camera.z + height / 2 });
  let intro: ReturnType<typeof burst> | null = null;
  let told: Stage | null = null;
  const trip = { of: -1, since: 0, arrived: false };

  return (ctx, _seconds, step) => {
    if (calm()) clock.at = SETTLED;
    else if (ready()) clock.at += step * SPEED;
    const at = clock.at;
    const stage = stageAt(at);
    if (stage !== told) {
      told = stage;
      onStage(stage);
    }
    // The initial sizing pass runs even when the board is several screens below the fold.
    if (!at && !step) return;
    const now = shown();
    sheet.data.fill(0);
    if (at < 4.82) {
      if (!intro) {
        Object.assign(camera, middle, { z: 1 });
        trip.of = -1;
        cells.forEach((cell, i) => Object.assign(cell, layout.cells[i]));
        const target = new Sheet(width, height);
        weave(target, view, 1, 0, now);
        const rooms = cells.filter((cell) => cell.id).map((cell) => ({ ...view(cell), r: cell.r }));
        intro = burst(target, rooms, new Set(Object.values(GROUND)));
      }
      intro(ctx, sheet, at, view(knots[now]));
      if (stage === "reveal") onView(view, 1, cells);
      return;
    }

    intro = null;
    if (trip.of !== now) Object.assign(trip, { of: now, since: Math.max(SETTLED, at), arrived: false });
    const close = calm() ? 1 : 1 - Math.exp(-CLOSING * step);
    const goal = zoom() > 1 ? knots[now] : middle;
    camera.z += (zoom() - camera.z) * close;
    camera.x += (goal.x - camera.x) * close;
    camera.y += (goal.y - camera.y) * close;

    const elapsed = Math.max(0, at - SETTLED);
    const phase = elapsed * Math.PI / 4;
    // Keep the four agent rooms fixed. Orbit the smaller rooms around their rest positions.
    cells.forEach((cell, i) => {
      if (cell.id) return;
      const origin = layout.cells[i];
      const angle = i * 1.7;
      const radius = layout === WIDE ? Math.min(origin.r * 0.13, 3.7) : 1;
      const dy = Math.sin(phase + angle) - Math.sin(angle);
      const perspective = 820 / (820 - radius * 1.6 * dy);
      cell.x = middle.x + (origin.x - middle.x + radius * (Math.cos(phase + angle) - Math.cos(angle))) * perspective;
      cell.y = middle.y + (origin.y - middle.y + radius * 0.55 * dy) * perspective;
      cell.r = origin.r * perspective;
    });
    weave(sheet, view, camera.z, phase, now);
    const path = (u: number) => view(bend(...knots[now].way, u));
    if (!calm()) {
      for (let n = 0; n < 3; n++) {
        const f = (elapsed / 4 + n / 3) % 1;
        for (let j = 0; j < 10; j++) {
          const p = path(Math.max(0, f - j / 210));
          sheet.set(p.x, p.y, j < 3 ? LIGHT : j < 6 ? LIT_STRANDS[3] : LIT_STRANDS[1]);
        }
        const p = path(f);
        for (let j = -2; j <= 2; j++) {
          sheet.set(p.x, p.y + j, LIGHT);
          sheet.set(p.x + j, p.y, LIGHT);
        }
      }
      flutter(sheet, elapsed, path);
    }
    ctx.putImageData(sheet.image, 0, 0);
    onView(view, camera.z, cells);
    knots.forEach((knot) => {
      const spot = view(knot);
      acorn(ctx, spot.x - 4, spot.y - 5);
    });
    if (!calm()) {
      for (let n = 0; n < OTHERS; n++) {
        const turn = elapsed / 2 + n / OTHERS;
        const i = (Math.floor(turn) * 5 + n * 4 + 1) % knots.length;
        if (i === now) continue;
        const spot = view(bend(...knots[i].way, soft(turn % 1)));
        acorn(ctx, spot.x - 4, spot.y - 5);
      }
    }
    const u = calm() ? 1 : smooth(0.14, 3.2, Math.max(0, at - trip.since) % 4);
    if (u >= 1 && !trip.arrived && !calm()) onArrive();
    trip.arrived = u >= 1;
    const [start, , end] = knots[now].way;
    const spot = path(u);
    const flip = end.x < start.x;
    const running = u > 0 && u < 1;
    const hop = running ? Math.floor(2 * Math.abs(Math.sin(elapsed * Math.PI * 2))) : 0;
    const inset = (flip ? 4 : -4) * smooth(0.82, 1, u);
    squirrel(ctx, spot.x - 10 + inset, spot.y + 3 - hop, { load: u < 1 ? "acorn" : "brief", running: running ? elapsed : undefined, flip, eyesShut: elapsed % 3 > 2.9 });
  };
}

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
