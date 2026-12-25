"use client";

import { useEffect, useRef } from "react";

import { cn } from "@/lib/utils";

import type { Frame, Scene, Spot } from "./pixel/raster";
import { dayScene, endScene, heroScene, mailScene, runnerScene } from "./pixel/scenes";

/** By name, so server components can ask for one: functions do not cross to the browser. */
const SCENES = {
  hero: heroScene,
  day: dayScene("all"),
  evening: dayScene(0),
  night: dayScene(1),
  morning: dayScene(2),
  mail: mailScene,
  end: endScene,
  runner: runnerScene,
} satisfies Record<string, Scene>;
export type SceneName = keyof typeof SCENES;

/** Pixel art moves in held steps, not at the screen's own rate. */
const FRAME_MS = 1000 / 15;
/** The moment shown to visitors who asked for less motion. */
const STILL_AT = 4;
/** Below this many CSS pixels a scene counts as a phone's. */
const PHONE_WIDTH = 820;

/**
 * One pixel-art scene on a canvas that fills its box. An art pixel is `scale` CSS pixels
 * (`phoneScale` on phones). It moves only while on screen, and stands still for visitors
 * who asked for less motion. `onSpots` hears where the falling leaves are, in CSS pixels.
 */
export function PixelScene({
  name,
  scale,
  phoneScale = scale,
  label,
  className,
  onSpots,
}: {
  name: SceneName;
  scale: number;
  phoneScale?: number;
  /** What the picture shows. Without it the canvas is decoration. */
  label?: string;
  className?: string;
  onSpots?: (spots: readonly Spot[]) => void;
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  const tell = useRef(onSpots);
  useEffect(() => {
    tell.current = onSpots;
  }, [onSpots]);

  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
    let frame: Frame | null = null;
    let size = "";
    let pixel = scale;
    let visible = false;
    let request = 0;
    let last = 0;

    const draw = (seconds: number) => {
      const spots = frame?.(ctx, seconds);
      if (spots) tell.current?.(spots.map(({ x, y }) => ({ x: x * pixel, y: y * pixel })));
    };
    const tick = (now: number) => {
      request = requestAnimationFrame(tick);
      if (now - last < FRAME_MS) return;
      last = now;
      draw(now / 1000);
    };
    const run = () => {
      cancelAnimationFrame(request);
      if (!frame) return;
      if (calm.matches) draw(STILL_AT);
      else if (visible) request = requestAnimationFrame(tick);
    };
    const prepare = () => {
      pixel = window.innerWidth < PHONE_WIDTH ? phoneScale : scale;
      const width = Math.ceil(canvas.clientWidth / pixel);
      const height = Math.ceil(canvas.clientHeight / pixel);
      if (!width || !height || size === `${width}x${height}`) return;
      size = `${width}x${height}`;
      canvas.width = width;
      canvas.height = height;
      frame = SCENES[name](width, height);
      draw(calm.matches ? STILL_AT : performance.now() / 1000);
      run();
    };

    const resized = new ResizeObserver(prepare);
    const seen = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      run();
    });
    resized.observe(canvas);
    seen.observe(canvas);
    calm.addEventListener("change", run);
    return () => {
      cancelAnimationFrame(request);
      resized.disconnect();
      seen.disconnect();
      calm.removeEventListener("change", run);
    };
  }, [name, scale, phoneScale]);

  const role = label ? { role: "img", "aria-label": label } : { "aria-hidden": true };
  return <canvas ref={ref} {...role} className={cn("block [image-rendering:pixelated]", className)} />;
}
