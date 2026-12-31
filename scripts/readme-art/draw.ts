/** Draws the README's pictures into docs/assets, from the same scenes as the front page of the web. */
import { lettering, picture, saveGif, savePng, type Ctx } from "./canvas";
import { DIAGRAMS, diagram } from "./memory-architecture";

import { acorn, agent, squirrel } from "../../web/src/components/landing/pixel/cast";
import { createForest, paintLibrary } from "../../web/src/components/landing/pixel/forest";
import { grass } from "../../web/src/components/landing/pixel/nature";
import { seeded } from "../../web/src/components/landing/pixel/raster";
import { endScene, evening, footing, mailScene, pile } from "../../web/src/components/landing/pixel/scenes";

const PAPER = "#fbf5e2";
const INK = "#17302a";
const OLIVE = "#82dc28";
/** Every picture is this many art pixels wide, four pixels to one: sharp at the width of a README. */
const WIDTH = 320;
const SCALE = 4;

type Banner = { title: readonly string[]; lead: string; bold: boolean };
// Galmuri has no simplified Chinese, and its bold cut has no kana.
const BANNERS: Record<string, Banner> = {
  "banner.png": { title: ["에이전트는 잊어도", "기억은 자랍니다"], lead: "내 AI 에이전트들이 함께 쓰는 셀프호스트 기억", bold: true },
  "banner.en.png": { title: ["Agents forget.", "Memory grows."], lead: "Self-hosted memory for all your AI agents", bold: true },
  "banner.ja.png": { title: ["エージェントは忘れても", "記憶は育つ"], lead: "AI エージェントが一緒に使うセルフホストの記憶", bold: false },
};

/** The moment to begin at: one with no star right after the headline, where it would read as a full stop. */
const START = 2;

function banner({ title, lead, bold }: Banner) {
  // The forest drops acorns at random; a picture should come out the same every time, drawn alone or with the others.
  Math.random = seeded(4);
  const canvas = picture(WIDTH, 160, SCALE, (ctx) => {
    const forest = createForest(WIDTH, 160);
    const step = 1 / 15;
    for (let i = 0; i < 15 * 5.6; i++) {
      if (i === 15 * 4) for (const x of [70, 176]) forest.drop({ x, y: 110 });
      forest.frame(ctx, START + i * step, step);
    }
  });
  const ctx = canvas.getContext("2d");
  const left = 72;
  ctx.drawImage(lettering("folio", { dot: 4, color: OLIVE, bold: true }), left, 58);
  title.forEach((line, i) => {
    const dot = bold ? 6 : 5;
    ctx.drawImage(lettering(line, { dot, color: INK, bold }), left + 4, 140 + i * 86 + 4);
    ctx.drawImage(lettering(line, { dot, color: PAPER, bold }), left, 140 + i * 86);
  });
  ctx.drawImage(lettering(lead, { dot: 2, color: INK }), left + 2, 326);
  ctx.drawImage(lettering(lead, { dot: 2, color: PAPER }), left, 324);
  return canvas;
}

/** One library in the middle, agents all round it, squirrels on their way in and out. */
function agents() {
  const height = 136;
  const names: [string, number, string][] = [["Claude Code", 34, "#e0563f"], ["Codex", 90, "#f0a860"], ["Antigravity", 238, "#7db0ff"], ["MCP", 286, OLIVE]];
  const line = height - 26;
  const canvas = picture(WIDTH, height, SCALE, (ctx) => {
    const { back, near, twinkling } = evening(WIDTH, height, (u) => Math.abs(u - 0.5) > 0.22);
    grass(back, near, ["#3d7d3c", "#82b83a", "#24563a"], 3, 0.6);
    ctx.drawImage(back.finish(), 0, 0);
    twinkling(ctx, 1);
    ctx.drawImage(paintLibrary(WIDTH, height, { x: 160, foot: Math.trunc(near(160)) + 6, size: 52, door: 8, half: 16, windows: true }), 0, 0);
    names.forEach(([, x, light]) => agent(ctx, x - 10, line - 2, "happy", light));
    squirrel(ctx, 113, line + 5, { running: 0, load: "acorn" });
    squirrel(ctx, 182, line + 5, { running: 0.13, fur: "grey", load: "brief" });
  });
  const ctx = canvas.getContext("2d");
  for (const [name, x] of names) {
    const label = lettering(name, { dot: 2, color: INK });
    const left = Math.round(x * SCALE - label.width / 2);
    ctx.fillStyle = INK;
    ctx.fillRect(left - 14, line * SCALE + 14, label.width + 28, 42);
    ctx.fillStyle = PAPER;
    ctx.fillRect(left - 10, line * SCALE + 18, label.width + 20, 34);
    ctx.drawImage(label, left, line * SCALE + 18);
  }
  return canvas;
}

/** A speech bubble, its tail over the head at `x`. */
function bubble(ctx: Ctx, x: number, y: number, rows: readonly number[]): void {
  const [w, h] = [Math.max(...rows) + 8, rows.length * 4 + 5];
  ctx.fillStyle = INK;
  ctx.fillRect(x + 1, y, w - 2, h);
  ctx.fillRect(x, y + 1, w, h - 2);
  ctx.fillRect(x + 5, y + h, 4, 2);
  ctx.fillStyle = PAPER;
  ctx.fillRect(x + 1, y + 1, w - 2, h - 2);
  ctx.fillRect(x + 6, y + h - 1, 2, 2);
  ctx.fillStyle = "#b8a677";
  rows.forEach((row, i) => ctx.fillRect(x + 4, y + 3 + i * 4, row, 1));
}

/** From a conversation to a brief, one picture for each step of the list under it. */
function steps() {
  const [gap, height, border] = [5, 84, 1];
  const width = Math.floor((WIDTH - gap * 3) / 4);
  const start = (i: number) => Math.round((i * (WIDTH - width)) / 3);
  const scenes: ((ctx: Ctx, w: number, foot: (x: number) => number) => void)[] = [
    (ctx, _w, foot) => {
      agent(ctx, 9, foot(9), "waiting");
      bubble(ctx, 14, 16, [30, 22]);
      bubble(ctx, 24, 32, [20]);
      squirrel(ctx, 45, foot(45) + 2, { flip: true });
    },
    (ctx, _w, foot) => {
      const ground = foot(48);
      [4, 3, 2, 1].forEach((count, row) => {
        for (let i = 0; i < count; i++) acorn(ctx, 52 + (i - count / 2) * 8, ground - 8 - row * 6);
      });
      squirrel(ctx, 9, foot(9) + 2, { load: "acorn" });
    },
    (ctx, _w, foot) => {
      squirrel(ctx, 8, foot(8) + 2, { fur: "grey", load: "page" });
    },
    (ctx, w, foot) => {
      squirrel(ctx, 9, foot(9) + 2, { load: "brief" });
      agent(ctx, w - 28, foot(w - 28), "happy", "#e0563f");
    },
  ];
  const canvas = picture(WIDTH, height, SCALE, (ctx) => {
    scenes.forEach((scene, i) => {
      const { back, near, twinkling } = evening(width - border * 2, height - border * 2, () => true, 58);
      grass(back, near, ["#3d7d3c", "#82b83a", "#24563a"], 3 + i, 0.6);
      if (i === 2) {
        pile(back, near, 34, 7);
        pile(back, near, 53, 4);
      }
      ctx.save();
      ctx.translate(start(i), 0);
      ctx.fillStyle = INK;
      ctx.fillRect(0, 0, width, height);
      ctx.beginPath();
      ctx.rect(border, border, width - border * 2, height - border * 2);
      ctx.clip();
      ctx.translate(border, border);
      ctx.drawImage(back.finish(), 0, 0);
      twinkling(ctx, 1 + i);
      scene(ctx, width - border * 2, footing(near));
      ctx.restore();
    });
  });
  const ctx = canvas.getContext("2d");
  scenes.forEach((_, i) => {
    const left = start(i) * SCALE;
    ctx.fillStyle = INK;
    ctx.fillRect(left, 0, 48, 52);
    ctx.fillStyle = OLIVE;
    ctx.fillRect(left + 4, 4, 40, 44);
    const number = lettering(String(i + 1), { dot: 3, color: INK, bold: true });
    ctx.drawImage(number, left + 14, 2);
  });
  return canvas;
}

/** One round trip of the letter: `mailScene` takes twelve seconds for it. */
function inbox() {
  const [perSecond, seconds, height] = [10, 12, 96];
  const scene = mailScene(WIDTH, height);
  return { perSecond, frames: Array.from({ length: perSecond * seconds }, (_, i) => picture(WIDTH, height, SCALE, (ctx) => scene(ctx, i / perSecond, 0))) };
}

const PICTURES: Record<string, () => void> = {
  ...Object.fromEntries(Object.entries(BANNERS).map(([name, text]) => [name, () => savePng(name, banner(text))])),
  "agents.png": () => savePng("agents.png", agents()),
  "steps.png": () => savePng("steps.png", steps()),
  "end.png": () => savePng("end.png", picture(WIDTH, 96, SCALE, (ctx) => endScene(WIDTH, 96)(ctx, 0.7, 0))),
  ...Object.fromEntries(Object.entries(DIAGRAMS).map(([name, words]) => [name, () => savePng(name, diagram(words))])),
  "inbox.gif": () => {
    const { frames, perSecond } = inbox();
    saveGif("inbox.gif", frames, perSecond);
  },
};

// Names on the command line draw only those pictures.
const wanted = process.argv.slice(2);
for (const name of wanted.length ? wanted : Object.keys(PICTURES)) PICTURES[name]();
