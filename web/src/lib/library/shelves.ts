import {
  BookOpen,
  Compass,
  Files,
  GraduationCap,
  NotebookText,
  Scale,
  Sparkles,
  StickyNote,
  type LucideIcon,
} from "lucide-react";

import type { LibraryKind } from "@/lib/api/library";

/**
 * What folio holds, told apart by who writes it: 기억 (agents write it while they work),
 * 자료 (written for agents to read; 기억 and 자료 together make the 에이전트 area of the
 * menu) and 배움 (what the owner learned). 자료 and 배움 hold docs and are split into
 * shelves, one per kind of doc. This file is the one place that knows the shelves:
 * the side menu, the addresses, the list screens and the editor all read it.
 */
export type RoomKey = "docs" | "study";

/** 기억 is a room without shelves: its screens are the memory screens. */
export const MEMORY_ROOM = { label: "기억", blurb: "에이전트가 남긴 것", icon: NotebookText } as const;

export interface Room {
  label: string;
  /** Who writes what is in the room: the one line that tells the rooms apart. */
  blurb: string;
  icon: LucideIcon;
  kinds: readonly LibraryKind[];
  /** Said on the library home while the room holds nothing. */
  empty: string;
}

export const ROOMS: Record<RoomKey, Room> = {
  docs: {
    label: "자료",
    blurb: "에이전트에게 주는 것",
    icon: Files,
    kinds: ["skill", "guide", "note"],
    empty: "아직 담은 스킬이나 문서가 없습니다",
  },
  study: {
    label: "배움",
    blurb: "내가 배운 것",
    icon: GraduationCap,
    kinds: ["book", "principle"],
    empty: "아직 담은 책이나 원칙이 없습니다",
  },
};

export interface Shelf {
  kind: LibraryKind;
  room: RoomKey;
  /** The name in the menu, on the badge and in the screen title. */
  label: string;
  /** The list address; a doc is at `{path}/{id}`. */
  path: string;
  icon: LucideIcon;
  /** One line under the screen title: what belongs on this shelf. */
  description: string;
  /** The button that starts a new doc. */
  newLabel: string;
  /** Said after a new doc is saved. */
  saved: string;
  emptyTitle: string;
  emptyHint: string;
  /** Shown in an empty body box: a shape to start writing from. */
  bodyHint: string;
}

export const SHELVES: Record<LibraryKind, Shelf> = {
  skill: {
    kind: "skill",
    room: "docs",
    label: "스킬",
    path: "/skills",
    icon: Sparkles,
    description: "에이전트가 일하는 방법을 적어 둔 스킬 문서입니다. 폴더째 한 번에 가져올 수 있습니다.",
    newLabel: "새 스킬",
    saved: "스킬을 담았습니다",
    emptyTitle: "아직 스킬이 없습니다",
    emptyHint: "새 스킬을 쓰거나, 폴더 가져오기로 ~/.claude/skills 같은 폴더를 한 번에 담아 보세요.",
    bodyHint: "## 언제 쓰나\n- ...\n\n## 절차\n1. ...",
  },
  guide: {
    kind: "guide",
    room: "docs",
    label: "지침",
    path: "/guides",
    icon: Compass,
    description: "에이전트가 따를 규칙을 적어 둔 글입니다. CLAUDE.md 같은 지침이 여기에 들어갑니다.",
    newLabel: "새 지침",
    saved: "지침을 담았습니다",
    emptyTitle: "아직 지침이 없습니다",
    emptyHint: "새 지침을 써서 에이전트가 지킬 규칙을 모아 보세요.",
    bodyHint: "## 지킬 것\n- ...\n\n## 하지 말 것\n- ...",
  },
  note: {
    kind: "note",
    room: "docs",
    label: "메모",
    path: "/notes",
    icon: StickyNote,
    description: "나중에 다시 볼 것을 그때그때 적어 두는 메모입니다.",
    newLabel: "새 메모",
    saved: "메모를 담았습니다",
    emptyTitle: "아직 메모가 없습니다",
    emptyHint: "새 메모를 써서 다시 볼 것을 남겨 보세요.",
    bodyHint: "적어 둘 내용을 마크다운으로 씁니다.",
  },
  book: {
    kind: "book",
    room: "study",
    label: "책",
    path: "/books",
    icon: BookOpen,
    description: "읽은 책과 읽을 책을 정리합니다. 책에서 얻은 원칙을 이어 둘 수 있습니다.",
    newLabel: "새 책",
    saved: "책을 담았습니다",
    emptyTitle: "아직 책이 없습니다",
    emptyHint: "새 책을 넣고, 읽으면서 정리한 내용을 적어 보세요.",
    bodyHint: "## 한 줄 평\n\n## 기억할 내용\n- ...\n\n## 내 생각",
  },
  principle: {
    kind: "principle",
    room: "study",
    label: "원칙",
    path: "/principles",
    icon: Scale,
    description: "일하면서 지키려는 개발 원칙입니다. 어느 책에서 얻었는지 이어 둘 수 있습니다.",
    newLabel: "새 원칙",
    saved: "원칙을 담았습니다",
    emptyTitle: "아직 원칙이 없습니다",
    emptyHint: "새 원칙을 쓰고, 책에서 얻은 것이면 출처 책을 골라 보세요.",
    bodyHint: "## 왜 지키나\n\n## 이렇게 한다\n- ...\n\n## 예외",
  },
};

/** The shelves in menu order: room by room. */
export const SHELF_LIST: Shelf[] = (Object.keys(ROOMS) as RoomKey[]).flatMap((room) =>
  ROOMS[room].kinds.map((kind) => SHELVES[kind]),
);

type DocRef = { id: string; kind: LibraryKind };

export function listPath(kind: LibraryKind): string {
  return SHELVES[kind].path;
}

export function docPath(doc: DocRef): string {
  return `${SHELVES[doc.kind].path}/${encodeURIComponent(doc.id)}`;
}

export function editPath(doc: DocRef): string {
  return `${docPath(doc)}/edit`;
}

/** Where a new doc of this kind is written; `source` starts a 원칙 from the book it came from. */
export function newPath(kind: LibraryKind, opts: { source?: string } = {}): string {
  const base = `${SHELVES[kind].path}/new`;
  return opts.source ? `${base}?source=${encodeURIComponent(opts.source)}` : base;
}

/** The shelf an address belongs to (its list, a doc on it, the editor), or null. */
export function shelfForPath(pathname: string): Shelf | null {
  return SHELF_LIST.find((s) => pathname === s.path || pathname.startsWith(`${s.path}/`)) ?? null;
}
