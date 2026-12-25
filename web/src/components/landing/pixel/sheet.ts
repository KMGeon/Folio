import type { Spot } from "./raster";

/** A colour as one number, in the byte order of image data. */
export function ink(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  return ((255 << 24) | (b << 16) | (g << 8) | r) >>> 0;
}

/** The pixels of one moment, written as numbers: tens of thousands of them, every frame. */
export class Sheet {
  readonly image: ImageData;
  readonly data: Uint32Array;

  constructor(
    readonly width: number,
    readonly height: number,
  ) {
    this.image = new ImageData(width, height);
    this.data = new Uint32Array(this.image.data.buffer);
  }

  set(x: number, y: number, color: number): void {
    const [px, py] = [Math.floor(x), Math.floor(y)];
    if (px >= 0 && py >= 0 && px < this.width && py < this.height) this.data[py * this.width + px] = color;
  }

  /** A strand from `a` to `b`, drawn towards `c` on its way. */
  strand(a: Spot, c: Spot, b: Spot, color: number): void {
    const steps = Math.ceil(Math.hypot(c.x - a.x, c.y - a.y) + Math.hypot(b.x - c.x, b.y - c.y));
    for (let i = 0; i <= steps; i++) {
      const at = bend(a, c, b, i / steps);
      this.set(at.x, at.y, color);
    }
  }
}

export function bend(a: Spot, c: Spot, b: Spot, u: number): Spot {
  const v = 1 - u;
  return { x: v * v * a.x + 2 * v * u * c.x + u * u * b.x, y: v * v * a.y + 2 * v * u * c.y + u * u * b.y };
}

export const clamp = (v: number) => Math.max(0, Math.min(1, v));
export const soft = (u: number) => u * u * (3 - 2 * u);
export const smooth = (a: number, b: number, t: number) => soft(clamp((t - a) / (b - a)));
export const lerp = (a: number, b: number, u: number) => a + (b - a) * u;
