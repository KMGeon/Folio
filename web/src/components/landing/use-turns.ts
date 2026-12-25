"use client";

import { useEffect, useState, type RefObject } from "react";

/** The visitor should come back to the same memory after scrolling away or switching tabs. */
export function useTurns(ms: number, running: boolean, board: RefObject<HTMLCanvasElement | null>): number {
  const [turn, setTurn] = useState(0);
  useEffect(() => {
    if (!running) return;
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    let timer: number | undefined;
    let visible = typeof IntersectionObserver === "undefined";
    const sync = () => {
      window.clearInterval(timer);
      if (visible && !document.hidden && !motion.matches) timer = window.setInterval(() => setTurn((n) => n + 1), ms);
    };
    const seen = visible ? null : new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      sync();
    });
    if (board.current) seen?.observe(board.current);
    motion.addEventListener("change", sync);
    document.addEventListener("visibilitychange", sync);
    sync();
    return () => {
      window.clearInterval(timer);
      seen?.disconnect();
      motion.removeEventListener("change", sync);
      document.removeEventListener("visibilitychange", sync);
    };
  }, [ms, running, board]);
  return turn;
}
