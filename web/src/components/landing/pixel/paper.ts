import { threshold, seeded, type Spot } from "./raster";
import { ink as c, smooth, lerp, type Sheet } from "./sheet";

type Point = Spot & { z: number };
type Vertex = Spot & { u: number; v: number };
type Sprite = Point & { rx: number; ry: number; rz: number; size: number; kind: number };
const TAU = Math.PI * 2;
const { cos, sin, abs, min, max, floor } = Math;
const colors: Record<string, string> = {
  K: "#24170f",
  P: "#fbf5e2",
  I: "#b0733c",
  G: "#c4f27a",
  Y: "#f8cf86",
  R: "#f0825a",
  L: "#82dc28",
  D: "#4b9a1c",
  S: "#2a6a30",
  T: "#c07a3e",
  O: "#f0a860",
  F: "#8a4e26",
};
const art = [
  [
    ".KKKKKKKK...",
    "KPPPPPPPYK..",
    "KPRRRRPYIYK.",
    "KPPPPPPKKKK.",
    "KPIIIIIIPPY.",
    "KPPPPPPPPPY.",
    "KPIIIIIPPPY.",
    "KPPPPPPPPPY.",
    "KPIIIIIIPPY.",
    "KPPPPPPPPPY.",
    "KPIIIPPPPPY.",
    "KPPPPPPPPPY.",
    "KYYYYYYYYYI.",
    ".KKKKKKKKK..",
  ],
  ["......GGG", "....GGGLD", "...GGLDLD", "..GGLDLD.", ".GGLDLD..", ".GLDLD...", ".LDDS....", ".SS......", "S........"],
  ["...KFFK..", "..KTTTTK.", ".KTYTFTTK", "KFTFTFTFK", "KKKKKKKK.", ".KYOOTFK.", ".KYOOTFK.", "..KOTFK..", "...KFK...", "....K...."],
];
const deep: Record<string, string> = {
  K: "#14282a",
  P: "#8fb7a5",
  I: "#537968",
  Y: "#9eac79",
  R: "#cc7b51",
  G: "#9adf45",
  L: "#57a728",
  D: "#357a2a",
  S: "#285532",
  T: "#855130",
  O: "#bb723a",
  F: "#5e3c20",
};
const tiles = art.map((a) => a.map((row) => [...row].map((k) => (k === "." ? null : [c(colors[k]), c(deep[k])]))));
const camera = 620;
const mix = (a: Point, b: Point, u: number) => ({ x: lerp(a.x, b.x, u), y: lerp(a.y, b.y, u), z: lerp(a.z, b.z, u) });
// Curved paper grid. Each patch is rasterized as a pair of triangles in camera space.
function sprite(surface: Sheet, o: Sprite) {
  const { width: W, height: H, data: buf } = surface;
  const project = (x: number, y: number, z: number) => ({ x: W / 2 + (x * camera) / (camera - z), y: H / 2 + (y * camera) / (camera - z) });
  const { x, y, z, rx, ry, rz, size, kind } = o;
  if (size < 1.1) return;
  const { x: X, y: Y } = project(x, y, z),
    radius = (size * camera) / (camera - z);
  if (X < -radius || Y < -radius || X >= W + radius || Y >= H + radius) return;
  const tile = tiles[kind],
    sx = sin(rx),
    cx = cos(rx),
    sy = sin(ry),
    cy = cos(ry),
    sz = sin(rz),
    cz = cos(rz);
  const grid = kind === 0 ? 4 : 1,
    rows: Vertex[][] = [];
  for (let j = 0; j <= grid; j++) {
    const row: Vertex[] = [];
    rows.push(row);
    for (let i = 0; i <= grid; i++) {
      const u = i / grid,
        v = j / grid,
        p = ((u - 0.5) * tile[0].length) / tile.length,
        q = v - 0.5;
      const curl = kind === 0 ? 0.81 * p * p + 0.46 * q * p - 0.055 : 0.08 * q * q;
      const X = cy * p + sy * curl,
        Z = -sy * p + cy * curl,
        Y = cx * q - sx * Z;
      row.push({ ...project(x + size * (cz * X - sz * Y), y + size * (sz * X + cz * Y), z + size * (sx * q + cx * Z)), u, v });
    }
  }
  const depth = smooth(-32, -200, z);
  function tri(A: Vertex, B: Vertex, C: Vertex) {
    const ax = B.x - A.x,
      ay = B.y - A.y,
      bx = C.x - A.x,
      by = C.y - A.y,
      det = ax * by - bx * ay;
    if (abs(det) < 0.0001) return;
    const xmin = max(0, floor(min(A.x, B.x, C.x))),
      ymin = max(0, floor(min(A.y, B.y, C.y)));
    const xmax = min(W - 1, Math.ceil(max(A.x, B.x, C.x))),
      ymax = min(H - 1, Math.ceil(max(A.y, B.y, C.y)));
    for (let j = ymin; j <= ymax; j++)
      for (let i = xmin; i <= xmax; i++) {
        const dx = i + 0.5 - A.x,
          dy = j + 0.5 - A.y,
          b = (dx * by - dy * bx) / det,
          d = (dy * ax - dx * ay) / det;
        if (b < 0 || d < 0 || b + d > 1) continue;
        const u = A.u + b * (B.u - A.u) + d * (C.u - A.u),
          v = A.v + b * (B.v - A.v) + d * (C.v - A.v);
        const col = tile[floor(v * tile.length)]?.[floor(u * tile[0].length)];
        if (col) buf[i + j * W] = col[depth > threshold(i + 2, j) ? 1 : 0];
      }
  }
  for (let j = 0; j < grid; j++)
    for (let i = 0; i < grid; i++) {
      const a = rows[j][i],
        b = rows[j][i + 1],
        d = rows[j + 1][i],
        e = rows[j + 1][i + 1];
      tri(a, b, d);
      tri(b, d, e);
    }
}
const rand = seeded(450);
const seeds = Array.from({ length: 196 }, (_, id) => ({ id, a: TAU * rand(), u: rand(), v: rand(), w: rand(), r: rand(), p: rand() }));
export function pages(buf: Sheet, time: number, rooms: readonly (Spot & { r: number })[]) {
  const h = buf.height;
  const all: Sprite[] = [],
    t = time - 2.2;
  if (t < 0 || t >= 2.9) return;
  for (const { id, a, u, v, w, r, p } of seeds) {
    const f = max(0, t - 0.17 * r);
    const fly = 1 - Math.exp(-3.35 * f),
      g = smooth(0.42 + w * 0.34, 1.61 + 0.93 * v, f);
    const theta = a + f * (0.24 + w * 0.69),
      reach = fly * (131 + 144 * p) * Math.min(1, buf.width / 440);
    const far = { x: cos(theta) * reach, y: h * 0.24 * (1 - fly) + sin(theta) * fly * (83 + 91 * p) - 62 * sin(min(f * 1.5, 3.14)), z: (u - 0.43) * 559 * fly };
    const cell = rooms[id % rooms.length],
      target = { x: cell.x - buf.width / 2 + cell.r * cos(a), y: cell.y - h / 2 + cell.r * sin(a), z: 0 };
    const pos = mix(far, target, g);
    const flip = smooth(0.21 + 0.39 * r, 0.45 + 0.44 * r, f),
      angle = 6 * u + f * (2.5 + 2 * p);
    const s = (10 + w * 13) * smooth(0, 0.17, f) * (1 - g);
    if (id % 3 && flip > 0.24)
      all.push({
        ...pos,
        kind: id % 11 === 0 ? 2 : 0,
        rx: 0.59 * sin(theta + f * 4),
        ry: angle * 0.79 + (1 - flip) * 1.6,
        rz: angle * (p - 0.45),
        size: s * flip * 1.17,
      });
    all.push({ ...pos, kind: 1, rx: 0.44 * sin(theta + f * 4), ry: angle * 0.66, rz: angle, size: s * (id % 3 ? 1 - flip : 1) * 0.72 });
  }
  all.sort((a, b) => a.z - b.z);
  for (const a of all) sprite(buf, a);
}

/** Pages carried by the current, in a small whirl over the middle of the active path. */
export function flutter(buf: Sheet, at: number, path: (u: number) => Spot) {
  const flying: Sprite[] = [];
  for (let i = 0; i < 5; i++) {
    const u = ((at / 2 + i * 0.041) % 1) / 0.45;
    if (u > 1) continue;
    const p = path(0.28 + 0.44 * u),
      angle = TAU * u + 1.1 * i,
      z = sin(angle + 1.4) * 130;
    // The centre follows the path even as the page turns towards the viewer.
    const d = (camera - z) / camera;
    flying.push({
      x: (p.x - buf.width / 2 + cos(angle) * 10) * d,
      y: (p.y - buf.height / 2 + sin(angle) * 14) * d,
      z,
      rx: 0.59 * sin(angle),
      ry: 0.85 * cos(angle),
      rz: 0.56 * sin(angle + 2),
      size: (i % 2 ? 8 : 11) * sin(u * Math.PI),
      kind: i % 3 === 1 ? 1 : 0,
    });
  }
  flying.sort((a, b) => a.z - b.z);
  for (const page of flying) sprite(buf, page);
}
