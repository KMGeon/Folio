/** Korean names for the memory API's codes. Unknown codes show as they are. */

import type { EpisodeKind } from "@/lib/api/memory";

const KIND: Record<EpisodeKind, string> = { note: "뽑은 기억", event: "직접 남긴 기억", legacy: "옮긴 기억" };
const CARD_KIND: Record<string, string> = {
  brief_edit: "브리프 고치기",
  page_split: "페이지 나누기",
  page_merge: "페이지 합치기",
  page_edit: "페이지 이름 바꾸기",
  promote_shared: "공용으로 올리기",
};
const CARD_STATUS: Record<string, string> = {
  pending: "검토 대기",
  applied: "반영됨",
  rejected: "거절됨",
  stale: "지난 제안",
  invalid: "반영 못 함",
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
export const cardStatusLabel = (status: string) => pick(CARD_STATUS, status);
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
