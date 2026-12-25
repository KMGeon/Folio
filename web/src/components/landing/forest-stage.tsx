"use client";

import { useCallback, useRef, type MouseEvent, type PointerEvent, type ReactNode } from "react";

import { cn } from "@/lib/utils";

import { createForest, type Forest } from "./pixel/forest";
import { usePixelCanvas } from "./use-pixel-canvas";

/** CSS pixels to an art pixel. */
const SCALE = 4;
/** Clicking these is not clicking the forest. */
const CONTROLS = "a, button, form";

const ignore = () => {};

/**
 * Evening in front of the library tree, behind `children`. The hills and leaves follow the pointer
 * and a click drops an acorn. It is play only: nothing on the page depends on it.
 */
export function ForestStage({
  onDrop,
  onStored = ignore,
  className,
  children,
}: {
  onDrop?: () => void;
  /** An acorn was carried into the tree. Must not change between renders. */
  onStored?: () => void;
  className?: string;
  children: ReactNode;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const forest = useRef<Forest | null>(null);
  const scene = useCallback(
    (width: number, height: number) => {
      forest.current = createForest(width, height, onStored);
      return forest.current.frame;
    },
    [onStored],
  );
  usePixelCanvas(canvas, scene, { scale: SCALE, fps: 30 });

  const spot = (event: MouseEvent<HTMLElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    return { x: (event.clientX - box.left) / SCALE, y: (event.clientY - box.top) / SCALE };
  };
  const drop = (event: MouseEvent<HTMLElement>) => {
    if ((event.target as Element).closest(CONTROLS)) return;
    forest.current?.drop(spot(event));
    onDrop?.();
  };

  return (
    <div
      onPointerMove={(event: PointerEvent<HTMLElement>) => forest.current?.point(spot(event))}
      onPointerLeave={() => forest.current?.point(null)}
      onClick={drop}
      className={cn("relative isolate overflow-hidden", className)}
    >
      <canvas ref={canvas} aria-hidden className="absolute inset-0 -z-10 size-full [image-rendering:pixelated]" />
      {children}
    </div>
  );
}
