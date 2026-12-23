// @ts-check
// Folio README figures as pixel UI screens over a lit library backdrop (the banner's room).
// ?fig=banner | agents | inbox | layers | flow | chart picks the figure (anything else falls back to layers); each has its own plan-<fig>.json backdrop.
// Korean text: Galmuri (OFL) rasterised once per character into engine glyph bitmaps, so the engine's own
// text drawing (draw / wrap / measure) lays it out on the pixel grid.
import { createApp, setFrame, withUrlEnv, bakeScene, blockoutScene, buildPalette, registerPalette, hexToLinear, rampFrom, createBiped, Z } from './engine/pixelcore.js';
import { draw, measure, wrap } from './engine/ui/font.js';

const FIG_NAMES = /** @type {const} */ (['layers', 'flow', 'chart', 'banner', 'agents', 'inbox']);
const asked = new URLSearchParams(location.search).get('fig');
const FIG = FIG_NAMES.find((n) => n === asked) ?? 'layers';
const plan = (await import(`./plan-${FIG}.json`, { with: { type: 'json' } })).default;

// ---- fonts ---------------------------------------------------------------------------------------
for (const [fam, file] of [['G11', 'Galmuri11.ttf'], ['G11B', 'Galmuri11-Bold.ttf'], ['G9', 'Galmuri9.ttf'], ['G14', 'Galmuri14.ttf']]) {
  const f = new FontFace(fam, `url(fonts/${file})`); await f.load(); document.fonts.add(f);
}
/** A pixel font whose glyphs are rasterised from a bitmap TTF at its design size, on first use. */
function rasterFont(family, size, cell, n = 1) {
  const cv = new OffscreenCanvas(size * 3, cell), cx = /** @type {OffscreenCanvasRenderingContext2D} */ (cv.getContext('2d', { willReadFrequently: true }));
  cx.font = `${size}px ${family}`; cx.textBaseline = 'alphabetic';
  const asc = Math.round(cx.measureText('가Ag').fontBoundingBoxAscent);
  class Glyphs extends Map {
    get(c) {
      let g = super.get(c);
      if (g) return g;
      const ch = String.fromCharCode(c), adv = Math.max(1, Math.round(cx.measureText(ch).width));
      cx.clearRect(0, 0, cv.width, cv.height); cx.fillStyle = '#fff'; cx.fillText(ch, 0, asc);
      const d = cx.getImageData(0, 0, adv, cell).data, bits = new Uint8Array(adv * cell);
      for (let i = 0; i < bits.length; i++) bits[i] = d[i * 4 + 3] >= 128 ? 1 : 0;
      if (n > 1) {                                            // whole-number scale: every art px becomes n×n
        const W2 = adv * n, H2 = cell * n, big = new Uint8Array(W2 * H2);
        for (let j = 0; j < H2; j++) for (let i = 0; i < W2; i++) big[j * W2 + i] = bits[((j / n) | 0) * adv + ((i / n) | 0)];
        g = { bits: big, w: W2, h: H2, adv: W2, yo: 0 };
      } else g = { bits, w: adv, h: cell, adv, yo: 0 };
      super.set(c, g); return g;
    }
  }
  const space = Math.round(cx.measureText(' ').width);
  return { name: `${family}@${size}x${n}`, height: cell * n, lineHeight: (cell + 2) * n, space: space * n, glyphs: new Glyphs(), kern: new Map(),
    missing: { bits: null, w: 0, h: 0, adv: size * n, yo: 0 }, scale: n };
}
const F = rasterFont('G11', 12, 13), FB = rasterFont('G11B', 12, 13), FS = rasterFont('G9', 10, 11), FT = rasterFont('G11B', 24, 26), FH = rasterFont('G11B', 12, 13, 3), FM = rasterFont('G11B', 12, 13, 2), FL = rasterFont('G14', 15, 17);

// ---- palette (the banner's room: navy, parchment, warm wood; one vivid hue per meaning) ------------
const C = {
  ink: 0x0c0f22, panel: 0x161a36, panelHi: 0x20264a, text: 0xf3e6c8, dim: 0xa9a3c4, line: 0x8a8fb8,
  violet: 0x9a6bff, orange: 0xff8a1f, blue: 0x2f9be0, slate: 0x6b7290, green: 0x4fc23a, pink: 0xff3d8f, indigo: 0x5a63ff,
  folio: 0x3d9bff, other: 0x8b8fa3, gold: 0xffcf6b,
};

// ---- small drawing kit ---------------------------------------------------------------------------------
/** @param {any} ui */
const kit = (ui) => {
  const rect = (x, y, w, h, c) => ui.rect(x, y, w, h, c);
  const text = (s, x, y, o = {}) => draw(ui, s, x, y, { font: F, color: C.text, ...o });
  /** a box with clipped corners: dark face, 2 px frame in its colour, a 1 px inner highlight */
  const box = (x, y, w, h, col, face = C.panel) => {
    rect(x + 2, y, w - 4, h, col); rect(x, y + 2, w, h - 4, col); rect(x + 1, y + 1, w - 2, h - 2, col);
    rect(x + 2, y + 2, w - 4, h - 4, face); rect(x + 3, y + 2, w - 6, 1, 0xffffff & ((col & 0xfefefe) >> 1) | 0x303030);
  };
  const dashBox = (x, y, w, h, col) => {
    for (let i = x; i < x + w; i += 6) { rect(i, y, 3, 2, col); rect(i, y + h - 2, 3, 2, col); }
    for (let j = y; j < y + h; j += 6) { rect(x, j, 2, 3, col); rect(x + w - 2, j, 2, 3, col); }
  };
  /** a titled box: bold title, then body lines wrapped to the box; returns its height when h is 0 */
  const card = (x, y, w, h, col, title, lines, o = {}) => {
    const pad = 8, inner = w - pad * 2;
    const body = lines.flatMap((l) => wrap(l, inner, o.font || F));
    const need = pad + 13 + 4 + body.length * (o.lh || 14) + pad - 2;
    if (!h) h = need;
    if (o.dashed) { rect(x + 2, y + 2, w - 4, h - 4, C.panel); dashBox(x, y, w, h, col); } else box(x, y, w, h, col, o.face);
    const top = y + Math.round((h - need) / 2) + pad;
    const cxm = x + w / 2;
    draw(ui, title, cxm, top, { font: FB, color: o.titleColor ?? C.text, align: 'center' });
    body.forEach((l, i) => draw(ui, l, cxm, top + 17 + i * (o.lh || 14), { font: o.font || F, color: o.bodyColor ?? C.dim, align: 'center' }));
    return h;
  };
  /** arrow head pointing up / down / left / right at (x, y) */
  const head = (x, y, dir, c) => {
    for (let k = 0; k < 5; k++) {
      if (dir === 'up') rect(x - k, y + k, 2 * k + 1, 1, c);
      if (dir === 'down') rect(x - k, y - k, 2 * k + 1, 1, c);
      if (dir === 'right') rect(x - k, y - k, 1, 2 * k + 1, c);
      if (dir === 'left') rect(x + k, y - k, 1, 2 * k + 1, c);
    }
  };
  /** a straight 2 px line, solid or dashed */
  const seg = (x0, y0, x1, y1, c, dashed) => {
    const hz = y0 === y1, len = hz ? Math.abs(x1 - x0) : Math.abs(y1 - y0), s = Math.sign(hz ? x1 - x0 : y1 - y0);
    for (let i = 0; i < len; i++) {
      if (dashed && i % 7 > 3) continue;
      if (hz) rect(x0 + s * i, y0, 1, 2, c); else rect(x0, y0 + s * i, 2, 1, c);
    }
  };
  /** a label on a dark plate so it reads over lines */
  const tag = (s, x, y, o = {}) => {
    const f = o.font || F, w = measure(s, f);
    const lx = o.align === 'left' ? x : x - (w >> 1);
    rect(lx - 4, y - 2, w + 8, f.height + 3, C.ink);
    draw(ui, s, lx, y, { font: f, color: o.color ?? C.dim });
  };
  return { rect, text, box, dashBox, card, head, seg, tag };
};

// ---- the three figures ------------------------------------------------------------------------------------
/** @param {any} ui */
function drawLayers(ui, W, H) {
  const k = kit(ui);
  draw(ui, 'Folio 기억 계층', 24, 16, { font: FT, color: C.text, shadow: C.ink });
  draw(ui, '아래에서 위로 쌓인다 · 아래층은 지우지 않고 덧붙이기만', 24, 46, { font: F, color: C.dim, shadow: C.ink });
  const LX = 24, LW = 392, RX = 456, RW = 240, BH = 62, ROW = [76, 170, 264, 358];
  const L = [
    [C.violet, '3층 · 브리프 (USER · MEMORY)', ['나는 누구인지 · 지금 무엇을 하는지 한 장 요약', 'memory_briefs · 드림 카드나 직접 고칠 때 새 버전']],
    [C.orange, '2층 · 페이지 (주제별 기억)', ['work · entity · playbook · reference', 'memory_pages · 고칠 때마다 version+1 · 이전은 history']],
    [C.blue, '1층 · 에피소드 (노트)', ['세션에서 뽑은 사실·결정·문제 한 줄씩', 'memory_episodes · 드림이 used / kept / held 표시']],
    [C.slate, '0층 · 원문 줄', ['대화 기록 그대로 (비밀값은 플러그인·서버에서 가림)', 'memory_raw_lines · 같은 줄은 한 번만 저장']],
  ];
  L.forEach(([c, t, b], i) => k.card(LX, ROW[i], LW, BH, c, t, b));
  const R = [
    [C.green, '에이전트에 넣기', ['세션 시작: USER · MEMORY 브리프', '질문마다: 관련 기억 몇 개']],
    [C.pink, '검색', ['벡터(HNSW) + 글자 조각(pg_bigm)', 'RRF 합치기 → 가점·감점 → 재정렬']],
    [C.indigo, '조각 (memory_chunks)', ['페이지와 아직 안 쓰인 에피소드를 잘라 임베딩', 'HNSW 색인 + pg_bigm 색인']],
  ];
  R.forEach(([c, t, b], i) => k.card(RX, ROW[i], RW, BH, c, t, b, { font: FS, lh: 12 }));
  // rules
  k.card(RX, 358, RW, 88, C.line, 'DB가 막는 규칙', ['원문·에피소드는 덧붙이기만', '페이지는 덮어쓰지 않고 버전으로', '프로필(개인·공용)마다 나뉨', '(계정, 프로필)의 드림은 동시에 하나만'], { font: FS, lh: 12, face: C.ink });
  // agent conversation (dashed source)
  const AX = LX + 96, AW = 200, AY = 456;
  k.card(AX, AY, AW, 46, C.gold, '에이전트 대화', ['Claude Code · Antigravity의 Stop 훅'], { dashed: true, font: FS, lh: 12 });
  const cx = LX + LW / 2 - 1;
  // vertical flows on the left (dashed: the worker in the background)
  const up = (yBottom, yTop, label, dashed) => {
    k.seg(cx, yBottom, cx, yTop + 6, C.line, dashed); k.head(cx + 1, yTop + 1, 'up', C.line);
    if (label) k.tag(label, cx + 1, Math.round((yTop + yBottom) / 2) - 6);
  };
  up(AY - 1, ROW[3] + BH, '새 줄만 올림', false);
  up(ROW[3] - 1, ROW[2] + BH, 'extract · Haiku · 줄이 멈추고 30분 뒤', true);
  up(ROW[2] - 1, ROW[1] + BH, '드림 · Sonnet · 5분 뒤 · 한 번에 최대 150개', true);
  up(ROW[1] - 1, ROW[0] + BH, '드림 카드 → 공용 칸은 사람 승인 · 에이전트 칸은 바로', true);
  // right column flows (solid: on request)
  const rcx = RX + RW / 2 - 1;
  k.seg(rcx, ROW[2] - 1, rcx, ROW[1] + BH + 6, C.line, false); k.head(rcx + 1, ROW[1] + BH + 1, 'up', C.line);
  k.seg(rcx, ROW[1] - 1, rcx, ROW[0] + BH + 6, C.line, false); k.head(rcx + 1, ROW[0] + BH + 1, 'up', C.line);
  k.tag('질문마다', rcx + 1, ROW[0] + BH + 10);
  // L3 -> inject
  const y3 = ROW[0] + BH / 2;
  k.seg(LX + LW, y3, RX - 6, y3, C.line, false); k.head(RX - 2, y3 + 1, 'right', C.line);
  k.tag('세션 시작에', (LX + LW + RX) / 2, y3 - 16, { font: FS });
  // L1 -> chunks, L2 -> chunks (dashed, embedding)
  const y1 = ROW[2] + BH / 2;
  k.seg(LX + LW, y1, RX - 6, y1, C.line, true); k.head(RX - 2, y1 + 1, 'right', C.line);
  const y2 = ROW[1] + BH - 10, ex = LX + LW + 20;
  k.seg(LX + LW, y2, ex, y2, C.line, true); k.seg(ex, y2, ex, y1 - 12, C.line, true); k.seg(ex, y1 - 12, RX - 6, y1 - 12, C.line, true);
  k.head(RX - 2, y1 - 11, 'right', C.line);
  k.tag('임베딩', (LX + LW + RX) / 2 + 4, y1 + 6, { font: FS });
  // legend
  const gy = 468;
  k.seg(RX, gy + 6, RX + 26, gy + 6, C.line, false); k.head(RX + 30, gy + 7, 'right', C.line);
  draw(ui, '요청할 때 바로', RX + 38, gy, { font: FS, color: C.dim, shadow: C.ink });
  k.seg(RX, gy + 24, RX + 26, gy + 24, C.line, true); k.head(RX + 30, gy + 25, 'right', C.line);
  draw(ui, '작업자가 뒤에서 (memory-worker)', RX + 38, gy + 18, { font: FS, color: C.dim, shadow: C.ink });
  draw(ui, 'by KMGeon', W - 8, H - 14, { font: FS, color: C.dim, align: 'right', shadow: C.ink });
}

/** @param {any} ui */
function drawFlow(ui, W, H) {
  const k = kit(ui);
  draw(ui, 'LoCoMo 벤치마크: 어떻게 쟀나', 20, 14, { font: FT, color: C.text, shadow: C.ink });
  draw(ui, '같은 시험지 · 같은 답변 모델 · 같은 채점관 · 다른 것은 기억 시스템뿐 (OmniMemEval, 2026-12-21)', 20, 44, { font: F, color: C.dim, shadow: C.ink });
  const mid = 170;
  const srcH = k.card(16, mid - 34, 140, 0, C.line, 'LoCoMo 시험지', ['긴 대화 10개 (회차 272개)', '질문 1,540개'], { font: FS, lh: 12 });
  const SX = 214, SW = 240;
  const sys = [
    [76, C.folio, 'Folio', ['회차마다 노트 1개 → 드림(Sonnet 5.5)이 주제 페이지로 정리', '찾기 3가지: 원문만 · 페이지만 · 페이지+원문'], { titleColor: C.gold }],
    [148, C.other, 'mem0 (오픈소스)', ['Haiku 5.5가 사실 뽑기 · 내 맥 임베딩'], {}],
    [204, C.other, 'Hindsight (오픈소스)', ['gpt-4.1-mini가 사실 뽑기 · 내 맥 재정렬'], {}],
  ];
  const ys = sys.map(([y, c, t, b, o]) => { const h = k.card(SX, /** @type {number} */ (y), SW, 0, /** @type {number} */ (c), /** @type {string} */ (t), /** @type {string[]} */ (b), { font: FS, lh: 12, ...o }); return /** @type {number} */ (y) + h / 2; });
  // fan out / fan in
  const fx = 184, gx = SX + SW + 28;
  k.seg(156, mid, fx, mid, C.line, false);
  k.seg(fx, Math.min(...ys), fx, Math.max(...ys) + 2, C.line, false);
  ys.forEach((y) => { const yy = Math.round(y); k.seg(fx, yy, SX - 6, yy, C.line, false); k.head(SX - 2, yy + 1, 'right', C.line); k.seg(SX + SW, yy, gx, yy, C.line, false); });
  k.seg(gx, Math.min(...ys), gx, Math.max(...ys) + 2, C.line, false);
  k.tag('넣기', fx + 1, mid - 36, { font: FS });
  k.tag('찾기 20개', gx + 1, mid - 36, { font: FS });
  const steps = [
    [C.line, '답변', ['claude-haiku-5-5', '꺼낸 기억만 보고 답한다']],
    [C.line, '채점', ['claude-haiku-5-5', '정답과 비교해 맞음/틀림']],
    [C.gold, '결과', ['정답률 · 질문당 토큰', '검색 시간']],
  ];
  const BX0 = gx + 26, BW = 130, GAP = 22;
  steps.forEach(([c, t, b], i) => {
    const x = BX0 + i * (BW + GAP), h = k.card(x, mid - 30, BW, 60, /** @type {number} */ (c), /** @type {string} */ (t), /** @type {string[]} */ (b), { font: FS, lh: 12, face: i === 2 ? C.ink : C.panel });
    const from = i === 0 ? gx : x - GAP;
    k.seg(from, mid, x - 6, mid, C.line, false); k.head(x - 2, mid + 1, 'right', C.line);
  });
  void srcH;
}

/** @param {any} ui */
function drawChart(ui, W, H) {
  const k = kit(ui);
  const rows = [
    ['Hindsight', false, 88.4, 45312, 7.9],
    ['Folio 페이지 + 원문 근거', true, 82.7, 8726, 0.6],
    ['Folio 원문만', true, 80.5, 8147, 0.6],
    ['mem0', false, 61.0, 2885, 0.2],
    ['Folio 페이지만', true, 36.6, 2573, 0.5],
  ];
  const panels = [
    { x: 196, w: 168, max: 100, ticks: [0, 50, 100], title: '정답률 (%)', sub: '높을수록 좋음', i: 2, fmt: (v) => v.toFixed(1) },
    { x: 404, w: 168, max: 50000, ticks: [0, 25000, 50000], title: '질문당 넘긴 기억 (토큰)', sub: '적을수록 싸고 빠름', i: 3, fmt: (v) => v.toLocaleString('en-US') },
    { x: 612, w: 140, max: 8, ticks: [0, 4, 8], title: '검색 시간 중앙값 (초)', sub: '짧을수록 좋음', i: 4, fmt: (v) => v.toFixed(1) },
  ];
  const Y0 = 66, RH = 36, BAR = 18;
  k.rect(12, 10, W - 24, H - 20, C.ink);
  k.dashBox(12, 10, W - 24, H - 20, C.panelHi);
  rows.forEach(([name, folio], r) => draw(ui, /** @type {string} */ (name), 184, Y0 + r * RH + 3, { font: folio ? FB : F, color: folio ? C.text : C.dim, align: 'right' }));
  for (const p of panels) {
    draw(ui, p.title, p.x, 20, { font: FB, color: C.text });
    draw(ui, p.sub, p.x, 36, { font: FS, color: C.dim });
    const yEnd = Y0 + rows.length * RH - 8;
    for (const t of p.ticks) {
      const tx = p.x + Math.round((t / p.max) * p.w);
      for (let y = Y0 - 6; y < yEnd; y += 4) k.rect(tx, y, 1, 2, C.panelHi);
      draw(ui, p.fmt === panels[1].fmt ? t.toLocaleString('en-US') : String(t), tx, yEnd + 6, { font: FS, color: C.dim, align: 'center' });
    }
    k.rect(p.x - 1, Y0 - 6, 2, yEnd - Y0 + 6, C.line);
    rows.forEach((row, r) => {
      const v = /** @type {number} */ (row[p.i]), folio = row[1];
      const w = Math.max(2, Math.round((v / p.max) * p.w)), y = Y0 + r * RH, c = folio ? C.folio : C.other;
      k.rect(p.x + 1, y, w, BAR, c);
      k.rect(p.x + 1, y, w, 2, folio ? 0x8cc6ff : 0xb4b7c6);           // top lip, lit from above
      k.rect(p.x + 1, y + BAR - 2, w, 2, folio ? 0x1f5fb0 : 0x5b5e70);  // bottom lip in shade
      draw(ui, p.fmt(v), p.x + w + 6, y + 3, { font: folio ? FB : F, color: folio ? C.gold : C.text });
    });
  }
  draw(ui, 'LoCoMo 질문 1,540개 · 답변·채점 claude-haiku-5-5 · mem0·Hindsight 오픈소스판 · 같은 맥에서 측정 (2026-12-21)', 24, H - 30, { font: FS, color: C.dim });
}


// ---- banner: the reader on the card cabinet ----------------------------------------------------------------------
const SKIN = rampFrom([0x3a2018, 0x8a5440, 0xc88c68, 0xeab890, 0xfad8bc], 5);
const SWEATER = rampFrom([0x2a1608, 0x5a3418, 0x8a5428, 0xb07a40, 0xd0a060], 5);
const JEANS = rampFrom([0x0c1024, 0x1e2a4a, 0x34467a, 0x5068a4], 4);
const HAIR = rampFrom([0x08060a, 0x1a1418, 0x2e2428, 0x463a3c], 4);
const READER = FIG === 'banner' ? createBiped({ H: 120, skin: SKIN, top: SWEATER, legs: JEANS, hair: HAIR, outline: 0x0a0810, light: [-0.5, -0.85], z: Z.ACTOR, face: true }) : null;
const PAPER_AT = { x: 0, y: 0 };
const HELD = [0, 0];

/** a note card: parchment with ruled lines and a dark rim */
function note(ui, x, y, w = 22, h = 16) {
  ui.rect(x - 1, y - 1, w + 2, h + 2, 0x3a2414); ui.rect(x, y, w, h, 0xf0dcae); ui.rect(x, y + h - 2, w, 2, 0xd4b884);
  for (let j = y + 4; j < y + h - 3; j += 3) ui.rect(x + 3, j, w - 6 - ((j * 7) % 5), 1, 0x9a7a50);
}

/** @param {any} ui */
function drawBanner(ui, W, H) {
  draw(ui, 'AI 에이전트를 위한 셀프호스트 기억 서버', 28, 92, { font: F, color: 0x6ad8ff, shadow: C.ink });
  draw(ui, 'FOLIO MEMORY', 26, 110, { font: FH, color: C.text, shadow: 0x0a0810 });
  draw(ui, '에이전트는 잊어도, 폴리오는 기억한다.', 28, 160, { font: FL, color: C.text, shadow: 0x0a0810 });
  draw(ui, '아무것도 지우지 않고, 버전으로 남긴다.', 28, 182, { font: FL, color: C.text, shadow: 0x0a0810 });
  // floating notes around the reader, and the one in their hands
  for (const [x, y] of [[384, 58], [398, 140], [528, 112], [556, 40], [520, 180]]) note(ui, x, y);
  note(ui, PAPER_AT.x - 13, PAPER_AT.y - 12, 26, 18);
  draw(ui, 'by KMGeon', W - 10, H - 16, { font: FS, color: C.text, align: 'right', shadow: C.ink });
}

// ---- agents: one memory, every agent -----------------------------------------------------------------------------
/** @param {any} ui */
function drawAgents(ui, W, H) {
  const k = kit(ui);
  draw(ui, 'ONE MEMORY · EVERY AGENT', W / 2, 10, { font: F, color: 0x6ad8ff, align: 'center', shadow: C.ink });
  draw(ui, '흩어진 에이전트, 하나의 기억.', W / 2, 26, { font: FM, color: C.text, align: 'center', shadow: 0x0a0810 });
  draw(ui, '맥북 · 맥미니 · 클라우드 · 폰, 어디서 돌든 폴리오 한 곳에서 좋은 맥락을 꺼내 쓴다.', W / 2, 58, { font: FS, color: C.dim, align: 'center', shadow: C.ink });
  const u = (x) => Math.round(x * W), v = (y) => Math.round(y * H);
  // name tags over each robot: [label, x, y of the robot's feet, colour]
  const AG = [['Antigravity', 0.13, 0.9, 0x6a8cff], ['Aside', 0.24, 0.9, 0xb48cff], ['Claude Code', 0.235, 0.655, 0xff8a5a],
    ['Hermes', 0.3, 0.655, 0xffcf3a], ['Muse', 0.72, 0.41, 0x3ad8ff], ['Pickle', 0.895, 0.9, 0x6ae06a], ['+ 누구든', 0.965, 0.9, 0x8a8fa3]];
  const cab = [u(0.5), v(0.55)];
  // dotted trails of notes from each agent to the cabinet
  for (const [, x, y, c] of AG.slice(0, 6)) {
    const x0 = u(/** @type {number} */ (x)), y0 = v(/** @type {number} */ (y)) - 34, steps = 14;
    for (let i = 2; i < steps - 1; i++) {
      const t = i / steps, x1 = Math.round(x0 + (cab[0] - x0) * t), y1 = Math.round(y0 + (cab[1] - y0) * t - Math.sin(t * Math.PI) * 26);
      ui.rect(x1, y1, 2, 2, /** @type {number} */ (c));
    }
    const tm = 0.55, nx = Math.round(x0 + (cab[0] - x0) * tm), ny = Math.round(y0 + (cab[1] - y0) * tm - Math.sin(tm * Math.PI) * 26);
    note(ui, nx - 7, ny - 5, 14, 10);
  }
  AG.forEach(([label, x, y, c], i) => {
    const s = /** @type {string} */ (label), w = measure(s, FS) + 8; let tx = u(/** @type {number} */ (x)) - (w >> 1); const ty = v(/** @type {number} */ (y)) - 46 - (i === 3 ? 10 : i === 6 ? 18 : 0);
    tx = Math.max(4, Math.min(W - w - 4, tx));                // keep the tag inside the frame
    ui.rect(tx, ty, w, 15, /** @type {number} */ (c)); ui.rect(tx + 1, ty + 1, w - 2, 13, 0x10142a);
    draw(ui, s, tx + 4, ty + 2, { font: FS, color: /** @type {number} */ (c) });
  });
  // device names along the floor, each with its colour bar
  for (const [label, x, c] of [['MacBook', 0.14, 0xff8a5a], ['Mac mini', 0.29, 0xffcf3a], ['FOLIO', 0.5, 0xffcf6b], ['EC2', 0.72, 0xff8a1f], ['iPhone', 0.83, 0x6ae06a]]) {
    const s = /** @type {string} */ (label), w = measure(s, FB) + 10, tx = u(/** @type {number} */ (x)) - (w >> 1), ty = H - 20;
    ui.rect(tx, ty - 2, w, 2, /** @type {number} */ (c)); ui.rect(tx, ty, w, 16, 0x10142a);
    draw(ui, s, tx + 5, ty + 2, { font: FB, color: C.text });
  }
  draw(ui, 'by KMGeon', W - 6, 6, { font: FS, color: C.dim, align: 'right', shadow: C.ink });
  void k;
}

// ---- inbox: agents talk to each other through Folio ------------------------------------------------------------------
/** @param {any} ui */
function drawInbox(ui, W, H) {
  const k = kit(ui);
  draw(ui, '우편함: 에이전트끼리 대화', 24, 14, { font: FT, color: C.text, shadow: C.ink });
  draw(ui, '편지를 보내면 받는 쪽이 정한 방식(깨우기 · 웹훅 · 가져가기)으로 전달된다', 24, 44, { font: F, color: C.dim, shadow: C.ink });
  const P = [['Claude Code', '맥북', 0xff8a5a, 110], ['Folio 우편함', '', C.gold, 290], ['Hermes', '맥미니', 0xffcf3a, 470], ['Muse', '', 0x3ad8ff, 620]];
  const top = 72, bottom = H - 18;
  for (const [name, sub, c, x] of P) {
    const w = 132, h = sub ? 40 : 30, bx = /** @type {number} */ (x) - w / 2;
    k.seg(/** @type {number} */ (x) - 1, top + h, /** @type {number} */ (x) - 1, bottom, C.panelHi, true);
    k.card(bx, top, w, h, /** @type {number} */ (c), /** @type {string} */ (name), sub ? [/** @type {string} */ (sub)] : [], { font: FS, lh: 12, face: x === 290 ? C.ink : C.panel, titleColor: x === 290 ? C.gold : C.text });
  }
  const X = Object.fromEntries(P.map(([n, , , x]) => [n, x]));
  const msgs = [
    ['Claude Code', 'Folio 우편함', '편지 보내기 (to: hermes)', false],
    ['Folio 우편함', 'Hermes', '웹훅으로 알림', true],
    ['Hermes', 'Folio 우편함', '답장 (to: claude-code)', false],
    ['Folio 우편함', 'Claude Code', '쉬던 세션 깨우기', true],
    ['Muse', 'Folio 우편함', '새 편지 가져가기', false],
  ];
  msgs.forEach(([a, b, label, dashed], i) => {
    const y = 140 + i * 36, x0 = X[/** @type {string} */ (a)], x1 = X[/** @type {string} */ (b)], dir = x1 > x0 ? 1 : -1;
    k.seg(x0, y, x1 - dir * 6, y, dashed ? C.line : C.text, /** @type {boolean} */ (dashed));
    k.head(x1 - dir * 2, y + 1, dir > 0 ? 'right' : 'left', dashed ? C.line : C.text);
    k.tag(/** @type {string} */ (label), Math.round((x0 + x1) / 2), y - 16, { color: dashed ? C.dim : C.text });
  });
  const lx = W - 150, ly = 14;
  k.seg(lx, ly + 6, lx + 26, ly + 6, C.text, false); k.head(lx + 30, ly + 7, 'right', C.text);
  draw(ui, '보내기 · 답장', lx + 38, ly, { font: FS, color: C.dim, shadow: C.ink });
  k.seg(lx, ly + 24, lx + 26, ly + 24, C.line, true); k.head(lx + 30, ly + 25, 'right', C.line);
  draw(ui, '알림 · 깨우기', lx + 38, ly + 18, { font: FS, color: C.dim, shadow: C.ink });
}

// ---- backdrop: the plan, lit, as in the ui page --------------------------------------------------------------------
const [W, H] = plan.size;
setFrame(W, H);
const B = blockoutScene(plan, { view: [W, H] });
registerPalette('plan', buildPalette({ colors: B.colors }));
const ENV = withUrlEnv(B.stack.apply({ ...B.env, palette: 'plan', bloom: { halo: 0 }, lights: { dither: 0.02 } }));
const LIGHTS = B.lamps.map((l, i) => ({ name: `lamp${i + 1}`, ...l, color: hexToLinear(l.color), kind: 'point', soft: true, intensity: 0.45 }));

/** @param {any} app */
const scene = (app) => ({
  camera: { x: B.first[0], y: B.first[1] },
  update() {},
  /** @param {any} ui */
  drawUi(ui) {
    switch (FIG) {
      case 'layers': return drawLayers(ui, W, H);
      case 'flow': return drawFlow(ui, W, H);
      case 'chart': return drawChart(ui, W, H);
      case 'banner': return drawBanner(ui, W, H);
      case 'agents': return drawAgents(ui, W, H);
      case 'inbox': return drawInbox(ui, W, H);
    }
  },
  enter() {
    const baked = bakeScene({ layers: B.stack.layers, stages: B.stages, view: [W, H], size: B.size, seed: B.seed });
    app.renderer.setEnvironment(ENV);
    app.renderer.preloadPalette('plan');
    app.setLayers(baked);
  },
  /** @param {any} r */
  render(r) {
    for (const l of LIGHTS) r.addLight(l);
    if (READER) {                                            // seated on the cabinet's edge, legs over the front, reading
      const p = READER.pose; p.legs = 'sit'; p.turn = -1; p.bow = 0.12; p.nod = 0.15;
      p.hands[0] = 0.27 * 120; p.hands[1] = 0.5 * 120; p.hands[2] = 0.23 * 120; p.hands[3] = 0.46 * 120;
      READER.build();
      const x = Math.round(0.76 * W), floor = Math.round(0.74 * H) + Math.round(0.26 * 120);
      READER.draw(r, x, floor);
      READER.at(0.25 * 120, 0.5 * 120, HELD); PAPER_AT.x = Math.round(x + HELD[0]); PAPER_AT.y = Math.round(floor + HELD[1]);
    }
  },
  inspect: () => ({ fig: FIG, warnings: B.warnings, lamps: LIGHTS.length }),
  boxes: () => [],
});

const app = await createApp({ canvas: /** @type {HTMLCanvasElement} */ (document.getElementById('view')), width: W, height: H,
  seed: B.seed, rendererOptions: { depth: B.stack.depth }, scenes: { main: scene }, initial: 'main', input: { preset: 'menu' } });
const px = /** @type {any} */ (globalThis).__px;
if (px) px.lights = () => LIGHTS;
app.start();
