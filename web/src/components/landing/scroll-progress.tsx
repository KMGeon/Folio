"use client";

import {
  createContext,
  useContext,
  useEffect,
  useRef,
  type CSSProperties,
  type ReactNode,
  type RefObject,
} from "react";

/** How far the page is scrolled, 0 at the top and 1 at the bottom. */
export type ScrollProgress = RefObject<number>;

const ProgressContext = createContext<ScrollProgress>({ current: 0 });

/** The page's scroll progress, read by the 3D sky each frame (no re-render). */
export function useScrollProgress(): ScrollProgress {
  return useContext(ProgressContext);
}

/** Scroll position as a share of the scrollable height, 0..1 (0 when the page does not scroll). */
export function readProgress(): number {
  const room = document.documentElement.scrollHeight - window.innerHeight;
  if (room <= 0) return 0;
  return Math.min(1, Math.max(0, window.scrollY / room));
}

/**
 * The landing page's `<main>`. It writes the scroll progress to the CSS variable
 * `--p` on itself, once per frame at most, so the story's CSS (`.scrub`) can move
 * without React re-rendering, and shares the same number with the 3D sky.
 */
export function ScrollRoot({ className, children }: { className?: string; children: ReactNode }) {
  const root = useRef<HTMLElement>(null);
  const progress = useRef(0);

  useEffect(() => {
    let frame = 0;
    const update = () => {
      frame = 0;
      const p = readProgress();
      progress.current = p;
      root.current?.style.setProperty("--p", p.toFixed(4));
    };
    const schedule = () => {
      if (!frame) frame = window.requestAnimationFrame(update);
    };
    update();
    window.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule);
    return () => {
      window.removeEventListener("scroll", schedule);
      window.removeEventListener("resize", schedule);
      if (frame) window.cancelAnimationFrame(frame);
    };
  }, []);

  return (
    <ProgressContext.Provider value={progress}>
      <main ref={root} className={className} style={{ "--p": 0 } as CSSProperties}>
        {children}
      </main>
    </ProgressContext.Provider>
  );
}
