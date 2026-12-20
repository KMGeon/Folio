import { GALAXY_TINTS, hexToRgb } from "./palette";
import { hashString, mulberry32 } from "./random";

/** Parallel arrays, one entry per star. */
export type StarCloud = {
  /** x, y, z per star. */
  positions: Float32Array;
  /** r, g, b per star, 0–1 (sRGB). */
  colors: Float32Array;
  sizes: Float32Array;
};

const DISC_RADIUS = 160;
const ARMS = 3;
const TWIST = 4.6; // radians of spiral turn from core to rim
const ARM_SPREAD = 0.2;
const THICKNESS = 6;
const PALETTE = GALAXY_TINTS.map(hexToRgb);

/**
 * A made-up spiral galaxy for `/`, in the four galaxy tints. Uses no server
 * data; the same `seed` always gives the same sky.
 */
export function decorStars(count: number, seed: number): StarCloud {
  const n = Number.isFinite(count) ? Math.max(0, Math.floor(count)) : 0;
  const positions = new Float32Array(n * 3);
  const colors = new Float32Array(n * 3);
  const sizes = new Float32Array(n);
  const rand = mulberry32(hashString(`decor:${seed}`));
  const gauss = () => {
    const u = 1 - rand();
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * rand());
  };
  for (let i = 0; i < n; i++) {
    // Dense core, thinning towards the rim.
    const t = Math.min(1, -Math.log(1 - rand() * 0.97) / 3.4);
    const r = DISC_RADIUS * t;
    const arm = Math.floor(rand() * ARMS);
    // Arms tighten towards the rim; the core is a round bulge, and a few stars
    // drift between the arms so the disc never looks empty.
    const spread = rand() < 0.12 ? Math.PI / ARMS : ARM_SPREAD + 1.2 * (1 - t) ** 4;
    const angle = (arm * 2 * Math.PI) / ARMS + t * TWIST + gauss() * spread;
    positions[i * 3] = r * Math.cos(angle);
    positions[i * 3 + 1] = gauss() * THICKNESS * (1 - 0.75 * t);
    positions[i * 3 + 2] = r * Math.sin(angle);
    colors.set(PALETTE[Math.floor(rand() * PALETTE.length)], i * 3);
    sizes[i] = 0.5 + 1.1 * rand() ** 4;
  }
  return { positions, colors, sizes };
}
