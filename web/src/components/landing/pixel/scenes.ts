import { agent, leaf, squirrel } from "./cast";
import { grass, hill, pines, sky, tree, wave } from "./nature";
import { Raster, type Line, type Scene } from "./raster";

/** Narrower than this many art pixels is a phone. */
const NARROW = 200;
/** The row feet stand on under a 20-pixel figure at `x`. */
const footing = (line: Line) => (x: number) => Math.trunc(line(x + 10)) + 1;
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

/** Two agents, two mailboxes, and a squirrel that carries the letter and brings back the answer. */
export const mailScene: Scene = (w, h) => {
  const back = new Raster(w, h);
  sky(back, ["#8cc4ae", "#bcdcb4", "#e4ecc0", "#f9efca"], h * 0.8);
  const far = wave(h * 0.6, h * 0.06, 0.03, 2, 2, 0.09);
  const near = wave(h * 0.8, h * 0.015, 0.03, 0);
  hill(back, far, ["#4f8a57", "#7fb27a", "#b9d58e"], h * 0.3);
  pines(back, { line: far, count: w / 12, seed: 8, min: 8, spread: 12, ramp: ["#2f6a50", "#4f8a57", "#8fc07a"] });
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
    agent(ctx, left, foot(left), at < 0.14 ? "happy" : "waiting");
    agent(ctx, right, foot(right), at > 0.86 ? "happy" : "waiting", "#e0563f");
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
  pines(back, { line: mid, count: w / 9, seed: 15, min: 7, spread: 12, ramp: ["#24563a", "#3a7a4a", "#7fb27a"] });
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
