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

import { STORY_ATTR } from "./story";

/** How far the scroll story has been scrolled through, 0 at its top and 1 at its end. */
export type ScrollProgress = RefObject<number>;

const ProgressContext = createContext<ScrollProgress>({ current: 0 });

/** The page's scroll progress, read by the 3D sky each frame (no re-render). */
export function useScrollProgress(): ScrollProgress {
  return useContext(ProgressContext);
}

/**
 * How far `story` has scrolled past the top of the viewport, as a share of the
 * distance it can scroll (its height minus one screen), 0..1. Without `story`
 * it is the whole page's scroll share. 0 when there is nothing to scroll.
 */
export function readProgress(story?: Element | null): number {
  const room = story
    ? story.getBoundingClientRect().height - window.innerHeight
    : document.documentElement.scrollHeight - window.innerHeight;
  if (room <= 0) return 0;
  const scrolled = story ? -story.getBoundingClientRect().top : window.scrollY;
  return Math.min(1, Math.max(0, scrolled / room));
}

/**
 * The landing page's `<main>`. It writes the progress through the element marked
 * `data-scroll-story` (or the whole page) to the CSS variable `--p` on itself, once per frame at most, so the story's CSS (`.scrub`) can move
 * without React re-rendering, and shares the same number with the 3D sky.
 */
export function ScrollRoot({ className, children }: { className?: string; children: ReactNode }) {
  const root = useRef<HTMLElement>(null);
  const progress = useRef(0);

  useEffect(() => {
    let frame = 0;
    const update = () => {
      frame = 0;
      const p = readProgress(root.current?.querySelector(`[${STORY_ATTR}]`));
      progress.current = p;
      root.current?.style.setProperty("--p", p.toFixed(4));
    };
    const schedule = () => {
      if (!frame) frame = window.requestAnimationFrame(update);
    };
    // The story opens empty and plays from the top: do not land mid-story after a reload.
    if ("scrollRestoration" in history) history.scrollRestoration = "manual";
    if (!window.location.hash) window.scrollTo({ top: 0, behavior: "instant" });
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
