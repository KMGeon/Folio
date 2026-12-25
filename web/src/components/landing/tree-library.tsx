"use client";

import { useCallback, useEffect, useRef, useState, type MouseEvent } from "react";

import type { LandingText } from "@/lib/i18n/landing";
import { cn } from "@/lib/utils";

import { Heading, WRAP } from "./parts";
import { FLOORS, LIBRARY_SIZE, floorAt, libraryScene, type Floor } from "./pixel/library";
import { usePixelCanvas } from "./use-pixel-canvas";
import { useTurns } from "./use-turns";

const TURN_MS = 4500;
/** The way a memory goes: up from the store. */
const UPWARD = FLOORS.toReversed();

/** The tree cut open. Pointing at a floor, or at its words, turns its lamp on. */
export function TreeLibrary({ text }: { text: LandingText["library"] }) {
  const [choice, setChoice] = useState<Floor | null>(null);
  const turn = useTurns(TURN_MS, choice === null);
  const lit = choice ?? UPWARD[turn % UPWARD.length];

  const canvas = useRef<HTMLCanvasElement>(null);
  const lamp = useRef<Floor>(lit);
  const scene = useCallback(() => libraryScene(() => lamp.current), []);
  const redraw = usePixelCanvas(canvas, scene, { scale: 1, size: LIBRARY_SIZE });
  useEffect(() => {
    lamp.current = lit;
    redraw();
  }, [lit, redraw]);

  const point = (event: MouseEvent<HTMLElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    const floor = floorAt(((event.clientY - box.top) / box.height) * LIBRARY_SIZE.height);
    if (floor) setChoice(floor);
  };

  return (
    <section id="library" className="bg-night py-[72px] md:py-[110px]">
      <div className={WRAP}>
        <Heading lines={text.title} />
        <p className="mt-4 max-w-[40em] text-[#c5d6cb]">{text.lead}</p>
        {/* The drawing is 2, 3 or 4 times its size, and each text starts level with its floor. */}
        <div className="mt-11 grid lg:grid-cols-[528px_1fr] xl:grid-cols-[704px_1fr]">
          <canvas
            ref={canvas}
            role="img"
            aria-label={text.picture}
            onPointerMove={point}
            onClick={point}
            className="-mx-6 h-[428px] w-[352px] cursor-pointer justify-self-center [image-rendering:pixelated] md:mx-0 md:h-[642px] md:w-[528px] xl:h-[856px] xl:w-[704px]"
          />
          <ul className="grid content-start gap-4 pt-4 lg:gap-0 lg:pt-[132px] xl:pt-[176px]">
            {FLOORS.map((floor) => (
              <li key={floor}>
                <button
                  type="button"
                  aria-pressed={choice === floor}
                  onPointerEnter={() => setChoice(floor)}
                  onFocus={() => setChoice(floor)}
                  onClick={() => setChoice(floor)}
                  className={cn(
                    "pixel-focus relative flex w-full cursor-pointer flex-col items-start justify-start text-left lg:h-[150px] lg:pt-1 lg:pl-9 xl:h-[200px] xl:pt-5 xl:pl-[58px]",
                    "before:absolute before:top-5 before:-left-[84px] before:h-1 before:w-[108px] max-lg:before:hidden xl:before:top-9 xl:before:-left-28 xl:before:w-[154px]",
                    lit === floor
                      ? "before:bg-[repeating-linear-gradient(90deg,#82dc28_0_8px,transparent_8px_12px)]"
                      : "opacity-60 before:bg-[repeating-linear-gradient(90deg,#4b8a4a_0_4px,transparent_4px_10px)]",
                  )}
                >
                  <span className="font-pixel text-[24px] leading-[1.4] font-bold">{text.floors[floor].title}</span>
                  <span className="mt-1.5 text-[16px] leading-[1.6] text-[#c5d6cb]">{text.floors[floor].body}</span>
                  <span className="mt-1.5 text-base text-[#a7dc72] xl:mt-2">{text.floors[floor].sample}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </section>
  );
}
