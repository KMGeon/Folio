import { agent, leaf, squirrel, type LeafColor } from "./cast";
import {
  RAMPS, grass, hill, hillAcross, moon, pines, sky, skyAcross, stars, sun, tree, twinkle, wave,
} from "./nature";
import { Raster, seeded, threshold, type Frame, type Line, type Ramp, type Scene, type Spot } from "./raster";

type Ctx = CanvasRenderingContext2D;

/** Narrower than this many art pixels is a phone. */
const NARROW = 200;
const LEAF_MIX: readonly LeafColor[] = ["green", "gold", "green", "red"];

/** The row feet stand on under a 20-pixel figure at `x`. */
const footing = (line: Line) => (x: number) => Math.trunc(line(x + 10)) + 1;
const blink = (t: number, offset = 0) => (t + offset) % 3.2 < 0.15;
/** 0→1→0 over `period` seconds, and whether it is on the way out. */
function roundTrip(t: number, period: number): { at: number; out: boolean } {
  const u = (t % period) / period;
  return u < 0.5 ? { at: u * 2, out: true } : { at: 2 - u * 2, out: false };
}

/** Evening: an agent works under the memory tree while squirrels gather what falls. */
export const heroScene: Scene = (w, h) => {
  const narrow = w < NARROW;
  const horizon = h * 0.86;
  const back = new Raster(w, h);
  sky(back, RAMPS.dusk, horizon);
  sun(back, {
    x: Math.trunc(w * (narrow ? 0.2 : 0.33)), y: Math.trunc(h * 0.73), radius: Math.trunc(Math.max(10, h * 0.075)),
    core: "#fdeeb8", glow: "#f8cf86",
  });
  const far = wave(h * 0.74, h * 0.035, 0.018, 1, h * 0.012, 0.06, 2);
  const mid = wave(h * 0.8, h * 0.03, 0.022, 3.4, h * 0.01, 0.07);
  const near = wave(horizon, h * 0.022, 0.014, 0.6, 2, 0.05, 1);
  hill(back, far, RAMPS.far, h * 0.14);
  hill(back, mid, RAMPS.mid, h * 0.16);
  pines(back, { line: mid, count: w / 7, seed: 5, min: 6, spread: 13, rampAt: () => RAMPS.mid.slice(0, 4) });
  hill(back, near, RAMPS.near, h * 0.15);
  grass(back, near, ["#3d7d3c", "#82b83a", "#24563a"], 3, 0.7);
  const trunkX = Math.trunc(w * (narrow ? 0.88 : 0.79));
  const size = narrow ? h * 0.2 : Math.min(h * 0.4, w * 0.21);
  tree(back, trunkX, Math.trunc(near(trunkX)) + 4, size);
  const still = back.finish();

  const night = stars(w * 0.16, 9, 0, w, h * 0.36);
  const random = seeded(21);
  const falling = Array.from({ length: narrow ? 9 : 20 }, () => ({
    x: trunkX + (random() - 0.5) * size * 1.9,
    top: near(trunkX) - size * (0.75 + random() * 0.5),
    speed: 5 + random() * 5,
    phase: random() * 60,
    sway: 3 + random() * 5,
    color: LEAF_MIX[Math.floor(random() * LEAF_MIX.length)],
  }));
  const foot = footing(near);
  const desk = narrow ? 12 : Math.round(trunkX - size * 0.42 - 34);

  return (ctx, t) => {
    ctx.drawImage(still, 0, 0);
    twinkle(ctx, night, t, "#8fb7a5");
    const spots: Spot[] = falling.map((f) => {
      const y = ((t + f.phase) * f.speed) % (horizon - f.top + 4);
      const spot = { x: f.x - y * 0.55 + Math.sin(t * 1.1 + f.phase) * f.sway, y: f.top + y };
      leaf(ctx, spot.x, spot.y, t * 2.2 + f.phase, f.color);
      return spot;
    });
    agent(ctx, desk, foot(desk), "typing", t);
    if (narrow) {
      squirrel(ctx, desk + 30, foot(desk + 30), { fur: "grey", flip: true, load: "leaf", eyesShut: blink(t) });
      return spots;
    }
    const { at, out } = roundTrip(t, 16);
    const x = desk - 24 - Math.min(86, w * 0.26) * at;
    squirrel(ctx, x, foot(x), { running: t, flip: out, load: out ? "leaf" : undefined });
    const resting = trunkX + size * 0.36;
    squirrel(ctx, resting, foot(resting), { fur: "grey", flip: true, load: "gold", eyesShut: blink(t) });
    return spots;
  };
};

const FAR_HILLS: readonly Ramp[] = [
  ["#1f5045", "#4f8a57", "#b3ab72"],
  ["#0d2435", "#123040", "#1c4350"],
  ["#2f6a50", "#7fb27a", "#c9d99a"],
];
const NEAR_HILLS: readonly Ramp[] = [
  ["#10261f", "#24563a", "#6d9a3c"],
  ["#081716", "#10261f", "#1f4a3a"],
  ["#24563a", "#4b9a1c", "#a9dc62"],
];
const DAY_PINES: readonly Ramp[] = [
  RAMPS.mid.slice(0, 4),
  ["#0a1a2a", "#102a36", "#173a45"],
  ["#2f6a50", "#4f8a57", "#8fc07a"],
];

/** Which part of the day a canvas shows: all three side by side, or one filling it (phones). */
export type Act = "all" | 0 | 1 | 2;

/** One landscape from evening through night to morning: notes, pages, brief. */
export function dayScene(act: Act): Scene {
  return (canvasWidth, h) => {
    const single = act !== "all";
    const w = single ? canvasWidth * 3 : canvasWidth;
    const shown = (n: Act) => !single || act === n;

    const back = new Raster(w, h);
    skyAcross(back, [RAMPS.dusk.slice(1), RAMPS.dusk.slice(1), RAMPS.night, RAMPS.night, RAMPS.daybreak, RAMPS.dawn], h * 0.82);
    // The top fades into the section's own night colour.
    for (let y = 0; y < h * 0.3; y++) {
      for (let x = 0; x < w; x++) if (1 - y / (h * 0.3) > threshold(x, y)) back.set(x, y, "#0a1a2a");
    }
    const far = wave(h * 0.66, h * 0.05, 0.02, 0.4, 3, 0.07, 1);
    const near = wave(h * 0.84, 1.6, 0.02, 2);
    hillAcross(back, far, FAR_HILLS, h * 0.2);
    pines(back, {
      line: far, count: w / 11, seed: 4, min: 7, spread: 15,
      rampAt: (across) => DAY_PINES[across < 0.3 ? 0 : across < 0.68 ? 1 : 2],
    });
    hillAcross(back, near, NEAR_HILLS, h * 0.13);
    const treeX = Math.trunc(w * (single ? 0.035 : 0.05));
    tree(back, treeX, Math.trunc(near(treeX)) + 2, h * (single ? 0.32 : 0.36));
    const midnight = w / 2;
    moon(back, Math.trunc(midnight + (single ? 30 : 44)), Math.trunc(h * 0.17));
    sun(back, {
      x: Math.trunc(w * 0.955), y: Math.trunc(h * 0.42), radius: Math.trunc(h * 0.1),
      core: "#fffbe6", glow: "#fdeeb8", above: far,
    });
    const still = back.finish();

    const night = stars(w * 0.3, 12, w * 0.3, w * 0.68, h * 0.5);
    const foot = footing(near);
    const evening = w / 6 - (single ? 16 : 14);
    const sleeper = midnight - (single ? 34 : 30);
    const books = Math.trunc(midnight + (single ? 22 : 30));
    const morning = (w * 5) / 6 - (single ? 34 : 22);

    return (ctx, t) => {
      ctx.setTransform(1, 0, 0, 1, single ? -act * canvasWidth : 0, 0);
      ctx.drawImage(still, 0, 0);
      twinkle(ctx, night, t, "#6fa0a8");
      if (shown(0)) drawEvening(ctx, t);
      if (shown(1)) drawNight(ctx, t);
      if (shown(2)) drawMorning(ctx, t);
    };

    function drawEvening(ctx: Ctx, t: number) {
      for (let i = 0; i < 9; i++) {
        const u = (t * 0.09 + i / 9) % 1;
        leaf(ctx, treeX + (i - 3) * w * 0.012 + u * 18 + Math.sin(t + i) * 4, h * (0.42 + u * 0.4), t * 2 + i, LEAF_MIX[i % 4]);
      }
      agent(ctx, evening, foot(evening), "typing", t);
      for (let i = 0; i < (single ? 2 : 6); i++) {
        leaf(ctx, evening + (single ? 32 : 36) + i * 5, near(evening + 40) - 3 - (i % 2), i % 2, LEAF_MIX[i % 4]);
      }
      if (single) {
        squirrel(ctx, evening + 30, foot(evening + 30), { load: "gold", flip: true, eyesShut: blink(t) });
      } else {
        const x = evening + 34 + (Math.sin(t * 0.7) + 1) * 9;
        squirrel(ctx, x, foot(x), { running: t, flip: Math.cos(t * 0.7) < 0, load: "gold" });
      }
    }

    function drawNight(ctx: Ctx, t: number) {
      squirrel(ctx, sleeper, foot(sleeper), { fur: "cream", eyesShut: true });
      ctx.fillStyle = "#bcdcb4";
      for (let i = 0; i < 3; i++) {
        const u = (t * 0.4 + i / 3) % 1;
        drawZ(ctx, sleeper + 18 + u * 9, foot(sleeper) - 21 - u * 16, i === 2 ? 3 : 2);
      }
      const ground = foot(books - 10);
      const count = 1 + (Math.trunc(t / 2.4) % 3);
      for (let i = 0; i < count; i++) drawBook(ctx, books, ground - (i + 1) * 5, ["#82dc28", "#fbf5e2", "#e0563f"][i]);
      squirrel(ctx, books - 10, ground - count * 5 - 1, { fur: "grey", load: "page", eyesShut: blink(t) });
      if (!single) {
        const { at, out } = roundTrip(t, 8);
        const x = books + 14 + Math.min(30, w * 0.09) * (1 - at);
        squirrel(ctx, x, foot(x), { fur: "red", running: t, flip: out, load: out ? "leaf" : undefined });
      }
      // Leaves spiral in and arrive as pages.
      for (let i = 0; i < 7; i++) {
        const u = (t * 0.2 + i / 7) % 1;
        const angle = i * 2.4 + u * 5;
        const reach = (1 - u) * (single ? 16 : 34);
        const x = books + Math.cos(angle) * reach;
        const y = ground - count * 5 - 20 - (1 - u) * h * 0.2 + Math.sin(angle) * reach * 0.4;
        if (u < 0.7) leaf(ctx, x, y, u * 12 + i, LEAF_MIX[i % 4]);
        else drawPage(ctx, x, y);
      }
    }

    function drawMorning(ctx: Ctx, t: number) {
      const walked = Math.min(1, (t % 9) / 2.7);
      const from = morning - (single ? 8 : 22);
      const x = from + (morning + (single ? 2 : 4) - from) * walked;
      const arrived = walked === 1;
      squirrel(ctx, x, foot(x), { running: arrived ? undefined : t, load: "brief", eyesShut: blink(t) });
      const desk = morning + (single ? 34 : 36);
      agent(ctx, desk, foot(desk), arrived ? "happy" : "waiting", t);
    }
  };
}

function drawZ(ctx: Ctx, x: number, y: number, size: number): void {
  const px = Math.trunc(x);
  const py = Math.trunc(y);
  ctx.fillRect(px, py, size + 1, 1);
  ctx.fillRect(px + size - 1, py + 1, 1, 1);
  ctx.fillRect(px + size - 2, py + 2, 1, 1);
  ctx.fillRect(px, py + 3, size + 1, 1);
}

function drawBook(ctx: Ctx, center: number, top: number, cover: string): void {
  ctx.fillStyle = "#d9cba4";
  ctx.fillRect(center - 11, top, 22, 4);
  ctx.fillStyle = cover;
  ctx.fillRect(center - 12, top, 24, 1);
  ctx.fillRect(center - 12, top, 2, 5);
}

function drawPage(ctx: Ctx, x: number, y: number): void {
  ctx.fillStyle = "#fbf5e2";
  ctx.fillRect(Math.trunc(x), Math.trunc(y), 6, 4);
  ctx.fillStyle = "#c3b68f";
  ctx.fillRect(Math.trunc(x) + 1, Math.trunc(y) + 1, 4, 1);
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

/** Two agents, two mailboxes, and a squirrel that carries the letter and brings back the answer. */
export const mailScene: Scene = (w, h) => {
  const back = new Raster(w, h);
  sky(back, ["#8cc4ae", "#bcdcb4", "#e4ecc0", "#f9efca"], h * 0.8);
  const far = wave(h * 0.6, h * 0.06, 0.03, 2, 2, 0.09);
  const near = wave(h * 0.8, h * 0.015, 0.03, 0);
  hill(back, far, ["#4f8a57", "#7fb27a", "#b9d58e"], h * 0.3);
  pines(back, { line: far, count: w / 12, seed: 8, min: 8, spread: 12, rampAt: () => ["#2f6a50", "#4f8a57", "#8fc07a"] });
  hill(back, near, ["#173a2a", "#24563a", "#4b9a1c", "#82b83a", "#c4f27a"], h * 0.2);
  mailbox(back, near, Math.trunc(w * 0.1), "#82dc28", "#4b9a1c");
  mailbox(back, near, Math.trunc(w * 0.9 - 22), "#e0563f", "#a93527");
  const still = back.finish();
  const foot = footing(near);
  const [left, right] = [Math.max(1, w * 0.1 - 24), Math.min(w - 21, w * 0.9 + 4)];

  return (ctx, t) => {
    ctx.drawImage(still, 0, 0);
    const { at, out } = roundTrip(t, 12);
    const x = w * 0.1 + 24 + (w * 0.8 - 68) * at;
    agent(ctx, left, foot(left), at < 0.14 ? "happy" : "waiting", t);
    agent(ctx, right, foot(right), at > 0.86 ? "happy" : "waiting", t, "#e0563f");
    squirrel(ctx, x, foot(x), { running: t, flip: !out, load: "letter" });
  };
};

/** Morning: everyone remembers. */
export const endScene: Scene = (w, h) => {
  const narrow = w < NARROW;
  const back = new Raster(w, h);
  sky(back, ["#efe5c4", "#e4ecc0", "#bcdcb4", "#e4ecc0", "#f9efca", "#fbdca0"], h * 0.88);
  const near = wave(h * 0.89, h * 0.012, 0.02, 0);
  const mid = wave(h * 0.8, h * 0.03, 0.024, 3);
  hill(back, wave(h * 0.72, h * 0.05, 0.018, 1, 2, 0.06, 2), ["#7fb27a", "#a5c98a", "#cfe0a4"], h * 0.2);
  hill(back, mid, ["#2f6a50", "#4f8a57", "#7fb27a", "#b9d58e"], h * 0.2);
  pines(back, { line: mid, count: w / 9, seed: 15, min: 7, spread: 12, rampAt: () => ["#24563a", "#3a7a4a", "#7fb27a"] });
  hill(back, near, ["#173a2a", "#24563a", "#4b9a1c", "#82dc28", "#c4f27a"], h * 0.16);
  grass(back, near, ["#82dc28", "#4b9a1c", "#c4f27a"], 8, 0.6);
  const trees = narrow ? [[0.86, 0.16]] : [[0.07, 0.24], [0.93, 0.27], [0.8, 0.13]];
  for (const [across, size] of trees) tree(back, Math.trunc(w * across), Math.trunc(near(w * across)) + 3, h * size);
  const still = back.finish();
  const foot = footing(near);
  const center = Math.trunc(w / 2);

  return (ctx, t) => {
    ctx.drawImage(still, 0, 0);
    const hop = (offset: number) => ((t * 1.6 + offset) % 1 < 0.35 ? 2 : 0);
    const stand = (x: number, hops: number, pose: Parameters<typeof squirrel>[3]) => squirrel(ctx, x, foot(x) - hops, pose);
    stand(center - 10, hop(0), { load: "brief", eyesShut: blink(t) });
    const [left, right] = narrow ? [center - 42, center + 22] : [center - 48, center + 28];
    agent(ctx, left, foot(left), "happy", t, "#e0563f");
    agent(ctx, right, foot(right), "happy", t);
    if (!narrow) {
      stand(center + 58, hop(0.4), { fur: "grey", flip: true, load: "leaf", eyesShut: blink(t, 2) });
      stand(center - 80, hop(0.7), { fur: "cream", load: "gold", eyesShut: blink(t, 0.5) });
    }
    for (let i = 0; i < 8; i++) {
      const y = (t * 5 + i * 23) % (h * 0.85);
      leaf(ctx, (i * 0.13 + 0.05) * w + Math.sin(t * 0.7 + i) * 6 - y * 0.2, y, t * 2 + i);
    }
  };
};

/** A lone squirrel running on the spot, for the benchmark bar. */
export const runnerScene: Scene = (w, h) => {
  const frame: Frame = (ctx, t) => {
    ctx.clearRect(0, 0, w, h);
    squirrel(ctx, 4, h - 3, { running: t, eyesShut: blink(t) });
  };
  return frame;
};
