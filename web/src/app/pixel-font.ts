import localFont from "next/font/local";

/*
 * Galmuri, the pixel type of every public page, Hangul and Latin. Each cut is drawn on its own
 * grid and is only sharp near multiples of it: 12px for Galmuri 11, 15px for Galmuri 14.
 */

/** Headlines and numbers (`font-pixel`): 12, 18, 24, 30, 36px and up. */
const headline = localFont({
  src: [
    { path: "../assets/fonts/Galmuri11.woff2", weight: "400" },
    { path: "../assets/fonts/Galmuri11-Bold.woff2", weight: "700" },
  ],
  variable: "--font-galmuri",
  display: "swap",
});

/** Everything that is read: 15px. */
const body = localFont({
  src: [
    { path: "../assets/fonts/Galmuri14.woff2", weight: "400" },
    { path: "../assets/fonts/Galmuri11-Bold.woff2", weight: "600 700" },
  ],
  variable: "--font-galmuri-body",
  display: "swap",
});

const code = localFont({
  src: "../assets/fonts/GalmuriMono11.woff2",
  variable: "--font-galmuri-code",
  display: "swap",
  preload: false,
});

/** Goes on the element that carries `data-pixel` (globals.css sets the type from these). */
export const pixelFonts = `${headline.variable} ${body.variable} ${code.variable}`;
