import { acorn, agent, squirrel } from "./cast";
import { RAMPS, foliage, type Blob } from "./nature";
import { Raster, blend, pick, seeded, threshold, type Frame } from "./raster";

/** The library is one drawing of a fixed size; CSS shows it 2, 3 or 4 times as large. */
export const LIBRARY_SIZE = { width: 176, height: 214 };

/** From the top down. */
export const FLOORS = ["desk", "shelves", "store"] as const;
export type Floor = (typeof FLOORS)[number];

const LEFT = 34;
const RIGHT = 142;
const ROOM = 46;
/** The row under each floor's boards, and where its lamp hangs. */
const PLAN: Record<Floor, { ground: number; lamp: number }> = {
  desk: { ground: 90, lamp: 94 },
  shelves: { ground: 140, lamp: 71 },
  store: { ground: 190, lamp: 76 },
};
const SHAFT = 123;
const DESK = { x: 76, width: 38, height: 11 };
const DRAWERS = { x: 40, y: PLAN.store.ground - 41, size: 12, columns: 6, rows: 3 };

/** The floor at a row of the drawing, or null outside the rooms. */
export function floorAt(y: number): Floor | null {
  return FLOORS.find((f) => y < PLAN[f].ground && y >= PLAN[f].ground - ROOM) ?? null;
}

/** The tree cut open: acorns in drawers below, books in the middle, the lending desk on top. `lit` picks the bright floor. */
export function libraryScene(lit: () => Floor): Frame {
  const { width, height } = LIBRARY_SIZE;
  const still = paintLibrary();

  return (ctx, t) => {
    ctx.clearRect(0, 0, width, height);
    ctx.drawImage(still, 0, 0);

    const stored = 13 + (Math.trunc(t / 3) % 5);
    for (let i = 0; i < stored; i++) {
      const column = i % DRAWERS.columns;
      const row = Math.floor(i / DRAWERS.columns);
      acorn(ctx, DRAWERS.x + column * DRAWERS.size + 2, DRAWERS.y + row * DRAWERS.size + 1);
    }
    drawLift(ctx, t);

    const { desk, shelves, store } = PLAN;
    squirrel(ctx, 98 + Math.sin(t * 0.8) * 3, store.ground - 3, { running: t, flip: Math.cos(t * 0.8) < 0, load: "acorn" });
    squirrel(ctx, 101, shelves.ground - 3, { fur: "grey", load: "page", flip: true, eyesShut: t % 3 < 0.13 });
    squirrel(ctx, 86, desk.ground - 11, { fur: "cream", load: "brief", flip: true, eyesShut: (t + 1) % 3 < 0.13 });
    // The desk again, in front of the squirrel that stands behind it.
    const deskTop = desk.ground - DESK.height - 3;
    ctx.drawImage(still, DESK.x, deskTop, DESK.width, DESK.height, DESK.x, deskTop, DESK.width, DESK.height);
    agent(ctx, 44, desk.ground - 3, lit() === "desk" ? "happy" : "waiting");

    for (const floor of FLOORS) {
      const top = PLAN[floor].ground - ROOM;
      if (floor === lit()) {
        drawLamp(ctx, PLAN[floor].lamp, top);
      } else {
        ctx.fillStyle = "rgba(6,14,18,.52)";
        ctx.fillRect(LEFT, top, RIGHT - LEFT, ROOM);
      }
    }
  };
}

/** Up the shaft: an acorn goes in at the bottom, and past the shelves it is a page. */
function drawLift(ctx: CanvasRenderingContext2D, t: number): void {
  const u = (t % 9) / 9;
  const ramp = (from: number, to: number) => Math.max(0, Math.min(1, (u - from) / (to - from)));
  const risen = (ramp(0.15, 0.45) + ramp(0.6, 0.9)) / 2;
  const y = Math.trunc(PLAN.store.ground - 5 - (PLAN.store.ground - PLAN.desk.ground) * risen);
  const box = (x: number, dy: number, w: number, h: number, color: string) => {
    ctx.fillStyle = color;
    ctx.fillRect(x, y + dy, w, h);
  };
  box(SHAFT, -13, 15, 15, "#141416");
  box(SHAFT + 1, -1, 13, 2, "#8a6238");
  box(SHAFT + 1, -12, 13, 11, "#3a2618");
  if (u < 0.5) {
    acorn(ctx, SHAFT + 3, y - 11);
  } else {
    box(SHAFT + 4, -11, 7, 9, "#fffaf0");
    box(SHAFT + 4, -11, 7, 2, "#82dc28");
  }
}

function drawLamp(ctx: CanvasRenderingContext2D, x: number, top: number): void {
  ctx.fillStyle = "#fdeeb8";
  ctx.fillRect(x - 2, top + 1, 5, 3);
  ctx.fillStyle = "rgba(253,238,184,.5)";
  for (let j = 0; j < 20; j++) {
    for (let i = -j - 4; i <= j + 4; i++) {
      if (threshold(x + i, j) < 0.13 * (1 - j / 20) + 0.02) ctx.fillRect(x + i, top + 4 + j, 1, 1);
    }
  }
}

const CROWN: readonly Blob[] = [
  [34, 50, 24], [64, 38, 27], [100, 36, 29], [138, 46, 26], [22, 74, 16], [156, 70, 17], [84, 30, 23],
  [50, 62, 16], [124, 60, 16], [13, 60, 10], [163, 56, 10], [116, 30, 15], [44, 36, 13],
];

function paintLibrary(): HTMLCanvasElement {
  const { width, height } = LIBRARY_SIZE;
  const to = new Raster(width, height);
  const rect = (x: number, y: number, w: number, h: number, color: string | ((i: number, j: number) => string)) => {
    for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) to.set(x + i, y + j, typeof color === "string" ? color : color(i, j));
  };

  // A patch of grass, so the tree does not float.
  for (let y = 184; y < height; y++) {
    for (let x = 0; x < width; x++) {
      if (((x - 88) / 86) ** 2 + ((y - 198) / 14) ** 2 < 1) to.set(x, y, pick(RAMPS.near, 1.05 - (y - 184) / 26, x, y));
    }
  }
  foliage(to, CROWN, RAMPS.crown);
  paintWalls(to);

  for (const floor of FLOORS) {
    const { ground } = PLAN[floor];
    for (let y = ground - ROOM; y < ground; y++) {
      for (let x = LEFT; x < RIGHT; x++) {
        const shade = 0.62 - ((y - ground + ROOM) / ROOM) * 0.3 - (x % 12 === 0 ? 0.3 : 0);
        to.set(x, y, pick(["#2a1a12", "#3a2618", "#4c3320", "#5d4028"], shade, x, y));
      }
    }
    rect(LEFT, ground - 3, RIGHT - LEFT, 1, (i) => ((LEFT + i) % 9 ? "#a8713d" : "#574029"));
    rect(LEFT, ground - 2, RIGHT - LEFT, 1, "#8a6238");
    rect(LEFT, ground - 1, RIGHT - LEFT, 1, "#c08b4c");
  }

  // Store: a chest of drawers, one name plate each.
  for (let row = 0; row < DRAWERS.rows; row++) {
    for (let column = 0; column < DRAWERS.columns; column++) {
      const x = DRAWERS.x + column * DRAWERS.size;
      const y = DRAWERS.y + row * DRAWERS.size;
      rect(x, y, 12, 12, (i, j) => (i === 0 || j === 0 || i === 11 || j === 11 ? "#8a6238" : "#24150d"));
      rect(x + 4, y + 11, 4, 1, "#fbf5e2");
    }
  }
  // Shelves: two rows of books.
  for (let row = 0; row < 2; row++) {
    const y = PLAN.shelves.ground - 42 + row * 19;
    rect(38, y + 17, 66, 1, "#a8713d");
    rect(38, y + 18, 66, 1, "#574029");
    for (const x of [38, 70, 103]) rect(x, y, 1, 18, "#8a6238");
    paintBooks(to, 40, y + 3, 29, 14, row * 7 + 2);
    paintBooks(to, 72, y + 3, 30, 14, row * 5 + 9);
  }
  // Desk, and a window on the night.
  const { ground } = PLAN.desk;
  rect(DESK.x, ground - DESK.height - 3, DESK.width, DESK.height, (i, j) => (j < 2 ? "#c08b4c" : (DESK.x + i) % 8 < 1 ? "#574029" : "#8a6238"));
  rect(44, ground - 38, 20, 16, (i, j) =>
    i < 1 || j < 1 || i > 18 || j > 14 || i === 10 || j === 7 ? "#8a6238" : (i + j) % 9 === 0 ? "#fdeeb8" : "#123040",
  );
  // The lift: a pulley, two ropes and a hole in each floor.
  rect(SHAFT + 2, ground - 38, 1, PLAN.store.ground - ground + 35, "#1a1410");
  rect(SHAFT + 12, ground - 38, 1, PLAN.store.ground - ground + 35, "#1a1410");
  rect(SHAFT - 1, ground - 41, 17, 3, (_, j) => (j ? "#574029" : "#c08b4c"));
  for (const floor of ["desk", "shelves"] as const) rect(SHAFT, PLAN[floor].ground - 3, 15, 3, "#1a1410");
  return to.finish();
}

/** Bark on both sides, spreading into roots; the beams between the rooms are the same wood. */
function paintWalls(to: Raster): void {
  for (let y = 40; y < 202; y++) {
    const root = y > 184 ? (y - 184) * 1.1 : 0;
    const left = LEFT - 8 - root + Math.sin(y * 0.07) * 1.4;
    const right = RIGHT + 8 + root + Math.sin(y * 0.06 + 2) * 1.4;
    for (let x = Math.round(left); x <= right; x++) {
      const across = x < LEFT ? (x - left) / (LEFT - left) : x >= RIGHT ? 1 - ((x - RIGHT) / (right - RIGHT)) * 0.8 : 0.55;
      const groove = (x * 5 + (y >> 2) * 3) % 7 === 0 ? 0.2 : 0;
      to.set(x, y, pick(RAMPS.bark, 0.72 - (x >= RIGHT ? 0.3 : 0) - Math.abs(across - 0.4) * 0.4 - groove, x, y));
    }
  }
}

const SPINES = ["#82dc28", "#e0563f", "#f0a860", "#fbf5e2", "#4b9a1c", "#3f7f82", "#8fc07a", "#b9772f"];

function paintBooks(to: Raster, left: number, top: number, width: number, height: number, seed: number): void {
  const random = seeded(seed);
  let x = left;
  while (x < left + width - 2) {
    const w = 2 + Math.floor(random() * 3);
    const h = height - Math.floor(random() * 4);
    const color = SPINES[Math.floor(random() * SPINES.length)];
    if (x + w > left + width) return;
    for (let i = 0; i < w; i++) {
      for (let j = 0; j < h; j++) {
        const shade = i === w - 1 ? 3 / 8 : j < 1 ? 2 / 8 : 0;
        to.set(x + i, top + height - 1 - j, blend(color, "#1a1410", shade, x + i, j));
      }
    }
    if (w > 2) to.set(x + 1, top + height - h + 2, "#fbf5e2");
    x += w + (random() < 0.12 ? 2 : 0);
  }
}
