/** Spines of different widths and heights, in the landing page's colours. */
const SPINES = [
  { color: "#e0563f", width: 20, height: 44 },
  { color: "#82dc28", width: 16, height: 52 },
  { color: "#3f7f82", width: 24, height: 48 },
  { color: "#f0a860", width: 16, height: 40 },
  { color: "#4b9a1c", width: 20, height: 52 },
  { color: "#b9772f", width: 24, height: 44 },
  { color: "#8fc07a", width: 16, height: 48 },
];

/** A shelf with one book for every page on it. Decoration: the pages are listed below it. */
export function BookShelf({ count, seed }: { count: number; seed: number }) {
  return (
    <div aria-hidden className="flex h-[60px] items-end gap-1 border-b-8 border-[#8a6238] px-3 shadow-[0_4px_0_#574029]">
      {Array.from({ length: count }, (_, i) => {
        const { color, width, height } = SPINES[(i * 3 + seed * 2) % SPINES.length];
        return (
          <span
            key={i}
            className="shadow-[inset_0_0_0_2px_#141416,inset_-6px_0_0_#0000002e]"
            style={{ backgroundColor: color, width, height }}
          />
        );
      })}
    </div>
  );
}
