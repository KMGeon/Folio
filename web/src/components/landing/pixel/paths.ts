import { acorn, squirrel } from "./cast";
import { RAMPS } from "./nature";
import { Raster, pick, seeded, threshold, type Spot } from "./raster";

type Ctx = CanvasRenderingContext2D;

/** One end of a path, and whether it is lit. */
export type PathEnd = Spot & { lit: boolean };
export type Paths = {
  width: number;
  height: number;
  /** Where the notes leave, where the agents receive, and the stump between them. */
  from: readonly PathEnd[];
  to: readonly PathEnd[];
  center: Spot;
  /** Phones stack the board: the paths run down instead of across. */
  down: boolean;
  pointer: Spot | null;
};

const STUMP = 60;
const STRANDS = 4;
const LIT = ["#c4f27a", "#82dc28", "#82dc28", "#f8cf86"];
const DIM = ["#3a6a58", "#2f5a4f", "#35624f", "#2f5a4f"];
/** Seconds for an acorn to come in and a page to go out. */
const ROUND = 2.4;

const random = seeded(3);
const SPREAD = Array.from({ length: 40 }, () => random() - 0.5);
let stump: HTMLCanvasElement | undefined;

/** Follows the S-shaped way from `a` to `b`; `u` runs 0 to 1. */
function along(a: Spot, b: Spot, down: boolean, u: number): Spot {
  const eased = u * u * (3 - 2 * u);
  const [ux, uy] = down ? [eased, u] : [u, eased];
  return { x: a.x + (b.x - a.x) * ux, y: a.y + (b.y - a.y) * uy };
}

/** Notes come in as acorns on the lit paths, and leave as pages to the agents that use them. */
export function drawPaths(ctx: Ctx, t: number, { width, height, from, to, center, down, pointer }: Paths): void {
  ctx.clearRect(0, 0, width, height);
  drawGrid(ctx, width, height, pointer);

  const strand = (a: Spot, b: Spot, lit: boolean, index: number) => {
    const length = Math.hypot(b.x - a.x, b.y - a.y);
    for (let s = 0; s < STRANDS; s++) {
      ctx.fillStyle = (lit ? LIT : DIM)[s];
      for (let i = 0; i <= length; i += lit ? 1 : 2) {
        const u = i / length;
        const at = along(a, b, down, u);
        const belly = Math.sin(u * Math.PI) * 9;
        const off = belly * (SPREAD[(index * STRANDS + s) % SPREAD.length] + Math.sin(u * 5 + t * 0.8 + s + index) * 0.14);
        const near = pointer ? 30 - Math.hypot(at.x - pointer.x, at.y - pointer.y) : 0;
        const bend = pointer && near > 0 ? near * 0.22 * (at.y < pointer.y ? -1 : 1) : 0;
        ctx.fillRect(Math.trunc(at.x + (down ? off : 0)), Math.trunc(at.y + (down ? 0 : off) + bend), 1, 1);
      }
    }
  };
  from.forEach((end, i) => strand(end, center, end.lit, i));
  to.forEach((end, i) => strand(center, end, end.lit, from.length + i));

  stump ??= paintStump();
  ctx.drawImage(stump, Math.trunc(center.x - STUMP), Math.trunc(center.y - STUMP));

  const u = (t % ROUND) / ROUND;
  if (u < 0.5) {
    for (const end of from) {
      if (!end.lit) continue;
      const at = along(end, center, down, u * 2);
      acorn(ctx, at.x - 4, at.y - 5);
    }
  }
  ctx.save();
  ctx.imageSmoothingEnabled = false;
  ctx.translate(Math.trunc(center.x), Math.trunc(center.y));
  ctx.scale(2, 2);
  squirrel(ctx, -12, 9, { load: u < 0.45 ? "acorn" : u < 0.6 ? "brief" : undefined, eyesShut: t % 3 < 0.13 });
  ctx.restore();
  if (u >= 0.5) {
    for (const end of to) if (end.lit) drawPage(ctx, along(center, end, down, u * 2 - 1));
  }
}

function drawGrid(ctx: Ctx, width: number, height: number, pointer: Spot | null): void {
  for (let y = 6; y < height; y += 12) {
    for (let x = 6; x < width; x += 12) {
      const d = pointer ? Math.hypot(x - pointer.x, y - pointer.y) : Infinity;
      const size = d < 34 ? 2 : 1;
      ctx.fillStyle = d < 34 ? "#82dc28" : d < 60 ? "#4b8a4a" : "#234a44";
      ctx.fillRect(x, y, size, size);
    }
  }
}

function drawPage(ctx: Ctx, { x, y }: Spot): void {
  const box = (dx: number, dy: number, w: number, h: number, color: string) => {
    ctx.fillStyle = color;
    ctx.fillRect(Math.trunc(x) + dx, Math.trunc(y) + dy, w, h);
  };
  box(-5, -6, 11, 12, "#141416");
  box(-4, -5, 9, 10, "#fffaf0");
  box(-4, -5, 9, 2, "#82dc28");
  box(-3, -1, 6, 1, "#b8a677");
  box(-3, 2, 5, 1, "#b8a677");
}

/** The memory tree from above: a ring for every year it has remembered. */
function paintStump(): HTMLCanvasElement {
  const to = new Raster(STUMP * 2, STUMP * 2);
  for (let y = 0; y < STUMP * 2; y++) {
    for (let x = 0; x < STUMP * 2; x++) {
      const angle = Math.atan2(y - STUMP, x - STUMP);
      const d = Math.hypot(x - STUMP, y - STUMP) + Math.sin(angle * 3) * 1.6 + Math.sin(angle * 7 + 1) * 0.8;
      if (d < 51) {
        const wood = pick(["#c08b4c", "#d9a766", "#e8c48a"], 0.75 - d / 90 + (STUMP - y) / 260, x, y);
        to.set(x, y, d % 7 < 1.4 ? "#a8713d" : wood);
      } else if (d < 56) {
        to.set(x, y, pick(RAMPS.bark, 0.35 + (angle > -2.6 && angle < 0.4 ? 0.3 : 0), x, y));
      } else if (d < 74 && (74 - d) / 40 > threshold(x, y)) {
        to.set(x, y, "#2b5a3c");
      }
    }
  }
  return to.finish();
}
