"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";

import { ErrorState, LoadingState } from "@/components/app/states";
import { Badge } from "@/components/ui/badge";
import { useEpisode } from "@/lib/api/memory";
import { formatDateTime } from "@/lib/format";

import { episodeKindLabel } from "./labels";

/** One memory in full (`/memories?id=`): where the links of home, the pages, the dream and an answer lead. */
export function EpisodeView({ id }: { id: number }) {
  const episode = useEpisode(id);
  const e = episode.data;
  return (
    <div className="mx-auto flex w-full max-w-[760px] flex-col gap-3">
      <Link href="/memories" className="inline-flex h-8 items-center gap-1.5 self-start text-[13px] text-fg-muted hover:text-fg hover:underline">
        <ArrowLeft aria-hidden className="size-4" />
        기억에 물어보기
      </Link>
      {episode.isPending ? (
        <LoadingState />
      ) : episode.isError ? (
        <ErrorState error={episode.error} onRetry={() => void episode.refetch()} />
      ) : e ? (
        <article aria-label={`기억 #${id}`} className="flex flex-col gap-4 rounded-lg border border-line bg-surface px-4 py-3">
          <header className="flex flex-wrap items-center gap-1.5">
            <h2 className="mr-1 text-base font-semibold">기억 #{id}</h2>
            <Badge>{episodeKindLabel(e.kind)}</Badge>
            {e.redacted ? <Badge variant="warning">가려짐</Badge> : null}
          </header>
          <p className="text-[15px] leading-[26px] whitespace-pre-wrap wrap-anywhere">{e.body}</p>
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 border-t border-line pt-3 text-[13px]">
            <Meta term="칸" value={e.profile} />
            <Meta term="에이전트" value={e.agent} />
            <Meta term="저장소" value={e.repo} />
            <Meta term="출처" value={e.source} />
            <Meta term="받은 때" value={formatDateTime(e.created_at)} />
          </dl>
        </article>
      ) : null}
    </div>
  );
}

function Meta({ term, value }: { term: string; value: string | null | undefined }) {
  return (
    <>
      <dt className="text-fg-muted">{term}</dt>
      <dd className="min-w-0 break-words">{value || "-"}</dd>
    </>
  );
}
