import { acorn, agent, leaf, squirrel } from "./cast";
import { RAMPS, grass, hill, pines, stars, sun, tree, twinkle, wave } from "./nature";
import { Raster, pick, type Frame, type Line, type Scene } from "./raster";

/** Narrower than this many art pixels is a phone. */
const NARROW = 200;
/** The row feet stand on under a 20-pixel figure at `x`. */
export const footing = (line: Line) => (x: number) => Math.trunc(line(x + 10)) + 1;
const blink = (t: number, offset = 0) => (t + offset) % 3.2 < 0.15;
/** 0→1→0 over `period` seconds, and whether it is on the way out. */
function roundTrip(t: number, period: number): { at: number; out: boolean } {
  const u = (t % period) / period;
  return u < 0.5 ? { at: u * 2, out: true } : { at: 2 - u * 2, out: false };
}

function mailbox(to: Raster, line: Line, x: number, light: string, dark: string): void {
  const ground = Math.trunc(line(x));
  for (let j = 0; j < 16; j++) for (let i = 0; i < 3; i++) to.set(x + 9 + i, ground - j, i ? "#8a6238" : "#574029");
  for (let j = 0; j < 13; j++) {
    for (let i = 0; i < 22; i++) {
      const cut = j < 3 && (i < 3 - j || i > 18 + j);
      if (!cut) to.set(x + i, ground - 28 + j, j < 2 ? "#fbf5e2" : i < 8 ? dark : light);
    }
  }
  for (let i = 2; i < 6; i++) to.set(x + i, ground - 22, "#24302a");
}

/** The evening sky down to the glow, and the glow itself down to the hills. */
const DEEP = RAMPS.dusk.slice(0, 4);
const GLOW = RAMPS.dusk.slice(3);
/** Rows of hills at the foot of a picture; the rest of it is sky. */
const HILLS = 80;

/** Where across the width (0 to 1) nothing is written: a star between letters reads as a dot in the text. */
type Clear = (across: number) => boolean;
const MARGINS: Clear = (u) => u < 0.07 || u > 0.93;
const RIGHT: Clear = (u) => u < 0.07 || u > 0.5;
const SIDES: Clear = (u) => Math.abs(u - 0.5) > 0.27;
/** Rows above the first line of any section. */
const HEADROOM = 16;

/** Stars down to `height`, only where no words stand. A phone's words fill the width, so only the top is left. */
function nightSky(w: number, h: number, seed: number, height: number, clear: Clear) {
  return stars((w * h) / 2600, seed, 0, w, height).filter(({ x, y }) => y < HEADROOM || (w > NARROW && clear(x / w)));
}

/** The evening of the first scene, for any height: words go on the deep part, the glow and the hills stay at its foot. */
export function evening(w: number, h: number, clear: Clear, hills = HILLS): { back: Raster; near: Line; twinkling: (ctx: CanvasRenderingContext2D, t: number) => void } {
  const back = new Raster(w, h);
  const top = Math.max(0, h - hills);
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) back.set(x, y, y < top ? pick(DEEP, y / top, x, y) : pick(GLOW, (y - top) / (hills * 0.62), x, y));
  }
  const line = (at: number) => top + hills * at;
  const far = wave(line(0.52), hills * 0.05, 0.018, 1, hills * 0.02, 0.06, 2);
  const mid = wave(line(0.64), hills * 0.06, 0.03, 2, 2, 0.09);
  const near = wave(line(0.82), hills * 0.015, 0.03, 0);
  hill(back, far, RAMPS.far, hills * 0.3);
  hill(back, mid, RAMPS.mid, hills * 0.3);
  pines(back, { line: mid, count: w / 12, seed: 8, min: 8, spread: 12, ramp: RAMPS.mid.slice(0, 4) });
  hill(back, near, RAMPS.near, hills * 0.2);
  const night = nightSky(w, h, 9, Math.max(top * 0.7, hills * 0.2), clear);
  return { back, near, twinkling: (ctx, t) => twinkle(ctx, night, t, "#8fb7a5") };
}

/** Behind a section of the landing page: the evening, ending in a glow over the hills. */
export const duskScene: Scene = (w, h) => {
  const { back, twinkling } = evening(w, h, MARGINS, 64);
  const still = back.finish();
  return (ctx, t) => {
    ctx.drawImage(still, 0, 0);
    twinkling(ctx, t);
  };
};

/** Between two evenings: the sky grows lighter and dark again, with no ground to stand on. */
export const nightScene: Scene = (w, h) => {
  const back = new Raster(w, h);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) back.set(x, y, pick(DEEP, Math.sin((y / h) * Math.PI) * 0.92, x, y));
  const still = back.finish();
  const night = nightSky(w, h, 5, h, MARGINS);
  return (ctx, t) => {
    ctx.drawImage(still, 0, 0);
    twinkle(ctx, night, t, "#8fb7a5");
  };
};

/** Behind the docs: the deep part of the evening only, so words read well anywhere on it. */
export const skyScene: Scene = (w, h) => {
  const back = new Raster(w, h);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) back.set(x, y, pick(DEEP, 0.12 + (y / h) * 0.72, x, y));
  const still = back.finish();
  const night = nightSky(w, h, 3, h * 0.8, MARGINS);
  return (ctx, t) => {
    ctx.drawImage(still, 0, 0);
    twinkle(ctx, night, t, "#8fb7a5");
  };
};

/** Two agents, two mailboxes, and a squirrel that carries the letter and brings back the answer. */
export const mailScene: Scene = (w, h) => {
  const { back, near, twinkling } = evening(w, h, RIGHT);
  mailbox(back, near, Math.trunc(w * 0.1), "#82dc28", "#4b9a1c");
  mailbox(back, near, Math.trunc(w * 0.9 - 22), "#e0563f", "#a93527");
  const still = back.finish();
  const foot = footing(near);
  const [left, right] = [Math.max(1, w * 0.1 - 24), Math.min(w - 21, w * 0.9 + 4)];

  return (ctx, t) => {
    ctx.drawImage(still, 0, 0);
    twinkling(ctx, t);
    const { at, out } = roundTrip(t, 12);
    const x = w * 0.1 + 24 + (w * 0.8 - 68) * at;
    agent(ctx, left, foot(left), at < 0.14 ? "happy" : "waiting");
    agent(ctx, right, foot(right), at > 0.86 ? "happy" : "waiting", "#e0563f");
    squirrel(ctx, x, foot(x), { running: t, flip: !out, load: "letter" });
  };
};

const BOOKS = ["#e0563f", "#82dc28", "#f0a860", "#3f7f82", "#fbf5e2", "#4b9a1c", "#b9772f"];

/** Books lying on each other, the lowest widest. */
export function pile(to: Raster, line: Line, x: number, count: number): void {
  const ground = Math.trunc(line(x + 9)) + 1;
  for (let k = 0; k < count; k++) {
    const [left, width] = [x + ((k * 5) % 3), 18 - k];
    for (let j = 0; j < 5; j++) {
      for (let i = 0; i < width; i++) {
        const edge = j === 0 || j === 4 || i === 0 || i === width - 1;
        const pages = i > width - 4 && !edge;
        to.set(left + i, ground - k * 4 - j, edge ? "#141416" : pages ? "#fffaf0" : BOOKS[k % BOOKS.length]);
      }
    }
  }
}

/** The library outdoors: a squirrel carries pages from the tree to the pile an agent reads from. */
export const docsScene: Scene = (w, h) => {
  const { back, near, twinkling } = evening(w, h, RIGHT);
  const trunk = Math.trunc(w * 0.84);
  tree(back, trunk, Math.trunc(near(trunk)) + 3, HILLS * 0.42);
  const reader = Math.trunc(w * 0.1);
  pile(back, near, reader + 24, 5);
  pile(back, near, reader + 45, 3);
  const still = back.finish();
  const foot = footing(near);

  return (ctx, t) => {
    ctx.drawImage(still, 0, 0);
    twinkling(ctx, t);
    const { at, out } = roundTrip(t, 14);
    agent(ctx, reader, foot(reader), at > 0.86 ? "happy" : "waiting");
    const [from, to] = [trunk - 34, reader + 68];
    const x = from + (to - from) * at;
    squirrel(ctx, x, foot(x), { running: t, flip: out, load: out ? "page" : undefined });
    if (w > NARROW) {
      const rest = trunk + 14;
      squirrel(ctx, rest, foot(rest) + 2, { fur: "grey", load: "brief", eyesShut: blink(t) });
    }
  };
};

/** Three agents, and a squirrel that walks past to ask each of them if it is well. */
export const statusScene: Scene = (w, h) => {
  const { back, near, twinkling } = evening(w, h, RIGHT);
  const still = back.finish();
  const foot = footing(near);
  const posts = [0.2, 0.5, 0.8].map((u) => Math.trunc(w * u - 10));

  return (ctx, t) => {
    ctx.drawImage(still, 0, 0);
    twinkling(ctx, t);
    const { at, out } = roundTrip(t, 16);
    const x = w * 0.08 + (w * 0.84 - 20) * at;
    for (const post of posts) agent(ctx, post, foot(post) - 3, Math.abs(x - post) < 26 ? "happy" : "waiting");
    squirrel(ctx, x, foot(x) + 4, { fur: "cream", running: t, flip: !out, load: "acorn" });
  };
};

/** One acorn on the left; a whole heap on the right, with a letter and a page to go with it. */
export const pricingScene: Scene = (w, h) => {
  const { back, near, twinkling } = evening(w, h, RIGHT);
  const still = back.finish();
  const foot = footing(near);
  const narrow = w < NARROW;
  const heap = Math.trunc(w * (narrow ? 0.56 : 0.72));
  const rows = [5, 4, 3, 2, 1];

  return (ctx, t) => {
    ctx.drawImage(still, 0, 0);
    twinkling(ctx, t);
    const left = w * (narrow ? 0.06 : 0.2);
    squirrel(ctx, left, foot(left) + 2, { load: "acorn", eyesShut: blink(t) });
    const ground = foot(heap);
    rows.forEach((count, row) => {
      for (let i = 0; i < count; i++) acorn(ctx, heap + (i - count / 2) * 8, ground - 8 - row * 6);
    });
    if (!narrow) squirrel(ctx, heap - 48, foot(heap - 48) + 2, { fur: "cream", load: "letter", eyesShut: blink(t, 1) });
    squirrel(ctx, heap + 28, foot(heap + 28) + 2, { fur: "grey", flip: true, load: "page", eyesShut: blink(t, 2) });
  };
};

/** The edge of the wood at the foot of a page, on the page's own ground. */
export const meadowScene: Scene = (w, h) => {
  const back = new Raster(w, h);
  const far = wave(h * 0.62, h * 0.07, 0.022, 1, 2, 0.07);
  const near = wave(h * 0.82, h * 0.02, 0.03, 0);
  hill(back, far, RAMPS.mid, h * 0.4);
  pines(back, { line: far, count: w / 14, seed: 21, min: 7, spread: 10, ramp: RAMPS.mid.slice(0, 4) });
  hill(back, near, ["#173a2a", "#173a2a", "#24563a", "#4b9a1c", "#82b83a", "#c4f27a"], h * 0.18);
  grass(back, near, ["#82dc28", "#4b9a1c", "#c4f27a"], 5, 0.5);
  const still = back.finish();
  const foot = footing(near);

  return (ctx, t) => {
    ctx.clearRect(0, 0, w, h);
    ctx.drawImage(still, 0, 0);
    const { at, out } = roundTrip(t, 40);
    const x = -24 + (w + 28) * at;
    squirrel(ctx, x, foot(x), { running: t, flip: !out, load: "acorn" });
  };
};

/** The end of the evening: everyone remembers. */
export const endScene: Scene = (w, h) => {
  const narrow = w < NARROW;
  const { back, near, twinkling } = evening(w, h, SIDES, 84);
  grass(back, near, ["#82dc28", "#4b9a1c", "#c4f27a"], 8, 0.6);
  const trees = narrow ? [[0.86, 0.16]] : [[0.07, 0.24], [0.93, 0.27], [0.8, 0.13]];
  for (const [across, size] of trees) tree(back, Math.trunc(w * across), Math.trunc(near(w * across)) + 3, h * size);
  const still = back.finish();
  const foot = footing(near);
  const center = Math.trunc(w / 2);

  return (ctx, t) => {
    ctx.drawImage(still, 0, 0);
    twinkling(ctx, t);
    const hop = (offset: number) => ((t * 1.6 + offset) % 1 < 0.35 ? 2 : 0);
    const stand = (x: number, hops: number, pose: Parameters<typeof squirrel>[3]) => squirrel(ctx, x, foot(x) - hops, pose);
    stand(center - 10, hop(0), { load: "brief", eyesShut: blink(t) });
    const [left, right] = narrow ? [center - 42, center + 22] : [center - 48, center + 28];
    agent(ctx, left, foot(left), "happy", "#e0563f");
    agent(ctx, right, foot(right), "happy");
    if (!narrow) {
      stand(center + 58, hop(0.4), { fur: "grey", flip: true, load: "acorn", eyesShut: blink(t, 2) });
      stand(center - 80, hop(0.7), { fur: "cream", load: "acorn", eyesShut: blink(t, 0.5) });
    }
    for (let i = 0; i < 8; i++) {
      const y = (t * 5 + i * 23) % (h * 0.85);
      leaf(ctx, (i * 0.13 + 0.05) * w + Math.sin(t * 0.7 + i) * 6 - y * 0.2, y, t * 2 + i);
    }
  };
};

/** A lone squirrel running on the spot, for the benchmark bar. */
export const runnerScene: Scene = (w, h) => (ctx, t) => {
  ctx.clearRect(0, 0, w, h);
  squirrel(ctx, 4, h - 3, { running: t, eyesShut: blink(t) });
};

/** A squirrel with an acorn, standing among the agents' marks. */
export const keeperScene: Scene = (w, h) => (ctx, t) => {
  ctx.clearRect(0, 0, w, h);
  squirrel(ctx, 5, h - 3, { load: "acorn", eyesShut: blink(t) });
};

/** The pictures in cards are all one place: a clearing at sunset, with whoever works there in front. */
function clearing(w: number, h: number, sunAt: number) {
  const { back, near } = evening(w, h, () => false, Math.trunc(h * 0.86));
  sun(back, { x: Math.trunc(w * sunAt), y: Math.trunc(h * 0.42), radius: 9, core: "#fdeeb5", glow: "#f8cf86" });
  // The hills again, in front of the sun.
  const mid = wave(h * 0.6, h * 0.04, 0.05, 2, 1, 0.12);
  hill(back, mid, RAMPS.mid, h * 0.3);
  pines(back, { line: mid, count: w / 9, seed: Math.trunc(sunAt * 50), min: 7, spread: 8, ramp: RAMPS.mid.slice(0, 4) });
  hill(back, near, RAMPS.near, h * 0.2);
  grass(back, near, ["#82dc28", "#4b9a1c", "#c4f27a"], 5, 0.5);
  return { back, near, foot: footing(near) };
}

/** Holds one picture: the still part, and the figures in front of it. */
const held = (still: HTMLCanvasElement, figures: (ctx: CanvasRenderingContext2D) => void): Frame => (ctx) => {
  ctx.drawImage(still, 0, 0);
  figures(ctx);
};

/** Notes: a squirrel picks up acorns one by one. */
export const notesScene: Scene = (w, h) => {
  const { back, foot } = clearing(w, h, 0.72);
  return held(back.finish(), (ctx) => {
    for (const u of [0.5, 0.64, 0.78]) acorn(ctx, w * u, foot(w * u) - 7);
    squirrel(ctx, w * 0.14, foot(w * 0.14) + 2, { load: "acorn" });
  });
};

/** Pages: the same acorns, now books on a pile. */
export const pagesScene: Scene = (w, h) => {
  const { back, near, foot } = clearing(w, h, 0.3);
  const shelf = Math.trunc(w * 0.5);
  pile(back, (x) => near(x) + 1, shelf, 6);
  pile(back, (x) => near(x) + 1, shelf + 21, 3);
  return held(back.finish(), (ctx) => squirrel(ctx, w * 0.12, foot(w * 0.12) + 2, { load: "page" }));
};

/** The brief: one sheet, handed to an agent before it starts. */
export const briefScene: Scene = (w, h) => {
  const { back, foot } = clearing(w, h, 0.5);
  return held(back.finish(), (ctx) => {
    squirrel(ctx, w * 0.16, foot(w * 0.16) + 2, { load: "brief" });
    agent(ctx, w * 0.66, foot(w * 0.66) + 2, "happy");
  });
};
