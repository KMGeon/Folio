import type { Viewport } from "next";

import { pixelFonts } from "@/app/pixel-font";
import { WRAP } from "@/components/landing/parts";
import { PixelScene } from "@/components/landing/pixel-scene";
import { SiteFooter } from "@/components/site/site-footer";
import { SiteHeader } from "@/components/site/site-header";
import { cn } from "@/lib/utils";

export const viewport: Viewport = { colorScheme: "dark", themeColor: "#0f2a30" };

/**
 * The public pages anyone can read without signing in: docs, use cases, status. `data-site`
 * puts them under the landing page's evening sky (globals.css); each page sets its own width.
 * 로그인 goes to /home: the proxy sends visitors without a session on to the sign-in screen.
 */
export default function SiteLayout({ children }: LayoutProps<"/">) {
  return (
    <div data-site data-pixel className={cn(pixelFonts, "relative isolate flex min-h-dvh flex-col bg-forest text-paper")}>
      <PixelScene name="sky" scale={4} className="fixed inset-0 -z-10 h-lvh w-full" />
      <a
        href="#site-main"
        className="sr-only z-50 bg-paper px-3 py-2 text-base text-ink focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
      >
        본문으로 건너뛰기
      </a>
      <div className="sticky top-0 z-20 border-b-2 border-[#1f4e49] bg-forest">
        <div className={WRAP}>
          <SiteHeader signInHref="/home" installHref="/docs/quickstart" />
        </div>
      </div>
      <main id="site-main" tabIndex={-1} className="flex-1 pb-16 outline-none">
        {children}
      </main>
      <PixelScene name="meadow" scale={3} className="-mb-px h-[132px] w-full" />
      <SiteFooter />
    </div>
  );
}
