/**
 * The only colour codes outside the theme: the landing sky. WebGL and the CSS
 * stars need raw colours. The backdrop itself is `--space` in globals.css.
 */

/** Tints of the CSS stars (browsers without WebGL). */
export const STAR_TINTS = ["#ffffff", "#dbe5ff", "#a9c0ff", "#6f94ff"];

/** Colours of the turning galaxy's stars. */
export const GALAXY_TINTS = ["#5b8cff", "#34d399", "#c4a7ff", "#ffb86b"];

/** `#rrggbb` → [r, g, b] in 0–1. */
export function hexToRgb(hex: string): [number, number, number] {
  const n = Number.parseInt(hex.slice(1), 16);
  return [((n >> 16) & 0xff) / 255, ((n >> 8) & 0xff) / 255, (n & 0xff) / 255];
}
