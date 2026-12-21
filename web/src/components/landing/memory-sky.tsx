"use client";

import { useEffect, useRef } from "react";

import { linkAlpha, makeDots, PHASES, target, type Dot, type Frame } from "@/lib/landing/constellation";
import { MEMORY_TINTS, rgbList } from "@/lib/landing/palette";

import { useMotionAllowed } from "./hooks";
import { useScrollProgress } from "./scroll-progress";
import { STORY_ATTR, STORY_SCENES } from "./story";

/** Matches Tailwind's `lg`: the scroll story only shows from here up. */
const WIDE = "(min-width: 1024px)";
/** Links fade out beyond this distance (CSS px). */
const REACH = 140;
/** The pointer pushes dots away within this radius (CSS px). */
const PUSH_RADIUS = 140;
/** Most lights travelling along links at once. */
const MAX_SPARKS = 7;

type Spark = { from: number; to: number; age: number; life: number };

/** One soft glowing disc per colour, drawn once and stamped for every dot. */
function makeGlows(): HTMLCanvasElement[] {
  return MEMORY_TINTS.map((hex) => {
    const glow = document.createElement("canvas");
    glow.width = glow.height = 64;
    const g = glow.getContext("2d");
    if (!g) return glow;
    const rgb = rgbList(hex);
    const fill = g.createRadialGradient(32, 32, 0, 32, 32, 32);
    fill.addColorStop(0, "rgba(255, 255, 255, 1)");
    fill.addColorStop(0.12, `rgba(${rgb}, 0.95)`);
    fill.addColorStop(0.4, `rgba(${rgb}, 0.25)`);
    fill.addColorStop(1, `rgba(${rgb}, 0)`);
    g.fillStyle = fill;
    g.fillRect(0, 0, 64, 64);
    return glow;
  });
}

/** Scene position 0..PHASES-1: the story's progress, then the sign-in coming up. */
function readStage(progress: number): number {
  const story = document.querySelector(`[${STORY_ATTR}]`);
  const rect = story?.getBoundingClientRect();
  if (!rect || rect.height === 0) return PHASES - 1; // narrow: only the sign-in shows
  const past = (window.innerHeight - rect.bottom) / window.innerHeight; // 0 → 1 as the sign-in slides up
  return progress * (STORY_SCENES - 1) + Math.min(1, Math.max(0, past));
}

/**
 * The landing page's background, fixed behind everything: slow colour clouds
 * (CSS) and a constellation of made-up memory dots (canvas) that link up,
 * gather into a new shape for each scene of the scroll story, keep wandering on
 * their own, and move out of the pointer's way. Decoration only: no real data.
 * Stops drawing while the tab is hidden; with less motion asked for it draws a
 * still picture that only changes as the page scrolls.
 */
export function MemorySky() {
  const canvas = useRef<HTMLCanvasElement>(null);
  const progress = useScrollProgress();
  const motion = useMotionAllowed();

  useEffect(() => {
    const element = canvas.current;
    let ctx: CanvasRenderingContext2D | null = null;
    try {
      ctx = element?.getContext("2d") ?? null;
    } catch {
      ctx = null; // no canvas support (or a test DOM): the colour clouds still show
    }
    if (!element || !ctx) return;
    const draw2d = ctx;

    const glows = makeGlows();
    const tints = MEMORY_TINTS.map(rgbList);
    let dots: Dot[] = [];
    let xs = new Float32Array(0);
    let ys = new Float32Array(0);
    let frame: Frame = { width: 1, height: 1, wide: false };
    let placed = false;

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      frame = { width: window.innerWidth, height: window.innerHeight, wide: window.matchMedia(WIDE).matches };
      element.width = Math.round(frame.width * dpr);
      element.height = Math.round(frame.height * dpr);
      draw2d.setTransform(dpr, 0, 0, dpr, 0, 0);
      const count = Math.round(Math.min(230, Math.max(70, (frame.width * frame.height) / 6500)));
      if (count !== dots.length) {
        dots = makeDots(count);
        xs = new Float32Array(count);
        ys = new Float32Array(count);
        placed = false;
      }
    };

    const pointer = { x: -9999, y: -9999 };
    const onPointer = (event: PointerEvent) => {
      pointer.x = event.clientX;
      pointer.y = event.clientY;
    };
    const onLeave = () => {
      pointer.x = pointer.y = -9999;
    };

    const sparks: Spark[] = [];
    let spawnIn = 0.4;
    let time = 0;
    let last = 0;
    let raf = 0;

    const render = (now: number) => {
      const dt = last ? Math.min((now - last) / 1000, 0.05) : 0;
      last = now;
      if (motion) time += dt;
      const stage = readStage(progress.current ?? 0);
      const { width, height } = frame;

      // Move every dot towards its place; each at its own pace, so shapes form organically.
      for (let i = 0; i < dots.length; i++) {
        const [tx, ty] = target(dots[i], i, stage, frame, time);
        if (!placed || !motion) {
          xs[i] = tx;
          ys[i] = ty;
          continue;
        }
        const k = 1 - Math.exp(-dt * dots[i].pace);
        xs[i] += (tx - xs[i]) * k;
        ys[i] += (ty - ys[i]) * k;
        const dx = xs[i] - pointer.x;
        const dy = ys[i] - pointer.y;
        const d2 = dx * dx + dy * dy;
        if (d2 < PUSH_RADIUS * PUSH_RADIUS && d2 > 1) {
          const d = Math.sqrt(d2);
          const push = (1 - d / PUSH_RADIUS) * 26 * dt * 6;
          xs[i] += (dx / d) * push;
          ys[i] += (dy / d) * push;
        }
      }
      placed = true;

      draw2d.clearRect(0, 0, width, height);
      draw2d.globalCompositeOperation = "lighter";

      // Links between near dots, tinted by the first dot's colour.
      draw2d.lineWidth = 0.7;
      for (let i = 0; i < dots.length; i++) {
        for (let j = i + 1; j < dots.length; j++) {
          const dx = xs[i] - xs[j];
          const dy = ys[i] - ys[j];
          if (Math.abs(dx) > REACH || Math.abs(dy) > REACH) continue;
          const alpha = linkAlpha(Math.sqrt(dx * dx + dy * dy), REACH) * 0.42;
          if (alpha < 0.01) continue;
          draw2d.strokeStyle = `rgba(${tints[dots[i].tone]}, ${alpha.toFixed(3)})`;
          draw2d.beginPath();
          draw2d.moveTo(xs[i], ys[i]);
          draw2d.lineTo(xs[j], ys[j]);
          draw2d.stroke();
        }
      }

      // Links to the pointer: the visitor becomes one more node.
      if (motion && pointer.x > -1000) {
        for (let i = 0; i < dots.length; i++) {
          const dx = xs[i] - pointer.x;
          const dy = ys[i] - pointer.y;
          const alpha = linkAlpha(Math.sqrt(dx * dx + dy * dy), PUSH_RADIUS * 1.3) * 0.5;
          if (alpha < 0.02) continue;
          draw2d.strokeStyle = `rgba(${tints[dots[i].tone]}, ${alpha.toFixed(3)})`;
          draw2d.beginPath();
          draw2d.moveTo(xs[i], ys[i]);
          draw2d.lineTo(pointer.x, pointer.y);
          draw2d.stroke();
        }
      }

      // Dots, each breathing a little.
      for (let i = 0; i < dots.length; i++) {
        const dot = dots[i];
        const breathe = motion ? 0.75 + 0.25 * Math.sin(time * (0.8 + dot.r2) + dot.r1 * 30) : 1;
        const r = dot.size * 6 * breathe;
        draw2d.globalAlpha = 0.55 + 0.45 * breathe;
        draw2d.drawImage(glows[dot.tone], xs[i] - r, ys[i] - r, r * 2, r * 2);
      }
      draw2d.globalAlpha = 1;

      // Lights travelling between linked dots; on the 우편함 scene, from one hub to the other.
      if (motion) {
        spawnIn -= dt;
        const inbox = Math.abs(stage - 4) < 0.5;
        if (spawnIn <= 0 && sparks.length < MAX_SPARKS && dots.length > 2) {
          spawnIn = inbox ? 0.25 : 0.5 + Math.random() * 0.6;
          const from = Math.floor(Math.random() * dots.length);
          let to = -1;
          if (inbox) {
            to = (from + 1 + 2 * Math.floor(Math.random() * (dots.length / 2 - 1))) % dots.length; // other hub
          } else {
            for (let tries = 0; tries < 12; tries++) {
              const j = Math.floor(Math.random() * dots.length);
              const d = Math.hypot(xs[from] - xs[j], ys[from] - ys[j]);
              if (j !== from && d < REACH * 1.6 && d > 20) {
                to = j;
                break;
              }
            }
          }
          if (to >= 0) sparks.push({ from, to, age: 0, life: inbox ? 1.1 : 0.9 + Math.random() * 0.6 });
        }
        for (let s = sparks.length - 1; s >= 0; s--) {
          const spark = sparks[s];
          spark.age += dt;
          const t = spark.age / spark.life;
          if (t >= 1 || spark.from >= dots.length || spark.to >= dots.length) {
            sparks.splice(s, 1);
            continue;
          }
          const e = t * t * (3 - 2 * t);
          const x = xs[spark.from] + (xs[spark.to] - xs[spark.from]) * e;
          const y = ys[spark.from] + (ys[spark.to] - ys[spark.from]) * e;
          const fade = Math.sin(Math.PI * t);
          draw2d.globalAlpha = fade;
          draw2d.drawImage(glows[dots[spark.from].tone], x - 9, y - 9, 18, 18);
          draw2d.strokeStyle = `rgba(${tints[dots[spark.from].tone]}, ${(0.5 * fade).toFixed(3)})`;
          draw2d.lineWidth = 1.2;
          draw2d.beginPath();
          draw2d.moveTo(xs[spark.from], ys[spark.from]);
          draw2d.lineTo(x, y);
          draw2d.stroke();
          draw2d.globalAlpha = 1;
        }
      }
      draw2d.globalCompositeOperation = "source-over";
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
    // Still mode: one picture, redrawn only when the page scrolls or resizes.
    const still = () => {
      if (raf) return;
      raf = window.requestAnimationFrame((now) => {
        raf = 0;
        render(now);
      });
    };

    const onResize = () => {
      resize();
      if (!motion) still();
    };
    resize();
    window.addEventListener("resize", onResize);
    if (motion) {
      window.addEventListener("pointermove", onPointer, { passive: true });
      document.addEventListener("pointerleave", onLeave);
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
      document.removeEventListener("pointerleave", onLeave);
      document.removeEventListener("visibilitychange", onVisibility);
      window.removeEventListener("scroll", still);
    };
  }, [motion, progress]);

  return (
    <div aria-hidden className="pointer-events-none fixed inset-0 -z-10 overflow-hidden bg-space">
      <div className="aurora aurora-a" />
      <div className="aurora aurora-b" />
      <div className="aurora aurora-c" />
      <canvas
        ref={canvas}
        className="absolute inset-0 size-full opacity-0 transition-opacity duration-[1800ms] data-[ready=true]:opacity-100"
      />
      {/* Keeps the copy on the left readable, and a fine grain over everything. */}
      <div className="absolute inset-0 bg-linear-to-r from-space/85 via-space/30 to-transparent" />
      <div className="grain absolute inset-0" />
    </div>
  );
}
