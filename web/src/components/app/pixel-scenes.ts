import { acorn, agent, squirrel } from "@/components/landing/pixel/cast";
import { RAMPS, grass, hill, pines, tree, wave } from "@/components/landing/pixel/nature";
import { Raster, type Scene } from "@/components/landing/pixel/raster";
import { evening, footing, pile } from "@/components/landing/pixel/scenes";

/** The squirrels of the signed-in screens. The same drawings as the public pages, in small places. */

const blink = (t: number, offset = 0) => (t + offset) % 3.2 < 0.15;

/** There and back in `period` seconds, resting a moment at both ends. */
function trip(t: number, period: number): { at: number; out: boolean; isResting: boolean } {
  const u = (t % period) / period;
  const REST = 0.06;
  const half = u < 0.5 ? u * 2 : u * 2 - 1;
  const gone = Math.min(1, Math.max(0, (half - REST) / (1 - REST * 2)));
  return { at: u < 0.5 ? gone : 1 - gone, out: u < 0.5, isResting: gone === 0 || gone === 1 };
}

/** Over the home screen: a squirrel fetches acorns from the agents and brings them to the tree. */
export const homeScene: Scene = (w, h) => {
  const { back, near, twinkling } = evening(w, h, (across) => across > 0.4, 44);
  const isNarrow = w < 260;
  const trunk = Math.trunc(w * (isNarrow ? 0.86 : 0.92));
  tree(back, trunk, Math.trunc(near(trunk)) + 3, h * 0.3);
  if (!isNarrow) pile(back, near, trunk - 48, 3);
  grass(back, near, ["#82dc28", "#4b9a1c", "#c4f27a"], 7, 0.4);
  const still = back.finish();
  const foot = footing(near);
  const posts = (isNarrow ? [0.06] : [0.42, 0.56]).map((u) => Math.trunc(w * u));
  const door = trunk - (isNarrow ? 34 : 74);

  return (ctx, t) => {
    ctx.drawImage(still, 0, 0);
    twinkling(ctx, t);
    const PERIOD = 14;
    // Each round it calls on the next agent.
    const post = posts[Math.trunc(t / PERIOD) % posts.length];
    const { at, out, isResting } = trip(t, PERIOD);
    const x = door + (post + 24 - door) * at;
    for (const p of posts) agent(ctx, p, foot(p), p === post && at > 0.8 ? "happy" : "waiting");
    squirrel(ctx, x, foot(x) + 1, { running: isResting ? undefined : t, flip: out, load: out ? undefined : "acorn", eyesShut: blink(t) });
    if (!isNarrow) squirrel(ctx, trunk + 12, foot(trunk + 12) + 1, { fur: "grey", flip: true, load: "brief", eyesShut: blink(t, 1.4) });
  };
};

/** At the foot of the side menu: a bit of the forest, where the squirrel carries the brief. No sky: the menu shows through. */
export const groveScene: Scene = (w, h) => {
  const back = new Raster(w, h);
  const mid = wave(h - 13, 2, 0.07, 1);
  const near = wave(h - 7, 1, 0.06, 0);
  hill(back, mid, RAMPS.mid, 14);
  pines(back, { line: mid, count: 7, seed: 5, min: Math.trunc(h * 0.22), spread: Math.trunc(h * 0.28), ramp: RAMPS.mid });
  tree(back, w - 17, h - 5, h * 0.42);
  hill(back, near, RAMPS.near, 7);
  grass(back, near, ["#82dc28", "#4b9a1c", "#c4f27a"], 7, 0.4);
  const still = back.finish();
  const foot = footing(near);
  return (ctx, t) => {
    ctx.clearRect(0, 0, w, h);
    ctx.drawImage(still, 0, 0);
    const { at, out, isResting } = trip(t, 22);
    const x = 4 + (w - 44) * at;
    squirrel(ctx, x, foot(x) + 1, { running: isResting ? undefined : t, flip: !out, load: "brief", eyesShut: blink(t) });
  };
};

/** Nothing here yet: one acorn on the ground, and a squirrel that waits beside it. */
export const emptyScene: Scene = (w, h) => (ctx, t) => {
  ctx.clearRect(0, 0, w, h);
  const mid = Math.trunc(w / 2);
  squirrel(ctx, mid - 18, h - 3, { eyesShut: blink(t) || t % 9 > 7.6 });
  acorn(ctx, mid + 11, h - 12);
};

/** Something failed: the agent's screen has a long face, the squirrel came to look. */
export const troubleScene: Scene = (w, h) => (ctx, t) => {
  ctx.clearRect(0, 0, w, h);
  const mid = Math.trunc(w / 2);
  squirrel(ctx, mid - 26, h - 3, { fur: "grey", eyesShut: blink(t) });
  agent(ctx, mid + 6, h - 3, "waiting", Math.trunc(t * 2) % 2 ? "#e0563f" : "#6d2820");
};

/** Still loading: it is on its way with an acorn. */
export const loadingScene: Scene = (w, h) => (ctx, t) => {
  ctx.clearRect(0, 0, w, h);
  squirrel(ctx, 5, h - 3, { running: t, load: "acorn" });
};
