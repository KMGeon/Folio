"use client";

import { Crown } from "lucide-react";

import { dots } from "@/components/app/pixel-icon";
import { ME } from "@/lib/api/inbox";
import { toneCss } from "@/lib/inbox/colors";
import { cn } from "@/lib/utils";

const NO_TONE = "var(--color-text-disabled)";

/** The colour mark of an agent: the user's crown, or a dot in the agent's colour. Decorative. */
export function AgentMark({ name, tone, className }: { name: string; tone: number | undefined; className?: string }) {
  if (name === ME) return <Crown aria-hidden className={cn("size-3.5 shrink-0 text-caution", className)} />;
  return (
    <span
      aria-hidden
      className={cn("inline-block size-2.5 shrink-0 rounded-full", className)}
      style={{ background: tone === undefined ? NO_TONE : toneCss(tone) }}
    />
  );
}

/** An agent is a small screen with a face, as on the public pages: `F` the case in its colour, `K` ink, `D` the glass, `G` the light. */
const SCREEN = [
  "..KKKKKKKKKKKK..", ".KFFFFFFFFFFFFK.", "KFFKKKKKKKKKKFFK", "KFKDDDDDDDDDDKFK", "KFKDDDDDDDDDDKFK", "KFKDDDDDDDDDDKFK",
  "KFKDDDDDDDDDDKFK", "KFKDDDDDDDDDDKFK", "KFKDDDDDDDDDDKFK", "KFFKKKKKKKKKKFFK", "KFFFFFFFFFFFFFFK", ".KFFFFFFFFFGGFK.",
  "..KKKKKKKKKKKK..", ".....KFFFFK.....", "...KKFFFFFFKK...", "...KKKKKKKKKK...",
];
/** Eyes and mouth, laid over the glass from its fourth row down. Agents side by side look different. */
const FACES = [
  ["...G....G...", "...G....G...", "............", "....G..G....", ".....GG....."],
  ["...G....G...", "..G.G..G.G..", "............", ".....GG.....", "............"],
  ["..GG....GG..", "..GG....GG..", "............", "....GGGG....", "............"],
  ["...G........", "...G...GGG..", "............", "...G...G....", "....GGG....."],
];
const CROWN = [
  "................", "................", ".......KK.......", "......KGGK......", ".KK...KGGK...KK.", "KGGK.KGGGGK.KGGK",
  "KGGGKGGGGGGKGGGK", "KGGGGGGGGGGGGGGK", "KGGGGGGGGGGGGGGK", ".KGGGGGGGGGGGGK.", ".KGGDGGGDDGGDGK.", ".KGGGGGGGGGGGGK.",
  ".KKKKKKKKKKKKKK.", "................", "................", "................",
];

/**
 * The face of an agent in its own colour, or a crown for the user. 16 dots at two pixels each.
 * Decorative; the name is always written next to it.
 */
export function AgentAvatar({ name, tone }: { name: string; tone: number | undefined }) {
  const isMe = name === ME;
  const body = isMe ? CROWN : SCREEN;
  const face = FACES[(tone ?? 0) % FACES.length];
  return (
    <svg aria-hidden viewBox="0 0 16 16" shapeRendering="crispEdges" className="size-8 shrink-0">
      <path fill="#141416" d={dots(body, "K")} />
      {isMe ? (
        <>
          <path fill="#f0a860" d={dots(body, "G")} />
          <path fill="#e0563f" d={dots(body, "D")} />
        </>
      ) : (
        <>
          <path style={{ fill: tone === undefined ? NO_TONE : toneCss(tone) }} d={dots(body, "F")} />
          <path fill="#17322b" d={dots(body, "D")} />
          <path fill="#a9ec5e" d={dots(body, "G") + dots(face, "G", 2, 3)} />
        </>
      )}
    </svg>
  );
}
