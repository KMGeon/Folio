/** The four layers of memory: how one change made in Claude Code reaches Codex. One layout, four languages. */
import { fileURLToPath } from "node:url";

import { useFont } from "./canvas";

import { Path2D, createCanvas, type Canvas } from "@napi-rs/canvas";

import { LEAVES, NAME } from "../../web/src/components/app/brand-pixels";

const packaged = (path: string) => fileURLToPath(new URL(`node_modules/${path}`, import.meta.url));
for (const [weight, name] of [[500, "Medium"], [700, "Bold"]] as const) {
  await useFont(`Latin${weight}`, packaged(`pretendard/dist/web/static/woff2/Pretendard-${name}.woff2`));
  await useFont(`Japanese${weight}`, packaged(`@fontsource/noto-sans-jp/files/noto-sans-jp-japanese-${weight}-normal.woff2`));
  await useFont(`Chinese${weight}`, packaged(`@fontsource/noto-sans-sc/files/noto-sans-sc-chinese-simplified-${weight}-normal.woff2`));
}

/** The evening forest of docs/design-system.md: amber for what is kept as it was said, olive for what is rewritten. */
const C = {
  forest: "#0f2a30", panel: "#17393f", inset: "#21484c", query: "#12343a", moss: "#24563a",
  rule: "#2b5054", edge: "#335c5e", quiet: "#7fa896",
  paper: "#fbf5e2", muted: "#b4cbbf",
  olive: "#82dc28", leaf: "#9be651", leafEdge: "#5f9f3a",
  amber: "#f0a860", amberFill: "#3d4238", amberEdge: "#8a6f48",
};

type Words = {
  /** The font that has this language's characters. Latin letters are Pretendard's in every language. */
  script?: "Japanese" | "Chinese";
  title: string; server: string; columns: readonly [string, string, string];
  said: readonly [string, string];
  dream: string; dreams: string; chores: readonly [string, string, string];
  conversation: readonly [string, string]; extract: string; notes: readonly [string, string];
  pages: string; previous: string; current: string; before: string; after: string;
  brief: readonly [string, string]; start: string;
  query: string; question: string; meaning: string; keywords: string; fusion: string; rerank: string;
  matches: string; source: string; foot: string; kept: string; rewritten: string;
};

export const DIAGRAMS: Record<string, Words> = {
  "memory-architecture.png": {
    title: "기억의 네 층", server: "내 서버의 PostgreSQL", columns: ["기록과 정리", "저장되는 기억", "검색과 전달"],
    said: ["결제 대기 시간을", "30초에서 60초로 바꿨어."],
    dream: "드림", dreams: "새 노트를 모아 정리", chores: ["주제별 페이지 갱신", "이전 판과 근거 보존", "선호와 설정 갱신"],
    conversation: ["대화 원문", "비밀값을 가리고 새 대화만 추가"], extract: "노트 추출", notes: ["노트", "결제 대기 시간을 60초로 변경"],
    pages: "주제별 페이지", previous: "이전 판", current: "현재 판", before: "30초", after: "60초",
    brief: ["브리프", "내 선호와 에이전트별 설정"], start: "세션 시작 시",
    query: "질문할 때", question: "결제 대기 시간은?", meaning: "뜻", keywords: "낱말", fusion: "순위 합치기 (RRF)", rerank: "필요하면 재정렬",
    matches: "관련 기억", source: "근거 노트 포함", foot: "기록을 남기고, 새 결정에 맞춰 기억을 고칩니다.", kept: "쌓이는 기록", rewritten: "갱신하는 기억",
  },
  "memory-architecture.en.png": {
    title: "Four layers of memory", server: "Self-hosted PostgreSQL", columns: ["Write & organize", "Memory storage", "Search & recall"],
    said: ["We changed the payment", "timeout from 30s to 60s."],
    dream: "Dream", dreams: "Review new notes", chores: ["Update topic pages", "Keep history and sources", "Refresh preferences"],
    conversation: ["Conversation", "Mask secrets, append new lines"], extract: "Extract notes", notes: ["Notes", "Payment timeout changed to 60s"],
    pages: "Topic pages", previous: "Previous", current: "Current", before: "30s", after: "60s",
    brief: ["Brief", "Preferences and agent settings"], start: "Session start",
    query: "On each query", question: "What’s the payment timeout?", meaning: "Meaning", keywords: "Keywords", fusion: "Rank fusion (RRF)", rerank: "Optional reranking",
    matches: "Top matches", source: "Source included", foot: "Folio saves earlier decisions alongside the latest one.", kept: "Saved records", rewritten: "Updated memory",
  },
  "memory-architecture.ja.png": {
    script: "Japanese",
    title: "記憶の4層", server: "自前の PostgreSQL", columns: ["記録と整理", "記憶の保存", "検索と受け渡し"],
    said: ["決済の待ち時間を30秒から", "60秒に変更したよ。"],
    dream: "ドリーム", dreams: "新しいノートを読む", chores: ["テーマ別ページを更新", "旧版と根拠を保管", "好みと設定を更新"],
    conversation: ["会話の原文", "秘密を伏せて新しい発言だけを追加"], extract: "ノートを抽出", notes: ["ノート", "決済の待ち時間を60秒に変更"],
    pages: "テーマ別ページ", previous: "旧版", current: "最新版", before: "30秒", after: "60秒",
    brief: ["ブリーフ", "好みとエージェントごとの設定"], start: "開始時",
    query: "質問する時", question: "決済の待ち時間は？", meaning: "意味", keywords: "キーワード", fusion: "順位の統合 (RRF)", rerank: "必要に応じて再評価",
    matches: "関連する記憶", source: "根拠付き", foot: "記録を残し、新しい決定に合わせて記憶を更新します。", kept: "残す記録", rewritten: "更新する記憶",
  },
  "memory-architecture.zh-CN.png": {
    script: "Chinese",
    title: "记忆的四个层级", server: "自托管 PostgreSQL", columns: ["记录与整理", "记忆存储", "检索与传递"],
    said: ["支付等待时间", "从 30 秒改成了 60 秒。"],
    dream: "梦境", dreams: "阅读新笔记", chores: ["更新主题页面", "保留历史版本和依据", "按需更新偏好"],
    conversation: ["对话原文", "隐藏敏感信息，只追加新对话"], extract: "提取笔记", notes: ["笔记", "支付等待时间改为 60 秒"],
    pages: "主题页面", previous: "上一版", current: "当前版本", before: "30 秒", after: "60 秒",
    brief: ["简报", "个人偏好和各个代理的设置"], start: "会话开始时",
    query: "提问时", question: "支付等待时间是多久？", meaning: "语义", keywords: "关键词", fusion: "排名融合 (RRF)", rerank: "按需重新排序",
    matches: "相关记忆", source: "附相关笔记", foot: "保留原始记录，根据新决定更新记忆。", kept: "保留的记录", rewritten: "更新的记忆",
  },
};

/** Line icons on a 24px grid. */
const ICONS = {
  terminal: "M4 4h16a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zM6 9l3 3-3 3M12 15h5",
  moon: "M20 14.5A8.5 8.5 0 1 1 10.5 4a7 7 0 0 0 9.5 10.5zM18 3v5M15.5 5.5h5",
  search: "M18 11a7 7 0 1 1-14 0 7 7 0 0 1 14 0zM16 16l5 5",
  chat: "M4 4h16a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H10l-4 4v-4H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zM7 8.5h10M7 12.5h6",
  note: "M6 2h8l5 5v13a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2zM14 2v5h5M8 12h7M8 16h5",
  book: "M12 6c-2-1.5-5-2-10-2v15c5 0 8 .5 10 2 2-1.5 5-2 10-2V4c-5 0-8 .5-10 2zM12 6v15",
  card: "M4 4h16a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zM11 10a2 2 0 1 1-4 0 2 2 0 0 1 4 0zM5.5 16c.5-2 1.5-2.5 3.5-2.5s3 .5 3.5 2.5M15.5 10h3M15.5 14h3",
  history: "M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5M12 7v5l3 2",
  database: "M20 5c0 1.7-3.6 3-8 3S4 6.7 4 5s3.6-3 8-3 8 1.3 8 3zM4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3",
  meaning: "M4 10v4M8 7v10M12 4v16M16 7v10M20 10v4",
  keywords: "M3 7V4h12v3M9 4v16M6 20h6M16 12h5M16 16h5M16 20h4",
};

type Type = { size?: number; color?: string; bold?: boolean; align?: "left" | "center" | "right"; /** The room it has. */ within?: number };
type Box = { fill: string; edge?: string; radius?: number; line?: number; dashed?: boolean };
type Point = readonly [x: number, y: number];

const [WIDTH, HEIGHT, SCALE] = [1200, 776, 2];

export function diagram(words: Words): Canvas {
  const canvas = createCanvas(WIDTH * SCALE, HEIGHT * SCALE);
  const ctx = canvas.getContext("2d");
  ctx.scale(SCALE, SCALE);
  ctx.fillStyle = C.forest;
  ctx.fillRect(0, 0, WIDTH, HEIGHT);

  /** Writes a line and gives back its width. Words that outgrow their box stop the drawing. */
  function text(line: string, x: number, y: number, { size = 19, color = C.muted, bold = false, align = "left", within = Infinity }: Type = {}): number {
    const weight = bold ? 700 : 500;
    ctx.font = `${size}px Latin${weight}${words.script ? `, ${words.script}${weight}` : ""}`;
    const { width } = ctx.measureText(line);
    if (width > within) throw new Error(`글이 칸보다 깁니다 (${Math.ceil(width)} > ${within}): ${line}`);
    ctx.fillStyle = color;
    ctx.textAlign = align;
    ctx.fillText(line, x, y);
    return width;
  }
  function box(x: number, y: number, w: number, h: number, { fill, edge, radius = 12, line = 1.5, dashed = false }: Box): void {
    ctx.beginPath();
    ctx.roundRect(x, y, w, h, radius);
    ctx.fillStyle = fill;
    ctx.fill();
    if (!edge) return;
    ctx.setLineDash(dashed ? [6, 5] : []);
    ctx.strokeStyle = edge;
    ctx.lineWidth = line;
    ctx.stroke();
    ctx.setLineDash([]);
  }
  function icon(name: keyof typeof ICONS, x: number, y: number, size: number, color: string): void {
    ctx.save();
    ctx.translate(x, y);
    ctx.scale(size / 24, size / 24);
    ctx.strokeStyle = color;
    ctx.lineWidth = 2;
    ctx.lineCap = ctx.lineJoin = "round";
    ctx.stroke(new Path2D(ICONS[name]));
    ctx.restore();
  }
  function arrow(points: readonly Point[], color = C.olive): void {
    const [from, to] = points.slice(-2);
    const angle = Math.atan2(to[1] - from[1], to[0] - from[0]);
    ctx.strokeStyle = ctx.fillStyle = color;
    ctx.lineWidth = 2.5;
    ctx.lineJoin = "round";
    ctx.beginPath();
    for (const [x, y] of points.slice(0, -1)) ctx.lineTo(x, y);
    ctx.lineTo(to[0] - Math.cos(angle) * 10, to[1] - Math.sin(angle) * 10);
    ctx.stroke();
    ctx.save();
    ctx.translate(...to);
    ctx.rotate(angle);
    ctx.fill(new Path2D("M0 0L-14 -7V7z"));
    ctx.restore();
  }
  const heading = (name: keyof typeof ICONS, line: string, x: number, y: number) => {
    icon(name, x, y - 23, 28, C.leaf);
    text(line, x + 40, y, { size: 23, color: C.paper, bold: true, within: 208 });
  };

  // The mark, the title and where all of it lives.
  ctx.save();
  ctx.translate(40, 23);
  ctx.scale(2, 2);
  for (const { light, dark, top, shade } of LEAVES) {
    ctx.fillStyle = light;
    ctx.fill(new Path2D(top));
    ctx.fillStyle = dark;
    ctx.fill(new Path2D(shade));
  }
  ctx.translate(23, 3);
  ctx.fillStyle = C.paper;
  ctx.fill(new Path2D(NAME));
  ctx.restore();
  ctx.fillStyle = C.rule;
  ctx.fillRect(163, 24, 1.5, 32);
  ctx.fillRect(40, 79, 1120, 1.5);
  text(words.title, 188, 51, { size: 31, color: C.paper, bold: true });
  icon("database", 1160 - text(words.server, 1160, 47, { size: 18, align: "right" }) - 34, 30, 22, C.muted);
  [40, 404, 864].forEach((x, i) => {
    text(String(i + 1), x, 122, { size: 20, color: C.leaf, bold: true });
    text(words.columns[i], x + 22, 122, { size: 20, color: C.paper, bold: true });
  });

  // Writing and organizing.
  box(40, 144, 296, 184, { fill: C.panel, edge: C.edge });
  heading("terminal", "Claude Code", 64, 191);
  box(56, 216, 264, 92, { fill: C.inset, radius: 8 });
  words.said.forEach((line, i) => text(line, 72, 254 + i * 31, { color: C.paper, within: 240 }));
  box(40, 424, 296, 288, { fill: C.panel, edge: C.edge });
  heading("moon", words.dream, 64, 474);
  text(words.dreams, 64, 515, { within: 256 });
  ctx.fillStyle = C.edge;
  ctx.fillRect(64, 539, 248, 1.5);
  (["book", "history", "card"] as const).forEach((name, i) => {
    icon(name, 64, 565 + i * 44, 23, C.muted);
    text(words.chores[i], 99, 583 + i * 44, { size: 18.5, within: 221 });
  });

  // The four layers.
  function layer(level: number, y: number, name: keyof typeof ICONS, title: string, about = ""): void {
    const [color, fill, edge] = level < 2 ? [C.amber, C.amberFill, C.amberEdge] : [C.leaf, C.moss, C.leafEdge];
    box(404, y, 392, 112, level === 2 ? { fill: C.moss, edge: C.olive } : { fill: C.panel, edge: C.edge });
    box(428, y + 20, 48, 32, { fill, edge, radius: 6, line: 1.2 });
    text(`L${level}`, 452, y + 42.5, { size: 18, color, bold: true, align: "center" });
    text(title, 492, y + 45, { size: 23, color: C.paper, bold: true, within: 236 });
    icon(name, 744, y + 23, 28, color);
    text(about, 428, y + 85, { within: 344 });
  }
  layer(0, 144, "chat", ...words.conversation);
  layer(1, 312, "note", ...words.notes);
  layer(2, 456, "book", words.pages);
  const before = 440 + text(words.previous, 428, 541, { size: 18.5 });
  const turn = before + text(words.before, before, 541, { color: C.paper, bold: true }) + 24;
  arrow([[turn, 535], [turn + 36, 535]], C.quiet);
  const after = turn + 72 + text(words.current, turn + 60, 541, { size: 18.5 });
  text(words.after, after, 541, { color: C.leaf, bold: true, within: 772 - after });
  layer(3, 600, "card", ...words.brief);
  text(words.start, 728, 643, { size: 17, align: "right" });

  // Searching and handing over.
  box(864, 144, 296, 372, { fill: C.query, edge: C.quiet, dashed: true });
  heading("search", words.query, 888, 191);
  text(words.question, 888, 235, { color: C.paper, within: 256 });
  ([["meaning", 880, words.meaning, "HNSW"], ["keywords", 1020, words.keywords, "pg_bigm"]] as const).forEach(([name, x, title, how]) => {
    box(x, 264, 124, 108, { fill: C.inset, edge: C.edge, radius: 8, line: 1.2 });
    icon(name, x + 49, 277, 26, C.leaf);
    text(title, x + 62, 329, { size: 18, color: C.paper, bold: true, align: "center", within: 108 });
    text(how, x + 62, 355, { size: 17, align: "center" });
    arrow([[x + 62, 373], [x + 62, 407]], C.quiet);
  });
  box(880, 408, 264, 88, { fill: C.inset, edge: C.edge, radius: 8, line: 1.2 });
  text(words.fusion, 1012, 445, { size: 18, color: C.paper, bold: true, align: "center", within: 240 });
  text(words.rerank, 1012, 474, { size: 17, align: "center", within: 240 });
  box(864, 572, 296, 140, { fill: C.moss, edge: C.olive, line: 2.5 });
  heading("terminal", "Codex", 888, 617);
  text(words.after, 888, 686, { size: 44, color: C.leaf, bold: true });
  text(words.source, 1136, 680, { size: 17, align: "right", within: 130 });

  // The way a memory goes.
  arrow([[337, 200], [402, 200]]);
  arrow([[516, 257], [516, 310]]);
  text(words.extract, 542, 290, { size: 17 });
  arrow([[403, 368], [188, 368], [188, 422]]);
  arrow([[337, 512], [402, 512]]);
  arrow([[337, 656], [402, 656]]);
  arrow([[797, 352], [862, 352]]);
  arrow([[797, 484], [862, 484]]);
  arrow([[797, 656], [862, 656]]);
  arrow([[1012, 517], [1012, 570]]);
  text(words.matches, 1036, 550, { size: 17, within: 124 });

  text(words.foot, 40, 749, { size: 17 });
  let right = 1160;
  for (const [line, fill] of [[words.rewritten, C.leaf], [words.kept, C.amber]]) {
    right -= text(line, right, 749, { size: 17, align: "right" }) + 24;
    box(right, 736, 14, 14, { fill, radius: 3 });
    right -= 32;
  }
  return canvas;
}
