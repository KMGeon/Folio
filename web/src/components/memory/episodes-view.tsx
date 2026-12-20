"use client";

import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { IconButton } from "@astryxdesign/core/IconButton";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Search, X } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { EmptyState, ErrorState, LoadingState } from "@/components/app/states";
import {
  EPISODE_KINDS,
  episodeKindFrom,
  useEpisode,
  useEpisodes,
  useProfiles,
  type Episode,
  type EpisodeFilter,
} from "@/lib/api/memory";
import { formatDateTime, formatNumber, formatRelative } from "@/lib/format";
import { cn } from "@/lib/utils";

import { SELECT_CLASS, episodeKindLabel } from "./labels";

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
    <div className="flex flex-col gap-4">
      <Filters params={params} onChange={(f) => set({ ...f, id: undefined })} />
      <div className={cn("grid items-start gap-4", params.id != null && "lg:grid-cols-[minmax(0,1fr)_400px]")}>
        <section aria-label="기억 목록" className="min-w-0">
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
              <ul className="flex flex-col divide-y divide-line rounded-lg border border-line bg-surface">
                {rows.map((e) => (
                  <EpisodeRow key={e.id} episode={e} active={e.id === params.id} onPick={() => set({ id: e.id })} />
                ))}
              </ul>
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
  const profiles = useProfiles();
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
    <form role="search" aria-label="기억 거르기" onSubmit={submit} className="flex flex-wrap items-end gap-2">
      <label className="flex flex-col gap-1 text-xs text-fg-muted">
        칸
        <select
          className={SELECT_CLASS}
          value={params.profile ?? ""}
          onChange={(e) => onChange({ ...params, profile: e.target.value || undefined })}
        >
          <option value="">모든 칸</option>
          {(profiles.data ?? []).map((p) => (
            <option key={p.name} value={p.name}>
              {p.name} ({formatNumber(p.episodes)})
            </option>
          ))}
          {params.profile && !profiles.data?.some((p) => p.name === params.profile) ? (
            <option value={params.profile}>{params.profile}</option>
          ) : null}
        </select>
      </label>
      <label className="flex flex-col gap-1 text-xs text-fg-muted">
        종류
        <select
          className={SELECT_CLASS}
          value={params.kind ?? ""}
          onChange={(e) => onChange({ ...params, kind: episodeKindFrom(e.target.value) })}
        >
          <option value="">모든 종류</option>
          {EPISODE_KINDS.map((k) => (
            <option key={k} value={k}>
              {episodeKindLabel(k)}
            </option>
          ))}
        </select>
      </label>
      <div className="min-w-48 flex-1">
        <TextInput
          type="search"
          label="내용에 든 글자"
          width="100%"
          startIcon={Search}
          value={q}
          placeholder="글자로 거르기 (Enter)"
          onChange={setQ}
        />
      </div>
      <Button type="submit" label="거르기" />
    </form>
  );
}

function EpisodeRow({ episode: e, active, onPick }: { episode: Episode; active: boolean; onPick: () => void }) {
  return (
    <li>
      <button
        type="button"
        onClick={onPick}
        aria-current={active ? "true" : undefined}
        className={cn(
          "flex w-full flex-col gap-1 px-4 py-3 text-left outline-none transition-colors focus-visible:ring-2 focus-visible:ring-brand",
          active ? "bg-raised" : "hover:bg-raised/60",
        )}
      >
        <span className="line-clamp-2 text-sm whitespace-pre-line">{e.body}</span>
        <span className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[12px] text-fg-faint">
          <span>{episodeKindLabel(e.kind)}</span>
          <span>· {e.profile}</span>
          {e.agent ? <span>· {e.agent}</span> : null}
          {e.repo ? <span>· {e.repo}</span> : null}
          <span>· {formatRelative(e.created_at)}</span>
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
        size="sm"
        label={loading ? "불러오는 중입니다" : "더 보기"}
        isDisabled={loading}
        onClick={onMore}
      />
    </div>
  );
}

function EpisodeDetail({ id, onClose }: { id: number; onClose: () => void }) {
  const episode = useEpisode(id);
  const e = episode.data;
  return (
    <aside
      aria-label="기억 자세히"
      className="flex flex-col gap-3 rounded-lg border border-line bg-surface p-4 lg:sticky lg:top-20"
    >
      <header className="flex items-center justify-between gap-2">
        <h2 className="text-[15px] font-semibold">기억 #{id}</h2>
        <IconButton label="닫기" variant="ghost" size="sm" icon={<X aria-hidden />} onClick={onClose} />
      </header>
      {episode.isPending ? (
        <LoadingState />
      ) : episode.isError ? (
        <ErrorState error={episode.error} onRetry={() => void episode.refetch()} />
      ) : e ? (
        <>
          <div className="flex flex-wrap gap-1.5">
            <Badge label={episodeKindLabel(e.kind)} />
            {e.redacted ? <Badge label="가려짐" variant="warning" /> : null}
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
