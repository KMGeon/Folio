"use client";

import type { ReactNode } from "react";

import { PageHeader } from "@/components/app/page-header";
import { useDreamOverview, type DreamOverview } from "@/lib/api/dream";
import { useMemoryStats } from "@/lib/api/memory";
import { formatNumber, formatRelative } from "@/lib/format";
import { cn } from "@/lib/utils";

import { BigChanges } from "./big-changes";
import { BriefChanges } from "./brief-changes";
import { EditedPages } from "./edited-pages";
import { HeldNotes } from "./held-notes";

export const DREAM_TABS = ["pages", "cards", "briefs", "held"] as const;
export type DreamTab = (typeof DREAM_TABS)[number];

const LISTS: Record<DreamTab, { label: string; List: () => ReactNode }> = {
  pages: { label: "고친 페이지", List: EditedPages },
  cards: { label: "큰 변경", List: BigChanges },
  briefs: { label: "브리프", List: BriefChanges },
  held: { label: "못 넣은 노트", List: HeldNotes },
};

/**
 * 드림: what the dream changed by itself. Four numbers on top are the switch for the list under them:
 * pages it edited, pages it merged, split or renamed, brief lines, and notes it could not place.
 * Reading only, except for a card that waits for an answer (automatic applying is off on this server).
 */
export function DreamView({ tab, onTab }: { tab: DreamTab; onTab: (tab: DreamTab) => void }) {
  const today = useDreamOverview().data;
  const stats = useMemoryStats().data;
  const waiting = stats?.pending_cards ?? 0;
  const { label, List } = LISTS[tab];
  const tile = (key: DreamTab) => ({ isOn: tab === key, onPick: () => onTab(key) });

  return (
    <>
      <PageHeader
        title="드림"
        description={
          stats ? `마지막 드림 ${stats.last_dream_at ? formatRelative(stats.last_dream_at) : "아직 없음"}. 새 노트가 쌓이면 스스로 다시 돕니다.` : "\u00a0"
        }
      />
      <div role="tablist" aria-label="무엇을 볼까" className="mb-3 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Tile
          {...tile("pages")}
          label="오늘 고친 페이지"
          value={today?.pages.changed}
          unit="장"
          note={today?.pages.edits ? `새 페이지 ${formatNumber(today.pages.created)} · 모두 ${formatNumber(today.pages.edits)}번 고침` : "새 노트로 고친 것"}
        />
        <Tile
          {...tile("cards")}
          label="오늘 큰 변경"
          value={today?.cards}
          unit="건"
          note={waiting ? <span className="text-caution">기다리는 카드 {formatNumber(waiting)}</span> : "합치기 · 나누기 · 이름 바꾸기"}
        />
        <Tile {...tile("briefs")} label="오늘 브리프" value={today?.briefs.edits} unit="번" note={today ? briefNote(today.briefs) : null} />
        <Tile
          {...tile("held")}
          label="못 넣은 노트"
          value={today && today.held.waiting + today.held.closed}
          unit="개"
          note={today?.held.closed ? `다시 읽음 ${formatNumber(today.held.waiting)} · 그만 읽음 ${formatNumber(today.held.closed)}` : "까닭과 다시 읽는 때"}
        />
      </div>
      <div role="tabpanel" aria-label={label}>
        <List />
      </div>
    </>
  );
}

function briefNote({ added, changed, removed }: DreamOverview["briefs"]): string {
  const parts = [
    [added, "더함"],
    [changed, "고침"],
    [removed, "뺌"],
  ] as const;
  return parts.flatMap(([n, what]) => (n ? [`${formatNumber(n)}줄 ${what}`] : [])).join(" · ") || "나 프로필 · 에이전트 칸";
}

/** One number that opens its list. Undefined: not known yet. */
function Tile({ isOn, onPick, label, value, unit, note }: { isOn: boolean; onPick: () => void; label: string; value?: number; unit: string; note: ReactNode }) {
  return (
    <button
      type="button"
      role="tab"
      aria-selected={isOn}
      onClick={onPick}
      className={cn(
        "min-w-0 cursor-pointer rounded-lg border bg-surface px-4 py-3 text-left outline-none transition-colors focus-visible:ring-2 focus-visible:ring-fg",
        isOn ? "border-brand" : "border-line hover:border-line-strong",
      )}
    >
      <span className="block truncate text-[13px] text-fg-muted">{label}</span>
      <span className="mt-1 block font-pixel text-2xl leading-8 font-bold tabular-nums">
        {formatNumber(value)}
        <span className="ml-1 font-sans text-[13px] font-medium text-fg-muted">{unit}</span>
      </span>
      {/* The line is kept while the note loads, so nothing jumps. */}
      <span className="block min-h-[18px] truncate text-[12px] text-fg-muted">{note}</span>
    </button>
  );
}
