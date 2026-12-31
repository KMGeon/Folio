"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, X } from "lucide-react";

import { notify } from "@/components/app/notify";
import { ErrorState, errorMessage } from "@/components/app/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { decideCard, memoryKeys, useCards, type Card } from "@/lib/api/memory";
import { formatDateTime, formatNumber } from "@/lib/format";

import { cardKindLabel, profileLabel } from "../labels";
import { Rows } from "./day-list";

/**
 * Cards that wait for an answer: the server is set not to apply them by itself
 * (`MEMORY_DREAM_AUTO_APPLY=false`), or applying one failed for the moment. Nothing when none wait.
 */
export function WaitingCards() {
  const cards = useCards("pending");
  if (cards.isError) return <ErrorState title="기다리는 카드를 불러오지 못했습니다" error={cards.error} onRetry={() => void cards.refetch()} />;
  if (!cards.data?.length) return null;
  return (
    <section>
      <h2 className="mb-1.5 flex items-baseline gap-2.5 text-base font-semibold">
        승인을 기다리는 카드 {formatNumber(cards.data.length)}개
        <span className="text-[12px] font-normal text-fg-muted">승인해야 반영됩니다</span>
      </h2>
      <Rows label="승인을 기다리는 카드">
        {cards.data.map((c) => (
          <WaitingCard key={c.id} card={c} />
        ))}
      </Rows>
    </section>
  );
}

function WaitingCard({ card }: { card: Card }) {
  const queryClient = useQueryClient();
  const decide = useMutation({
    mutationFn: (decision: "approve" | "reject") => decideCard(card.id, decision),
    onSuccess: async (result, decision) => {
      if (result?.status === "stale") notify.error("페이지가 그 사이 바뀌어 이 카드는 지난 제안이 되었습니다");
      else notify.success(decision === "approve" ? "승인했습니다" : "거절했습니다");
      await queryClient.invalidateQueries({ queryKey: memoryKeys.all });
    },
  });
  const { lead, body } = proposal(card);
  return (
    <li className="flex flex-col gap-2 px-4 py-3 text-[13px]">
      <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
        <Badge variant="info">{cardKindLabel(card.kind)}</Badge>
        <span className="min-w-0 font-semibold wrap-anywhere">{card.title}</span>
        <span className="ml-auto text-[12px] text-fg-muted tabular-nums">
          {profileLabel(card.profile)} · {formatDateTime(card.created_at)}
        </span>
      </div>
      {card.reason ? <p className="text-fg-muted wrap-anywhere">{card.reason}</p> : null}
      {lead ? <p className="wrap-anywhere">{lead}</p> : null}
      {body ? <p className="max-h-60 overflow-y-auto rounded-md bg-raised p-3 whitespace-pre-wrap wrap-anywhere">{body}</p> : null}
      {decide.isError ? (
        <p role="alert" className="text-danger">
          {errorMessage(decide.error)}
        </p>
      ) : null}
      <div className="flex gap-2">
        <Button size="sm" disabled={decide.isPending} onClick={() => decide.mutate("approve")}>
          <Check aria-hidden />
          승인
        </Button>
        <Button variant="outline" size="sm" disabled={decide.isPending} onClick={() => decide.mutate("reject")}>
          <X aria-hidden />
          거절
        </Button>
      </div>
    </li>
  );
}

const text = (v: unknown): string | null => (typeof v === "string" && v ? v : null);
const pageName = (v: unknown): string | null => {
  if (!v || typeof v !== "object") return text(v);
  const { type, slug } = v as Record<string, unknown>;
  return [text(type), text(slug)].filter(Boolean).join("/") || null;
};

/** What the card would change, in words, and the text it would write. */
function proposal(card: Card): { lead: string | null; body: string | null } {
  const p = card.payload ?? {};
  const page = pageName(p.page) ?? "페이지";
  if (card.kind === "brief_edit") {
    const scope = text(p.scope);
    const evidence = Array.isArray(p.evidence_episode_ids) ? p.evidence_episode_ids.length : 0;
    const name = scope === "shared" ? "공용 브리프" : scope ? `${scope} 브리프` : "브리프";
    return { lead: `${name}를 이렇게 바꿉니다${evidence ? ` (근거 노트 ${evidence}개)` : ""}`, body: text(p.body) };
  }
  if (card.kind === "page_split") {
    const parts = Array.isArray(p.new_pages) ? p.new_pages.map(pageName).filter(Boolean) : [];
    return { lead: `${page}를 ${parts.length}개로 나눕니다${parts.length ? `: ${parts.join(", ")}` : ""}`, body: null };
  }
  if (card.kind === "page_merge") {
    return { lead: `${pageName(p.source) ?? "페이지"}를 ${pageName(p.target) ?? "다른 페이지"}에 합칩니다`, body: text(p.merged_current) };
  }
  if (card.kind === "page_edit") {
    const [before, after] = [p.page as Record<string, unknown> | undefined, { type: p.new_type, slug: p.new_slug }];
    const name = pageName({ type: after.type ?? before?.type, slug: after.slug ?? before?.slug });
    const title = text(p.title);
    return { lead: name && name !== page ? `${page}의 이름을 ${name}(으)로 바꿉니다` : `${page}의 제목을 ‘${title ?? ""}’(으)로 바꿉니다`, body: null };
  }
  if (card.kind === "promote_shared") return { lead: `${page}를 공용으로 올립니다`, body: null };
  return { lead: null, body: null };
}
