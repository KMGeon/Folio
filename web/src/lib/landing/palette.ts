/**
 * The only colour codes outside the theme: the landing background's canvas
 * needs raw colours. Order matches the 영역 order of the constellation dots:
 * company (blue), personal dev (olive, the brand green), study (violet), life (amber).
 * The backdrop itself is `--space` in globals.css.
 */
export const MEMORY_TINTS = ["#5b8cff", "#82dc28", "#b69bff", "#ffb86b"] as const;

/** `#rrggbb` → "r, g, b" (0–255) for `rgba()`. */
export function rgbList(hex: string): string {
  const n = Number.parseInt(hex.slice(1), 16);
  return `${(n >> 16) & 0xff}, ${(n >> 8) & 0xff}, ${n & 0xff}`;
}
