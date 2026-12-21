"use client";

import { Pause, Play, RotateCcw } from "lucide-react";
import { useEffect, useRef, useState, type CSSProperties } from "react";

import { useMotionAllowed } from "./hooks";
import { STORY_ATTR, STORY_SCENES } from "./story";

/** Time on the opening scene before the tour moves on (the feed fills up meanwhile). */
export const FIRST_HOLD_MS = 7000;
/** Time on each later scene. */
const HOLD_MS = 4200;
/** Time to glide from one scene to the next. */
const GLIDE_MS = 1900;

type Mode = "wait" | "play" | "stop" | "done";

/** Scroll positions of the scene centres, then the very bottom (the sign-in). */
function stops(): number[] {
  const story = document.querySelector(`[${STORY_ATTR}]`);
  if (!story) return [];
  const rect = story.getBoundingClientRect();
  const top = rect.top + window.scrollY;
  const room = rect.height - window.innerHeight;
  const centres = Array.from({ length: STORY_SCENES }, (_, i) => top + (room * i) / (STORY_SCENES - 1));
  return [...centres, document.documentElement.scrollHeight - window.innerHeight];
}

function easeInOut(t: number): number {
  return t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2;
}

/**
 * Plays the scroll story by itself: after the opening it glides from scene to
 * scene, holds each one, and stops at the sign-in. Any wheel, touch, key or
 * click hands control back to the visitor; the button resumes or replays.
 * Off when less motion is asked for.
 */
export function AutoTour() {
  const motion = useMotionAllowed();
  const [mode, setMode] = useState<Mode>("wait");
  const [step, setStep] = useState(0);
  const button = useRef<HTMLButtonElement>(null);

  // The visitor takes over as soon as they scroll, touch, press a key or click elsewhere.
  useEffect(() => {
    if (!motion || (mode !== "wait" && mode !== "play")) return;
    const takeOver = (event: Event) => {
      if (button.current?.contains(event.target as Node)) return;
      setMode("stop");
    };
    const events = ["wheel", "touchstart", "keydown", "pointerdown"] as const;
    events.forEach((name) => window.addEventListener(name, takeOver, { passive: true }));
    return () => events.forEach((name) => window.removeEventListener(name, takeOver));
  }, [motion, mode]);

  // Start once the opening has played, unless the visitor already scrolled.
  useEffect(() => {
    if (!motion || mode !== "wait") return;
    const id = window.setTimeout(() => setMode(window.scrollY < 8 ? "play" : "stop"), FIRST_HOLD_MS);
    return () => window.clearTimeout(id);
  }, [motion, mode]);

  // Glide to the next stop, hold, repeat.
  useEffect(() => {
    if (mode !== "play") return;
    let raf = 0;
    let timer = 0;
    let cancelled = false;
    const next = () => {
      const all = stops();
      const index = all.findIndex((y) => y > window.scrollY + 4);
      if (index < 0) {
        setMode("done");
        return;
      }
      setStep(index);
      const from = window.scrollY;
      const to = all[index];
      const began = performance.now();
      const glide = (now: number) => {
        if (cancelled) return;
        const t = Math.min(1, (now - began) / GLIDE_MS);
        window.scrollTo({ top: from + (to - from) * easeInOut(t), behavior: "instant" });
        if (t < 1) raf = window.requestAnimationFrame(glide);
        else if (index === all.length - 1) setMode("done");
        else timer = window.setTimeout(next, HOLD_MS);
      };
      raf = window.requestAnimationFrame(glide);
    };
    next();
    return () => {
      cancelled = true;
      window.cancelAnimationFrame(raf);
      window.clearTimeout(timer);
    };
  }, [mode]);

  if (!motion) return null;

  const playing = mode === "play" || mode === "wait";
  const onClick = () => {
    if (playing) setMode("stop");
    else if (mode === "done") {
      window.scrollTo({ top: 0, behavior: "instant" });
      setStep(0);
      setMode("play");
    } else setMode("play");
  };

  return (
    <button
      ref={button}
      type="button"
      onClick={onClick}
      className="tour-pill intro flex items-center gap-2.5 rounded-full border border-line bg-white/[0.04] py-1.5 pr-3.5 pl-2 text-[11px] text-fg-muted backdrop-blur-md transition-colors hover:border-fg-muted hover:text-fg"
      style={{ "--d": "1800ms" } as CSSProperties}
    >
      <span className="flex size-5 items-center justify-center rounded-full bg-white/10 text-fg">
        {playing ? (
          <Pause aria-hidden className="size-2.5" />
        ) : mode === "done" ? (
          <RotateCcw aria-hidden className="size-2.5" />
        ) : (
          <Play aria-hidden className="size-2.5" />
        )}
      </span>
      <span>{playing ? "자동 재생 중" : mode === "done" ? "처음부터 다시 보기" : "자동으로 보기"}</span>
      {playing ? (
        <span className="relative h-0.5 w-10 overflow-hidden rounded-full bg-white/10">
          <span
            key={`${mode}-${step}`}
            className="tour-bar absolute inset-y-0 left-0 rounded-full bg-brand"
            style={{ "--hold": `${mode === "wait" ? FIRST_HOLD_MS : HOLD_MS + GLIDE_MS}ms` } as CSSProperties}
          />
        </span>
      ) : null}
    </button>
  );
}
