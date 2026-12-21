"use client";

import { useEffect, useRef } from "react";

import { BOOK_TINTS, LAMP, NIGHT, WINDOW_TINTS } from "@/lib/landing/palette";
import { mulberry32 } from "@/lib/landing/random";
import {
  CELL,
  horizonOf,
  isLit,
  litRatio,
  makeSkyline,
  ridgeHeight,
  windowHash,
  windowOf,
  type Building,
  type Frame,
  type Window,
} from "@/lib/landing/seoul";

import { useMotionAllowed } from "./hooks";
import { useScrollProgress } from "./scroll-progress";
import { STORY_ATTR, STORY_SCENES } from "./story";

/** Matches Tailwind's `lg`: the scroll story only shows from here up. */
const WIDE = "(min-width: 1024px)";
/** Extra city on each side of the window, so the layers can slide. */
const MARGIN = 80;
/** How often the lit windows are redrawn (people switching lamps on and off). */
const WINDOWS_EVERY_MS = 450;

type Layer = { canvas: HTMLCanvasElement; ctx: CanvasRenderingContext2D; width: number; height: number };

function makeLayer(width: number, height: number, dpr: number): Layer | null {
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.ceil(width * dpr));
  canvas.height = Math.max(1, Math.ceil(height * dpr));
  const ctx = canvas.getContext("2d");
  if (!ctx) return null;
  ctx.scale(dpr, dpr);
  return { canvas, ctx, width, height };
}

/** Scene position 0..5: the story's progress, then the sign-in coming up. */
function readStage(progress: number): number {
  const story = document.querySelector(`[${STORY_ATTR}]`);
  const rect = story?.getBoundingClientRect();
  if (!rect || rect.height === 0) return 5;
  const past = (window.innerHeight - rect.bottom) / window.innerHeight;
  return progress * (STORY_SCENES - 1) + Math.min(1, Math.max(0, past));
}

function archPath(ctx: CanvasRenderingContext2D, w: Window, inset = 0) {
  const cx = (w.left + w.right) / 2;
  const spring = w.top + w.radius;
  ctx.beginPath();
  ctx.moveTo(w.left + inset, w.sill);
  ctx.lineTo(w.left + inset, spring);
  ctx.arc(cx, spring, w.radius - inset, Math.PI, 0);
  ctx.lineTo(w.right - inset, w.sill);
  ctx.closePath();
}

/** The library wall: rows of book spines on dark shelves, warmed by the lamp. */
function paintInterior(layer: Layer, frame: Frame, win: Window, lamp: [number, number]) {
  const { ctx } = layer;
  const { width, height } = frame;
  const random = mulberry32(7);
  ctx.fillStyle = NIGHT.wall;
  ctx.fillRect(0, 0, width, height);
  const row = Math.max(90, height * 0.15);
  for (let top = height * 0.03; top < height; top += row) {
    const base = top + row - 10;
    let x = 0;
    while (x < width) {
      const w = 7 + random() * 12;
      const h = (row - 22) * (0.68 + random() * 0.3);
      if (random() > 0.95) {
        x += w * 2; // a gap on the shelf
        continue;
      }
      ctx.fillStyle = BOOK_TINTS[Math.floor(random() * BOOK_TINTS.length)];
      ctx.fillRect(x, base - h, w - 1, h);
      ctx.fillStyle = "rgba(255, 255, 255, 0.05)";
      ctx.fillRect(x, base - h, 1, h);
      if (random() > 0.6) {
        ctx.fillStyle = "rgba(214, 172, 96, 0.35)";
        ctx.fillRect(x + 1, base - h + 6, w - 3, 1.5);
        ctx.fillRect(x + 1, base - 10, w - 3, 1.5);
      }
      x += w;
    }
    ctx.fillStyle = NIGHT.shelf;
    ctx.fillRect(0, base, width, 10);
    ctx.fillStyle = "rgba(255, 210, 150, 0.06)";
    ctx.fillRect(0, base, width, 1);
  }
  // Dim it all, then let the lamp warm the part of the wall near it.
  ctx.fillStyle = "rgba(4, 3, 8, 0.55)";
  ctx.fillRect(0, 0, width, height);
  const glow = ctx.createRadialGradient(lamp[0], lamp[1], 0, lamp[0], lamp[1], height * 0.85);
  glow.addColorStop(0, "rgba(255, 179, 92, 0.22)");
  glow.addColorStop(0.5, "rgba(255, 150, 70, 0.07)");
  glow.addColorStop(1, "rgba(255, 150, 70, 0)");
  ctx.globalCompositeOperation = "lighter";
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, width, height);
  ctx.globalCompositeOperation = "source-over";
  // The window's deep reveal: a soft shadow just around the opening.
  ctx.save();
  archPath(ctx, win, -18);
  ctx.fillStyle = "rgba(0, 0, 0, 0.45)";
  ctx.fill();
  ctx.restore();
}

/** Night sky inside the window: deep blue above, the city's warm haze at the horizon, a crescent moon. */
function paintSky(layer: Layer, win: Window, horizon: number) {
  const { ctx } = layer;
  const sky = ctx.createLinearGradient(0, win.top, 0, horizon);
  sky.addColorStop(0, NIGHT.skyTop);
  sky.addColorStop(0.55, NIGHT.skyMid);
  sky.addColorStop(0.88, NIGHT.skyLow);
  sky.addColorStop(1, NIGHT.horizonGlow);
  ctx.fillStyle = sky;
  ctx.fillRect(0, 0, layer.width, layer.height);
  const mx = win.right - win.radius * 0.42;
  const my = win.top + win.radius * 0.55;
  const halo = ctx.createRadialGradient(mx, my, 0, mx, my, 90);
  halo.addColorStop(0, "rgba(255, 240, 210, 0.18)");
  halo.addColorStop(1, "rgba(255, 240, 210, 0)");
  ctx.fillStyle = halo;
  ctx.fillRect(mx - 90, my - 90, 180, 180);
  const moon = makeLayer(40, 40, 2);
  if (moon) {
    moon.ctx.fillStyle = "#f4ebd3";
    moon.ctx.beginPath();
    moon.ctx.arc(20, 20, 13, 0, Math.PI * 2);
    moon.ctx.fill();
    moon.ctx.globalCompositeOperation = "destination-out";
    moon.ctx.beginPath();
    moon.ctx.arc(26, 16, 12, 0, Math.PI * 2);
    moon.ctx.fill();
    ctx.drawImage(moon.canvas, mx - 20, my - 20, 40, 40);
  }
}

/** Mountain ridge with Namsan and N Seoul Tower's silhouette. */
function paintMountains(layer: Layer, span: number, height: number, namsanAt: number) {
  const { ctx } = layer;
  const base = layer.height;
  ctx.fillStyle = NIGHT.mountain;
  ctx.beginPath();
  ctx.moveTo(0, base);
  for (let x = 0; x <= span; x += 6) ctx.lineTo(x, base - ridgeHeight(x, span, height, namsanAt));
  ctx.lineTo(span, base);
  ctx.closePath();
  ctx.fill();
  const peak = base - ridgeHeight(namsanAt, span, height, namsanAt);
  const shaft = height * 0.12;
  ctx.fillStyle = "#0e1124";
  ctx.fillRect(namsanAt - 2.5, peak - shaft, 5, shaft);
  ctx.beginPath();
  ctx.ellipse(namsanAt, peak - shaft + 4, 11, 5, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillRect(namsanAt - 1, peak - shaft - height * 0.045, 2, height * 0.045);
}

function paintBuildings(layer: Layer, buildings: Building[], which: 0 | 1, horizon: number, top: number) {
  const { ctx } = layer;
  ctx.fillStyle = which === 0 ? NIGHT.cityFar : NIGHT.cityNear;
  for (const b of buildings) {
    if (b.layer !== which) continue;
    ctx.fillRect(b.x, horizon - top - b.height, b.width, b.height);
    if (which === 1 && b.seed > 0.7) ctx.fillRect(b.x + b.width * 0.4, horizon - top - b.height - 8, 2, 8); // antenna
  }
  if (which === 0) {
    // Far windows: a fixed scatter of faint dots.
    for (const b of buildings) {
      if (b.layer !== 0) continue;
      for (let r = 0; r < b.height / 7; r++) {
        for (let c = 0; c < b.width / 6; c++) {
          const h = windowHash(b.seed, c, r);
          if (h > 0.22) continue;
          ctx.fillStyle = h < 0.05 ? "rgba(207, 227, 255, 0.35)" : "rgba(255, 213, 138, 0.3)";
          ctx.fillRect(b.x + 3 + c * 6, horizon - top - b.height + 4 + r * 7, 2, 2);
        }
      }
    }
  }
}

function paintWindows(layer: Layer, buildings: Building[], horizon: number, top: number, ratio: number, time: number) {
  const { ctx } = layer;
  ctx.clearRect(0, 0, layer.width, layer.height);
  for (const b of buildings) {
    if (b.layer !== 1) continue;
    const roof = horizon - top - b.height;
    for (let r = 0; r < b.rows; r++) {
      for (let c = 0; c < b.cols; c++) {
        const h = windowHash(b.seed, c, r);
        if (!isLit(h, ratio, time)) continue;
        ctx.fillStyle = WINDOW_TINTS[Math.floor(h * 997) % WINDOW_TINTS.length];
        ctx.globalAlpha = 0.55 + 0.45 * ((h * 13) % 1);
        ctx.fillRect(b.x + CELL.gap + c * (CELL.w + CELL.gap), roof + CELL.gap * 2 + r * (CELL.h + CELL.gap), CELL.w, CELL.h);
      }
    }
  }
  ctx.globalAlpha = 1;
}

type Mote = { x: number; y: number; r: number; speed: number; phase: number };
type Car = { x: number; speed: number; lane: 0 | 1 };
type Cloud = { x: number; y: number; w: number; speed: number };

/**
 * The landing page's background, fixed behind everything: a library at night,
 * looking out over Seoul through a tall arched window. Bookshelves and a green
 * reading lamp inside, dust drifting in its light; outside, Namsan with N Seoul
 * Tower changing colour, high-rise windows switching on and off, cars crossing
 * a Han river bridge and the city shimmering in the water. As the story
 * scrolls, more windows light up (memories piling up) and the layers slide at
 * different depths; the pointer moves them too. Made up; no real data. Stops
 * drawing while the tab is hidden; with less motion asked for it is a still
 * picture redrawn only on scroll.
 */
export function NightLibrary() {
  const canvas = useRef<HTMLCanvasElement>(null);
  const progress = useScrollProgress();
  const motion = useMotionAllowed();

  useEffect(() => {
    const element = canvas.current;
    let ctx: CanvasRenderingContext2D | null = null;
    try {
      ctx = element?.getContext("2d") ?? null;
    } catch {
      ctx = null; // no canvas (or a test DOM): the plain dark backdrop stays
    }
    if (!element || !ctx) return;
    const g = ctx;

    let frame: Frame = { width: 1, height: 1, wide: false };
    let win: Window = windowOf(frame);
    let horizon = 0;
    let span = 0;
    let lamp: [number, number] = [0, 0];
    let namsanAt = 0;
    let buildings: Building[] = [];
    let interior: Layer | null = null;
    let sky: Layer | null = null;
    let mountains: Layer | null = null;
    let farCity: Layer | null = null;
    let nearCity: Layer | null = null;
    let lights: Layer | null = null;
    let cityTop = 0;
    let motes: Mote[] = [];
    let cars: Car[] = [];
    let clouds: Cloud[] = [];
    let stars: [number, number, number][] = [];
    let lastWindows = -1e9;
    let lastRatio = -1;

    const build = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      frame = { width: window.innerWidth, height: window.innerHeight, wide: window.matchMedia(WIDE).matches };
      const { width, height } = frame;
      element.width = Math.round(width * dpr);
      element.height = Math.round(height * dpr);
      g.setTransform(dpr, 0, 0, dpr, 0, 0);
      win = windowOf(frame);
      horizon = horizonOf(frame);
      span = win.right - win.left + MARGIN * 2;
      lamp = [win.left + (win.right - win.left) * (frame.wide ? 0.1 : 0.16), win.sill];
      namsanAt = MARGIN + (win.right - win.left) * 0.2;
      buildings = makeSkyline(span, height);
      cityTop = horizon - height * 0.5;
      const random = mulberry32(11);

      interior = makeLayer(width, height, dpr);
      if (interior) paintInterior(interior, frame, win, [lamp[0], lamp[1] - 40]);
      sky = makeLayer(width, horizon, dpr);
      if (sky) paintSky(sky, win, horizon);
      mountains = makeLayer(span, height * 0.25, Math.min(dpr, 1.5));
      if (mountains) paintMountains(mountains, span, height, namsanAt);
      farCity = makeLayer(span, horizon - cityTop, Math.min(dpr, 1.5));
      if (farCity) paintBuildings(farCity, buildings, 0, horizon, cityTop);
      nearCity = makeLayer(span, horizon - cityTop, Math.min(dpr, 1.5));
      if (nearCity) paintBuildings(nearCity, buildings, 1, horizon, cityTop);
      lights = makeLayer(span, horizon - cityTop, Math.min(dpr, 1.5));
      lastRatio = -1;

      stars = Array.from({ length: 46 }, () => [
        win.left + random() * (win.right - win.left),
        win.top + random() * (horizon - win.top - height * 0.2),
        random(),
      ]);
      motes = Array.from({ length: 70 }, () => ({
        x: random() * width,
        y: random() * height,
        r: 0.6 + random() * 1.4,
        speed: 4 + random() * 9,
        phase: random() * 100,
      }));
      cars = Array.from({ length: 22 }, (_, i) => ({
        x: random() * span,
        speed: 28 + random() * 40,
        lane: (i % 2) as 0 | 1,
      }));
      clouds = Array.from({ length: 4 }, () => ({
        x: random() * span,
        y: win.top + win.radius * (0.5 + random() * 0.9),
        w: 160 + random() * 220,
        speed: 3 + random() * 5,
      }));
    };

    const pointer = { x: 0, y: 0, tx: 0, ty: 0 };
    const onPointer = (event: PointerEvent) => {
      pointer.tx = (event.clientX / frame.width) * 2 - 1;
      pointer.ty = (event.clientY / frame.height) * 2 - 1;
    };

    let time = 0;
    let last = 0;
    let raf = 0;
    let eased = 0;

    const render = (now: number) => {
      const dt = last ? Math.min((now - last) / 1000, 0.05) : 0;
      last = now;
      if (motion) time += dt;
      const stage = readStage(progress.current ?? 0);
      eased = motion ? eased + (stage - eased) * Math.min(1, dt * 3) : stage;
      pointer.x += (pointer.tx - pointer.x) * Math.min(1, dt * 2.5);
      pointer.y += (pointer.ty - pointer.y) * Math.min(1, dt * 2.5);
      const { width, height } = frame;
      const slide = (depth: number) => win.left - MARGIN - (eased / 5) * 50 * depth - pointer.x * 16 * depth;

      if (interior) g.drawImage(interior.canvas, 0, 0, width, height);

      // Everything outside, seen through the window.
      g.save();
      archPath(g, win);
      g.clip();
      if (sky) g.drawImage(sky.canvas, 0, 0, width, horizon);
      for (const [x, y, s] of stars) {
        g.globalAlpha = 0.25 + 0.45 * (0.5 + 0.5 * Math.sin(time * (0.6 + s) + s * 40));
        g.fillStyle = "#e8ecff";
        g.fillRect(x - pointer.x * 3, y, s > 0.85 ? 1.6 : 1, s > 0.85 ? 1.6 : 1);
      }
      g.globalAlpha = 1;
      for (const cloud of clouds) {
        cloud.x = (cloud.x + cloud.speed * dt) % (span + cloud.w);
        const cx = slide(0.1) + cloud.x - cloud.w / 2;
        const fill = g.createRadialGradient(cx, cloud.y, 0, cx, cloud.y, cloud.w / 2);
        fill.addColorStop(0, "rgba(150, 110, 150, 0.10)");
        fill.addColorStop(1, "rgba(150, 110, 150, 0)");
        g.save();
        g.translate(cx, cloud.y);
        g.scale(1, 0.28);
        g.translate(-cx, -cloud.y);
        g.fillStyle = fill;
        g.fillRect(cx - cloud.w / 2, cloud.y - cloud.w / 2, cloud.w, cloud.w);
        g.restore();
      }

      // Namsan and N Seoul Tower: the observation deck glows in slowly changing colours.
      const mx = slide(0.2);
      if (mountains) g.drawImage(mountains.canvas, mx, horizon - mountains.height, mountains.width, mountains.height);
      const peak = horizon - ridgeHeight(namsanAt, span, height, namsanAt);
      const deckY = peak - height * 0.12 + 4;
      const hue = (time * 14 + 200) % 360;
      const deck = g.createRadialGradient(mx + namsanAt, deckY, 0, mx + namsanAt, deckY, 30);
      deck.addColorStop(0, `hsla(${hue}, 85%, 70%, 0.9)`);
      deck.addColorStop(0.25, `hsla(${hue}, 85%, 60%, 0.35)`);
      deck.addColorStop(1, `hsla(${hue}, 85%, 60%, 0)`);
      g.fillStyle = deck;
      g.fillRect(mx + namsanAt - 30, deckY - 30, 60, 60);
      g.fillStyle = `hsla(${hue}, 90%, 78%, 0.95)`;
      g.fillRect(mx + namsanAt - 9, deckY - 1, 18, 2);
      const blink = Math.sin(time * 3) > 0.6 ? 1 : 0.15;
      g.fillStyle = `rgba(255, 60, 60, ${blink})`;
      g.beginPath();
      g.arc(mx + namsanAt, peak - height * 0.165, 1.8, 0, Math.PI * 2);
      g.fill();

      // City: far, then near with its lit windows (redrawn now and then, as lamps go on and off).
      const cityH = horizon - cityTop;
      if (farCity) g.drawImage(farCity.canvas, slide(0.35), cityTop, span, cityH);
      const nx = slide(0.6);
      if (nearCity) g.drawImage(nearCity.canvas, nx, cityTop, span, cityH);
      const ratio = litRatio(eased);
      if (lights && (now - lastWindows > WINDOWS_EVERY_MS || Math.abs(ratio - lastRatio) > 0.01)) {
        paintWindows(lights, buildings, horizon, cityTop, ratio, time);
        lastWindows = now;
        lastRatio = ratio;
      }
      if (lights) g.drawImage(lights.canvas, nx, cityTop, span, cityH);
      for (const b of buildings) {
        if (!b.beacon) continue;
        g.fillStyle = `rgba(255, 70, 60, ${0.25 + 0.75 * Math.max(0, Math.sin(time * 2.2 + b.seed * 9))})`;
        g.fillRect(nx + b.x + b.width / 2 - 1, horizon - b.height - 3, 2, 2);
      }

      // The Han: dark water mirroring the lit windows, rippling.
      const water = g.createLinearGradient(0, horizon, 0, win.sill);
      water.addColorStop(0, "#141a3a");
      water.addColorStop(1, NIGHT.river);
      g.fillStyle = water;
      g.fillRect(win.left, horizon, win.right - win.left, win.sill - horizon);
      if (lights) {
        const scale = lights.canvas.height / cityH;
        for (let y = horizon; y < win.sill; y += 3) {
          const depth = (y - horizon) / (win.sill - horizon);
          const source = cityH - (y - horizon) * 1.5;
          if (source < 0) break;
          g.globalAlpha = 0.2 * (1 - depth);
          const ripple = Math.sin(time * 1.8 + y * 0.35) * (2 + depth * 6);
          g.drawImage(lights.canvas, 0, source * scale, lights.canvas.width, 4.5 * scale, nx + ripple, y, span, 3);
          g.drawImage(lights.canvas, 0, source * scale, lights.canvas.width, 4.5 * scale, nx - ripple * 0.6 + 2, y + 1, span, 2);
        }
        g.globalAlpha = 1;
      }

      // A bridge low over the water: lamps along the deck, cars both ways.
      const bridgeY = horizon + (win.sill - horizon) * 0.32;
      const bx = slide(0.8);
      g.fillStyle = "#0a0c1c";
      g.fillRect(bx, bridgeY, span, 4);
      for (let x = 10; x < span; x += 90) g.fillRect(bx + x, bridgeY + 4, 5, win.sill - bridgeY);
      for (let x = 0; x < span; x += 24) {
        g.fillStyle = "rgba(255, 196, 120, 0.85)";
        g.fillRect(bx + x, bridgeY - 1.5, 1.5, 1.5);
      }
      for (const car of cars) {
        car.x = (car.x + (car.lane === 0 ? 1 : -1) * car.speed * dt + span) % span;
        g.fillStyle = car.lane === 0 ? "rgba(255, 248, 230, 0.95)" : "rgba(255, 70, 60, 0.9)";
        g.fillRect(bx + car.x, bridgeY + (car.lane === 0 ? 0.5 : 2), car.lane === 0 ? 3 : 2.5, 1.2);
      }
      // A faint reflection on the glass.
      const glass = g.createLinearGradient(win.left, win.top, win.right, win.sill);
      glass.addColorStop(0, "rgba(255, 255, 255, 0.035)");
      glass.addColorStop(0.5, "rgba(255, 255, 255, 0)");
      glass.addColorStop(1, "rgba(255, 220, 170, 0.03)");
      g.fillStyle = glass;
      g.fillRect(win.left, win.top, win.right - win.left, win.sill - win.top);
      g.restore();

      // Window frame: the arch, a centre mullion, the transom where the arch springs, and the sill.
      g.strokeStyle = NIGHT.frame;
      g.lineWidth = 14;
      archPath(g, win);
      g.stroke();
      g.strokeStyle = "rgba(255, 190, 120, 0.08)";
      g.lineWidth = 1;
      archPath(g, win, 7);
      g.stroke();
      const cx = (win.left + win.right) / 2;
      g.fillStyle = NIGHT.frame;
      g.fillRect(cx - 3, win.top, 6, win.sill - win.top);
      g.fillRect(win.left, win.top + win.radius - 3, win.right - win.left, 6);
      g.fillStyle = "#1c1611";
      g.fillRect(win.left - 22, win.sill, win.right - win.left + 44, 14);
      g.fillStyle = "rgba(255, 200, 140, 0.12)";
      g.fillRect(win.left - 22, win.sill, win.right - win.left + 44, 1);

      // The green reading lamp on the sill, its light pooling below.
      const unit = Math.min(width, height);
      const [lx, ly] = lamp;
      const pool = g.createRadialGradient(lx, ly, 0, lx, ly, unit * 0.35);
      pool.addColorStop(0, "rgba(255, 196, 120, 0.30)");
      pool.addColorStop(1, "rgba(255, 196, 120, 0)");
      g.globalCompositeOperation = "lighter";
      g.fillStyle = pool;
      g.fillRect(lx - unit * 0.35, ly - unit * 0.35, unit * 0.7, unit * 0.7);
      g.globalCompositeOperation = "source-over";
      const s = unit * 0.06;
      g.fillStyle = "#6b5426";
      g.beginPath();
      g.ellipse(lx, ly - 2, s * 0.45, s * 0.1, 0, 0, Math.PI * 2);
      g.fill();
      g.fillRect(lx - 1.5, ly - s * 0.9, 3, s * 0.9);
      const shade = g.createLinearGradient(0, ly - s * 1.25, 0, ly - s * 0.8);
      shade.addColorStop(0, "#3f8a4c");
      shade.addColorStop(1, "#163d22");
      g.fillStyle = shade;
      g.beginPath();
      g.ellipse(lx, ly - s * 0.85, s * 0.75, s * 0.42, 0, Math.PI, 0);
      g.fill();
      g.fillStyle = "rgba(255, 220, 160, 0.9)";
      g.fillRect(lx - s * 0.6, ly - s * 0.86, s * 1.2, 1.5);

      // Dust drifting up through the lamplight.
      g.globalCompositeOperation = "lighter";
      for (const mote of motes) {
        if (motion) {
          mote.y -= mote.speed * dt;
          if (mote.y < -10) mote.y = height + 10;
        }
        const x = mote.x + Math.sin(time * 0.4 + mote.phase) * 14;
        const near = Math.max(0, 1 - Math.hypot(x - lx, mote.y - ly) / (unit * 0.75));
        if (near <= 0) continue;
        g.globalAlpha = near * (0.35 + 0.35 * Math.sin(time * 1.3 + mote.phase));
        g.fillStyle = LAMP;
        g.beginPath();
        g.arc(x, mote.y, mote.r, 0, Math.PI * 2);
        g.fill();
      }
      g.globalAlpha = 1;
      g.globalCompositeOperation = "source-over";
    };

    const loop = (now: number) => {
      render(now);
      raf = window.requestAnimationFrame(loop);
    };
    const start = () => {
      if (raf || document.visibilityState === "hidden") return;
      last = 0;
      raf = window.requestAnimationFrame(loop);
    };
    const stop = () => {
      if (raf) window.cancelAnimationFrame(raf);
      raf = 0;
    };
    const onVisibility = () => (document.visibilityState === "hidden" ? stop() : start());
    const still = () => {
      if (raf) return;
      raf = window.requestAnimationFrame((now) => {
        raf = 0;
        render(now);
      });
    };
    const onResize = () => {
      build();
      if (!motion) still();
    };

    build();
    window.addEventListener("resize", onResize);
    if (motion) {
      window.addEventListener("pointermove", onPointer, { passive: true });
      document.addEventListener("visibilitychange", onVisibility);
      start();
    } else {
      window.addEventListener("scroll", still, { passive: true });
      still();
    }
    element.dataset.ready = "true";

    return () => {
      stop();
      window.removeEventListener("resize", onResize);
      window.removeEventListener("pointermove", onPointer);
      document.removeEventListener("visibilitychange", onVisibility);
      window.removeEventListener("scroll", still);
    };
  }, [motion, progress]);

  return (
    <div aria-hidden className="pointer-events-none fixed inset-0 -z-10 overflow-hidden bg-space">
      <canvas
        ref={canvas}
        className="absolute inset-0 size-full opacity-0 transition-opacity duration-[1800ms] data-[ready=true]:opacity-100"
      />
      {/* Keeps the copy on the left readable over the shelves, and a fine grain over everything. */}
      <div className="absolute inset-0 hidden bg-linear-to-r from-space/80 via-space/25 to-transparent lg:block" />
      {/* Phones: the copy sits at the top, over the window, so darken from the top down. */}
      <div className="absolute inset-0 bg-linear-to-b from-space/85 via-space/45 to-space/10 lg:hidden" />
      <div className="grain absolute inset-0" />
    </div>
  );
}
