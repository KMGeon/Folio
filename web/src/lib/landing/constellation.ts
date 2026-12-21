import { mulberry32 } from "./random";

/**
 * The landing page's moving background: a constellation of made-up "memory"
 * dots. Each scene of the scroll story has its own arrangement, and the dots
 * travel between them as the page scrolls:
 *
 *   0 opening  — a loose field on the right
 *   1 메모      — notes scattered over the whole screen
 *   2 페이지    — four clusters, one per 영역
 *   3 브리프    — one bright ring
 *   4 우편함    — two hubs that send light to each other
 *   5 sign-in  — a wide halo around the sign-in card
 *
 * Pure maths only (no DOM), so it can be tested; `memory-sky.tsx` draws it.
 */

export const PHASES = 6;

export type Dot = {
  /** 0..3: the 영역 colour (company, personal-dev, study, life). */
  tone: number;
  /** Fixed random numbers, so every layout is the same on every visit. */
  r1: number;
  r2: number;
  r3: number;
  r4: number;
  /** How quickly this dot catches up with its target (per second). */
  pace: number;
  /** Radius in CSS pixels. */
  size: number;
};

export function makeDots(count: number, seed = 20261221): Dot[] {
  const random = mulberry32(seed);
  return Array.from({ length: count }, (_, i) => ({
    tone: i % 4,
    r1: random(),
    r2: random(),
    r3: random(),
    r4: random(),
    pace: 1.4 + random() * 1.8,
    size: random() > 0.9 ? 2.2 + random() * 1.2 : 0.9 + random() * 1.1,
  }));
}

export type Frame = { width: number; height: number; wide: boolean };

/** Rough normal number from two uniform ones (Box–Muller). */
function gauss(a: number, b: number): number {
  return Math.sqrt(-2 * Math.log(Math.max(a, 1e-6))) * Math.cos(2 * Math.PI * b);
}

/** Centre of the pictures (right side on wide screens). */
export function stageCentre({ width, height, wide }: Frame): [number, number] {
  return [wide ? width * 0.72 : width * 0.5, height * 0.5];
}

/** Where `dot` sits in `phase`, before the slow turning, in CSS pixels. */
export function restingPlace(dot: Dot, index: number, phase: number, frame: Frame): [number, number] {
  const { width, height } = frame;
  const unit = Math.min(width, height);
  const [cx, cy] = stageCentre(frame);
  switch (phase) {
    case 0:
      return [width * (0.32 + 0.72 * dot.r1), height * (-0.04 + 1.08 * dot.r2)];
    case 1:
      return [width * (-0.02 + 1.04 * dot.r3), height * (-0.02 + 1.04 * dot.r4)];
    case 2: {
      const angle = (dot.tone / 4) * Math.PI * 2 - Math.PI / 4;
      const spread = unit * 0.06;
      return [
        cx + Math.cos(angle) * unit * 0.21 + gauss(dot.r1, dot.r2) * spread,
        cy + Math.sin(angle) * unit * 0.21 + gauss(dot.r3, dot.r4) * spread,
      ];
    }
    case 3: {
      const angle = dot.r1 * Math.PI * 2;
      const radius = unit * (0.16 + gauss(dot.r2, dot.r3) * 0.012);
      return [cx + Math.cos(angle) * radius, cy + Math.sin(angle) * radius];
    }
    case 4: {
      const side = index % 2 === 0 ? -1 : 1;
      const spread = unit * 0.08;
      // Behind the two agent chips at the top of the inbox picture.
      return [
        cx + side * unit * 0.2 + gauss(dot.r1, dot.r2) * spread,
        cy - unit * 0.08 + gauss(dot.r3, dot.r4) * spread,
      ];
    }
    default: {
      const angle = dot.r1 * Math.PI * 2;
      const radius = unit * (0.3 + dot.r2 * 0.18);
      const hx = frame.wide ? width * 0.76 : width * 0.5;
      return [hx + Math.cos(angle) * radius * 1.25, cy + Math.sin(angle) * radius];
    }
  }
}

/**
 * How much each phase turns about its centre over time. The field phases do
 * not, and neither does the inbox: its hubs must stay behind the two agents.
 */
const TURN_WEIGHT = [0, 0, 1, 1, 0, 0.35];
/** Radians per second of the slow turning. */
export const TURN_SPEED = 0.09;

/** The point a phase turns around. */
function turnCentre(phase: number, frame: Frame): [number, number] {
  if (phase === 5) return [frame.wide ? frame.width * 0.76 : frame.width * 0.5, frame.height * 0.5];
  return stageCentre(frame);
}

/** `restingPlace` turned by the phase's slow rotation at `time` seconds. */
export function placeAt(dot: Dot, index: number, phase: number, frame: Frame, time: number): [number, number] {
  const [x, y] = restingPlace(dot, index, phase, frame);
  const angle = time * TURN_SPEED * TURN_WEIGHT[phase] * (dot.tone % 2 === 0 ? 1 : 0.85);
  if (!angle) return [x, y];
  const [ox, oy] = turnCentre(phase, frame);
  const cos = Math.cos(angle);
  const sin = Math.sin(angle);
  return [ox + (x - ox) * cos - (y - oy) * sin, oy + (x - ox) * sin + (y - oy) * cos];
}

/** Smooth 0→1. */
export function ease(t: number): number {
  const c = Math.min(1, Math.max(0, t));
  return c * c * (3 - 2 * c);
}

/**
 * Target of `dot` for a story position `stage` (0..PHASES-1, fractional while
 * moving between scenes), with its small idle wander.
 */
export function target(dot: Dot, index: number, stage: number, frame: Frame, time: number): [number, number] {
  const s = Math.min(PHASES - 1, Math.max(0, stage));
  const from = Math.floor(s);
  const to = Math.min(PHASES - 1, from + 1);
  const mix = ease(s - from);
  const [ax, ay] = placeAt(dot, index, from, frame, time);
  const [bx, by] = mix > 0 ? placeAt(dot, index, to, frame, time) : [ax, ay];
  const wander = 6 + dot.r4 * 14;
  const speed = 0.25 + dot.r3 * 0.35;
  return [
    ax + (bx - ax) * mix + Math.sin(time * speed + dot.r1 * 20) * wander,
    ay + (by - ay) * mix + Math.cos(time * speed * 0.9 + dot.r2 * 20) * wander,
  ];
}

/** Opacity of a link between two dots `distance` apart, 0 beyond `reach`. */
export function linkAlpha(distance: number, reach: number): number {
  if (distance >= reach) return 0;
  const t = 1 - distance / reach;
  return t * t;
}
