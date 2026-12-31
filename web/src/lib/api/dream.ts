"use client";

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";

import { apiFetch, buildQuery } from "./client";

/**
 * What the dream changed (docs/CONTRACTS.md "드림 기록"): read only, admins only. Memory declares no
 * response models for these routes, so the shapes are written by hand like the ones in `memory.ts`.
 */
const BASE = "/memory/api/memory/dream";

/** The numbers on top: today's (the server's day) and the notes on hold now. */
export interface DreamOverview {
  day: string;
  timezone: string;
  pages: { changed: number; created: number; edits: number };
  /** Big changes applied today. */
  cards: number;
  /** Dream edits of a brief today, and the lines they added, reworded and took out. */
  briefs: { edits: number; added: number; changed: number; removed: number };
  held: { waiting: number; closed: number };
}

/** One changed line: only `before` was taken out, only `after` was added, both was reworded. */
export interface LineChange {
  before: string | null;
  after: string | null;
}

export interface DreamPage {
  id: number;
  profile: string | null;
  type: string;
  slug: string;
  title: string;
  pinned: boolean;
  /** The dream made it that day. */
  created: boolean;
  /** How many times it was edited that day. */
  edits: number;
  /** The last edit of the day, in one line, and when. */
  change: string;
  at: string;
}
export interface DreamPagesDay {
  day: string;
  changed: number;
  created: number;
  edits: number;
  pages: DreamPage[];
}

/** A note as the dream read it, cut to 600 characters. */
export interface DreamNote {
  id: number;
  body: string;
  profile: string;
  agent: string | null;
  at: string;
}
export interface DreamPageEdit {
  version: number;
  at: string;
  change: string;
  /** `review`: the look back over existing pages, which reads no new notes. */
  by: "dream" | "review";
  lines: LineChange[];
  notes: DreamNote[];
}

/** A page a card names. `title` only when the card sets one. */
export interface DreamPageRef {
  type: string;
  slug: string;
  title: string | null;
  profile: string | null;
}
export interface DreamCard {
  id: string;
  kind: "page_merge" | "page_split" | "page_edit" | "promote_shared" | string;
  at: string;
  reason: string;
  source: DreamPageRef;
  targets: DreamPageRef[];
}
export interface DreamCardsDay {
  day: string;
  cards: DreamCard[];
}

export interface DreamBrief {
  id: number;
  scope: string;
  version: number;
  at: string;
  reason: string;
  lines: LineChange[];
}
export interface DreamBriefsDay {
  day: string;
  briefs: DreamBrief[];
}

export interface HeldNote extends DreamNote {
  /** Why, as a code (`heldReason` names it). null: held before reasons were kept. */
  reason: string | null;
  tries: number;
  held_at: string;
  reread: "next_dream" | "after" | "never";
  /** The dream after this time reads it again; only for `after`. */
  reread_at: string | null;
  /** The page the reason is about. */
  page: DreamPageRef | null;
}
export interface HeldNotes {
  /** A note held this many times is not read again. */
  limit: number;
  notes: HeldNote[];
  next_before_id: number | null;
}

/** Days with something in them, newest first; `next_before` asks for older ones. */
interface DaysPage<D> {
  days: D[];
  next_before: string | null;
}

// Under "memory", so that a write that refreshes `memoryKeys.all` refreshes these too.
const key = (...rest: unknown[]) => ["memory", "dream", ...rest] as const;

export function useDreamOverview() {
  return useQuery({ queryKey: key("overview"), queryFn: ({ signal }) => apiFetch<DreamOverview>(BASE, { signal }) });
}

function useDays<D>(list: "pages" | "cards" | "briefs") {
  return useInfiniteQuery({
    queryKey: key(list),
    initialPageParam: null as string | null,
    queryFn: ({ pageParam, signal }) => apiFetch<DaysPage<D>>(`${BASE}/${list}${buildQuery({ before: pageParam })}`, { signal }),
    getNextPageParam: (last) => last.next_before ?? undefined,
    select: (d) => d.pages.flatMap((p) => p.days),
  });
}
export type DaysQuery<D> = ReturnType<typeof useDays<D>>;

export const useDreamPages = () => useDays<DreamPagesDay>("pages");
export const useDreamCards = () => useDays<DreamCardsDay>("cards");
export const useDreamBriefs = () => useDays<DreamBriefsDay>("briefs");

export function useDreamPageEdits(id: number, day: string) {
  return useQuery({
    queryKey: key("page", id, day),
    queryFn: ({ signal }) => apiFetch<{ id: number; day: string; edits: DreamPageEdit[] }>(`${BASE}/pages/${id}${buildQuery({ day })}`, { signal }),
    select: (d) => d.edits,
  });
}

export function useHeldNotes() {
  return useInfiniteQuery({
    queryKey: key("held"),
    initialPageParam: null as number | null,
    queryFn: ({ pageParam, signal }) => apiFetch<HeldNotes>(`${BASE}/held${buildQuery({ before_id: pageParam })}`, { signal }),
    getNextPageParam: (last) => last.next_before_id ?? undefined,
  });
}
