/**
 * The only colour codes outside the theme: the landing background's canvas
 * (a library at night over Seoul) needs raw colours. The backdrop itself is
 * `--space` in globals.css.
 */
export const NIGHT = {
  skyTop: "#04060f",
  skyMid: "#0a1030",
  skyLow: "#2b2142",
  horizonGlow: "#7a4a3a",
  mountain: "#0a0d1d",
  cityFar: "#0c1026",
  cityNear: "#06081a",
  river: "#04060f",
  wall: "#0b0a10",
  shelf: "#1a1410",
  frame: "#120f14",
} as const;

/** Lit window colours: mostly warm lamps, some cool screens. */
export const WINDOW_TINTS = ["#ffd58a", "#ffc46b", "#ffe7b8", "#cfe3ff"] as const;

/** Book spines: oxblood, forest, navy, ochre, plum, slate. */
export const BOOK_TINTS = ["#4a2222", "#1f3a29", "#1c2644", "#5a4520", "#36223b", "#2e3038"] as const;

/** Warm lamplight. */
export const LAMP = "#ffb35c";
