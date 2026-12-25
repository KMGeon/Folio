"use client";

import { useRef } from "react";

import { cn } from "@/lib/utils";

import type { Scene } from "./pixel/raster";
import {
  docsScene,
  duskScene,
  endScene,
  keeperScene,
  mailScene,
  meadowScene,
  nightScene,
  pricingScene,
  runnerScene,
  skyScene,
  statusScene,
} from "./pixel/scenes";
import { usePixelCanvas } from "./use-pixel-canvas";

/** By name, so server components can ask for one: functions do not cross to the browser. */
const SCENES = {
  dusk: duskScene,
  night: nightScene,
  sky: skyScene,
  mail: mailScene,
  docs: docsScene,
  status: statusScene,
  pricing: pricingScene,
  meadow: meadowScene,
  end: endScene,
  runner: runnerScene,
  keeper: keeperScene,
} satisfies Record<string, Scene>;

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

/** The evening sky behind a section. The section itself has to be `relative isolate`. */
export function Evening({ name = "dusk" }: { name?: "dusk" | "night" }) {
  return <PixelScene name={name} scale={4} className="absolute inset-0 -z-10 size-full" />;
}
