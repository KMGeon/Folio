"use client";

import { useRef, useState, type PointerEvent, type ReactNode } from "react";

import type { Spot } from "./pixel/raster";
import { PixelScene } from "./pixel-scene";

/** How near the pointer has to be to a leaf, in CSS pixels. */
const REACH = 40;
const NOTE_WIDTH = 270;

/** The opening scene. Pointing at a falling leaf reads the (made-up) note it carries. */
export function HeroScene({ notes, children }: { notes: readonly { from: string; text: string }[]; children: ReactNode }) {
  const spots = useRef<readonly Spot[]>([]);
  const [note, setNote] = useState<{ index: number; x: number; y: number } | null>(null);

  const point = (event: PointerEvent<HTMLElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    const x = event.clientX - box.left;
    const y = event.clientY - box.top;
    const index = spots.current.findIndex((s) => Math.hypot(s.x - x, s.y - y) < REACH);
    setNote(index < 0 ? null : { index, x: Math.min(x + 18, box.width - NOTE_WIDTH), y: Math.max(8, y - 72) });
  };
  const shown = note && notes[note.index % notes.length];

  return (
    <section onPointerMove={point} onPointerLeave={() => setNote(null)} className="relative h-svh min-h-[680px] overflow-hidden">
      <PixelScene
        name="hero"
        scale={5}
        phoneScale={4}
        className="absolute inset-0 size-full"
        onSpots={(next) => {
          spots.current = next;
        }}
      />
      {children}
      {note && shown ? (
        // For the pointer only: the same kind of note is written out further down the page.
        <p
          aria-hidden
          className="pointer-events-none absolute z-10 max-w-[250px] bg-paper px-3.5 py-2.5 text-base text-ink shadow-[4px_4px_0_#0b1f2499]"
          style={{ left: note.x, top: note.y }}
        >
          <span className="block text-xs text-moss">{shown.from}</span>
          {shown.text}
        </p>
      ) : null}
    </section>
  );
}
