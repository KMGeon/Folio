import type { AiAnswer, AiProvider, AiSettings, ProviderId } from "@/lib/api/ai";
import type { UsageRow } from "@/lib/api/memory";

import { hasKey, inOrder, refuses } from "./ai-parts";

/** The work AI does here, in the order a talk goes through it. `purposes`: what `GET /api/usage` calls it. */
export const WORKS = [
  { id: "extract", name: "노트 뽑기", about: "대화에서 남길 사실을 고르고, 하루의 한 일을 정리합니다", purposes: ["extract", "worklog", "standup", "answer"] },
  { id: "dream", name: "페이지 정리", about: "드림이 노트를 주제별 페이지로 묶습니다", purposes: ["dream"] },
  { id: "embed", name: "검색", about: "물음과 뜻이 비슷한 기억을 찾습니다", purposes: ["embed", "recall_embed"] },
  { id: "rerank", name: "순위 매기기", about: "찾은 기억을 알맞은 차례로 놓습니다", purposes: ["rerank"] },
] as const;
export type Work = (typeof WORKS)[number];
export type WorkId = Work["id"];
/** Work whose model a person picks. Ranking has none: it is on when a company that can do it has a key. */
export type PickedWork = Exclude<WorkId, "rerank">;

type Model = { provider: ProviderId; model: string };

/** The model that does this work now; null when nothing does. */
export function modelOf(ai: AiSettings, work: WorkId): Model | null {
  if (work === "embed" || work === "rerank") return ai[work];
  if (!ai.llm) return null;
  return work === "extract"
    ? { provider: ai.llm.provider, model: ai.llm.extract_model }
    : { provider: ai.llm.dream_provider, model: ai.llm.dream_model };
}

export type WorkState = "on" | "indexing" | "stopped" | "off" | "unused";
export type WorkRow = Work & { company: AiProvider | null; model: string | null; state: WorkState; calls: number | null };

const sum = (usage: UsageRow[] | undefined, mine: (r: UsageRow) => boolean) =>
  usage ? usage.reduce((n, r) => n + (mine(r) ? r.calls : 0), 0) : null;

/** `usage`: the calls of the last days; left out while they are not known. */
export function workRows(ai: AiSettings, usage?: UsageRow[]): WorkRow[] {
  return WORKS.map((work) => {
    const now = modelOf(ai, work.id);
    const company = ai.providers.find((p) => p.id === now?.provider) ?? null;
    const state: WorkState = !now
      ? work.id === "rerank"
        ? "unused"
        : "off"
      : !hasKey(ai, now.provider) || (company && refuses(company))
        ? "stopped"
        : work.id === "embed" && ai.switching
          ? "indexing"
          : "on";
    return {
      ...work,
      company,
      model: now?.model ?? null,
      state,
      calls: sum(usage, (r) => (work.purposes as readonly string[]).includes(r.purpose)),
    };
  });
}

/** What the company last said; until it has said anything, whether the key is in use. */
export type KeyState = AiAnswer | "used" | "idle" | "none" | "broken";
export type KeyRow = {
  provider: AiProvider;
  /** What the key is used for now. */
  works: string[];
  /** What it could be used for. */
  could: string[];
  state: KeyState;
  calls: number | null;
};

/** One row a company, those in use first. */
export function keyRows(ai: AiSettings, usage?: UsageRow[]): KeyRow[] {
  const rows = inOrder(ai.providers).map((provider): KeyRow => {
    const works: string[] = WORKS.filter((w) => modelOf(ai, w.id)?.provider === provider.id).map((w) => w.name);
    if (ai.switching?.provider === provider.id) works.push("새 색인");
    return {
      provider,
      works,
      could: [provider.llm && "정리", provider.embed && "검색", provider.rerank && "순위"].filter((w) => w !== false),
      state: !provider.key ? "none" : provider.key.broken ? "broken" : (provider.status?.state ?? (works.length ? "used" : "idle")),
      calls: sum(usage, (r) => r.provider === provider.id),
    };
  });
  return [...rows.filter((r) => r.works.length), ...rows.filter((r) => !r.works.length)];
}
