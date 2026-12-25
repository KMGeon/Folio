"use client";

import { useCallback, useEffect, useRef, type RefObject } from "react";

import type { Frame, Scene } from "./pixel/raster";

/** Pixel art moves in held steps, not at the screen's own rate. */
const DEFAULT_FPS = 15;
/** The moment shown to visitors who asked for less motion. */
const STILL_AT = 4;
/** After a pause (another tab, scrolled away) time goes on from where it was, not in one jump. */
const LONGEST_STEP = 0.07;
/** Below this many CSS pixels a scene counts as a phone's. */
export const PHONE_WIDTH = 820;

type Options = {
  /** CSS pixels to an art pixel, and the same on phones. Whole numbers only. */
  scale: number;
  phoneScale?: number;
  fps?: number;
  /** A drawing of one fixed size, scaled by CSS, instead of one that fills its box. */
  size?: { width: number; height: number };
};

/**
 * Runs `scene` on a canvas: sizes it, draws only while it is on screen, and stands still for
 * visitors who asked for less motion. Returns a function that draws the current moment again,
 * for when something other than time changed the picture. `scene` must not change between renders.
 */
export function usePixelCanvas(
  ref: RefObject<HTMLCanvasElement | null>,
  scene: Scene,
  { scale, phoneScale = scale, fps = DEFAULT_FPS, size: fixed }: Options,
): () => void {
  const again = useRef<() => void>(() => {});
  const fixedWidth = fixed?.width;
  const fixedHeight = fixed?.height;

  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
    let frame: Frame | null = null;
    let made = "";
    let visible = false;
    let request = 0;
    let last = 0;

    const draw = (now: number, step: number) => frame?.(ctx, calm.matches ? STILL_AT : now / 1000, calm.matches ? 0 : step);
    const tick = (now: number) => {
      request = requestAnimationFrame(tick);
      if (now - last < 1000 / fps) return;
      const step = Math.min(LONGEST_STEP, (now - last) / 1000);
      last = now;
      draw(now, step);
    };
    const run = () => {
      cancelAnimationFrame(request);
      if (!frame) return;
      if (calm.matches) draw(0, 0);
      else if (visible) request = requestAnimationFrame(tick);
    };
    const prepare = () => {
      const pixel = window.innerWidth < PHONE_WIDTH ? phoneScale : scale;
      // A box without a size is hidden at this width.
      if (!canvas.clientWidth || !canvas.clientHeight) return;
      const width = fixedWidth ?? Math.ceil(canvas.clientWidth / pixel);
      const height = fixedHeight ?? Math.ceil(canvas.clientHeight / pixel);
      if (made === `${width}x${height}`) return;
      made = `${width}x${height}`;
      canvas.width = width;
      canvas.height = height;
      frame = scene(width, height);
      draw(performance.now(), 0);
      run();
    };
    again.current = () => draw(performance.now(), 0);

    const resized = new ResizeObserver(prepare);
    const seen = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      run();
    });
    resized.observe(canvas);
    seen.observe(canvas);
    calm.addEventListener("change", run);
    return () => {
      again.current = () => {};
      cancelAnimationFrame(request);
      resized.disconnect();
      seen.disconnect();
      calm.removeEventListener("change", run);
    };
  }, [ref, scene, scale, phoneScale, fps, fixedWidth, fixedHeight]);

  return useCallback(() => again.current(), []);
}
