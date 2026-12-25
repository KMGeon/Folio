import { cn } from "@/lib/utils";

/** The three leaves of the mark, green, silver and red, in pixels on an 18×17 grid. */
const LEAVES = [
  { light: "#82dc28", dark: "#4b9a1c", top: "M5 0h12v1h-12zM3 1h14v1h-14zM2 2h14v1h-14zM1 3h12v1h-12z", shade: "M1 4h5v1h-5zM14 2h2v1h-2z" },
  { light: "#d5dade", dark: "#98a1a8", top: "M5 6h10v1h-10zM3 7h12v1h-12zM2 8h12v1h-12zM1 9h10v1h-10z", shade: "M1 10h4v1h-4zM12 8h2v1h-2z" },
  { light: "#e0563f", dark: "#a93527", top: "M5 12h8v1h-8zM3 13h10v1h-10zM2 14h10v1h-10zM1 15h8v1h-8z", shade: "M1 16h3v1h-3zM10 14h2v1h-2z" },
];

function Leaves() {
  return LEAVES.map(({ light, dark, top, shade }) => (
    <g key={light}>
      <path fill={light} d={top} />
      <path fill={dark} d={shade} />
    </g>
  ));
}

/**
 * The folio mark. `decorative` hides it from screen readers where the name "folio" is
 * already in the same link.
 */
export function Brand({ decorative = false, className }: { decorative?: boolean; className?: string }) {
  return (
    <svg
      viewBox="0 0 18 17"
      shapeRendering="crispEdges"
      data-brand="folio"
      {...(decorative ? { "aria-hidden": true } : { role: "img", "aria-label": "folio" })}
      className={cn("h-[17px] w-[18px] shrink-0", className)}
    >
      <Leaves />
    </svg>
  );
}

/** "folio" in pixels (from Galmuri 11 Bold), so the name needs no font of its own. */
const NAME = "M2 0h3v1h-3zM14 0h2v1h-2zM17 0h2v1h-2zM1 1h4v1h-4zM14 1h2v1h-2zM17 1h2v1h-2zM1 2h2v1h-2zM14 2h2v1h-2zM0 3h5v1h-5zM7 3h5v1h-5zM14 3h2v1h-2zM17 3h2v1h-2zM21 3h5v1h-5zM0 4h5v1h-5zM6 4h7v1h-7zM14 4h2v1h-2zM17 4h2v1h-2zM20 4h7v1h-7zM1 5h2v1h-2zM6 5h2v1h-2zM11 5h2v1h-2zM14 5h2v1h-2zM17 5h2v1h-2zM20 5h2v1h-2zM25 5h2v1h-2zM1 6h2v1h-2zM6 6h2v1h-2zM11 6h2v1h-2zM14 6h2v1h-2zM17 6h2v1h-2zM20 6h2v1h-2zM25 6h2v1h-2zM1 7h2v1h-2zM6 7h2v1h-2zM11 7h2v1h-2zM14 7h2v1h-2zM17 7h2v1h-2zM20 7h2v1h-2zM25 7h2v1h-2zM1 8h2v1h-2zM6 8h2v1h-2zM11 8h2v1h-2zM14 8h2v1h-2zM17 8h2v1h-2zM20 8h2v1h-2zM25 8h2v1h-2zM1 9h2v1h-2zM6 9h7v1h-7zM14 9h2v1h-2zM17 9h2v1h-2zM20 9h7v1h-7zM1 10h2v1h-2zM7 10h5v1h-5zM14 10h2v1h-2zM17 10h2v1h-2zM21 10h5v1h-5z";

/** The mark and the name on one pixel grid, two CSS pixels to a pixel. The link around it says where it goes. */
export function Wordmark({ className }: { className?: string }) {
  return (
    <svg aria-hidden data-brand="folio" viewBox="0 0 51 17" shapeRendering="crispEdges" className={cn("h-[34px] w-[102px] shrink-0", className)}>
      <Leaves />
      <path fill="currentColor" transform="translate(23 3)" d={NAME} />
    </svg>
  );
}
