"use client";

import { useRef } from "react";

import { usePixelCanvas } from "@/components/landing/use-pixel-canvas";
import { cn } from "@/lib/utils";

import { emptyScene, homeScene, groveScene, loadingScene, troubleScene } from "./pixel-scenes";

const SCENES = { home: homeScene, grove: groveScene, empty: emptyScene, trouble: troubleScene, loading: loadingScene };

/** Two CSS pixels to an art pixel, everywhere in the app: dots of two sizes on one screen look broken. */
const SCALE = 2;

/** A squirrel at work. Always decoration: what it shows is written beside it. */
export function PixelPicture({ name, className }: { name: keyof typeof SCENES; className?: string }) {
  const ref = useRef<HTMLCanvasElement>(null);
  usePixelCanvas(ref, SCENES[name], { scale: SCALE });
  return <canvas ref={ref} aria-hidden data-picture={name} className={cn("block [image-rendering:pixelated]", className)} />;
}
