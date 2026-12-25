import localFont from "next/font/local";

/**
 * Galmuri 11 Bold alone, for the few large words and numbers of the signed-in screens (`font-pixel`).
 * Apart from pixel-font.ts, which would make every one of those screens fetch the reading and code cuts too.
 */
const title = localFont({
  src: "../assets/fonts/Galmuri11-Bold.woff2",
  weight: "700",
  variable: "--font-galmuri",
  display: "swap",
});

export const pixelTitleFont = title.variable;
