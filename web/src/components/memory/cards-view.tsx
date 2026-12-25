"use client";

import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { SegmentedControl, SegmentedControlItem } from "@astryxdesign/core/SegmentedControl";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, ChevronRight, X } from "lucide-react";
import { useId, useState } from "react";

import { notify } from "@/components/app/notify";
import { PageHeader } from "@/components/app/page-header";
import { EmptyState, ErrorState, LoadingState, errorMessage } from "@/components/app/states";
import { decideCard, memoryKeys, useCards, useMemoryStats, type Card, type CardStatus } from "@/lib/api/memory";
import { formatDateTime, formatRelative } from "@/lib/format";
import { cn } from "@/lib/utils";

import { cardKindLabel, cardStatusLabel, profileLabel } from "./labels";

const TABS: CardStatus[] = ["applied", "pending", "invalid", "stale", "rejected"];

/**
 * 드림: the memory dream reads new notes and keeps topic pages current by itself. The
 * bigger changes (rewrite a brief, split or merge pages) are cards that the server applies
 * right after the dream, like mem0; this lists them. Pending ones (server setting off, or a
 * passing error) can still be approved or rejected (`GET /memory/api/memory/cards`, `POST /memory/api/memory/cards/{id}/approve|reject`).
 */
export function CardsView() {
  const [status, setStatus] = useState<CardStatus>("applied");
  const cards = useCards(status);
  const stats = useMemoryStats();

  return (
    <>
      <PageHeader
        title="드림"
        description={
          <>
            드림이 새 메모로 페이지를 고치고, 합치기·나누기 같은 큰 변경도 바로 반영합니다. 고정한 페이지는 건드리지 않습니다.
            {stats.data ? ` 마지막 드림: ${stats.data.last_dream_at ? formatRelative(stats.data.last_dream_at) : "아직 없음"}.` : ""}
          </>
        }
      />
      <div className="mb-3">
        <SegmentedControl label="카드 상태" size="sm" value={status} onChange={(v) => setStatus(v as CardStatus)}>
          {TABS.map((s) => (
            <SegmentedControlItem key={s} value={s} label={cardStatusLabel(s)} />
          ))}
        </SegmentedControl>
      </div>
      {cards.isPending ? (
        <LoadingState />
      ) : cards.isError ? (
        <ErrorState error={cards.error} onRetry={() => void cards.refetch()} />
      ) : cards.data.length === 0 ? (
        <EmptyState
          title={`${cardStatusLabel(status)} 카드가 없습니다`}
          description={status === "applied" ? "드림이 큰 변경을 반영하면 여기에 나옵니다." : undefined}
        />
      ) : (
        <ul aria-label="카드" className="divide-y divide-line overflow-hidden rounded-lg border border-line bg-surface">
          {cards.data.map((c) => (
            <CardItem key={c.id} card={c} />
          ))}
        </ul>
      )}
    </>
  );
}

/** One 40px line; the change itself opens under it. A card that waits for a decision starts open. */
function CardItem({ card }: { card: Card }) {
  const queryClient = useQueryClient();
  const decide = useMutation({
    mutationFn: (decision: "approve" | "reject") => decideCard(card.id, decision),
    onSuccess: async (result, decision) => {
      if (result?.status === "stale") notify.error("페이지가 그 사이 바뀌어 이 카드는 지난 제안이 되었습니다");
      else notify.success(decision === "approve" ? "승인했습니다" : "거절했습니다");
      await queryClient.invalidateQueries({ queryKey: memoryKeys.all });
    },
  });
  const pending = card.status === "pending";
  const [open, setOpen] = useState(pending);
  const bodyId = useId();

  return (
    <li>
      <h2>
        <button
          type="button"
          aria-expanded={open}
          aria-controls={bodyId}
          onClick={() => setOpen(!open)}
          className="flex min-h-10 w-full flex-wrap items-center gap-x-2.5 gap-y-1 px-3 py-1.5 text-left outline-none transition-colors hover:bg-raised/60 focus-visible:ring-2 focus-visible:ring-fg focus-visible:ring-inset"
        >
          <ChevronRight aria-hidden className={cn("size-4 shrink-0 text-fg-faint transition-transform", open && "rotate-90")} />
          <Badge label={cardKindLabel(card.kind)} variant="info" />
          <span className="min-w-0 truncate text-sm font-semibold">{card.title}</span>
          {card.reason && !open ? <span className="hidden min-w-0 flex-1 truncate text-[13px] text-fg-muted md:block">{card.reason}</span> : null}
          <span className="ml-auto flex shrink-0 items-center gap-3 text-[12px] text-fg-muted">
            {profileLabel(card.profile)}
            <span className="tabular-nums">{formatDateTime(card.created_at)}</span>
          </span>
        </button>
      </h2>
      <div id={bodyId} hidden={!open} className="px-4 pb-4 md:pl-9">
        <div className="flex flex-col gap-3">
          {card.reason ? <p className="text-sm text-fg-muted">{card.reason}</p> : null}
          <Proposal card={card} />
          {decide.isError ? (
            <p role="alert" className="text-sm text-danger">
              {errorMessage(decide.error)}
            </p>
          ) : null}
          {pending ? (
            <div className="flex gap-2">
              <Button
                variant="primary"
                size="sm"
                label="승인"
                icon={<Check aria-hidden />}
                isDisabled={decide.isPending}
                onClick={() => decide.mutate("approve")}
              />
              <Button
                size="sm"
                label="거절"
                icon={<X aria-hidden />}
                isDisabled={decide.isPending}
                onClick={() => decide.mutate("reject")}
              />
            </div>
          ) : null}
        </div>
      </div>
    </li>
  );
}

const text = (v: unknown): string | null => (typeof v === "string" && v ? v : null);
const pageName = (v: unknown): string | null =>
  text(v) ??
  (v && typeof v === "object" && "slug" in v ? [text((v as Record<string, unknown>).type), text((v as Record<string, unknown>).slug)].filter(Boolean).join("/") : null);

/** What the card would change, in words where the shape is known; the raw payload under "자세히". */
function Proposal({ card }: { card: Card }) {
  const p = card.payload ?? {};
  let lead: string | null = null;
  let body: string | null = null;
  if (card.kind === "brief_edit") {
    const scope = text(p.scope);
    const evidence = Array.isArray(p.evidence_episode_ids) ? p.evidence_episode_ids.length : 0;
    lead = `${scope === "shared" ? "공용 브리프" : scope ? `${scope} 브리프` : "브리프"}를 이렇게 바꿉니다${evidence ? ` (근거 노트 ${evidence}개)` : ""}`;
    body = text(p.body);
  } else if (card.kind === "page_split") {
    const parts = Array.isArray(p.new_pages) ? (p.new_pages as unknown[]).map(pageName).filter(Boolean) : [];
    lead = `${pageName(p.page) ?? "페이지"}를 ${parts.length}개로 나눕니다${parts.length ? `: ${parts.join(", ")}` : ""}`;
  } else if (card.kind === "page_merge") {
    lead = `${pageName(p.source) ?? "페이지"}를 ${pageName(p.target) ?? "다른 페이지"}에 합칩니다`;
    body = text(p.merged_current);
  }
  return (
    <div className="flex flex-col gap-1.5">
      {lead ? <p className="text-sm">{lead}</p> : null}
      {body ? (
        <p className="max-h-60 overflow-y-auto rounded-md bg-raised p-3 text-[13px] whitespace-pre-wrap break-words">{body}</p>
      ) : null}
      <details>
        <summary className="cursor-pointer text-[13px] text-fg-muted">자세히</summary>
        <pre className="mt-1 max-h-72 overflow-auto rounded-md bg-raised p-3 text-[12px]">{JSON.stringify(p, null, 2)}</pre>
      </details>
    </div>
  );
}
