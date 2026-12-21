import type { Metadata, Viewport } from "next";
import { Newsreader } from "next/font/google";
import localFont from "next/font/local";

// globals.css MUST be the first stylesheet: it declares the cascade layer order.
import "./globals.css";
import "../themes/folio/built/folio.css";

import { Providers } from "./providers";

const pretendard = localFont({
  src: "../../node_modules/pretendard/dist/web/variable/woff2/PretendardVariable.woff2",
  variable: "--font-pretendard",
  weight: "45 920",
  display: "swap",
});

/** Serif italic for the "folio" wordmark only (`font-serif`); Korean text stays in Pretendard. */
const newsreader = Newsreader({
  subsets: ["latin"],
  style: "italic",
  variable: "--font-newsreader",
  // Used on / and /login only; the signed-in screens should not download it.
  preload: false,
  display: "swap",
});

export const metadata: Metadata = {
  title: { default: "folio", template: "%s · folio" },
  description: "기억이 머무는 서재",
};

export const viewport: Viewport = { colorScheme: "light", themeColor: "#ffffff" };

/**
 * The folio theme attributes sit on <html> from the first byte, so the light
 * tokens reach <body>, portals and toasts before React hydrates.
 */
export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="ko"
      className={`${pretendard.variable} ${newsreader.variable}`}
      data-astryx-theme="folio"
      data-theme="light"
    >
      <body className="min-h-svh">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
