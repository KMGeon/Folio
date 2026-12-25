"use client";

import { useEffect, useState } from "react";

/**
 * Counts up every `ms` while `running`, for a picture that shows its parts in turn until the visitor
 * picks one. Stays at 0 for visitors who asked for less motion.
 */
export function useTurns(ms: number, running: boolean): number {
  const [turn, setTurn] = useState(0);
  useEffect(() => {
    if (!running || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const timer = setInterval(() => setTurn((n) => n + 1), ms);
    return () => clearInterval(timer);
  }, [ms, running]);
  return turn;
}
