import { acorn, squirrel } from "./cast";
import { grass, hill, stars, twinkle, wave } from "./nature";
import { Raster, pick, seeded, type Frame, type Ramp } from "./raster";

/** Narrower than this many art pixels is a phone. */
const NARROW = 200;
/** The links' column (`WRAP`), and the least room beside it. */
const COLUMN = 240;
const LEAST_MARGIN = 6;

/** "folio", one letter to an entry. Every letter stands on the last row. */
const O = [".######.", "########", "##....##", "##....##", "##....##", "##....##", "########", ".######."];
const TALL = 12;
const LETTERS: readonly (readonly string[])[] = [
  ["..####", ".#####", ".##...", ".##...", "######", "######", ...Array<string>(6).fill(".##...")],
  O,
  Array<string>(TALL).fill("##"),
  ["##", "##", "..", "..", ...Array<string>(8).fill("##")],
  O,
];
const GAP = 2;
const WORD_WIDTH = LETTERS.reduce((sum, rows) => sum + rows[0].length + GAP, -GAP);
/** Room over the word for the squirrel, and under it for the floor. */
const HEADROOM = 26;
const FLOOR = 11;

const EARTH: Ramp = ["#0b1a18", "#0d211c", "#112c22", "#173a2a"];
const ROOT: Ramp = ["#1f2a20", "#33291f", "#574029", "#7a5732"];
/** Roots behind the links: close to the earth, so the words stay easy to read. */
const FAINT_ROOT: Ramp = ["#11261d", "#162e23", "#1c3628"];
const SOIL: Ramp = ["#141c17", "#1d1a1a", "#33291f", "#574029", "#8a6238"];
const WORD: Ramp = ["#3d7d1f", "#4b9a1c", "#82dc28", "#c4f27a"];
/** How many brightnesses of the word are painted ahead. */
const LEVELS = 10;
/** The light moves over the word in strips this wide. */
const STRIP = 2;

const SQUIRREL_WIDTH = 20;
const FEET = 11;
/** Seconds to rest at each end when nobody is pointing. */
const REST = 2.5;

export type Underground = {
  frame: Frame;
  /** Where the pointer is across the picture, in art pixels, or null when it left. */
  point: (x: number | null) => void;
};

/**
 * Under the meadow the landing page ends on: roots, buried acorns, and the name on the floor.
 * A squirrel runs along the top of the letters after the pointer, and they light up around it.
 */
export function createUnderground(w: number, h: number): Underground {
  const band = w < NARROW ? 76 : 108;
  const cell = Math.max(1, Math.floor(Math.min((w * 0.86) / WORD_WIDTH, (band - HEADROOM - FLOOR) / TALL)));
  const width = WORD_WIDTH * cell;
  const left = Math.trunc((w - width) / 2);
  const top = h - FLOOR - TALL * cell;

  const back = paintEarth(w, h, { band, beside: left });
  const floor = paintFloor(w, h);
  const word = Array.from({ length: LEVELS }, (_, i) => paintWord(cell, i / (LEVELS - 1)));
  const specks = stars(w * 0.14, 31, 0, w, h - FLOOR);
  const surface = surfaceOf(cell).map((y) => top + y);

  /** The highest letter under the squirrel's feet, so it is up before it gets there. */
  const standing = (x: number) => {
    const from = Math.max(0, Math.trunc(x - left + 5));
    return Math.min(...surface.slice(from, from + FEET));
  };

  const perches = perchesOf(cell).map(([from, to]) => [left + from - SQUIRREL_WIDTH / 2, left + to - SQUIRREL_WIDTH / 2]);
  const [first, last] = [perches[0][0], perches[perches.length - 1][1]];
  /** The nearest place to stop with both feet on a letter. */
  const perch = (to: number) =>
    perches
      .map(([from, until]) => Math.max(from, Math.min(until, to)))
      .reduce((best, at) => (Math.abs(at - to) < Math.abs(best - to) ? at : best));
  let pointer: number | null = null;
  let x = first;
  let y = standing(x);
  let flip = false;
  let rest = REST;

  const frame: Frame = (ctx, t, step) => {
    let goal = x;
    if (pointer !== null) goal = perch(pointer - SQUIRREL_WIDTH / 2);
    else if (rest > 0) {
      rest -= step;
      goal = perch(x);
    }
    else goal = flip ? first : last;

    const away = goal - x;
    const running = Math.abs(away) > 1;
    if (running) {
      x += Math.sign(away) * Math.min(Math.abs(away), (pointer === null ? 30 : 90) * step);
      flip = away < 0;
    } else if (pointer === null && rest <= 0) {
      flip = !flip;
      rest = REST;
    }
    y += (standing(x) - y) * Math.min(1, step * 16);

    ctx.drawImage(back, 0, 0);
    twinkle(ctx, specks, t, "#3a6a58");
    const middle = x + SQUIRREL_WIDTH / 2 - left;
    for (let sx = 0; sx < width; sx += STRIP) {
      const near = Math.max(0, 1 - Math.abs(sx - middle) / (width * 0.3));
      ctx.drawImage(word[Math.round(near * (LEVELS - 1))], sx, 0, STRIP, TALL * cell, left + sx, top, STRIP, TALL * cell);
    }
    ctx.drawImage(floor, 0, 0);
    squirrel(ctx, x, Math.round(y), { running: running ? t : undefined, flip, load: "acorn", eyesShut: t % 3.2 < 0.15 });
  };

  return { frame, point: (at) => { pointer = at; } };
}

function paintEarth(w: number, h: number, { band, beside }: { band: number; beside: number }): HTMLCanvasElement {
  const to = new Raster(w, h);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) to.set(x, y, pick(EARTH, 1 - (y / h) * 1.1, x, y));
  const random = seeded(12);
  const margin = Math.max(LEAST_MARGIN, Math.trunc((w - COLUMN) / 2));
  const count = w < NARROW ? 2 : 5;
  const spread = w < NARROW ? margin : Math.max(margin, 40);
  // From the inside out, so the faint ones never cross the ones in front.
  for (let i = count - 1; i >= 0; i--) {
    const across = (i / count) * spread;
    const length = h * (0.75 - (i / count) * 0.5) * (0.8 + random() * 0.3);
    root(to, { x: across, y: 0, length, width: 4 - i * 0.6, lean: 0.1 }, margin, random);
    root(to, { x: w - 1 - across, y: 0, length: length * (0.75 + random() * 0.4), width: 4 - i * 0.6, lean: -0.1 }, margin, random);
  }
  const canvas = to.finish();
  const ctx = canvas.getContext("2d");
  // Beside the name, where there is room for them.
  if (ctx && beside > 30) {
    for (const [across, up] of [[0.35, 0.86], [0.72, 0.38]]) {
      acorn(ctx, beside * across, h - band * up);
      acorn(ctx, w - beside * (1.1 - across) - 9, h - band * (up + 0.12));
    }
  }
  return canvas;
}

type Root = { x: number; y: number; length: number; width: number; lean: number };

/** A root that wanders down, thins out, and lets smaller ones go on the way. It is faint inside `margin`. */
function root(to: Raster, { x, y, length, width, lean }: Root, margin: number, random: () => number): void {
  let at = x;
  let drift = lean;
  for (let i = 0; i < length; i++) {
    drift += (random() - 0.5) * 0.35 - (drift - lean) * 0.08;
    at += drift;
    const half = Math.max(0.5, width * (1 - i / length));
    for (let k = -half; k < half; k++) {
      const [px, py] = [Math.trunc(at + k), Math.trunc(y + i)];
      const ramp = px < margin - 2 || px >= to.width - margin + 2 ? ROOT : FAINT_ROOT;
      to.set(px, py, pick(ramp, 0.6 - (k / half) * 0.35 - (i / length) * 0.4, px, py));
    }
    if (width > 1.4 && random() < 0.035) {
      const branch = { x: at, y: y + i, length: (length - i) * 0.45, width: width * 0.45, lean: random() < 0.5 ? -0.8 : 0.8 };
      root(to, branch, margin, random);
    }
  }
}

function paintFloor(w: number, h: number): HTMLCanvasElement {
  const to = new Raster(w, h);
  const line = wave(h - FLOOR - 1, 1.6, 0.045, 1, 0.8, 0.11);
  hill(to, line, SOIL, FLOOR * 1.3);
  grass(to, line, ["#3d7d3c", "#4b9a1c", "#82b83a"], 17, 0.22);
  return to.finish();
}

/** Calls `each` for every filled cell of the word. */
function cells(each: (x: number, y: number) => void): void {
  let left = 0;
  for (const rows of LETTERS) {
    rows.forEach((row, j) => {
      for (let i = 0; i < row.length; i++) if (row[i] === "#") each(left + i, TALL - rows.length + j);
    });
    left += rows[0].length + GAP;
  }
}

function paintWord(cell: number, light: number): HTMLCanvasElement {
  const to = new Raster(WORD_WIDTH * cell, TALL * cell);
  cells((cx, cy) => {
    for (let j = 0; j < cell; j++) {
      for (let i = 0; i < cell; i++) {
        const [x, y] = [cx * cell + i, cy * cell + j];
        to.set(x, y, pick(WORD, 0.12 + light * 0.8 + (1 - y / (TALL * cell)) * 0.12, x, y));
      }
    }
  });
  return to.finish();
}

/** How far down each column of the word begins. A gap is as high as the letter before it. */
function surfaceOf(cell: number): number[] {
  const tops = Array<number>(WORD_WIDTH).fill(Infinity);
  cells((x, y) => { tops[x] = Math.min(tops[x], y); });
  for (let x = 1; x < WORD_WIDTH; x++) if (tops[x] === Infinity) tops[x] = tops[x - 1];
  return tops.flatMap((y) => Array<number>(cell).fill(y * cell));
}

/** Where the middle of the squirrel can rest: over the top row of each letter, feet inside its ends. */
function perchesOf(cell: number): [from: number, to: number][] {
  let left = 0;
  return LETTERS.map((rows) => {
    const from = (left + rows[0].indexOf("#")) * cell + FEET / 2;
    const to = (left + rows[0].lastIndexOf("#") + 1) * cell - FEET / 2;
    left += rows[0].length + GAP;
    // A letter thinner than the feet: stand on its middle.
    return from <= to ? [from, to] : [(from + to) / 2, (from + to) / 2];
  });
}
