"use client";

import { useState, type PointerEvent, type ReactNode } from "react";
import { createPortal } from "react-dom";

import { ChartNumbers } from "./chart-parts";

type Tip = { x: number; y: number; name: string; text: string };

/** What a mark says when pointed at: spread on the element, inside a `HoverTips`. */
export const tip = (name: string, text: string) => ({ "data-tip": name, "data-tip-text": text });

/**
 * One box for all the marks inside that carry a `tip`: a picture of a hundred cells needs no
 * hundred listeners. For the pointer only; the marks say the same to screen readers themselves.
 */
export function HoverTips({ children }: { children: ReactNode }) {
  const [shown, setShown] = useState<Tip | null>(null);
  const follow = (e: PointerEvent) => {
    const mark = (e.target as Element).closest<HTMLElement>("[data-tip]");
    setShown(mark ? { x: e.clientX, y: e.clientY, name: mark.dataset.tip ?? "", text: mark.dataset.tipText ?? "" } : null);
  };
  return (
    <div className="min-w-0" onPointerMove={follow} onPointerDown={follow} onPointerLeave={() => setShown(null)}>
      {children}
      {shown
        ? createPortal(
            <div aria-hidden className="pointer-events-none fixed z-50" style={place(shown.x, shown.y)}>
              <ChartNumbers name={shown.name} total={shown.text} />
            </div>,
            document.body,
          )
        : null}
    </div>
  );
}

/** Beside the pointer, on the side of the window that has more room. */
function place(x: number, y: number) {
  return {
    ...(x > innerWidth / 2 ? { right: innerWidth - x + 14 } : { left: x + 14 }),
    ...(y > innerHeight - 96 ? { bottom: innerHeight - y + 12 } : { top: y + 16 }),
  };
}
