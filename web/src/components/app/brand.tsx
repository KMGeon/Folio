import { LEAVES, NAME } from "@/components/app/brand-pixels";
import { cn } from "@/lib/utils";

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

/** The mark and the name on one pixel grid, two CSS pixels to a pixel. The link around it says where it goes. */
export function Wordmark({ className }: { className?: string }) {
  return (
    <svg aria-hidden data-brand="folio" viewBox="0 0 51 17" shapeRendering="crispEdges" className={cn("h-[34px] w-[102px] shrink-0", className)}>
      <Leaves />
      <path fill="currentColor" transform="translate(23 3)" d={NAME} />
    </svg>
  );
}
