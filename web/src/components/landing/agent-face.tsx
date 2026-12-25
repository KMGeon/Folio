import { cn } from "@/lib/utils";

/** A portrait in letters: one letter is one pixel. */
type Portrait = { ground: string; colors: Record<string, string>; rows: readonly string[] };

/** After the app icon of Hermes Agent (Nous Research, MIT). */
const HERMES: Portrait = {
  ground: "#f0a860",
  colors: { K: "#1b1a22", h: "#4a4862", W: "#fffaf0", p: "#f0b7a0" },
  rows: [
    "........KKKKKKKK........",
    "......KKKKKKWWKKKK......",
    ".....KKKKKKKKWWKKKKK....",
    "....KKKKKKKKKKWWKKKKK...",
    "...KKKKKKKKKKKKWWKKKK...",
    "...KKhKKhKKhKKKWWKhKKK..",
    "..KKhhKhhKhhKKKKWWhKKK..",
    "..KKKKKKKKKKKKKKWWKKKKK.",
    "..KKKKKKKKKKKKKKWWKKKKK.",
    "..KKKWKKKWKKKWKKKKKKKKK.",
    "...KWWWKWWWWWWKKKKKKKKK.",
    "...KWKKWWWKKKWWKKKKhKKK.",
    "...KWKKWWWKKKWWKKKKhKKK.",
    "...KWKKWWWKKWWWKKKKhKKK.",
    "...KWWWWWWWWWWWKKKKhKKK.",
    "...KppWWWWWpppWKKKKKKKK.",
    "..KKWWWWWWWWWWWKKKKKKKK.",
    ".KKKKWWKKWWWWWKKKKKKKKKK",
    "K.KK.KWWWWWWWWKKKKKKKKKK",
    "KKKK..KWWWWWWKKKKKKKKKKK",
    ".KK.....KKWWWKKKKKKKKKK.",
    "........KKWWKKWWWKKKKK..",
    "......KKKKKKWWWWWWKKK...",
    ".....KKKKKWWWWWWWWWKK...",
  ],
};

/** The Claude mark, set on pixels. */
const CLAUDE: Portrait = {
  ground: "#f7e3bd",
  colors: { C: "#d97757" },
  rows: [
    "........................",
    "........................",
    "...........CC...........",
    "......CC...CC...CC......",
    ".......CC..CC..CC.......",
    ".......CCC.CC.CCC.......",
    ".......CCC.CC.CCC.......",
    "....CCC.CCCCCCCC.CCC....",
    "....CCCC.CCCCCC.CCCC....",
    ".....CCCCCCCCCCCCCC.....",
    ".......CCCCCCCCCC.......",
    ".CCCCCCCCCCCCCCCCCCCCCC.",
    ".CCCCCCCCCCCCCCCCCCCCCC.",
    ".......CCCCCCCCCC.......",
    ".....CCCCCCCCCCCCCC.....",
    "....CCCC.CCCCCC.CCCC....",
    "....CCC.CCCCCCCC.CCC....",
    ".......CCC.CC.CCC.......",
    ".......CCC.CC.CCC.......",
    ".......CC..CC..CC.......",
    "......CC...CC...CC......",
    "...........CC...........",
    "........................",
    "........................",
  ],
};

/** After the furry character of Muse (Meta), smiling out of its hood. */
const MUSE: Portrait = {
  ground: "#8fc3dc",
  colors: { l: "#e6d3b9", F: "#d0b799", d: "#a5876a", W: "#f9e3ba", K: "#2b1d18", p: "#ee9f8c" },
  rows: [
    "........................",
    "........................",
    "........llllllll........",
    "......llllllllllll......",
    ".....llllFFFFFFllll.....",
    "....lllFFddddddFFlll....",
    "....llFdWWWWWWWWdFll....",
    "...lFFdWWWWWWWWWWdFFl...",
    "...lFdWWWWWWWWWWWWdFl...",
    "...lFdWWWWWWWWWWWWdFl...",
    "...lFdWKKWWWWWWKKWdFl...",
    "...FFdKWWKWWWWKWWKdFF...",
    "...FFdWWWWWWWWWWWWdFF...",
    "...FFdpppWKWWKWpppdFF...",
    "...FFdpppWWKKWWpppdFF...",
    "..FFFFdWWWWWWWWWWdFFFF..",
    "..FFFFFddddddddddFFFFF..",
    "..FFFFFFFFFFFFFFFFFFFF..",
    ".FFFFFFFFFFFFFFFFFFFFFF.",
    ".FFdFFFFdFFFFFFdFFFFdFF.",
    "FFFdFFFFFFFFFFFFFFFFdFFF",
    "FFFdFFdFFFFddFFFFdFFdFFF",
    "FFdFFFFFFFFFFFFFFFFFFdFF",
    "FFdFFFFdFFFFFFFFdFFFFdFF",
  ],
};

const FACES: Record<string, Portrait> = { "Claude Code": CLAUDE, Hermes: HERMES, Muse: MUSE };

/** The face of an agent the page quotes, three CSS pixels to a pixel at `size-[72px]`. Nothing for one it does not know. */
export function AgentFace({ name, className }: { name: string; className?: string }) {
  const face = FACES[name];
  if (!face) return null;
  return (
    <svg
      aria-hidden
      data-face={name}
      viewBox="0 0 24 24"
      shapeRendering="crispEdges"
      className={cn("size-[72px] shrink-0 shadow-[0_0_0_3px_#17302a]", className)}
      style={{ backgroundColor: face.ground }}
    >
      {Object.entries(face.colors).map(([letter, color]) => (
        <path key={letter} fill={color} d={face.rows.map((row, y) => runs(row, letter, y)).join("")} />
      ))}
    </svg>
  );
}

/** One row's stretches of a letter, as path steps. */
function runs(row: string, letter: string, y: number): string {
  return [...row.matchAll(new RegExp(`${letter}+`, "g"))].map((run) => `M${run.index} ${y}h${run[0].length}v1h-${run[0].length}z`).join("");
}
