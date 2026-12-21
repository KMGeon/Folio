"use client";

import dynamic from "next/dynamic";
import { useEffect, useState } from "react";

import { useMediaMatch } from "./hooks";
import { useScrollProgress } from "./scroll-progress";
import { Starfield } from "./starfield";
import { canUseWebGL } from "./webgl";

const DecorScene = dynamic(() => import("./decor-scene"), { ssr: false });

/** CSS stars for browsers without WebGL 2. */
const cssSky = <Starfield count={160} />;

/**
 * The sky behind the main page. The page paints first with only the dark
 * backdrop; once the browser is idle it checks for WebGL and loads the turning
 * galaxy, or falls back to the CSS stars. With `media`, nothing loads until
 * that query matches (the sky's column is hidden on narrow screens). `shift`
 * moves the galaxy right by that share of the width. The galaxy follows the
 * page's scroll progress (from `ScrollRoot`): it turns and the camera moves in.
 */
export function LandingSky({ media, shift }: { media?: string; shift?: number }) {
  const [sky, setSky] = useState<"wait" | "webgl" | "css">("wait");
  const shown = useMediaMatch(media);
  const progress = useScrollProgress();

  useEffect(() => {
    if (!shown || sky !== "wait") return;
    const decide = () => setSky(canUseWebGL() ? "webgl" : "css");
    if (typeof window.requestIdleCallback === "function") {
      const id = window.requestIdleCallback(decide, { timeout: 1200 });
      return () => window.cancelIdleCallback(id);
    }
    const id = window.setTimeout(decide, 200);
    return () => window.clearTimeout(id);
  }, [shown, sky]);

  if (!shown) return null;
  if (sky === "webgl") return <DecorScene fallback={cssSky} shift={shift} progress={progress} />;
  if (sky === "css") return cssSky;
  return null;
}
