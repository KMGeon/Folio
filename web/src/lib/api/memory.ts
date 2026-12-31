"use client";

import { keepPreviousData, useInfiniteQuery, useQuery } from "@tanstack/react-query";

import { ApiError, apiFetch, buildQuery, json, pathSegment } from "./client";
import type { components, paths } from "./memory-schema.gen";
import type { ServerSchemas } from "./schemas";

/**
 * The memory API (docs/CONTRACTS.md §3, §4). The server mounts the memory service at
 * `/memory` and forwards `/memory/<path>` to memory `/<path>` unchanged, after checking the
 * session cookie. Memory's own read/write routes live under `/api/memory`.
 */
const BASE = "/memory/api/memory";

// ---------- shapes ----------
//
// Paths, query parameters and request bodies come from memory's OpenAPI document
// (`memory-schema.gen.ts`, made by `make api-types`). Most of memory's routes declare no
// response models yet, so the answer shapes below are still written by hand from its routes; the
// screen tests check them against what each route returns.

type MemorySchemas = components["schemas"];
type QueryOf<P extends keyof paths> = paths[P] extends { get: { parameters: { query?: infer Q } } } ? NonNullable<Q> : never;

type EpisodesQuery = QueryOf<"/api/memory/episodes">;
/** `event` left on purpose by a person or agent, `note` drawn from a conversation, `legacy` brought in from another memory server. */
export type EpisodeKind = NonNullable<EpisodesQuery["kind"]>;
/** In filter order. The `Record` in the labels keeps it complete. */
export const EPISODE_KINDS = ["note", "event", "legacy"] as const satisfies readonly EpisodeKind[];

/** A kind from the address bar or a select, or undefined when it is not one memory knows. */
export function episodeKindFrom(value: string | null | undefined): EpisodeKind | undefined {
  return EPISODE_KINDS.find((k) => k === value);
}

export interface Episode {
  id: number;
  profile: string;
  kind: EpisodeKind | string;
  body: string;
  repo: string | null;
  agent: string | null;
  source: string | null;
  created_at: string;
}

export interface EpisodeDetail extends Episode {
  redacted: boolean;
}

export interface EpisodesPage {
  episodes: Episode[];
  /** Pass as `before_id` for the next, older page; null when there is none. */
  next_before_id: number | null;
}

export type EpisodeFilter = { [K in "profile" | "kind" | "q"]?: NonNullable<EpisodesQuery[K]> };

export interface MemoryStats {
  episodes: number;
  pages: number;
  by_profile: Record<string, number>;
  by_kind: Record<string, number>;
  pending_cards: number;
  last_dream_at: string | null;
  /** When the last review of existing pages started. */
  last_review_at: string | null;
  /** Pages changed or never looked at, waiting for a review. */
  pages_to_review: number;
  /** Notes the dream put on hold. */
  held_notes: number;
  /** Held notes the dream no longer rereads (held three times). */
  closed_held_notes: number;
  /** Notes that extraction made in the last 7 days but did not keep. */
  skipped_notes_7d: number;
  /** Background jobs that ended as failed. */
  failed_jobs: number;
  /** Dream runs still marked running after the job lease time has passed. */
  stale_dream_runs: number;
}

export interface ProfileInfo {
  name: string;
  episodes: number;
  pages: number;
}

export type AskBody = MemorySchemas["AskIn"];
/** The longest question memory takes (`QUESTION_MAX` in its ask/schemas.py). */
export const QUESTION_MAX = 500;

/** A memory an answer rests on, or a topic near a question that has no answer. */
export interface AskSource {
  /** `page:12` or `episode:345`. */
  id: string;
  source_type: "page" | "episode" | string;
  source_id: number;
  /** `type/slug` for a page. */
  page: string | null;
  /** A page's title; a note has none. */
  title: string | null;
  profile: string | null;
  date: string | null;
  /** The words found, at most 300 characters and then `…`. */
  text: string;
}

export interface Answer {
  /** The one profile (and the shared pages) that was searched. */
  profile: string;
  found: boolean;
  /** One sentence; empty when not found. */
  answer: string;
  detail: string;
  /** Three at most, never empty when found: memory drops an answer whose sources it did not hand to the model. */
  sources: AskSource[];
  /** Only when not found: pages about the same thing, two at most. */
  near: AskSource[];
}

export interface PageSummary {
  id: number;
  profile: string | null;
  type: string;
  slug: string;
  repo: string | null;
  title: string;
  summary: string;
  status: string;
  version: number;
  /** Pinned pages are never changed by the dream or by cards. */
  pinned: boolean;
  updated_at: string;
}

export interface Page extends PageSummary {
  current: string;
  merged_into: number | null;
  created_at: string;
}

export interface PageVersion {
  version: number;
  change: string;
  created_at: string;
}

export interface PageEvidence {
  id: number;
  kind: string;
  body: string;
  at: string;
}

export interface PageDetail {
  page: Page;
  history: PageVersion[];
  evidence: PageEvidence[];
}

export interface PageHistoryEntry extends PageVersion {
  previous_current: string | null;
  fact_changed_at: string | null;
  run_id: string | null;
  card_id: string | null;
}

export interface PageHistory {
  page: Page;
  history: PageHistoryEntry[];
}

export type PageFilter = { [K in "profile" | "type" | "status"]?: NonNullable<QueryOf<"/api/memory/pages">[K]> };

/**
 * One brief: `shared` goes to every agent, any other scope only to the agent of that name. An agent's
 * session starts with `shared` + its own scope. The dream keeps `shared` (the user may edit it too); each
 * agent edits its own scope (and the dream applies its proposals there without approval).
 */
export interface BriefScope {
  scope: string;
  body: string;
  version: number;
  approved_at: string | null;
  /** Who wrote the latest version: "person", "dream", or the agent's name. null before the first. */
  edited_by: string | null;
  /** Characters this scope holds: fewer for the profile than for an agent's scope. An older memory server sends none. */
  limit?: number;
}
export interface Briefs {
  /** The most any scope holds. */
  limit: number;
  scopes: BriefScope[];
}
export const SHARED_SCOPE = "shared";
/** How a brief scope is named on screen. */
export const briefTitle = (scope: string) => (scope === SHARED_SCOPE ? "공용 · 모든 에이전트" : `${scope} 전용`);
/** Characters one scope holds (the memory server checks it too): its own limit, or the common one from an older server. */
export const briefLimit = (briefs?: Pick<Briefs, "limit">, scope?: Pick<BriefScope, "limit">) =>
  scope?.limit || briefs?.limit || 6000;

export type CardKind = "brief_edit" | "page_split" | "page_merge";
export type CardStatus = "pending" | "applied" | "rejected" | "stale" | "invalid";

export interface Card {
  id: string;
  profile: string | null;
  run_id: string | null;
  kind: CardKind | string;
  title: string;
  reason: string;
  payload: Record<string, unknown>;
  base_version: number | null;
  status: CardStatus | string;
  created_at: string;
  decided_at: string | null;
}

/** AI calls of the last days with what they cost, and the memory engine's job queue (`GET /api/usage`). */
export type Usage = ServerSchemas["Usage"];
/** AI calls of one day, provider, model and purpose. */
export type UsageRow = ServerSchemas["UsageRow"];
/** What each agent did with the memory (`GET /api/usage/agents`). */
export type AgentsUsage = ServerSchemas["AgentsUsage"];
export type AgentUsage = ServerSchemas["AgentUsage"];

/** One line of a standup: the sentence, short evidence labels ("PR #31", an agent) and the notes it came from. */
export type StandupItem = MemorySchemas["StandupItem"];
export type StandupBody = MemorySchemas["StandupIn"];
export const STANDUP_SECTIONS = ["yesterday", "today", "blockers"] as const;
export type StandupSection = (typeof STANDUP_SECTIONS)[number];

export interface Standup {
  day: string;
  yesterday: StandupItem[];
  today: StandupItem[];
  blockers: StandupItem[];
  /** How many notes the AI read (yesterday's and today's so far). */
  episodes_read: number;
  model: string | null;
  generated_at: string;
  /** Set once a person changed it by hand. */
  edited_at: string | null;
}

export interface StandupAnswer {
  day: string;
  standup: Standup | null;
}

/** `today` in hours, the others in days; `all` in months once it is longer than two months. */
export type TrendSpan = NonNullable<QueryOf<"/api/memory/trend">["span"]>;

/** Memories saved (by agent) and searches made over a span, one number per bucket, oldest first. */
export interface Trend {
  span: TrendSpan;
  unit: "hour" | "day" | "month";
  timezone: string;
  /** "09", "2026-12-24" or "2026-12", empty ones included. */
  buckets: string[];
  agents: { agent: string; counts: number[]; total: number }[];
  total: number;
  searches: number[];
  searches_total: number;
}

/** What was done on one day, or in one week, as the AI wrote it down from the conversations (docs/CONTRACTS.md "한 일"). */
export type WorklogDay = MemorySchemas["WorklogDay"];
export type WorklogWeek = MemorySchemas["WorklogWeek"];
export type WorkEntry = MemorySchemas["WorkEntry"];
/** Something left to do or decided, with the work it came from. */
export type WorkPoint = MemorySchemas["WorkPoint"];

// ---------- keys ----------

export const memoryKeys = {
  all: ["memory"] as const,
  episodes: (f: EpisodeFilter) => ["memory", "episodes", f] as const,
  episode: (id: number) => ["memory", "episode", id] as const,
  ask: (question: string, profile?: string) => ["memory", "ask", profile ?? null, question] as const,
  askSuggestions: (profile?: string) => ["memory", "ask-suggestions", profile ?? null] as const,
  stats: ["memory", "stats"] as const,
  profiles: ["memory", "profiles"] as const,
  pages: (f: PageFilter) => ["memory", "pages", f] as const,
  page: (type: string, slug: string) => ["memory", "page", type, slug] as const,
  pageHistory: (id: number) => ["memory", "page-history", id] as const,
  briefs: ["memory", "briefs"] as const,
  cards: (status: string) => ["memory", "cards", status] as const,
  standup: (day: string) => ["memory", "standup", day] as const,
  trend: (span: TrendSpan, profile?: string) => ["memory", "trend", span, profile ?? null] as const,
  worklogDay: (day: string | null, profile?: string) => ["memory", "worklog", "day", day, profile ?? null] as const,
  worklogWeek: (day: string | null, profile?: string) => ["memory", "worklog", "week", day, profile ?? null] as const,
};

// ---------- reads ----------

export const EPISODE_PAGE_SIZE = 50;

/** Newest first, 50 at a time; `fetchNextPage` asks for the ones before the oldest shown. */
export function useEpisodes(filter: EpisodeFilter) {
  return useInfiniteQuery({
    queryKey: memoryKeys.episodes(filter),
    initialPageParam: null as number | null,
    queryFn: ({ pageParam, signal }) =>
      apiFetch<EpisodesPage>(
        `${BASE}/episodes${buildQuery({ ...filter, before_id: pageParam, limit: EPISODE_PAGE_SIZE })}`,
        { signal },
      ),
    getNextPageParam: (last) => last.next_before_id ?? undefined,
    placeholderData: keepPreviousData,
  });
}

export function useEpisode(id: number | null) {
  return useQuery({
    queryKey: memoryKeys.episode(id ?? 0),
    queryFn: ({ signal }) => apiFetch<EpisodeDetail>(`${BASE}/episodes/${id}`, { signal }),
    enabled: id != null,
  });
}

/**
 * Asks the memories one question. Every ask is a paid AI call, so an answer is kept for the visit:
 * going back to it does not ask again. `refetch` does, and so does a write that refreshes `memoryKeys.all`.
 */
export function useAsk(question: string | undefined, profile?: string) {
  return useQuery({
    queryKey: memoryKeys.ask(question ?? "", profile),
    queryFn: ({ signal }) => {
      const body: AskBody = { question: question ?? "", profile };
      return apiFetch<Answer>(`${BASE}/ask`, { ...json("POST", body), signal });
    },
    enabled: !!question,
    staleTime: Infinity,
    gcTime: 30 * 60_000,
    retry: false,
  });
}

/** Questions the memories can answer now, four at most; none when no AI is set up or it failed. */
export function useAskSuggestions(profile?: string) {
  return useQuery({
    queryKey: memoryKeys.askSuggestions(profile),
    queryFn: ({ signal }) => apiFetch<{ profile: string; questions: string[] }>(`${BASE}/ask/suggestions${buildQuery({ profile })}`, { signal }),
    select: (d) => d.questions,
    staleTime: 10 * 60_000,
    retry: false,
  });
}

export function useMemoryStats(enabled = true) {
  return useQuery({
    queryKey: memoryKeys.stats,
    queryFn: ({ signal }) => apiFetch<MemoryStats>(`${BASE}/stats`, { signal }),
    enabled,
  });
}

export function useProfiles() {
  return useQuery({
    queryKey: memoryKeys.profiles,
    queryFn: ({ signal }) => apiFetch<{ profiles: ProfileInfo[] }>(`${BASE}/profiles`, { signal }),
    select: (d) => d.profiles,
    staleTime: 5 * 60_000,
  });
}

export function usePages(filter: PageFilter) {
  return useQuery({
    queryKey: memoryKeys.pages(filter),
    queryFn: ({ signal }) =>
      apiFetch<{ profile: string; pages: PageSummary[] }>(`${BASE}/pages${buildQuery({ ...filter })}`, { signal }),
    placeholderData: keepPreviousData,
  });
}

export function usePage(type: string, slug: string, profile?: string) {
  return useQuery({
    queryKey: [...memoryKeys.page(type, slug), profile ?? null],
    queryFn: ({ signal }) =>
      apiFetch<PageDetail>(`${BASE}/pages/${pathSegment(type)}/${pathSegment(slug)}${buildQuery({ profile })}`, {
        signal,
      }),
  });
}

export function usePageHistory(id: number | null) {
  return useQuery({
    queryKey: memoryKeys.pageHistory(id ?? 0),
    queryFn: ({ signal }) => apiFetch<PageHistory>(`${BASE}/pages/${id}/history`, { signal }),
    enabled: id != null,
  });
}

export function useBriefs() {
  return useQuery({
    queryKey: memoryKeys.briefs,
    queryFn: ({ signal }) => apiFetch<Briefs>(`${BASE}/briefs`, { signal }),
  });
}

export function useCards(status: CardStatus = "pending", enabled = true) {
  return useQuery({
    queryKey: memoryKeys.cards(status),
    queryFn: ({ signal }) => apiFetch<{ cards: Card[] }>(`${BASE}/cards${buildQuery({ status })}`, { signal }),
    select: (d) => d.cards,
    enabled,
  });
}

/** The standup of one day (Seoul time), or `standup: null` when none was written yet. */
export function useStandup(day: string) {
  return useQuery({
    queryKey: memoryKeys.standup(day),
    queryFn: ({ signal }) => apiFetch<StandupAnswer>(`${BASE}/standup${buildQuery({ day })}`, { signal }),
  });
}

export function useTrend(span: TrendSpan, profile?: string) {
  return useQuery({
    queryKey: memoryKeys.trend(span, profile),
    queryFn: ({ signal }) => apiFetch<Trend>(`${BASE}/trend${buildQuery({ span, profile })}`, { signal }),
    // The old picture stays up while the next span loads; it names its own buckets.
    placeholderData: keepPreviousData,
    refetchInterval: 5 * 60_000,
  });
}

/** How often a day or a week that is being made is read again. It rests while the tab is hidden. */
const MAKING_POLL_MS = 3000;

/** One day's work; null is today, by the server's clock (a day turns at four in the morning). */
export function useWorklogDay(day: string | null, profile?: string, enabled = true) {
  return useQuery({
    queryKey: memoryKeys.worklogDay(day, profile),
    queryFn: ({ signal }) => apiFetch<WorklogDay>(`${BASE}/worklog${buildQuery({ day, profile })}`, { signal }),
    enabled,
    // The server may have made it while another screen was open.
    staleTime: 0,
    // Today grows, and turns into another day at four in the morning, while the browser tab is left open.
    refetchOnWindowFocus: day === null,
    refetchInterval: (query) => (query.state.data?.state.making ? MAKING_POLL_MS : false),
  });
}

/** The week that holds `day`, from its Monday; null is this week. */
export function useWorklogWeek(day: string | null, profile?: string, enabled = true) {
  return useQuery({
    queryKey: memoryKeys.worklogWeek(day, profile),
    queryFn: ({ signal }) => apiFetch<WorklogWeek>(`${BASE}/worklog/week${buildQuery({ day, profile })}`, { signal }),
    enabled,
    staleTime: 0,
    refetchOnWindowFocus: day === null,
    refetchInterval: (query) => (query.state.data?.making ? MAKING_POLL_MS : false),
  });
}

export function useUsage(days: number) {
  return useQuery({
    queryKey: ["usage", days],
    queryFn: ({ signal }) => apiFetch<Usage>(`/api/usage${buildQuery({ days })}`, { signal }),
  });
}

export function useUsageAgents(days: number) {
  return useQuery({
    queryKey: ["usage", "agents", days],
    queryFn: ({ signal }) => apiFetch<AgentsUsage>(`/api/usage/agents${buildQuery({ days })}`, { signal }),
  });
}

// ---------- writes ----------

/** `version` is the one the edit started from: the dream may have written a newer one meanwhile, and that one stays. */
export async function saveBrief(scope: string, body: string, version: number) {
  const request: MemorySchemas["BriefIn"] = { scope, body, base_version: version };
  const saved = await apiFetch<{ status: string; brief_version?: number }>(`${BASE}/brief`, json("PUT", request));
  if (saved.status === "stale") {
    throw new ApiError(409, "고치는 사이에 이 칸이 바뀌어 저장하지 않았습니다. 쓴 글을 복사해 두고, 취소한 뒤 새 내용에 다시 고쳐 주세요.");
  }
  return saved;
}

export function setPagePinned(id: number, pinned: boolean) {
  return apiFetch<{ id: number; pinned: boolean }>(`${BASE}/pages/${id}/${pinned ? "pin" : "unpin"}`, { method: "POST" });
}

export function decideCard(id: string, decision: "approve" | "reject") {
  return apiFetch<{ status: string }>(`${BASE}/cards/${pathSegment(id)}/${decision}`, { method: "POST" });
}

/** Asks the AI to write the day's standup again from yesterday's and today's notes (replaces the old one). */
export function generateStandup(day: string) {
  return apiFetch<StandupAnswer>(`${BASE}/standup/generate${buildQuery({ day })}`, { method: "POST" });
}

export function saveStandup(day: string, body: StandupBody) {
  return apiFetch<StandupAnswer>(`${BASE}/standup${buildQuery({ day })}`, json("PUT", body));
}

/** Asks the server to make a day. It answers at once with the day as it stands; reading it again tells when it is done. */
export function makeWorklog(day: string, profile?: string) {
  return apiFetch<WorklogDay>(`${BASE}/worklog/generate${buildQuery({ day, profile })}`, { method: "POST" });
}
