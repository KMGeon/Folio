"use client";

import { useCallback, useEffect, useRef, useState, type PointerEvent, type ReactNode } from "react";

import type { LandingText } from "@/lib/i18n/landing";
import { cn } from "@/lib/utils";

import { AGENTS, type AgentId } from "./agents";
import { Heading, WRAP } from "./parts";
import { drawPaths, type PathEnd } from "./pixel/paths";
import type { Scene, Spot } from "./pixel/raster";
import { usePixelCanvas } from "./use-pixel-canvas";
import { useTurns } from "./use-turns";

const SCALE = 2;
const TURN_MS = 4500;

/** Who left each memory, who used it since, and which of them answers. The words are in lib/i18n/landing.ts. */
const MEMORIES: readonly { by: AgentId; readers: readonly AgentId[]; speaker: AgentId }[] = [
  { by: "claude", readers: ["codex", "antigravity"], speaker: "codex" },
  { by: "codex", readers: ["claude"], speaker: "claude" },
  { by: "antigravity", readers: ["claude", "codex"], speaker: "claude" },
  { by: "claude", readers: ["codex", "antigravity", "mcp"], speaker: "antigravity" },
];
const READERS: readonly AgentId[] = ["claude", "codex", "antigravity", "mcp"];

/** One memory and everyone who used it, or one agent and everything it used. */
type Choice = { memory: number } | { agent: AgentId };

function lit(choice: Choice) {
  if ("agent" in choice) {
    const memories = MEMORIES.map(({ readers }) => readers.includes(choice.agent));
    return { memories, readers: READERS.map((id) => id === choice.agent), told: memories.indexOf(true), speaker: choice.agent };
  }
  const { readers, speaker } = MEMORIES[choice.memory];
  return {
    memories: MEMORIES.map((_, i) => i === choice.memory),
    readers: READERS.map((id) => readers.includes(id)),
    told: choice.memory,
    speaker,
  };
}

/** Memories on the left, the agents that used them on the right, and the paths between them. */
export function MemoryPaths({ text }: { text: LandingText["paths"] }) {
  const [choice, setChoice] = useState<Choice | null>(null);
  const turn = useTurns(TURN_MS, choice === null);
  const shown = lit(choice ?? { memory: turn % MEMORIES.length });
  const name = (id: AgentId) => (id === "mcp" ? text.otherAgents : AGENTS[id].name);
  const { ask, answer } = text.memories[shown.told];

  const panel = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const pointer = useRef<Spot | null>(null);
  const scene = useCallback<Scene>(
    (width, height) => (ctx, t) => {
      if (panel.current) drawPaths(ctx, t, { width, height, pointer: pointer.current, ...measure(panel.current) });
    },
    [],
  );
  const redraw = usePixelCanvas(canvas, scene, { scale: SCALE, fps: 25 });
  useEffect(redraw, [redraw, choice, turn]);

  const point = (event: PointerEvent<HTMLElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    pointer.current = { x: (event.clientX - box.left) / SCALE, y: (event.clientY - box.top) / SCALE };
  };

  return (
    <section id="paths" className="bg-forest py-[72px] md:py-[110px]">
      <div className={WRAP}>
        <Heading lines={text.title} />
        <p className="mt-4 max-w-[40em] text-[#c5d6cb]">{text.lead}</p>
        <div
          ref={panel}
          onPointerMove={point}
          onPointerLeave={() => {
            pointer.current = null;
          }}
          className="relative mt-11 grid items-center bg-[#12343a] p-[18px] shadow-[inset_0_0_0_2px_#2f5a4f] lg:grid-cols-[270px_1fr_250px] lg:px-9 lg:py-[34px]"
        >
          <canvas ref={canvas} aria-hidden className="absolute inset-0 size-full [image-rendering:pixelated]" />
          <Column title={text.left}>
            {text.memories.map(({ title, body }, i) => (
              <Card
                key={title}
                end="from"
                agent={MEMORIES[i].by}
                lit={shown.memories[i]}
                pressed={choice !== null && "memory" in choice && choice.memory === i}
                onPick={() => setChoice({ memory: i })}
              >
                <span>
                  {title}
                  <small className="block text-xs text-[#a9c4b6] md:text-sm">{body}</small>
                </span>
              </Card>
            ))}
          </Column>
          <div data-center className="h-[290px] lg:h-[240px]" />
          <Column title={text.used}>
            {READERS.map((id, i) => (
              <Card
                key={id}
                end="to"
                agent={id}
                lit={shown.readers[i]}
                pressed={choice !== null && "agent" in choice && choice.agent === id}
                onPick={() => setChoice({ agent: id })}
              >
                <span>{name(id)}</span>{" "}
                <b className="ml-auto font-pixel text-[22px] leading-none text-[#c4f27a]">
                  {MEMORIES.filter(({ readers }) => readers.includes(id)).length}
                </b>
              </Card>
            ))}
          </Column>
        </div>
        {/* Read out only for a visitor who picked something: until then it changes by itself. */}
        <div
          aria-live={choice ? "polite" : "off"}
          className="flex min-h-[136px] flex-col items-start justify-center gap-3 bg-[#0b2227] px-6 py-[18px] md:min-h-[78px] md:flex-row md:items-center md:justify-start md:gap-3.5"
        >
          <p className="bg-paper px-3.5 py-1.5 text-ink">{ask}</p>
          <p>
            <b className="mr-2.5 text-[#a7dc72]">{name(shown.speaker)}</b>
            {answer}
          </p>
        </div>
      </div>
    </section>
  );
}

function Column({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="relative grid grid-cols-2 gap-2.5 lg:grid-cols-1 lg:gap-3.5">
      {/* Its own background: on phones the paths pass behind it. */}
      <p className="col-span-full w-fit bg-[#12343a] pr-2 text-base text-[#a9c4b6]">{title}</p>
      {children}
    </div>
  );
}

function Card({
  end,
  agent,
  lit,
  pressed,
  onPick,
  children,
}: {
  end: "from" | "to";
  agent: AgentId;
  lit: boolean;
  pressed: boolean;
  onPick: () => void;
  children: ReactNode;
}) {
  const { Mark } = AGENTS[agent];
  return (
    <button
      type="button"
      data-path={end}
      data-lit={lit}
      aria-pressed={pressed}
      onPointerEnter={onPick}
      onFocus={onPick}
      onClick={onPick}
      className={cn(
        "pixel-focus flex cursor-pointer items-center gap-2 p-2.5 text-left text-base leading-[1.35] md:gap-3 md:px-3.5 md:py-3 md:text-[16px]",
        lit ? "bg-moss shadow-[inset_0_0_0_2px_#82dc28,0_4px_0_#82dc28]" : "bg-[#173f43] shadow-[inset_0_0_0_2px_#35624f]",
      )}
    >
      <Mark className="size-6" />
      {children}
    </button>
  );
}

/** Where the cards stand on the canvas now, in art pixels. Stacked columns make the paths run down. */
function measure(panel: HTMLElement) {
  const origin = panel.getBoundingClientRect();
  const place = (x: number, y: number): Spot => ({ x: (x - origin.left) / SCALE, y: (y - origin.top) / SCALE });
  const middle = panel.querySelector("[data-center]")!.getBoundingClientRect();
  const cards = (end: "from" | "to") => [...panel.querySelectorAll<HTMLElement>(`[data-path=${end}]`)];
  const from = cards("from");
  const down = middle.top >= from[0].getBoundingClientRect().bottom;
  const ends = (end: "from" | "to", list: readonly HTMLElement[]) =>
    list.map((card): PathEnd => {
      const box = card.getBoundingClientRect();
      const spot = down
        ? place(box.left + box.width / 2, end === "from" ? box.bottom : box.top)
        : place(end === "from" ? box.right : box.left, box.top + box.height / 2);
      return { ...spot, lit: card.dataset.lit === "true" };
    });
  return {
    from: ends("from", from),
    to: ends("to", cards("to")),
    center: place(middle.left + middle.width / 2, middle.top + middle.height / 2),
    down,
  };
}
