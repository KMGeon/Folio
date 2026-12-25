"use client";

import { ArrowLeft, ArrowRight, Minus, Plus, RotateCcw, Undo2 } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";

import { landingText } from "@/lib/i18n/landing";
import type { Locale } from "@/lib/i18n/locale";
import { cn } from "@/lib/utils";

import { AGENTS, type AgentId } from "./agents";
import { Heading, WRAP } from "./parts";
import { NARROW, SETTLED, TURN_MS, WIDE, hang, networkScene, type Cell, type Stage, type View } from "./pixel/network";
import { Evening } from "./pixel-scene";
import type { Scene, Spot } from "./pixel/raster";
import { TopicIcon } from "./topic-icon";
import { usePixelCanvas } from "./use-pixel-canvas";
import { useTurns } from "./use-turns";

const SCALE = 2;
const ZOOMS = [1, 1.6, 2.4, 3.4];
const CLOSE = 2;
/** Names of the memories nearby show from this close. */
const NAMED_FROM = 1.5;
const USES_BEFORE = 128;

/** Who left each memory and who used it since, in the order of the words in lib/i18n/landing.ts. */
const MEMORIES: readonly { by: AgentId; reader: AgentId }[] = [
  { by: "claude", reader: "codex" },
  { by: "claude", reader: "antigravity" },
  { by: "claude", reader: "mcp" },
  { by: "codex", reader: "claude" },
  { by: "codex", reader: "antigravity" },
  { by: "codex", reader: "mcp" },
  { by: "antigravity", reader: "claude" },
  { by: "antigravity", reader: "codex" },
  { by: "antigravity", reader: "mcp" },
  { by: "mcp", reader: "codex" },
  { by: "mcp", reader: "claude" },
  { by: "mcp", reader: "antigravity" },
];
/** Shown in this order, so that each one leads to another part of the network. */
const ORDER = [8, 0, 3, 1, 9, 6, 5, 10, 7, 2, 4, 11];
/** Indices into MEMORIES, ordered like the four illustrated rooms in both layouts. */
const TOPICS = [[0, 3, 4, 9, 10], [8, 5, 11], [2, 1], [6, 7]];
const ROOMS: readonly AgentId[] = ["claude", "codex", "antigravity", "mcp"];
const HUNG = [NARROW, WIDE].map((layout) => ({ layout, knots: hang(layout, MEMORIES) }));

const room = (id: string) => HUNG.map(({ layout }) => layout.cells.find((cell) => cell.id === id)!);
const step = (from: number, by: number) => ORDER[(ORDER.indexOf(from) + by + ORDER.length) % ORDER.length];

/** Agents at work: memories hang in a network of rooms, squirrels carry them, and the camera follows the one picked. */
export function MemoryNetwork({ locale }: { locale: Locale }) {
  // Read here, not handed down: some of these words are functions, and those do not cross from the server.
  const text = landingText(locale).paths;
  const [picked, setPicked] = useState<number | null>(null);
  const [zoom, setZoom] = useState(0);
  const [uses, setUses] = useState(USES_BEFORE);
  // Until the first frame the network's words are simply there: they do not depend on the picture.
  const [stage, setStage] = useState<Stage>("formed");
  const canvas = useRef<HTMLCanvasElement>(null);
  const turn = useTurns(TURN_MS, picked === null && stage === "formed", canvas);
  const shown = picked ?? ORDER[turn % ORDER.length];
  const { by, reader } = MEMORIES[shown];
  const { title, body, ask, answer } = text.memories[shown];
  const name = (id: AgentId) => (id === "mcp" ? text.otherAgents : AGENTS[id].name);

  const words = useRef<HTMLDivElement>(null);
  const clock = useRef({ at: 0 });
  const looking = useRef({ shown, zoom: ZOOMS[zoom] });
  const scene = useCallback<Scene>((width, height) => {
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    return networkScene(width, height, {
      clock: clock.current,
      trips: MEMORIES,
      shown: () => looking.current.shown,
      zoom: () => looking.current.zoom,
      calm: () => motion.matches,
      // The story waits until most of the board is on screen.
      ready: () => clock.current.at > 0 || (canvas.current?.getBoundingClientRect().top ?? 0) < window.innerHeight * 0.55,
      onStage: setStage,
      onView: (view, scale, cells) => follow(words.current, view, scale, width, cells),
      onArrive: () => setUses((n) => n + 1),
    });
  }, []);
  const redraw = usePixelCanvas(canvas, scene, { scale: SCALE, fps: 30 });
  useEffect(() => {
    looking.current = { shown, zoom: ZOOMS[zoom] };
    redraw();
  }, [redraw, shown, zoom]);

  const look = (memory: number, close = zoom || CLOSE) => {
    // Someone who tabs in does not have to wait for the tree.
    clock.current.at = Math.max(clock.current.at, SETTLED);
    setPicked(memory);
    setZoom(close);
  };
  const cycle = (memories: number[], close?: number) => look(memories[(memories.indexOf(shown) + 1) % memories.length], close);
  const lookAtAll = () => {
    setPicked(null);
    setZoom(0);
  };

  return (
    <section
      id="paths"
      className="relative isolate pt-[72px] pb-[250px] md:pt-[110px] md:pb-[290px]"
      onKeyDown={(event) => {
        if (event.key === "Escape") lookAtAll();
      }}
    >
      <Evening />
      <div className={WRAP}>
        <Heading lines={text.title} />
        <p className="mt-4 max-w-[52em]">{text.lead}</p>
        <div className="mt-9 flex min-h-11 flex-wrap items-center justify-between gap-x-6 gap-y-2">
          <p className="flex items-center gap-2.5 tabular-nums">
            <span aria-hidden className="size-2.5 bg-olive shadow-[0_0_0_2px_#0b1f24] motion-safe:animate-pulse" />
            {text.count(MEMORIES.length, uses)}
          </p>
          <div className="flex items-center gap-1">
            {picked !== null ? (
              <button type="button" onClick={lookAtAll} className="pixel-focus mr-3 flex cursor-pointer items-center gap-2 py-2 hover:underline hover:underline-offset-4">
                <Undo2 aria-hidden className="size-4" />
                {text.all}
              </button>
            ) : null}
            <Tool label={text.farther} disabled={zoom === 0} onPress={() => (zoom === 1 ? lookAtAll() : look(shown, zoom - 1))}>
              <Minus aria-hidden className="size-4" />
            </Tool>
            <span className="w-14 text-center tabular-nums">{ZOOMS[zoom]}×</span>
            <Tool label={text.closer} disabled={zoom === ZOOMS.length - 1} onPress={() => look(shown, zoom + 1)}>
              <Plus aria-hidden className="size-4" />
            </Tool>
          </div>
        </div>

        <div
          // Clipped, not hidden: focus on a name outside the view must not scroll the picture away.
          data-stage={stage}
          className="relative mt-2 max-sm:-mx-4 h-[calc(var(--narrow)*1px)] overflow-clip bg-[#0f2a3066] after:pointer-events-none after:absolute after:inset-0 after:shadow-[inset_0_0_0_2px_#35624f] lg:h-[calc(var(--wide)*1px)]"
          style={{ "--narrow": NARROW.height * SCALE, "--wide": WIDE.height * SCALE } as CSSProperties}
        >
          <canvas ref={canvas} aria-hidden className="absolute inset-0 size-full [image-rendering:pixelated]" />
          <div ref={words} className={cn("group/words transition-opacity duration-300 motion-reduce:transition-none", (stage === "grow" || stage === "scatter") && "pointer-events-none opacity-0")}>
            {ROOMS.map((id) => {
              const { Mark } = AGENTS[id];
              const spots = room(id);
              return (
                <button
                  key={id}
                  type="button"
                  data-room={id}
                  data-lit={id === by || id === reader}
                  aria-label={text.agentHint(name(id))}
                  // Each press goes on to the next memory this agent left.
                  onClick={() => cycle(ORDER.filter((i) => MEMORIES[i].by === id))}
                  style={home(spots, spots.map(({ r }) => r * 1.3))}
                  className="pixel-focus absolute top-[var(--ny)] left-[var(--nx)] flex size-[var(--ns)] -translate-1/2 cursor-pointer flex-col items-center justify-center gap-2 text-center leading-6 lg:top-[var(--wy)] lg:left-[var(--wx)] lg:size-[var(--ws)]"
                >
                  <Mark className={cn("size-10 shrink-0 lg:size-12", (id === "codex" || id === "claude") && "lg:size-16")} />
                  <span className="text-[13px] leading-tight font-bold whitespace-nowrap lg:text-[18px] xl:text-[20px]">{name(id)}</span>
                </button>
              );
            })}
            {TOPICS.map((memories, i) => {
              const spots = HUNG.map(({ layout }) => layout.cells[i]);
              return (
                <button
                  type="button"
                  key={i}
                  data-topic={i}
                  aria-pressed={picked !== null && memories.includes(picked)}
                  aria-label={text.topicHint(text.topics[i])}
                  onClick={() => cycle(memories, 0)}
                  style={home(spots, spots.map(({ r }) => r * 1.28))}
                  className="pixel-focus absolute top-[var(--ny)] left-[var(--nx)] flex size-[var(--ns)] -translate-1/2 cursor-pointer flex-col items-center justify-center gap-2 text-[16px] font-bold text-[#d5ead1] hover:text-paper aria-pressed:text-[#c4f27a] lg:top-[var(--wy)] lg:left-[var(--wx)] lg:size-[var(--ws)] lg:text-[20px]"
                >
                  <TopicIcon index={i} />
                  {text.topics[i]}
                </button>
              );
            })}
            {MEMORIES.map((memory, i) => {
              const { Mark } = AGENTS[memory.by];
              const current = zoom > 0 && i === picked;
              return (
                <button
                  key={i}
                  type="button"
                  data-knot={i}
                  aria-pressed={i === picked}
                  onClick={() => look(i)}
                  style={home(HUNG.map(({ knots }) => knots[i]), [15, 15])}
                  className={cn(
                    "pixel-focus group absolute top-[var(--ny)] left-[var(--nx)] size-[var(--ns)] -translate-1/2 cursor-pointer lg:top-[var(--wy)] lg:left-[var(--wx)]",
                    current ? "z-20" : "z-10 hover:z-30 focus-visible:z-30",
                  )}
                >
                  <span
                    className={cn(
                      "pointer-events-none absolute left-1/2 flex -translate-x-1/2 items-center gap-2 px-2.5 py-1 leading-6 whitespace-nowrap",
                      nameBelow(HUNG[0].knots[i].angle) ? "top-full mt-1.5" : "bottom-full mb-1.5",
                      nameBelow(HUNG[1].knots[i].angle) ? "lg:top-full lg:bottom-auto lg:mt-1.5 lg:mb-0" : "lg:top-auto lg:bottom-full lg:mt-0 lg:mb-1.5",
                      current
                        ? "bg-moss font-bold shadow-[inset_0_0_0_2px_#82dc28,0_3px_0_#82dc28]"
                        : "bg-[#0f2a30] opacity-0 shadow-[inset_0_0_0_2px_#35624f] group-hover:opacity-100 group-focus-visible:opacity-100 lg:group-data-[near=true]/words:opacity-100",
                    )}
                  >
                    <Mark className="size-4" />
                    {text.memories[i].title}
                  </span>
                </button>
              );
            })}
          </div>
          {stage === "formed" ? (
            <button
              type="button"
              aria-label={text.again}
              title={text.again}
              onClick={() => {
                clock.current.at = 0.01;
                lookAtAll();
              }}
              className="pixel-focus absolute right-3 bottom-3 z-30 flex size-9 cursor-pointer items-center justify-center bg-[#0f2a30] shadow-[inset_0_0_0_2px_#35624f] hover:bg-moss motion-reduce:hidden"
            >
              <RotateCcw aria-hidden className="size-4" />
            </button>
          ) : stage === "reveal" ? null : (
            <p aria-hidden className="absolute top-5 left-1/2 -translate-x-1/2 bg-paper px-4 py-2 whitespace-nowrap text-ink">
              {text.story[stage]}
            </p>
          )}
        </div>

        <div className="bg-[#0b2227]">
          <div className="grid grid-cols-[44px_1fr_44px] items-center gap-2 px-3 py-4 md:px-5">
            <Tool label={text.previous} onPress={() => look(step(shown, -1), zoom)}>
              <ArrowLeft aria-hidden className="size-5" />
            </Tool>
            {/* Read out only for a visitor who picked something: until then it changes by itself. */}
            <div aria-live={picked === null ? "off" : "polite"} className="grid items-center gap-x-8 gap-y-3 text-center md:min-h-14 md:grid-cols-[1fr_auto_1fr]">
              <Agent id={by} label={text.left} name={name(by)} className="md:justify-self-end" />
              <p className="max-md:order-first">
                <b className="block font-pixel text-[24px] leading-8">{title}</b>
                {body}
              </p>
              <Agent id={reader} label={text.used} name={name(reader)} className="md:justify-self-start" />
            </div>
            <Tool label={text.next} onPress={() => look(step(shown, 1), zoom)} className="justify-self-end">
              <ArrowRight aria-hidden className="size-5" />
            </Tool>
          </div>
          <div data-talk className="flex min-h-[124px] flex-col items-start justify-center gap-3 border-t-2 border-[#1f4e49] px-6 py-4 md:min-h-[74px] md:flex-row md:items-center md:justify-center md:gap-3.5">
            <p className="bg-paper px-3.5 py-1.5 text-ink">{ask}</p>
            <p>
              <b className="mr-2.5 text-[#a7dc72]">{name(reader)}</b>
              {answer}
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}

function Tool({ label, disabled, onPress, className, children }: { label: string; disabled?: boolean; onPress: () => void; className?: string; children: ReactNode }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      disabled={disabled}
      onClick={onPress}
      className={cn("pixel-focus flex size-11 cursor-pointer items-center justify-center enabled:hover:bg-moss disabled:cursor-default disabled:opacity-35", className)}
    >
      {children}
    </button>
  );
}

function Agent({ id, label, name, className }: { id: AgentId; label: string; name: string; className?: string }) {
  const { Mark } = AGENTS[id];
  return (
    <div className={cn("flex items-center gap-3 text-left max-md:justify-center", className)}>
      <Mark className="size-7" />
      <p className="leading-6">
        {label}
        <b className="block">{name}</b>
      </p>
    </div>
  );
}

/** At the top and bottom of a room a name hangs inside it, clear of the room across; at the sides, away from its middle. */
function nameBelow(angle: number): boolean {
  const down = Math.sin(angle);
  return Math.abs(down) > 0.6 ? down < 0 : down >= 0;
}

/** Where words stand at 1×, over their place on the canvas in either layout. `follow` moves them from there. */
function home(spots: readonly Spot[], sizes: readonly number[]): CSSProperties {
  const [narrow, wide] = HUNG.map(({ layout }, i) => ({
    x: `calc(50% + ${((spots[i].x - layout.width / 2) * SCALE).toFixed(1)}px)`,
    y: `${(spots[i].y * SCALE).toFixed(1)}px`,
    size: `${Math.round(sizes[i] * SCALE)}px`,
  }));
  return { "--nx": narrow.x, "--ny": narrow.y, "--ns": narrow.size, "--wx": wide.x, "--wy": wide.y, "--ws": wide.size } as CSSProperties;
}

/** Keeps the words on their rooms and knots while the camera moves. */
function follow(words: HTMLElement | null, view: View, scale: number, width: number, cells: readonly Cell[]): void {
  if (!words) return;
  words.dataset.near = String(scale > NAMED_FROM);
  const { layout, knots } = HUNG[cells.length === WIDE.cells.length ? 1 : 0];
  for (const el of words.querySelectorAll<HTMLElement>("[data-room], [data-knot], [data-topic]")) {
    const { room: id, knot, topic } = el.dataset;
    const at = topic !== undefined ? layout.cells[Number(topic)] : id ? layout.cells.find((cell) => cell.id === id)! : knots[Number(knot)];
    const now = view(topic !== undefined ? cells[Number(topic)] : at);
    const x = (now.x - width / 2 - (at.x - layout.width / 2)) * SCALE;
    const y = (now.y - at.y) * SCALE;
    el.style.transform = scale === 1 && topic === undefined ? "" : `translate(${Math.round(x)}px, ${Math.round(y)}px)`;
  }
}
