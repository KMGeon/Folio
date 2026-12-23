// A library at night behind every README picture: the same room (navy wall, shelves of books, a dusk window over the
// city, warm lamps), laid out per frame. The banner and the agents picture add their own props (a card cabinet,
// a clock, a desk, a server rack, a phone, small robots). Writes briefs/<fig>.json for refkit plan.
import fs from 'node:fs';

const flat = (id, plane, box, tone, o = {}) => ({ id, plane, box, tone, form: 'flat', pattern: 'none', role: 'mass', ...o });

/** shelf boards and rows of book spines between x0 and x1, seeded so every run is the same */
function books(w, h, spans, top = 0.06, bottom = 0.86) {
  let seed = w * 31 + h; const rnd = () => ((seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648);
  const TONES = ['#5a2a2a', '#2f4a3a', '#4a3a26', '#2c3a5e', '#5c4a2a', '#4a2e4e'];
  const out = []; const shelfH = 0.16, bw = 6 / w;
  for (const [x0, x1] of spans) {
    for (let y = top; y < bottom; y += shelfH) {
      out.push(flat(`board${out.length}`, 'mid', [x0, y + shelfH - 0.02, x1 - x0, 0.02], '#3a2a20'));
      for (let x = x0 + 0.005; x < x1 - bw; ) {
        const ww = bw * (1 + Math.floor(rnd() * 2)), hh = (shelfH - 0.02) * (0.6 + rnd() * 0.35);
        if (rnd() > 0.12) out.push(flat(`book${out.length}`, 'mid', [x, y + shelfH - 0.02 - hh, ww - 1 / w, hh], TONES[Math.floor(rnd() * TONES.length)]));
        x += ww;
      }
    }
  }
  return out;
}

/** a window with a frame, bars and a sill; city blocks with a few lit windows and stars when `city` */
function windowAt(w, h, [x, y, ww, wh], city) {
  const D = '#141830', out = [
    { id: 'window', plane: 'far', box: [x, y, ww, wh], tone: '#3a2d6e', form: 'flat', pattern: { kind: 'panels', cell: 0.12 }, role: city ? 'mass' : 'opening', emis: 40 },
  ];
  if (city) {
    let seed = 7; const rnd = () => ((seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648);
    for (let bx = x; bx < x + ww; ) {
      const bw = (14 + Math.floor(rnd() * 14)) / w, bh = wh * (0.18 + rnd() * 0.3), by = y + wh - bh;
      out.push(flat(`city${out.length}`, 'far', [bx, by, Math.min(bw, x + ww - bx), bh], '#1a1d3e'));
      for (let j = by + 6 / h; j < y + wh - 6 / h; j += 7 / h)
        for (let i = bx + 3 / w; i < Math.min(bx + bw, x + ww) - 4 / w; i += 6 / w)
          if (rnd() > 0.72) out.push(flat(`lit${out.length}`, 'far', [i, j, 2 / w, 3 / h], rnd() > 0.5 ? '#ffd27a' : '#7ad8ff', { role: 'light', emis: 90 }));
      bx += bw + 2 / w;
    }
    for (let s = 0; s < 7; s++) out.push(flat(`star${s}`, 'far', [x + ww * (0.1 + 0.8 * rnd()), y + wh * (0.05 + 0.35 * rnd()), 2 / w, 2 / h], '#f3e6c8', { role: 'light', emis: 90 }));
  }
  out.push(flat('mullV', 'far', [x + ww / 2 - 2 / w, y, 4 / w, wh], D));
  for (const [i, t] of [0.3, 0.55].entries()) out.push(flat(`mullH${i}`, 'far', [x, y + wh * t, ww, 3 / h], D));
  out.push(flat('frameT', 'far', [x - 4 / w, y - 0.01, ww + 8 / w, 5 / h], D));
  out.push(flat('frameL', 'far', [x - 4 / w, y - 0.01, 4 / w, wh + 0.01], D));
  out.push(flat('frameR', 'far', [x + ww, y - 0.01, 4 / w, wh + 0.01], D));
  out.push(flat('sill', 'far', [x - 8 / w, y + wh, ww + 16 / w, 5 / h], '#3a2a20'));
  return out;
}

/** a card cabinet: a wood mass with drawer fronts and brass pulls */
function cabinet(w, h, [x, y, cw, ch], cols, rows) {
  const out = [{ id: 'cabinet', plane: 'play', box: [x, y, cw, ch], tone: '#6a3d22', form: 'relief', pattern: 'none', role: 'mass' },
    flat('cabTop', 'play', [x - 3 / w, y, cw + 6 / w, 4 / h], '#8a5430')];
  const dw = cw / cols, dh = (ch - 6 / h) / rows;
  for (let c = 0; c < cols; c++) for (let r = 0; r < rows; r++) {
    const dx = x + c * dw + 3 / w, dy = y + 6 / h + r * dh + 2 / h;
    out.push(flat(`drawer${c}_${r}`, 'play', [dx, dy, dw - 6 / w, dh - 5 / h], '#7a4828', { form: 'relief' }));
    out.push(flat(`pull${c}_${r}`, 'play', [dx + (dw - 6 / w) / 2 - 4 / w, dy + 3 / h, 8 / w, 3 / h], '#e0a84a'));
  }
  return out;
}

/** a small robot standing with its feet at (x, y): head, eyes, body, antenna with a coloured tip */
function robot(w, h, id, x, y, tip, dim = false) {
  const G = dim ? '#5a5e70' : '#9aa0b4', B = dim ? '#44485a' : '#6e7488', u = 1 / w, v = 1 / h;
  return [
    flat(`${id}Ant`, 'play', [x - 1 * u, y - 27 * v, 2 * u, 4 * v], B),
    flat(`${id}Tip`, 'play', [x - 1 * u, y - 29 * v, 2 * u, 2 * v], tip, { role: 'light', emis: 90 }),
    flat(`${id}Head`, 'play', [x - 7 * u, y - 23 * v, 14 * u, 10 * v], G, { form: 'relief' }),
    flat(`${id}EyeL`, 'play', [x - 4 * u, y - 19 * v, 2 * u, 2 * v], '#10142a'),
    flat(`${id}EyeR`, 'play', [x + 2 * u, y - 19 * v, 2 * u, 2 * v], '#10142a'),
    flat(`${id}Body`, 'play', [x - 5 * u, y - 12 * v, 10 * u, 8 * v], B, { form: 'relief' }),
    flat(`${id}Belt`, 'play', [x - 5 * u, y - 9 * v, 10 * u, 2 * v], tip),
    flat(`${id}LegL`, 'play', [x - 4 * u, y - 4 * v, 3 * u, 4 * v], B),
    flat(`${id}LegR`, 'play', [x + 1 * u, y - 4 * v, 3 * u, 4 * v], B),
  ];
}

const KEY = { azimuth: 200, elevation: 30, behind: false, color: '#8090ff', intensity: 0.35 };

function brief(w, h, shapes, lamps, regionBox) {
  return {
    size: [w, h], scene: [1, 1], planes: ['mid', 'far'], backdrop: true, shapes,
    light: { key: KEY, fill: { near: 0.3, far: 0.3 }, haze: { color: '#28305a', from: 0.3, to: 0.6 }, lamps, mirrors: [] },
    motion: [], regions: [{ name: 'window', box: regionBox, shape: 'window' }],
  };
}

/** the plain room behind the diagrams */
function diagramRoom(fig, w, h) {
  const wide = w / h > 2.4, winW = wide ? 0.14 : 0.2, win = [0.5 - winW / 2, 0.04, winW, 0.62];
  return brief(w, h, [
    { id: 'wall', plane: 'far', box: [0, 0, 1, 1], tone: '#1c2140', form: 'flat', pattern: { kind: 'panels', cell: 0.22 }, role: 'mass' },
    { id: 'floor', plane: 'play', box: [0, 0.9, 1, 0.1], tone: '#3b2618', form: 'flat', pattern: 'boards', role: 'mass', cast: 'slab' },
    ...(fig === 'layers' ? [{ id: 'lamp', plane: 'play', box: [0.93, 0.8, 0.03, 0.05], tone: '#ffcf7a', form: 'flat', role: 'light', emis: 110 }] : []),
    ...windowAt(w, h, win, false),
    ...books(w, h, [[0.01, 0.29], [0.71, 0.99]]),
  ], [{ x: 0.945, y: 0.82, radius: 0.9, color: '#ffb35c', plane: 'play' }, { x: 0.5, y: 0.3, radius: 0.6, color: '#9a7cff', plane: 'far' }], win);
}

/** the banner: a reader on a card cabinet by the window, a clock, a green desk lamp */
function banner(w, h) {
  const win = [0.42, 0.06, 0.2, 0.64];
  return brief(w, h, [
    { id: 'wall', plane: 'far', box: [0, 0, 1, 1], tone: '#1c2140', form: 'flat', pattern: { kind: 'panels', cell: 0.22 }, role: 'mass' },
    { id: 'floor', plane: 'play', box: [0, 0.94, 1, 0.06], tone: '#3b2618', form: 'flat', pattern: 'boards', role: 'mass', cast: 'slab' },
    ...windowAt(w, h, win, true),
    ...books(w, h, [[0.0, 0.38], [0.86, 1.0]], 0.02, 0.9),
    { id: 'clockRim', plane: 'mid', box: [0.68, 0.05, 0.14, 0.28], kind: 'ellipse', tone: '#3a2a20', form: { kind: 'round', of: 'dome' }, role: 'mass' },
    { id: 'clockFace', plane: 'mid', box: [0.69, 0.07, 0.12, 0.24], kind: 'ellipse', tone: '#e8d4a8', form: { kind: 'round', of: 'dome' }, role: 'mass', emis: 30 },
    flat('handH', 'mid', [0.748, 0.12, 3 / w, 0.07], '#1a1420'),
    flat('handM', 'mid', [0.75, 0.186, 0.045, 3 / h], '#1a1420'),
    ...cabinet(w, h, [0.57, 0.74, 0.43, 0.2], 4, 2),
    flat('lampBase', 'play', [0.905, 0.715, 0.05, 0.025], '#c8963a'),
    flat('lampPole', 'play', [0.927, 0.62, 3 / w, 0.1], '#c8963a'),
    { id: 'lampShade', plane: 'play', box: [0.895, 0.56, 0.07, 0.07], kind: 'ellipse', tone: '#2f8a4a', form: { kind: 'round', of: 'dome' }, role: 'mass' },
    flat('lampBulb', 'play', [0.915, 0.615, 0.03, 0.015], '#ffe2a0', { role: 'light', emis: 110 }),
  ], [
    { x: 0.93, y: 0.64, radius: 0.55, color: '#ffc070', plane: 'play' },
    { x: 0.52, y: 0.3, radius: 0.55, color: '#9a7cff', plane: 'far' },
    { x: 0.7, y: 0.55, radius: 0.3, color: '#ffb35c', plane: 'play' },
  ], win);
}

/** the agents picture: a desk with a laptop and a Mac mini, the Folio cabinet, a server rack under a cloud, a phone */
function agents(w, h) {
  const win = [0.39, 0.25, 0.22, 0.3];
  const u = 1 / w, v = 1 / h;
  const rack = [0.67, 0.5, 0.1, 0.4];
  const leds = [];
  for (let i = 0; i < 9; i++) leds.push(flat(`led${i}`, 'play', [rack[0] + 6 * u, rack[1] + (10 + i * 12) * v, 4 * u, 2 * v], i % 3 ? '#4fc23a' : '#ff8a1f', { role: 'light', emis: 90 }));
  return brief(w, h, [
    { id: 'wall', plane: 'far', box: [0, 0, 1, 1], tone: '#1c2140', form: 'flat', pattern: { kind: 'panels', cell: 0.22 }, role: 'mass' },
    { id: 'floor', plane: 'play', box: [0, 0.9, 1, 0.1], tone: '#3b2618', form: 'flat', pattern: 'boards', role: 'mass', cast: 'slab' },
    ...windowAt(w, h, win, true),
    ...books(w, h, [[0.0, 0.36], [0.64, 1.0]], 0.02, 0.9),
    // desk with a laptop and a Mac mini
    flat('deskTop', 'play', [0.03, 0.69, 0.35, 0.03], '#7a4828', { form: 'relief' }),
    flat('deskLegL', 'play', [0.05, 0.72, 0.02, 0.18], '#5a3420'),
    flat('deskLegR', 'play', [0.34, 0.72, 0.02, 0.18], '#5a3420'),
    flat('lapBase', 'play', [0.07, 0.67, 0.15, 0.02], '#b4b8c4'),
    flat('lapLid', 'play', [0.085, 0.5, 0.12, 0.17], '#2a2e3a'),
    flat('lapScreen', 'play', [0.093, 0.515, 0.104, 0.14], '#163048', { role: 'light', emis: 50 }),
    flat('lapCode1', 'play', [0.1, 0.54, 0.05, 3 * v], '#5ad8e6', { role: 'light', emis: 90 }),
    flat('lapCode2', 'play', [0.1, 0.57, 0.07, 3 * v], '#9a6bff', { role: 'light', emis: 90 }),
    flat('mini', 'play', [0.24, 0.655, 0.12, 0.035], '#d8dce4', { form: 'relief' }),
    flat('miniLed', 'play', [0.34, 0.668, 3 * u, 2 * v], '#e6f0ff', { role: 'light', emis: 90 }),
    // Folio: the card cabinet, two lit cards open on top
    ...cabinet(w, h, [0.38, 0.58, 0.24, 0.32], 4, 3),
    flat('cardL', 'play', [0.455, 0.53, 0.04, 0.05], '#f3e6c8', { role: 'light', emis: 60 }),
    flat('cardR', 'play', [0.505, 0.53, 0.04, 0.05], '#f3e6c8', { role: 'light', emis: 60 }),
    // EC2: a rack under a cloud
    flat('rack', 'play', rack, '#262a36', { form: 'relief' }), ...leds,
    { id: 'cloudA', plane: 'play', box: [0.655, 0.44, 0.13, 0.05], kind: 'ellipse', tone: '#c8d0e4', form: 'relief', role: 'mass' },
    { id: 'cloudB', plane: 'play', box: [0.67, 0.405, 0.055, 0.065], kind: 'ellipse', tone: '#d8dff0', form: 'relief', role: 'mass' },
    { id: 'cloudC', plane: 'play', box: [0.705, 0.39, 0.06, 0.08], kind: 'ellipse', tone: '#d8dff0', form: 'relief', role: 'mass' },
    // iPhone
    flat('phone', 'play', [0.795, 0.6, 0.065, 0.29], '#2a2e3a', { form: 'relief' }),
    flat('phoneScreen', 'play', [0.801, 0.615, 0.053, 0.26], '#1d2236', { role: 'light', emis: 40 }),
    flat('bub1', 'play', [0.806, 0.65, 0.025, 0.02], '#8a90a8'),
    flat('bub2', 'play', [0.82, 0.7, 0.028, 0.02], '#4fc23a', { role: 'light', emis: 70 }),
    flat('bub3', 'play', [0.806, 0.75, 0.025, 0.02], '#8a90a8'),
    flat('bub4', 'play', [0.82, 0.8, 0.028, 0.02], '#4fc23a', { role: 'light', emis: 70 }),
    // the agents
    ...robot(w, h, 'antigravity', 0.13, 0.9, '#6a8cff'),
    ...robot(w, h, 'aside', 0.24, 0.9, '#b48cff'),
    ...robot(w, h, 'claude', 0.235, 0.655, '#ff8a5a'),
    ...robot(w, h, 'hermes', 0.3, 0.655, '#ffcf3a'),
    ...robot(w, h, 'muse', 0.72, 0.41, '#3ad8ff'),
    ...robot(w, h, 'pickle', 0.895, 0.9, '#6ae06a'),
    ...robot(w, h, 'anyone', 0.965, 0.9, '#8a8fa3', true),
  ], [
    { x: 0.5, y: 0.4, radius: 0.5, color: '#9a7cff', plane: 'far' },
    { x: 0.5, y: 0.55, radius: 0.35, color: '#ffd27a', plane: 'play' },
    { x: 0.15, y: 0.58, radius: 0.3, color: '#5ad8e6', plane: 'play' },
    { x: 0.83, y: 0.72, radius: 0.2, color: '#6ae06a', plane: 'play' },
  ], win);
}

const FIGS = { layers: [720, 520], flow: [960, 270], chart: [800, 300], inbox: [720, 330], banner: [600, 300], agents: [600, 300] };
for (const [fig, [w, h]] of Object.entries(FIGS)) {
  const b = fig === 'banner' ? banner(w, h) : fig === 'agents' ? agents(w, h) : diagramRoom(fig, w, h);
  fs.writeFileSync(new URL(`./${fig}.json`, import.meta.url), JSON.stringify(b, null, 1));
}
