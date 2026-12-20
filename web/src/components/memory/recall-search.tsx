"use client";

import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { TextInput } from "@astryxdesign/core/TextInput";
import { useMutation } from "@tanstack/react-query";
import { Sparkles } from "lucide-react";
import Link from "next/link";
import { useState, type FormEvent } from "react";

import { EmptyState, errorMessage } from "@/components/app/states";
import { recall, useProfiles, type RecallResponse, type RecallResult } from "@/lib/api/memory";
import { formatRelative } from "@/lib/format";

import { SELECT_CLASS, episodeKindLabel, pageHref, scorePercent, sourceLabel } from "./labels";

const TOP_K = [5, 10, 20];

/**
 * Search by meaning (`POST /memory/api/memory/recall`): the memory server mixes vector and keyword
 * search and re-ranks. Results are pages and notes, best first, with a score.
 */
export function RecallSearch({ onOpenEpisode }: { onOpenEpisode?: (id: number) => void }) {
  const profiles = useProfiles();
  const [query, setQuery] = useState("");
  const [profile, setProfile] = useState("");
  const [topK, setTopK] = useState(10);
  const search = useMutation({
    mutationFn: (q: string) => recall({ query: q, top_k: topK, profile: profile || undefined }),
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const q = query.trim();
    if (q) search.mutate(q);
  };

  return (
    <div className="flex flex-col gap-4">
      <form role="search" aria-label="뜻으로 찾기" onSubmit={submit} className="flex flex-wrap items-end gap-2">
        <div className="min-w-60 flex-1">
          <TextInput
            label="찾을 말"
            width="100%"
            startIcon={Sparkles}
            value={query}
            placeholder="예: 배포는 어떻게 하지?"
            onChange={setQuery}
          />
        </div>
        <label className="flex flex-col gap-1 text-xs text-fg-muted">
          칸
          <select className={SELECT_CLASS} value={profile} onChange={(e) => setProfile(e.target.value)}>
            <option value="">기본 칸</option>
            {(profiles.data ?? []).map((p) => (
              <option key={p.name} value={p.name}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-xs text-fg-muted">
          개수
          <select className={SELECT_CLASS} value={topK} onChange={(e) => setTopK(Number(e.target.value))}>
            {TOP_K.map((n) => (
              <option key={n} value={n}>
                {n}개
              </option>
            ))}
          </select>
        </label>
        <Button
          type="submit"
          variant="primary"
          label={search.isPending ? "찾는 중입니다" : "찾기"}
          isDisabled={search.isPending || !query.trim()}
        />
      </form>

      {search.isError ? (
        <p role="alert" className="text-sm text-danger">
          {errorMessage(search.error)}
        </p>
      ) : null}
      {search.data ? <Results data={search.data} onOpenEpisode={onOpenEpisode} /> : null}
    </div>
  );
}

function Results({ data, onOpenEpisode }: { data: RecallResponse; onOpenEpisode?: (id: number) => void }) {
  if (!data.results.length) {
    return <EmptyState title="맞는 기억이 없습니다" description="다른 말로 찾아보세요." />;
  }
  return (
    <section aria-label="찾은 기억" className="flex flex-col gap-2">
      <p className="text-xs text-fg-muted">
        {data.profile} 칸에서 {data.results.length}개를 찾았습니다
        {data.timing_ms ? ` · ${Math.round(data.timing_ms.total)}ms` : ""}
      </p>
      <ol className="flex flex-col divide-y divide-line rounded-lg border border-line bg-surface">
        {data.results.map((r) => (
          <ResultRow key={r.id} result={r} onOpenEpisode={onOpenEpisode} />
        ))}
      </ol>
    </section>
  );
}

function ResultRow({ result: r, onOpenEpisode }: { result: RecallResult; onOpenEpisode?: (id: number) => void }) {
  const [type, slug] = r.page?.split("/", 2) ?? [];
  return (
    <li className="flex flex-col gap-1.5 px-4 py-3">
      <div className="flex flex-wrap items-center gap-2">
        <Badge label={sourceLabel(r.source_type)} variant={r.source_type === "page" ? "info" : undefined} />
        <span className="text-xs tabular-nums text-fg-muted" aria-label={`점수 ${scorePercent(r.score)}`}>
          {scorePercent(r.score)}
        </span>
        {r.source_type === "page" && type && slug ? (
          <Link href={pageHref(type, slug, r.profile)} className="text-sm font-medium text-brand hover:underline">
            {r.title || r.page}
          </Link>
        ) : r.source_type === "episode" && onOpenEpisode ? (
          <button
            type="button"
            className="text-sm font-medium text-brand hover:underline"
            onClick={() => onOpenEpisode(r.source_id)}
          >
            기억 #{r.source_id}
          </button>
        ) : (
          <span className="text-sm font-medium">{r.title ?? r.id}</span>
        )}
      </div>
      <p className="line-clamp-4 text-sm whitespace-pre-line">{r.text}</p>
      <p className="text-[12px] text-fg-faint">
        {[
          r.episode_kind ? episodeKindLabel(r.episode_kind) : null,
          r.profile,
          r.agent,
          r.repo,
          r.date ? formatRelative(r.date) : null,
        ]
          .filter(Boolean)
          .join(" · ")}
      </p>
    </li>
  );
}
