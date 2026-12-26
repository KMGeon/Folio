import Link from "next/link";

import type { LandingText } from "@/lib/i18n/landing";
import { cn } from "@/lib/utils";

import { AGENTS } from "./agents";
import { CARD, Heading, LEAD, PHONE_ROW, PICTURE, WRAP } from "./parts";
import { Evening, PixelScene } from "./pixel-scene";

const PICTURES = ["notes", "pages", "brief"] as const;
/** Wide, the cards are stairs: each layer stands a step above the one it is made from. */
const STEPS = ["lg:mt-20", "lg:mt-10", ""];

/**
 * How a memory is kept: one fact followed from a note to a page to the brief, all standing on the
 * conversation it came from. Still pictures and plain text: there is nothing to press to understand it.
 * What each layer holds: docs/guide/memory-layers.md.
 */
export function MemoryLayers({ text }: { text: LandingText["layers"] }) {
  return (
    <section id="layers" className="relative isolate pt-20 pb-[230px] md:pt-[110px] md:pb-[290px]">
      <Evening />
      <div className={WRAP}>
        <Heading lines={text.title} />
        <p className={cn(LEAD, "max-w-[44em]")}>{text.lead}</p>

        {/* Read from the ground up. Wide, the ground is drawn where it belongs: under the stairs. */}
        <div className="mt-8 flex flex-col gap-4 lg:mt-2 lg:gap-5">
          <div className="flex flex-col gap-x-8 gap-y-2 bg-moss p-5 pb-2.5 shadow-[inset_0_4px_#82dc28] lg:order-last lg:flex-row lg:items-center lg:pb-5">
            <Name level={text.source.level}>{text.source.name}</Name>
            <p className="lg:flex-1">{text.source.what}</p>
            <Link href="/docs/memory-layers" className="pixel-focus w-fit underline underline-offset-4 max-lg:py-2.5">
              {text.more}
            </Link>
          </div>
          <ol className={cn(PHONE_ROW, "lg:grid lg:grid-cols-3 lg:gap-5")}>
            {text.steps.map(({ level, name, what, example }, i) => (
              <li key={name} className={cn("flex flex-col", CARD, STEPS[i])}>
                <div className="flex flex-1 flex-col p-5">
                  <Name level={level}>{name}</Name>
                  <p className="mt-3 mb-4">{what}</p>
                  <figure className="relative mt-auto bg-[#0b1f24] px-4 py-2.5">
                    <figcaption className="absolute top-2.5 right-4 text-[#c5d6cb]">{text.example}</figcaption>
                    {example.map((line, n) => (
                      // The fact itself, then what the layer adds to it.
                      <p key={line} className={n ? "text-[#c5d6cb]" : "pr-8 font-bold text-[#d8ecc8]"}>
                        {line}
                      </p>
                    ))}
                  </figure>
                </div>
                <PixelScene name={PICTURES[i]} scale={4} still className={PICTURE} />
              </li>
            ))}
          </ol>
        </div>

        <div className="mt-6 flex flex-wrap items-center gap-x-5 gap-y-2">
          <span aria-hidden className="flex gap-4">
            {Object.values(AGENTS).map(({ name, Mark }) => (
              <Mark key={name} className="size-6" />
            ))}
          </span>
          <p>{text.shared}</p>
        </div>
      </div>
    </section>
  );
}

function Name({ level, children }: { level: string; children: string }) {
  return (
    <h3 className="flex shrink-0 items-center gap-3 font-pixel text-[24px] leading-8 font-bold">
      <span className="pixel-corners flex h-9 items-center bg-olive px-2.5 text-[18px] whitespace-nowrap text-ink">{level}</span>
      {children}
    </h3>
  );
}
