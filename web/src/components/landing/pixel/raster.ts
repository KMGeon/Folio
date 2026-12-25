/**
 * A tiny pixel-art kit: one art pixel is one canvas pixel, colours come from fixed ramps,
 * and the steps between them are mixed with an ordered 4×4 pattern.
 */

/** Draws one moment of a scene; may say where its falling leaves are. */
export type Frame = (ctx: CanvasRenderingContext2D, seconds: number) => readonly Spot[] | void;
/** Prepares a scene for a canvas of this many art pixels. */
export type Scene = (width: number, height: number) => Frame;
export type Spot = { x: number; y: number };
export type Ramp = readonly string[];
export type Line = (x: number) => number;

const PATTERN = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map((v) => (v + 0.5) / 16);

/** The mixing threshold (0..1) of one pixel. */
export function threshold(x: number, y: number): number {
  return PATTERN[(y & 3) * 4 + (x & 3)];
}

/** The colour `t` (0..1) of the way through a ramp, dithered between its two nearest steps. */
export function pick(ramp: Ramp, t: number, x: number, y: number): string {
  const at = Math.max(0, Math.min(0.9999, t)) * (ramp.length - 1);
  const step = Math.floor(at);
  return ramp[Math.min(ramp.length - 1, step + (at - step > threshold(x, y) ? 1 : 0))];
}

type Rgb = readonly [number, number, number];
const parsed = new Map<string, Rgb>();

function rgb(hex: string): Rgb {
  let value = parsed.get(hex);
  if (!value) {
    value = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)) as unknown as Rgb;
    parsed.set(hex, value);
  }
  return value;
}

const blends = new Map<string, string>();
const BLEND_STEPS = 8;

/** Between two colours in eight dithered steps, for places where the time of day changes sideways. */
export function blend(from: string, to: string, t: number, x: number, y: number): string {
  const at = t * BLEND_STEPS;
  const step = Math.min(BLEND_STEPS, Math.floor(at) + (at % 1 > threshold(x + 2, y + 1) ? 1 : 0));
  const key = `${from}${to}${step}`;
  let value = blends.get(key);
  if (!value) {
    const [a, b] = [rgb(from), rgb(to)];
    value = `#${a.map((v, i) => Math.round(v + ((b[i] - v) * step) / BLEND_STEPS).toString(16).padStart(2, "0")).join("")}`;
    blends.set(key, value);
  }
  return value;
}

/** Repeatable random numbers, so a scene looks the same on every visit. */
export function seeded(seed: number): () => number {
  let s = seed;
  return () => {
    s = (s + 0x6d2b79f5) | 0;
    let t = Math.imul(s ^ (s >>> 15), 1 | s);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** The still part of a scene, painted pixel by pixel once and then copied every frame. */
export class Raster {
  readonly canvas: HTMLCanvasElement;
  private readonly image: ImageData;

  constructor(
    readonly width: number,
    readonly height: number,
  ) {
    this.canvas = document.createElement("canvas");
    this.canvas.width = width;
    this.canvas.height = height;
    this.image = new ImageData(width, height);
  }

  set(x: number, y: number, color: string): void {
    const px = Math.trunc(x);
    const py = Math.trunc(y);
    if (px < 0 || py < 0 || px >= this.width || py >= this.height) return;
    const [r, g, b] = rgb(color);
    this.image.data.set([r, g, b, 255], (py * this.width + px) * 4);
  }

  finish(): HTMLCanvasElement {
    this.canvas.getContext("2d")?.putImageData(this.image, 0, 0);
    return this.canvas;
  }
}
