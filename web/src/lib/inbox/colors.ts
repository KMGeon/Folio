import { ME } from "@/lib/api/inbox";

/**
 * One soft colour per agent, the same in the address book and the conversation.
 * Built only from the theme's colour tokens (some mixed half and half, so there are
 * more than the four base hues). The hex after each token is a note of what it looks like.
 * Red is left out: it is the colour of the unread badge.
 */
type Token = { token: string; fallback: string };

const INFO: Token = { token: "--color-text-info", fallback: "#5b8cff" };
const ACCENT: Token = { token: "--color-text-accent", fallback: "#2fb344" };
const PURPLE: Token = { token: "--color-text-purple", fallback: "#c4a7ff" };
const WARNING: Token = { token: "--color-text-warning", fallback: "#f5a524" };
const ERROR: Token = { token: "--color-text-error", fallback: "#e5484d" };
const PRIMARY: Token = { token: "--color-text-primary", fallback: "#f5f5f7" };

/** A tone is one token, or two mixed half and half. */
export type Tone = readonly [Token] | readonly [Token, Token];

export const AGENT_TONES: readonly Tone[] = [
  [INFO],
  [ACCENT],
  [PURPLE],
  [WARNING],
  [INFO, ACCENT],
  [PURPLE, ERROR],
  [INFO, PRIMARY],
  [ACCENT, WARNING],
];

/** FNV-1a: a small stable number from a name. */
export function hashName(name: string): number {
  let h = 0x811c9dc5;
  for (let i = 0; i < name.length; i++) {
    h ^= name.charCodeAt(i);
    h = Math.imul(h, 0x01000193);
  }
  return h >>> 0;
}

/**
 * The tone of every agent. Each starts at the tone its name hashes to; when two names
 * land on the same tone, the later one (by name) takes the next free one, so a handful
 * of agents never share a colour. The user is not in here: it has its own look.
 */
export function assignTones(names: string[]): Map<string, number> {
  const out = new Map<string, number>();
  const used = new Set<number>();
  const n = AGENT_TONES.length;
  for (const name of [...new Set(names)].filter((x) => x !== ME).sort()) {
    let index = hashName(name) % n;
    for (let step = 0; step < n && used.has(index); step++) index = (index + 1) % n;
    used.add(index);
    out.set(name, index);
  }
  return out;
}

/** CSS colour of a tone, for the page (faces and dots). */
export function toneCss(index: number): string {
  const tone = AGENT_TONES[((index % AGENT_TONES.length) + AGENT_TONES.length) % AGENT_TONES.length];
  if (tone.length === 1) return `var(${tone[0].token})`;
  return `color-mix(in srgb, var(${tone[0].token}) 50%, var(${tone[1].token}))`;
}
