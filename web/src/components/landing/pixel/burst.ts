import { leaf, squirrel } from "./cast";
import { oak } from "./oak";
import { pages } from "./paper";
import { Raster, seeded, threshold, type Spot } from "./raster";
import { Sheet, clamp, ink, lerp, smooth } from "./sheet";

const { abs, cos, floor, round, sin, PI } = Math;
const TAU = 2 * PI;
const flare = ["#a04f22", "#df752e", "#f0a860", "#f8cf86", "#ffe990", "#fffacf"].map(ink);
const sparks = ["#c4f27a", "#f8cf86", "#82dc28", "#f8cf86", "#8fb7a5", "#f0825a", "#fffaf0"].map(ink);
export const IMPACT = 2.22;

function star(to: Sheet, x: number, y: number, arm: number, color: number) {
  to.set(x, y, color);
  for (let i = 1; i <= arm; i++) {
    to.set(x, y + i, color);
    to.set(x, y - i, color);
    if (i < arm || i === 1) {
      to.set(x - i, y, color);
      to.set(x + i, y, color);
    }
  }
}

function glow(to: Sheet, centre: Spot, time: number) {
  const { x, y } = centre;
  const power = smooth(0.6, IMPACT, time),
    r = 5 + 26 * power ** 3;
  const flash = Math.exp(-(((time - IMPACT - 0.06) / 0.115) ** 2));
  const extent = Math.ceil(Math.max(r * 1.5, flash * 110));
  for (let j = -extent; j <= extent; j++)
    for (let i = -extent; i <= extent; i++) {
      const d = (i / r) ** 2 + (j / (r * (1.45 - 0.46 * power))) ** 2;
      const ray = (Math.min(abs(i), abs(j)) * 12 + Math.hypot(i, j)) / 115;
      const light = Math.max(0, 1 - Math.hypot(i, j) / 109, 1 - ray * 0.45) * flash;
      const bright = clamp((1 - d) * 0.88 + 0.2 * power + 0.11 * sin(5 * time) + 0.077);
      if (light > 0.36 || light * 1.9 > threshold(i, j) + 0.17) {
        to.set(x + i, y + j, flare[Math.min(5, 2 + floor(5 * light))]);
      } else if (time < IMPACT && d <= 1 && threshold(i, j) >= (d - 0.49) * power * 1.94) {
        to.set(x + i, y + j, flare[floor(bright * 4.9 + threshold(i, j))]);
      }
    }
  if (power > 0.32 && time < IMPACT) {
    star(to, x, y, round((23 + 6 * sin(13 * time)) * power), flare[5]);
    for (let i = 0; i < 7; i++)
      for (let n = 0; n < 42; n++) {
        const a = time * 3 + (i * TAU) / 7 + n * 0.023,
          length = r * 0.81 + 4 + sin(a * 3) * 4;
        to.set(x + cos(a) * length, y + sin(a) * length * 0.86, sparks[i]);
      }
  }
}

/** Prepare the tree once, then pull its pixels in clusters around the glowing hollow. */
function canopy(width: number, height: number, ground: number, size: number, centre: Spot) {
  const tree = new Raster(width, height);
  oak(tree, ground, size);
  const raw = tree.finish().getContext("2d")!.getImageData(0, 0, width, height);
  const random = seeded(523);
  const grid = Math.ceil(width / 4);
  const patches = Array.from({ length: grid * Math.ceil(height / 4) }, () => ({
    delay: random(),
    stop: 2.15 + random() * 0.07,
    roll: 0.82 + random() * 1.65,
    z: (random() - 0.5) * 157,
  }));
  const grains: { x: number; y: number; color: number; start: number; stop: number; roll: number; z: number }[] = [];
  new Uint32Array(raw.data.buffer).forEach((color, i) => {
    if (!color) return;
    const x = i % width,
      y = floor(i / width);
    const { delay, stop, roll, z } = patches[(x >> 2) + (y >> 2) * grid];
    const green = ((color >> 8) & 255) > (color & 255);
    const start = y > ground - 13 ? 1.73 + delay * 0.25 : green ? 0.84 + delay * 0.63 + (0.19 * y) / height : 1.53 + delay * 0.35;
    grains.push({ x, y, color, start, stop, roll, z });
  });
  const leaves = Array.from({ length: 144 }, () => ({ a: random() * TAU, r: 74 + 62 * random(), delay: 0.68 + 0.81 * random() }));
  return (to: Sheet, t: number) => {
    const gather = smooth(0.84, 2.14, t);
    for (const { x, y, color, start, stop, roll, z } of grains) {
      const u = smooth(start, stop, t);
      if (u === 1) continue;
      const swing = smooth(0, 0.47, t) * smooth(ground - 25, ground - 190 * size, y);
      const sway = (2.45 * sin(t * 4.2 + 0.014 * y) + 0.66 * sin(y * 0.071 + 7.5 * t) + gather * 2 * sin(24 * t)) * swing;
      if (!u) {
        to.set(x + round(sway), y, color);
        continue;
      }
      const a = u * roll,
        d = 1 - u * u,
        dx = x + sway - centre.x,
        dy = y - centre.y;
      const xx = d * (dx * cos(a) - z * sin(a) + 44 * u * sin(2 * a + roll));
      const zz = d * (z * cos(a) + dx * sin(a) - z);
      const yy = d * (dy * (1 - 0.35 * u) + 26 * u * sin(roll * 7 + 4 * u));
      const f = 570 / (570 - zz);
      to.set(centre.x + f * xx, centre.y + f * yy, u > 0.92 ? sparks[round(roll * 58) % 6] : color);
    }
    return (ctx: CanvasRenderingContext2D) => {
      leaves.forEach(({ a, r, delay }, i) => {
        const u = smooth(delay, IMPACT, t);
        if (!u || u === 1) return;
        const x = centre.x + r * size * (1 - u * u) * cos(a + 1.2 * u);
        const y = centre.y + (1 - u) * size * (-100 + 70 * sin(a + 1.2 * u));
        leaf(ctx, x, y, floor(t * 7 + i), i % 6 ? "green" : "gold");
      });
    };
  };
}

/** The strands fly out from the hollow and ease back onto their exact interactive coordinates. */
function scatter(target: Sheet, centre: Spot, fill: Set<number>) {
  const { width, height, data } = target;
  const random = seeded(197);
  const dust = Array.from({ length: 910 }, () => ({ a: random() * TAU, r: 81 + 284 * random(), z: random() - 0.5, life: 0.55 + 1.82 * random() }));
  const times = new Float32Array(data.length);
  const strands: { x: number; y: number; angle: number; z: number; start: number; stop: number; radius: number; color: number }[] = [];
  data.forEach((color, i) => {
    if (!color) return;
    const x = i % width,
      y = floor(i / width),
      dist = abs(x - width / 2) / width;
    times[i] = 3.49 + dist * 0.78 + random() * 0.83;
    if (fill.has(color) || random() > 0.55) return;
    const k = random();
    strands.push({
      x,
      y,
      color,
      angle: Math.atan2(y - height / 2, x - width / 2) + 0.77 * (k - 0.5),
      z: (random() - 0.5) * 340,
      start: 2.28 + 0.42 * k,
      stop: 3.71 + 0.75 * k + 0.58 * dist,
      radius: 138 + random() * 196,
    });
  });
  return (to: Sheet, t: number) => {
    const r = t - IMPACT;
    if (r <= 0) return;
    for (let i = 0; i < data.length; i++) if (data[i] && t >= times[i]) to.data[i] = data[i];
    for (const { x, y, color, angle, z, start, stop, radius } of strands) {
      if (t < start || t >= stop) continue;
      const f = smooth(start, stop, t),
        settle = smooth(0.24, 1, f);
      const reach = (radius * (1 - Math.exp(-6.5 * (t - start))) * 650) / (650 - z * sin(PI * f));
      const a = angle + 0.87 * (f - 0.52);
      const xx = centre.x + cos(a) * reach * Math.min(1, width / 475);
      const yy = lerp(centre.y, height / 2, smooth(0, 0.37, f)) + sin(a) * reach * 0.56 - 42 * sin(PI * f);
      to.set(lerp(xx, x, settle), lerp(yy, y, settle), f < 0.41 ? sparks[floor(radius) % 7] : color);
    }
    dust.forEach(({ a, r: reach, z, life }, i) => {
      if (r >= life) return;
      const dist = (1 - Math.exp(-3.31 * r)) * reach;
      const f = 560 / (560 - z * dist);
      const x = centre.x + f * dist * cos(a),
        y = centre.y + f * dist * (0.73 * sin(a) - 0.47) + 73 * r * r;
      star(to, x, y, i % 41 === 0 ? round(smooth(life, 0.17, r) * 3) : 0, sparks[i % 7]);
    });
  };
}

export function burst(target: Sheet, rooms: readonly (Spot & { r: number })[], fill: Set<number>) {
  const { width, height } = target;
  const size = Math.min((height - 71) / 225, width / 248, 1.15);
  const ground = round((height + 15 + 225 * size) / 2);
  const centre = { x: floor(width / 2) + round(2 * size), y: ground - round(46 * size) };
  const foot = centre.x - 60 * size;
  const tree = canopy(width, height, ground, size, centre);
  const fly = scatter(target, centre, fill);
  return (ctx: CanvasRenderingContext2D, to: Sheet, t: number, dest: Spot) => {
    const foliage = t < IMPACT ? tree(to, t) : null;
    fly(to, t);
    if (t < IMPACT + 0.35) glow(to, centre, t);
    pages(to, t, rooms);
    ctx.putImageData(to.image, 0, 0);
    foliage?.(ctx);
    const u = smooth(2.03, 3.18, t),
      v = smooth(3.16, 4.82, t);
    const x = lerp(lerp(foot, centre.x - 16, u), dest.x - 10, v);
    const y = lerp(lerp(ground + 2, height * 0.59, u), dest.y + 3, v) - 55 * sin(PI * u) - 35 * sin(PI * v);
    if (t > 2.12 && t < 4.33) {
      const r = round(18 * smooth(2.12, 2.4, t) * smooth(4.33, 3.92, t));
      ctx.fillStyle = "#82dc28";
      ctx.fillRect(round(x + 9) - r, round(y) + 2, 2 * r, 2);
      ctx.fillStyle = "#eefab0";
      ctx.fillRect(round(x + 9) - r, round(y) + 1, 2 * r, 1);
    }
    squirrel(ctx, x, y, {
      eyesShut: (t > 0.55 && t < 0.69) || (t > 2.17 && t < 2.32),
      load: t < 3.86 || t > 4.48 ? "acorn" : "brief",
      running: t > 1.9 && t < 4.75 ? t : undefined,
      flip: t > 3.24 && (t < 4.6 ? dest.x < centre.x : dest.x > centre.x),
    });
  };
}
