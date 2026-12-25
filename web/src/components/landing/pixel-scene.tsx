"use client";

import { useRef } from "react";

import { cn } from "@/lib/utils";

import type { Scene } from "./pixel/raster";
import { endScene, keeperScene, mailScene, runnerScene } from "./pixel/scenes";
import { usePixelCanvas } from "./use-pixel-canvas";

/** By name, so server components can ask for one: functions do not cross to the browser. */
const SCENES = { mail: mailScene, end: endScene, runner: runnerScene, keeper: keeperScene } satisfies Record<string, Scene>;

/** A pixel-art scene that only moves by itself, on a canvas that fills its box. */
export function PixelScene({
  name,
  scale,
  phoneScale,
  label,
  className,
}: {
  name: keyof typeof SCENES;
  scale: number;
  phoneScale?: number;
  /** What the picture shows. Without it the canvas is decoration. */
  label?: string;
  className?: string;
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  usePixelCanvas(ref, SCENES[name], { scale, phoneScale });
  const role = label ? { role: "img", "aria-label": label } : { "aria-hidden": true };
  return <canvas ref={ref} {...role} className={cn("block [image-rendering:pixelated]", className)} />;
}
