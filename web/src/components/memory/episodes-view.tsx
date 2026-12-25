"use client";

import { Search, X } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { SelectField } from "@/components/app/select-field";
import { TextField } from "@/components/app/text-field";
import { EmptyState, ErrorState, LoadingState } from "@/components/app/states";
import {
  EPISODE_KINDS,
  episodeKindFrom,
  useEpisode,
  useEpisodes,
  type Episode,
  type EpisodeFilter,
} from "@/lib/api/memory";
import { formatDateTime, formatRelative } from "@/lib/format";
import { cn } from "@/lib/utils";

import { episodeKindLabel } from "./labels";

export type EpisodeParams = EpisodeFilter & { id?: number };

/**
 * Notes and events, newest first, 50 at a time; the next 50 load when the end of the
 * list comes into view (or from the "더 보기" button). Picking one shows it beside the list.
 * Filters live in the caller (the address), so going back keeps them.
 */
export function EpisodesView({
  params,
  onChange,
}: {
  params: EpisodeParams;
  onChange: (next: EpisodeParams) => void;
}) {
  const filter: EpisodeFilter = { profile: params.profile, kind: params.kind, q: params.q };
  const episodes = useEpisodes(filter);
  const rows = episodes.data?.pages.flatMap((p) => p.episodes) ?? [];
  const set = (patch: Partial<EpisodeParams>) => onChange({ ...params, ...patch });

  return (
    <div className="flex flex-col gap-3">
      <Filters params={params} onChange={(f) => set({ ...f, id: undefined })} />
      <div className={cn("grid items-start gap-3", params.id != null && "lg:grid-cols-[minmax(0,1fr)_380px]")}>
        <section aria-label="기억 목록" className="@container min-w-0">
          {episodes.isPending ? (
            <LoadingState />
          ) : episodes.isError && !rows.length ? (
            <ErrorState error={episodes.error} onRetry={() => void episodes.refetch()} />
          ) : rows.length === 0 ? (
            <EmptyState
              title={filter.q || filter.kind || filter.profile ? "맞는 기억이 없습니다" : "아직 기억이 없습니다"}
              description="에이전트가 메모를 남기거나 세션을 올리면 여기에 쌓입니다."
            />
          ) : (
            <>
              <div className="overflow-hidden rounded-lg border border-line bg-surface">
                <ColumnNames />
                <ul className="flex flex-col divide-y divide-line">
                  {rows.map((e) => (
                    <EpisodeRow key={e.id} episode={e} active={e.id === params.id} onPick={() => set({ id: e.id })} />
                  ))}
                </ul>
              </div>
              <MoreRows
                hasMore={!!episodes.hasNextPage}
                loading={episodes.isFetchingNextPage}
                failed={episodes.isFetchNextPageError}
                onMore={() => void episodes.fetchNextPage()}
              />
            </>
          )}
        </section>
        {params.id != null ? <EpisodeDetail id={params.id} onClose={() => set({ id: undefined })} /> : null}
      </div>
    </div>
  );
}

function Filters({ params, onChange }: { params: EpisodeParams; onChange: (f: EpisodeFilter) => void }) {
  const [q, setQ] = useState(params.q ?? "");
  // The address can change under us (back button): follow it.
  const [shownQ, setShownQ] = useState(params.q);
  if (shownQ !== params.q) {
    setShownQ(params.q);
    setQ(params.q ?? "");
  }
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onChange({ profile: params.profile, kind: params.kind, q: q.trim() || undefined });
  };

  return (
    <form role="search" aria-label="기억 거르기" onSubmit={submit} className="flex flex-wrap items-center gap-2">
      <SelectField
        label="종류"
        hideLabel
        value={params.kind ?? ""}
        options={[{ value: "", label: "모든 종류" }, ...EPISODE_KINDS.map((k) => ({ value: k, label: episodeKindLabel(k) }))]}
        onChange={(kind) => onChange({ ...params, kind: episodeKindFrom(kind) })}
        className="w-28"
      />
      <div className="min-w-48 flex-1">
        <TextField
          type="search"
          label="내용에 든 글자"
          hideLabel
          icon={Search}
          value={q}
          placeholder="글자로 거르기 (Enter)"
          onChange={setQ}
        />
      </div>
      <Button variant="outline" type="submit">
        거르기
      </Button>
    </form>
  );
}

/**
 * The columns of the list, by the width of the list itself: from 672px one 40px line with who and
 * when, from 1024px also the kind, the profile and the repository. Below that the same facts are a
 * second line under the memory.
 */
const COLUMN = {
  kind: "@2xl:hidden @5xl:block @5xl:w-14",
  profile: "@2xl:hidden @5xl:block @5xl:w-20",
  agent: "@2xl:w-28",
  repo: "@2xl:hidden @5xl:block @5xl:w-36",
  at: "@2xl:w-20 @2xl:text-right",
};

function ColumnNames() {
  return (
    <div aria-hidden className="hidden h-9 items-center gap-4 border-b border-line bg-raised px-4 text-[12px] font-medium text-fg-muted @2xl:flex">
      <span className="min-w-0 flex-1">내용</span>
      <span className={COLUMN.kind}>종류</span>
      <span className={COLUMN.profile}>칸</span>
      <span className={COLUMN.agent}>에이전트</span>
      <span className={COLUMN.repo}>저장소</span>
      <span className={COLUMN.at}>받은 때</span>
    </div>
  );
}

function EpisodeRow({ episode: e, active, onPick }: { episode: Episode; active: boolean; onPick: () => void }) {
  const fact = "max-w-full truncate @2xl:shrink-0";
  return (
    <li>
      <button
        type="button"
        onClick={onPick}
        aria-current={active ? "true" : undefined}
        className={cn(
          "flex w-full flex-col gap-1 px-4 py-2.5 text-left outline-none transition-colors focus-visible:ring-2 focus-visible:ring-brand focus-visible:ring-inset",
          // 40px with the line under it, like the rows of a table.
          "@2xl:h-[39px] @2xl:flex-row @2xl:items-center @2xl:gap-4 @2xl:py-0",
          active ? "bg-raised" : "hover:bg-raised/60",
        )}
      >
        <span className="line-clamp-2 min-w-0 text-sm @2xl:line-clamp-1 @2xl:flex-1">{e.body}</span>
        <span className="flex max-w-full flex-wrap items-center gap-x-3 gap-y-0.5 text-[12px] text-fg-muted @2xl:contents">
          <span className={cn(fact, COLUMN.kind)}>{episodeKindLabel(e.kind)}</span>
          <span className={cn(fact, COLUMN.profile)}>{e.profile}</span>
          <span className={cn(fact, COLUMN.agent, !e.agent && "hidden @2xl:block")}>{e.agent ?? "-"}</span>
          <span className={cn(fact, COLUMN.repo, !e.repo && "hidden")}>{e.repo ?? "-"}</span>
          <span className={cn(fact, COLUMN.at)}>{formatRelative(e.created_at)}</span>
        </span>
      </button>
    </li>
  );
}

/** Loads the next page when the sentinel scrolls into view; the button does the same by hand. */
function MoreRows({
  hasMore,
  loading,
  failed,
  onMore,
}: {
  hasMore: boolean;
  loading: boolean;
  failed: boolean;
  onMore: () => void;
}) {
  const sentinel = useRef<HTMLDivElement>(null);
  const more = useRef(onMore);
  useEffect(() => {
    more.current = onMore;
  });

  useEffect(() => {
    const el = sentinel.current;
    if (!el || !hasMore || loading || failed || typeof IntersectionObserver === "undefined") return;
    const observer = new IntersectionObserver((entries) => {
      if (entries.some((entry) => entry.isIntersecting)) more.current();
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, [hasMore, loading, failed]);

  if (!hasMore) {
    return <p className="py-4 text-center text-xs text-fg-faint">마지막 기억입니다</p>;
  }
  return (
    <div ref={sentinel} className="flex flex-col items-center gap-2 py-4">
      {failed ? <p className="text-xs text-danger">더 불러오지 못했습니다</p> : null}
      <Button
        variant="outline"
        size="sm"
        disabled={loading}
        onClick={onMore}
      >
        {loading ? "불러오는 중입니다" : "더 보기"}
      </Button>
    </div>
  );
}

function EpisodeDetail({ id, onClose }: { id: number; onClose: () => void }) {
  const episode = useEpisode(id);
  const e = episode.data;
  return (
    <aside aria-label="기억 자세히" className="flex flex-col gap-2 rounded-lg border border-line bg-surface px-4 py-3 lg:sticky lg:top-15">
      <header className="flex items-center justify-between gap-2">
        <h2 className="text-base font-semibold">기억 #{id}</h2>
        <Button variant="ghost" size="icon-sm" aria-label="닫기" onClick={onClose}>
          <X aria-hidden />
        </Button>
      </header>
      {episode.isPending ? (
        <LoadingState />
      ) : episode.isError ? (
        <ErrorState error={episode.error} onRetry={() => void episode.refetch()} />
      ) : e ? (
        <>
          <div className="flex flex-wrap gap-1.5">
            <Badge>{episodeKindLabel(e.kind)}</Badge>
            {e.redacted ? <Badge variant="warning">가려짐</Badge> : null}
          </div>
          <p className="text-sm whitespace-pre-wrap break-words">{e.body}</p>
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-[13px]">
            <Meta term="칸" value={e.profile} />
            <Meta term="에이전트" value={e.agent} />
            <Meta term="저장소" value={e.repo} />
            <Meta term="출처" value={e.source} />
            <Meta term="받은 때" value={formatDateTime(e.created_at)} />
          </dl>
        </>
      ) : null}
    </aside>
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
