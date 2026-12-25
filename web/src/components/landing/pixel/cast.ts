/**
 * Who appears in the scenes. A squirrel is Folio at work, a screen with a face is an agent,
 * a leaf is something worth remembering. `ground` is always the row the feet stand on.
 */
type Ctx = CanvasRenderingContext2D;
type Palette = Readonly<Record<string, string>>;

const INK = "#141416";
const PAPER = "#fffaf0";
const RULE = "#b8a677";
const OLIVE = "#82dc28";
const PERSIMMON = "#e0563f";

/** Fills rectangles at whole pixels from (x, y); `mirror` is the width to flip within. */
function brush(ctx: Ctx, x: number, y: number, mirror?: number) {
  const left = Math.trunc(x);
  const top = Math.trunc(y);
  return (dx: number, dy: number, w: number, h: number, color: string) => {
    ctx.fillStyle = color;
    ctx.fillRect(left + (mirror === undefined ? dx : mirror - dx - w), top + dy, w, h);
  };
}

function shadow(ctx: Ctx, x: number, ground: number, width: number): void {
  const paint = brush(ctx, x, ground);
  paint(0, 1, width, 1, "rgba(10,24,20,.35)");
  paint(2, 2, width - 4, 1, "rgba(10,24,20,.35)");
}

type Sprite = { right: HTMLCanvasElement; left: HTMLCanvasElement };

/** A drawing in letters, with a one-pixel ink outline all round. */
function outlined(rows: readonly string[], palette: Palette): Sprite {
  const width = Math.max(...rows.map((row) => row.length));
  const at = (x: number, y: number): string | undefined => palette[rows[y]?.[x] ?? "."];
  const draw = (flip: boolean) => {
    const canvas = document.createElement("canvas");
    canvas.width = width + 2;
    canvas.height = rows.length + 2;
    const ctx = canvas.getContext("2d");
    if (!ctx) return canvas;
    const paint = brush(ctx, 0, 0, flip ? canvas.width : undefined);
    for (let y = -1; y <= rows.length; y++) {
      for (let x = -1; x <= width; x++) {
        const edge = at(x - 1, y) || at(x + 1, y) || at(x, y - 1) || at(x, y + 1);
        const color = at(x, y) ?? (edge ? INK : undefined);
        if (color) paint(x + 1, y + 1, 1, 1, color);
      }
    }
    return canvas;
  };
  return { right: draw(false), left: draw(true) };
}

const LEAF_TURNS = [
  ["..LL.", ".LGGD", "LGGD.", "GDD..", "S...."],
  [".....", "LLLL.", "GGGGD", ".DDDS", "....."],
  [".LL..", "DGGL.", ".DGGL", "..DDG", "....S"],
  ["..L..", ".LGD.", ".LGD.", ".GGD.", "..S.."],
] as const;
const LEAF_COLORS = {
  green: { L: "#c4f27a", G: OLIVE, D: "#4b9a1c", S: "#3a6b22" },
  gold: { L: "#f8cf86", G: "#f0a860", D: "#b96a34", S: "#7a4526" },
  red: { L: "#f08a70", G: PERSIMMON, D: "#a93527", S: "#6d2820" },
} satisfies Record<string, Palette>;
export type LeafColor = keyof typeof LEAF_COLORS;

/** A 5×5 leaf; `turn` picks one of its four poses as it tumbles. */
export function leaf(ctx: Ctx, x: number, y: number, turn: number, color: LeafColor = "green"): void {
  const paint = brush(ctx, x, y);
  const palette: Palette = LEAF_COLORS[color];
  LEAF_TURNS[Math.trunc(turn) & 3].forEach((row, j) => {
    for (let i = 0; i < row.length; i++) if (row[i] !== ".") paint(i, j, 1, 1, palette[row[i]]);
  });
}

const BODY = [
  ".......bb......bb.", ".......bb.BBBB.bb.", "........bbBbbBbb..", "........bbBbbBbbb.", ".......bbbBbbBbbbb",
  ".......bbbbbbbbbbb", ".......bbbbbbbbbbb", "........bbbbccbbbb", "........ccccccccb.", ".......cccccccccc.",
  ".......cccccccccc.", "........cccccccc..", "......bbbbcccbbb..", ".....bbbbccccbbb..", ".....bbbbccccbb...",
];
const TAIL = [
  "..bbbb.....", ".bbbbbbb...", "bbccbbbbb..", "bccbbBbbb..", "bccbbBBbbb.", ".cbbbbBbbb.", "..bbbbBBbb.", "...bbbbBbb.",
  "..bbbbbBbb.", "..bbbbbBbb.", "..bbbbBBbb.", "..bbbbBbbb.", "...bbbBbbbb", "...bbbbbbbb", "....bbbbbbb",
];
/** Standing, then the two steps of a run. */
const FEET = ["......BBB..BBB....", ".....BBB....BBB...", ".......BBBBBB....."];
const FURS = {
  brown: { b: "#c07a3e", B: "#8a4e26", c: "#f7e3bd" },
  grey: { b: "#98a3ae", B: "#66727e", c: "#eef1ee" },
  cream: { b: "#ecca92", B: "#b98f52", c: "#fff6de" },
  red: { b: "#d2603f", B: "#92352a", c: "#fadcc0" },
};
export type Fur = keyof typeof FURS;
export type Load = "leaf" | "gold" | "page" | "brief" | "letter";

const sprites = new Map<string, Sprite>();
function sprite(key: string, rows: readonly string[], palette: Palette): Sprite {
  let made = sprites.get(key);
  if (!made) {
    made = outlined(rows, palette);
    sprites.set(key, made);
  }
  return made;
}

export type SquirrelPose = {
  fur?: Fur;
  /** Seconds, while running. */
  running?: number;
  /** Faces left. */
  flip?: boolean;
  load?: Load;
  eyesShut?: boolean;
};

const SQUIRREL_WIDTH = 20;

export function squirrel(ctx: Ctx, x: number, ground: number, pose: SquirrelPose = {}): void {
  const { fur = "brown", running, flip = false, load, eyesShut = false } = pose;
  const coat = FURS[fur];
  const step = running === undefined ? 0 : 1 + (Math.trunc(running * 8) % 2);
  const side = flip ? "left" : "right";
  const body = sprite(`${fur}${step}`, [...BODY, FEET[step]], coat);
  const tail = sprite(`${fur}-tail`, TAIL, coat);
  const left = Math.trunc(x);
  const hop = step === 2 ? 1 : 0;
  const top = Math.trunc(ground) - 17 - hop;
  const paint = brush(ctx, left, top, flip ? SQUIRREL_WIDTH : undefined);

  shadow(ctx, left + 5, ground, 12);
  ctx.drawImage(tail[side], left + (flip ? SQUIRREL_WIDTH - 9 : -4), top - 1 + hop);
  ctx.drawImage(body[side], left, top);

  for (const eye of [10, 16]) {
    if (eyesShut) {
      paint(eye - 1, 8, 3, 1, INK);
    } else {
      paint(eye, 6, 2, 3, INK);
      paint(eye, 6, 1, 1, "#ffffff");
    }
  }
  paint(13, 8, 2, 1, INK);
  paint(12, 10, 1, 1, INK);
  paint(15, 10, 1, 1, INK);
  paint(13, 11, 2, 1, INK);
  paint(8, 10, 2, 1, "#f0a08a");
  paint(17, 10, 1, 1, "#f0a08a");

  if (!load) return;
  carry(paint, load);
  const reach = load === "brief" ? 3 : 2;
  paint(15, 13, reach, 2, coat.b);
  paint(15, 15, reach, 1, INK);
}

function carry(paint: ReturnType<typeof brush>, load: Load): void {
  if (load === "leaf" || load === "gold") {
    const { L, G, D } = LEAF_COLORS[load === "leaf" ? "green" : "gold"];
    paint(18, 11, 4, 1, INK);
    paint(17, 12, 6, 4, INK);
    paint(18, 16, 3, 1, INK);
    paint(19, 12, 3, 1, L);
    paint(18, 13, 4, 2, G);
    paint(18, 15, 2, 1, D);
    paint(20, 14, 2, 1, D);
  } else if (load === "brief") {
    paint(18, 7, 10, 11, INK);
    paint(19, 8, 8, 9, PAPER);
    paint(19, 8, 8, 2, OLIVE);
    paint(20, 11, 6, 1, RULE);
    paint(20, 13, 5, 1, RULE);
    paint(20, 15, 6, 1, RULE);
  } else if (load === "page") {
    paint(16, 12, 8, 6, INK);
    paint(17, 13, 6, 4, PAPER);
    paint(18, 14, 4, 1, RULE);
  } else {
    paint(16, 12, 10, 6, INK);
    paint(17, 13, 8, 4, PAPER);
    for (const [px, py] of [[17, 13], [18, 14], [24, 13], [23, 14]]) paint(px, py, 1, 1, RULE);
    paint(20, 14, 2, 2, PERSIMMON);
  }
}

/** `typing` works, `waiting` has not heard yet, `happy` got its page. */
export type Mood = "typing" | "waiting" | "happy";
const GLOW = "#a9ec5e";

/** An agent: a small screen with a face, 20 pixels wide. */
export function agent(ctx: Ctx, x: number, ground: number, mood: Mood, t: number, light = "#f0a860"): void {
  const paint = brush(ctx, x, ground - 19);
  shadow(ctx, Math.trunc(x) + 2, ground, 16);
  paint(1, 0, 18, 16, INK);
  paint(0, 1, 20, 14, INK);
  paint(1, 1, 18, 14, "#efe6cf");
  paint(1, 13, 18, 2, "#cdbf99");
  paint(3, 2, 14, 10, INK);
  paint(4, 3, 12, 8, "#17322b");
  paint(14, 13, 3, 1, light);
  paint(3, 13, 4, 1, "#a89a74");
  paint(6, 16, 8, 2, INK);
  paint(7, 16, 6, 1, "#cdbf99");
  paint(3, 17, 14, 3, INK);
  paint(4, 18, 12, 1, "#efe6cf");

  if (mood === "typing") {
    let left = Math.trunc(t * 7) % 22;
    for (const [row, length, color] of [[4, 7, GLOW], [6, 5, light], [8, 8, GLOW]] as const) {
      const shown = Math.min(length, left);
      if (shown > 0) paint(5, row, shown, 1, color);
      left = Math.max(0, left - length);
    }
  } else if (mood === "waiting") {
    paint(7, 5, 2, 3, GLOW);
    paint(12, 5, 2, 3, GLOW);
    paint(9, 9, 3, 1, GLOW);
  } else {
    for (const [px, py] of [[6, 6], [7, 5], [8, 6], [12, 6], [13, 5], [14, 6], [9, 8], [12, 8]]) paint(px, py, 1, 1, GLOW);
    paint(10, 9, 2, 1, GLOW);
  }
}
