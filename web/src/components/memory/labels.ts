/** Korean names for the memory API's codes. Unknown codes show as they are. */

import type { EpisodeKind } from "@/lib/api/memory";

const KIND: Record<EpisodeKind, string> = { note: "뽑은 기억", event: "직접 남긴 기억", legacy: "옮긴 기억" };
const CARD_KIND: Record<string, string> = {
  brief_edit: "브리프 고치기",
  page_split: "나누기",
  page_merge: "합치기",
  page_edit: "이름 바꾸기",
  promote_shared: "공용으로 올리기",
};
/** Why the dream could not put a note on a page (`WHY_HELD` in memory's pages/marks.py). */
const HELD_REASON: Record<string, string> = {
  unsure: "확실한 결정인지 알 수 없다",
  missed: "드림이 이 노트를 빠뜨리고 답했다",
  page_full: "넣으면 페이지가 한도(6,000자)를 넘는다",
  waits_split: "페이지를 나눈 뒤에 넣는다",
  page_changed: "그사이 페이지가 바뀌었다",
  page_taken: "같은 드림이 이미 고친 페이지다",
  bad_name: "지은 페이지 이름이 규칙에 맞지 않았다",
  bad_edit: "고칠 줄을 페이지에서 찾지 못했다",
  unseen: "본문을 보지 못한 페이지를 고치려 했다",
};
const SOURCE: Record<string, string> = { page: "페이지", episode: "노트" };

const pick = (table: Record<string, string>, code: string | null | undefined) =>
  code ? (Object.hasOwn(table, code) ? table[code] : code) : "-";

const PAGE_TYPE: Record<string, string> = {
  work: "작업",
  playbook: "방법서",
  entity: "인물·대상",
  reference: "참고 자료",
  topic: "주제",
  person: "사람",
};

export const episodeKindLabel = (kind: string | null | undefined) => pick(KIND, kind);
export const cardKindLabel = (kind: string) => pick(CARD_KIND, kind);
export const heldReasonLabel = (reason: string | null) => (reason ? pick(HELD_REASON, reason) : "까닭이 남아 있지 않다");
export const sourceLabel = (source: string) => pick(SOURCE, source);
export const pageTypeLabel = (type: string) => pick(PAGE_TYPE, type);
/** Shared pages have no profile. */
export const profileLabel = (profile: string | null | undefined) => profile ?? "공용";

/** A page's address in the web app. */
export function pageHref(type: string, slug: string, profile?: string | null): string {
  const base = `/pages/${encodeURIComponent(type)}/${encodeURIComponent(slug)}`;
  return profile ? `${base}?profile=${encodeURIComponent(profile)}` : base;
}

/** 0.8731 → "87%". */
export function scorePercent(score: number): string {
  return `${Math.round(score * 100)}%`;
}
