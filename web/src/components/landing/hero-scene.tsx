"use client";

import { useCallback, useState, type ReactNode } from "react";

import { cn } from "@/lib/utils";

import { ForestStage } from "./forest-stage";

/** The board starts here, and counts every acorn the visitor sees carried in. */
const STORED_BEFORE = 24;

/** The opening scene: the forest, the board that counts the acorns, and a hint until the first click. */
export function HeroScene({ stored, hint, children }: { stored: string; hint: string; children: ReactNode }) {
  const [carried, setCarried] = useState(0);
  const [dropped, setDropped] = useState(false);
  const store = useCallback(() => setCarried((n) => n + 1), []);

  return (
    <section>
      <ForestStage onStored={store} onDrop={() => setDropped(true)} className="h-svh min-h-[680px] cursor-crosshair">
        {children}
        {/* Both only make sense next to the moving picture. */}
        <div aria-hidden className="pointer-events-none">
          <p
            className={cn(
              "absolute bottom-3.5 left-1/2 -translate-x-1/2 bg-[#0f2a30e6] px-4 py-2 text-[15px] leading-6 whitespace-nowrap transition-opacity duration-300 motion-reduce:hidden md:bottom-[22px]",
              dropped && "opacity-0",
            )}
          >
            {hint}
          </p>
          <p
            key={carried}
            className={cn(
              "absolute right-4 bottom-[66px] flex items-center gap-2 bg-[#5b3b22] px-3 py-2 text-base leading-6 shadow-[inset_0_0_0_3px_#a8713d] md:right-[max(24px,calc(50%-600px))] md:bottom-[22px] md:px-4 md:py-2.5",
              carried > 0 && "pixel-hop",
            )}
          >
            {stored}
            <b className="font-pixel text-[24px] leading-none text-[#f8cf86]">{STORED_BEFORE + carried}</b>
          </p>
        </div>
      </ForestStage>
    </section>
  );
}
