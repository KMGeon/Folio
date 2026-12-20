"use client";

import { Crown } from "lucide-react";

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

/**
 * A round face for an agent: the first letter of its name on a soft wash of its colour,
 * or a crown for the user. Decorative; the name is always written next to it.
 */
export function AgentAvatar({ name, tone, size = "md" }: { name: string; tone: number | undefined; size?: "sm" | "md" }) {
  const box = size === "sm" ? "size-7 text-xs" : "size-9 text-sm";
  if (name === ME) {
    return (
      <span aria-hidden className={cn("inline-flex shrink-0 items-center justify-center rounded-full bg-caution-muted", box)}>
        <Crown className={cn("text-caution", size === "sm" ? "size-3.5" : "size-4")} />
      </span>
    );
  }
  const color = tone === undefined ? NO_TONE : toneCss(tone);
  return (
    <span
      aria-hidden
      className={cn("inline-flex shrink-0 items-center justify-center rounded-full font-semibold uppercase", box)}
      style={{ color, background: `color-mix(in srgb, ${color} 18%, transparent)` }}
    >
      {[...name][0] ?? "?"}
    </span>
  );
}
