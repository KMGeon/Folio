/**
 * The web's pixel scenes, drawn without a browser. They ask for `document.createElement("canvas")`
 * and `ImageData`, so this file has to be imported before them.
 */
import { spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

import { GlobalFonts, ImageData, createCanvas, type Canvas } from "@napi-rs/canvas";
import { decompress } from "wawoff2";

const ROOT = fileURLToPath(new URL("../../", import.meta.url));
const FONTS = join(ROOT, "web/src/assets/fonts");

Object.assign(globalThis, { ImageData, document: { createElement: () => createCanvas(1, 1) } });

/** The canvas does not read woff2, and draws in another font without a word when it lacks one. */
export async function useFont(name: string, file: string): Promise<void> {
  const font = Buffer.from(await decompress(readFileSync(file)));
  if (!GlobalFonts.register(font, name)) throw new Error(`글꼴을 읽지 못했습니다: ${file}`);
}
await useFont("Pixel", join(FONTS, "Galmuri11.woff2"));
await useFont("PixelBold", join(FONTS, "Galmuri11-Bold.woff2"));

/** What the scenes draw on. The two canvases agree on everything the scenes use. */
export type Ctx = CanvasRenderingContext2D;
export const context = (canvas: Canvas): Ctx => canvas.getContext("2d") as unknown as Ctx;

/** Runs `draw` on a canvas of this many art pixels, and gives it back `scale` times larger, every pixel a clean square. */
export function picture(width: number, height: number, scale: number, draw: (ctx: Ctx) => void): Canvas {
  const small = createCanvas(width, height);
  draw(context(small));
  return enlarge(small, scale);
}

export function enlarge(from: Canvas, scale: number): Canvas {
  const to = createCanvas(from.width * scale, from.height * scale);
  const ctx = to.getContext("2d");
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(from, 0, 0, to.width, to.height);
  return to;
}

type Type = { dot: number; color: string; bold?: boolean };
/** Galmuri 11 sits on a 12px grid: at 12px one dot of a letter is one pixel. */
const EM = 12;
/** Letters are drawn this much larger and read at the middle of each dot, so none of them is half on. */
const CLOSE = 8;

/** A line of pixel type whose dots are `dot` pixels wide, with no soft edges. */
export function lettering(text: string, { dot, color, bold = false }: Type): Canvas {
  const font = `${EM * CLOSE}px ${bold ? "PixelBold" : "Pixel"}`;
  const ruler = createCanvas(1, 1).getContext("2d");
  ruler.font = font;
  const [width, height] = [Math.ceil(ruler.measureText(text).width / CLOSE) + 1, EM + 4];
  const large = createCanvas(width * CLOSE, height * CLOSE).getContext("2d");
  large.font = font;
  large.fillText(text, 0, EM * CLOSE);
  const { data } = large.getImageData(0, 0, width * CLOSE, height * CLOSE);
  const line = createCanvas(width * dot, height * dot);
  const ctx = line.getContext("2d");
  ctx.fillStyle = color;
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const middle = ((y + 0.5) * CLOSE * width + x + 0.5) * CLOSE;
      if (data[middle * 4 + 3] > 127) ctx.fillRect(x * dot, y * dot, dot, dot);
    }
  }
  return line;
}

const asset = (name: string) => join(ROOT, "docs/assets", name);

export function savePng(name: string, canvas: Canvas): void {
  writeFileSync(asset(name), canvas.toBuffer("image/png"));
  console.log(name, `${canvas.width}×${canvas.height}`);
}

/** Frames → a GIF that loops for ever. Needs ffmpeg. */
export function saveGif(name: string, frames: readonly Canvas[], perSecond: number): void {
  const folder = mkdtempSync(join(tmpdir(), "folio-art-"));
  try {
    frames.forEach((frame, i) => writeFileSync(join(folder, `${String(i).padStart(4, "0")}.png`), frame.toBuffer("image/png")));
    const palette = "split[a][b];[a]palettegen=stats_mode=full[p];[b][p]paletteuse=dither=none:diff_mode=rectangle";
    const made = spawnSync("ffmpeg", ["-y", "-v", "error", "-framerate", `${perSecond}`, "-i", join(folder, "%04d.png"), "-vf", palette, "-loop", "0", asset(name)], { stdio: "inherit" });
    if (made.status !== 0) throw new Error("ffmpeg 로 GIF 를 만들지 못했습니다");
  } finally {
    rmSync(folder, { recursive: true });
  }
  console.log(name, `${frames.length} frames`);
}
