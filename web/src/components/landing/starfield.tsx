import type { CSSProperties } from "react";

import { STAR_TINTS } from "@/lib/landing/palette";
import { cn } from "@/lib/utils";

type Star = {
  left: number;
  top: number;
  size: number;
  dim: number;
  period: number;
  delay: number;
  tint: string;
};

/** Small deterministic PRNG so server and client render the same stars. */
function mulberry32(seed: number) {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function makeStars(count: number, seed: number): Star[] {
  const random = mulberry32(seed);
  const round = (n: number) => Math.round(n * 100) / 100;
  return Array.from({ length: count }, () => {
    const big = random() > 0.9;
    return {
      left: round(random() * 100),
      top: round(random() * 100),
      size: round(big ? 2 + random() * 1.5 : 0.8 + random() * 1.2),
      dim: round(0.15 + random() * 0.35),
      period: round(3 + random() * 5),
      delay: round(-random() * 8),
      tint: STAR_TINTS[Math.floor(random() * STAR_TINTS.length)],
    };
  });
}

/** Decorative stars only. Never derived from real memories. */
export function Starfield({
  count = 120,
  seed = 7,
  className,
}: {
  count?: number;
  seed?: number;
  className?: string;
}) {
  const stars = makeStars(count, seed);
  return (
    <div aria-hidden className={cn("pointer-events-none absolute inset-0", className)}>
      {stars.map((star, i) => (
        <span
          key={i}
          className="star"
          style={
            {
              left: `${star.left}%`,
              top: `${star.top}%`,
              width: star.size,
              height: star.size,
              color: star.tint,
              boxShadow: star.size > 2 ? `0 0 ${star.size * 3}px ${star.tint}` : undefined,
              "--star-dim": star.dim,
              "--star-period": `${star.period}s`,
              "--star-delay": `${star.delay}s`,
            } as CSSProperties
          }
        />
      ))}
    </div>
  );
}
