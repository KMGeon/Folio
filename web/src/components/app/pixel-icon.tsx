import { cn } from "@/lib/utils";

/** Every letter's stretches as one path. One letter is one dot. */
export const dots = (rows: readonly string[], letter: string, left = 0, top = 0) =>
  rows
    .flatMap((row, y) =>
      [...row.matchAll(new RegExp(`${letter}+`, "g"))].map((run) => `M${left + run.index} ${top + y}h${run[0].length}v1h-${run[0].length}z`),
    )
    .join("");

const COLORS: Record<string, string> = {
  K: "#141416", C: "#7a4e2a", c: "#a8713d", N: "#d98f3e", m: "#f8cf86", P: "#fbf5e2", R: "#b8a677", G: "#82dc28", D: "#4b9a1c", O: "#e0563f", B: "#8fd3e0", W: "#ffffff", S: "#98a3ae", T: "#1f3b34",
};

/** The things of the forest, as on the public pages: an acorn is a memory, a book a page. */
const ICONS = {
  acorn: [
    "......KK....", "......KC....", "...KKKKKKK..", "..KCCcCCCCK.", ".KCCcCCCCCCK", ".KKKKKKKKKKK", "..KNmNNNNNK.", "..KNmNNNNNK.", "..KNNNNNNNK.", "...KNNNNNK..", "....KNNNK...", ".....KKK....",
  ],
  glass: [
    "...KKKKK....", "..KSSSSSK...", ".KSBWBBBSK..", ".KSWBBBBSK..", ".KSBBBBBSK..", ".KSBBBBBSK..", "..KSSSSSK...", "...KKKKKCK..", ".......KCCK.", "........KCCK", ".........KCK", "..........K.",
  ],
  book: [
    "............", ".KKKKKKKKKK.", "KGDGGGGGGGGK", "KGDGPPPPPGGK", "KGDGPRRRPGGK", "KGDGPPPPPGGK", "KGDGGGGGGGGK", "KGDGGGGGGGGK", "KGKKKKKKKKKK", "KGPPPPPPPPPK", ".KKKKKKKKKK.", "............",
  ],
  letter: [
    "............", "............", "KKKKKKKKKKKK", "KRPPPPPPPPRK", "KPRPPPPPPRPK", "KPPRPPPPRPPK", "KPPPROORPPPK", "KPPPPOOPPPPK", "KPPPPPPPPPPK", "KKKKKKKKKKKK", "............", "............",
  ],
  home: [
    ".....KK.....", "....KOOK....", "...KOOOOK...", "..KOOOOOOK..", ".KOOOOOOOOK.", "KKKKKKKKKKKK", ".KPPPPPPPPK.", ".KPBBPPCCPK.", ".KPBBPPCCPK.", ".KPPPPPCCPK.", ".KKKKKKKKKK.", "............",
  ],
  calendar: [
    "............", "..KK....KK..", "KKKKKKKKKKKK", "KOOOOOOOOOOK", "KKKKKKKKKKKK", "KPPPPPPPPPPK", "KPGGPRRPRRPK", "KPGGPRRPRRPK", "KPPPPPPPPPPK", "KPRRPRRPPPPK", "KPPPPPPPPPPK", "KKKKKKKKKKKK",
  ],
  agent: [
    "KKKKKKKKKKKK", "KPPPPPPPPPPK", "KPTTTTTTTTPK", "KPTGTTTTGTPK", "KPTGTTTTGTPK", "KPTTTTTTTTPK", "KPTTGGGGTTPK", "KPPPPPPPPPPK", "KKKKKKKKKKKK", "....KRRK....", "..KKKKKKKK..", "............",
  ],
  pin: [
    "...KKKKKK...", "...KOOOOK...", "....KOOK....", "....KOOK....", "...KOOOOK...", "..KOOOOOOK..", "..KKKKKKKK..", ".....SS.....", ".....SS.....", ".....SS.....", ".....KK.....", "............",
  ],
  moon: [
    "....KKKK....", "..KKmmK.....", ".KmmmK......", ".KmmK....K..", "KmmmK...KmK.", "KmmmK....K..", "KmmmmK......", "KmmmmmK..KK.", ".KmmmmmKKmK.", ".KmmmmmmmmK.", "..KKmmmmKK..", "....KKKK....",
  ],
  sprout: [
    "............", ".KKK....KKK.", "KGGGK..KGGGK", "KDGGGKKGGGDK", ".KDGGKKGGDK.", "..KKDGGDKK..", "....KDDK....", ".....DD.....", "..KKKDDKKK..", ".KCCCCCCCCK.", "KCcCCCCcCCCK", "KKKKKKKKKKKK",
  ],
  key: [
    "............", "............", "..KKKK......", ".KNNNNK.....", "KNmKKNNK....", "KNK..KNKKKKK", "KNK..KNNNNNK", "KNNKKNNKNKNK", ".KNNNNKKNKNK", "..KKKK.K.K.K", "............", "............",
  ],
  bars: [
    "........KKKK", "........KGGK", "....KKKKKGGK", "....KNNKKGGK", "....KNNKKGGK", "KKKKKNNKKGGK", "KBBKKNNKKGGK", "KBBKKNNKKGGK", "KBBKKNNKKGGK", "KBBKKNNKKGGK", "KKKKKKKKKKKK", "............",
  ],
  clock: [
    "...KKKKKK...", "..KPPPPPPK..", ".KPPPKPPPPK.", "KPPPPKPPPPPK", "KPPPPKPPPPPK", "KPPPPKPPPPPK", "KPPPPKOOOPPK", "KPPPPPPPPPPK", "KPPPPPPPPPPK", ".KPPPPPPPPK.", "..KPPPPPPK..", "...KKKKKK...",
  ],
  gear: [
    "....KKKK....", ".KK.KSSK.KK.", "KSSKKSSKKSSK", "KSSSSSSSSSSK", ".KSSSKKSSSK.", "KSSSK..KSSSK", "KSSSK..KSSSK", ".KSSSKKSSSK.", "KSSSSSSSSSSK", "KSSKKSSKKSSK", ".KK.KSSK.KK.", "....KKKK....",
  ],
} as const;

export type PixelIconName = keyof typeof ICONS;

/** A picture of 12 dots at two pixels each. Decoration: the word is beside it. */
export function PixelIcon({ name, className }: { name: PixelIconName; className?: string }) {
  const rows = ICONS[name];
  return (
    <svg aria-hidden viewBox="0 0 12 12" shapeRendering="crispEdges" className={cn("size-6 shrink-0", className)}>
      {[...new Set(rows.join("").replaceAll(".", ""))].map((letter) => (
        <path key={letter} fill={COLORS[letter]} d={dots(rows, letter)} />
      ))}
    </svg>
  );
}
