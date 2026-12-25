"use client";

import { useCallback, useRef, type PointerEvent, type ReactNode } from "react";

import { createUnderground, type Underground } from "@/components/landing/pixel/underground";
import { usePixelCanvas } from "@/components/landing/use-pixel-canvas";

/**
 * The footer on its picture: the ground under the meadow, with the name at the bottom and a squirrel
 * that follows the pointer along it. It is play only: nothing on the page depends on it.
 */
export function FooterStage({ children }: { children: ReactNode }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const underground = useRef<Underground | null>(null);
  const scene = useCallback((width: number, height: number) => {
    underground.current = createUnderground(width, height);
    return underground.current.frame;
  }, []);
  usePixelCanvas(canvas, scene, { scale: 5, phoneScale: 3, fps: 30 });

  const follow = (event: PointerEvent<HTMLElement>) => {
    // A finger scrolls past; only a mouse stays to be followed.
    if (event.pointerType !== "mouse" || !canvas.current) return;
    const box = event.currentTarget.getBoundingClientRect();
    underground.current?.point(((event.clientX - box.left) / box.width) * canvas.current.width);
  };

  return (
    <footer
      onPointerMove={follow}
      onPointerLeave={() => underground.current?.point(null)}
      className="relative isolate overflow-hidden bg-[#173a2a] text-paper"
    >
      <canvas ref={canvas} aria-hidden className="absolute inset-0 -z-10 size-full [image-rendering:pixelated]" />
      {children}
    </footer>
  );
}
