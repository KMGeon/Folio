"use client";

import { useQuery } from "@tanstack/react-query";

import { ApiError, apiFetch, pathSegment } from "./client";
import type { ServerSchemas } from "./schemas";

/** Every kind of writing the library keeps, in shelf order. */
export type LibraryKind = ServerSchemas["LibraryDocOut"]["kind"];
export const LIBRARY_KINDS = ["skill", "guide", "note", "book", "principle"] as const satisfies readonly LibraryKind[];

export const KIND_LABELS: Record<LibraryKind, string> = {
  skill: "스킬",
  guide: "지침",
  note: "메모",
  book: "책",
  principle: "원칙",
};

/** Where the reading of a book stands, in the order a book moves through them. */
export type ReadingStatus = NonNullable<ServerSchemas["LibraryDocOut"]["reading_status"]>;
export const READING_STATUSES = ["todo", "reading", "done"] as const satisfies readonly ReadingStatus[];

export const READING_LABELS: Record<ReadingStatus, string> = {
  todo: "읽을 책",
  reading: "읽는 중",
  done: "다 읽음",
};

export interface LibraryFile {
  name: string;
  body: string;
}

/**
 * What the editor sends; the server cleans tags and refuses secrets. The fields
 * after `files` belong to one kind each and the server blanks them for the others.
 */
export interface LibraryDocInput {
  title: string;
  kind: LibraryKind;
  summary: string;
  tags: string[];
  files: LibraryFile[];
  /** 책: who wrote it. */
  author?: string;
  /** 책: where the reading stands. */
  reading_status?: ReadingStatus | null;
  /** 책: the day it was finished (`YYYY-MM-DD`); kept only for 다 읽음. */
  finished_on?: string | null;
  /** 원칙: the book it came from (a 책 of the same account). */
  source_id?: string | null;
  /** 원칙: where in the book, or where else, it came from. */
  source_note?: string;
}

/** One doc as the server gives it back. */
export type LibraryDoc = ServerSchemas["LibraryDocOut"];

/** How many docs each shelf holds. Every kind is present, zero included. */
export type LibraryCounts = ServerSchemas["LibraryCounts"];

const BASE = "/api/library";
/** Every library key starts with this one, so a refresh after a save or a delete reaches them all. */
export const libraryQueryKey = ["library"] as const;
/** Docs sit under "doc", so no id that comes from an address can land on another key. */
export const libraryDocKey = (id: string) => ["library", "doc", id] as const;
export const libraryCountsKey = ["library", "counts"] as const;

/**
 * Doc ids are UUIDs. Anything else that comes from an address (`/skills/counts`) is no doc,
 * and the server is not asked: `/api/library/counts` is where the shelf counts live.
 */
const DOC_ID = /^[0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12}$/i;

/** Every doc of every shelf, bodies included (a personal library is small). `enabled` false reads nothing. */
export function useLibraryDocs(enabled = true) {
  return useQuery({ queryKey: libraryQueryKey, queryFn: () => apiFetch<LibraryDoc[]>(BASE), enabled });
}

export function useLibraryDoc(id: string) {
  return useQuery({
    queryKey: libraryDocKey(id),
    queryFn: () =>
      DOC_ID.test(id)
        ? apiFetch<LibraryDoc>(`${BASE}/${pathSegment(id)}`)
        : Promise.reject(new ApiError(404, "글을 찾을 수 없습니다")),
  });
}

/** The numbers beside the shelves in the side menu: one small request, no doc bodies. */
export function useLibraryCounts() {
  return useQuery({
    queryKey: libraryCountsKey,
    queryFn: ({ signal }) => apiFetch<LibraryCounts>(`${BASE}/counts`, { signal }),
  });
}

export function createLibraryDoc(body: LibraryDocInput): Promise<LibraryDoc> {
  return apiFetch<LibraryDoc>(BASE, { method: "POST", body: JSON.stringify(body) });
}

export function updateLibraryDoc(id: string, body: LibraryDocInput): Promise<LibraryDoc> {
  return apiFetch<LibraryDoc>(`${BASE}/${pathSegment(id)}`, {
    method: "PUT",
    body: JSON.stringify(body),
  });
}

export function deleteLibraryDoc(id: string): Promise<void> {
  return apiFetch<void>(`${BASE}/${pathSegment(id)}`, { method: "DELETE" });
}
