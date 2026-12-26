"use client";

import { useMutation } from "@tanstack/react-query";
import { Sparkles } from "lucide-react";
import Link from "next/link";
import { useState, type FormEvent } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { SelectField } from "@/components/app/select-field";
import { TextField } from "@/components/app/text-field";
import { EmptyState, errorMessage } from "@/components/app/states";
import { recall, type RecallEvidence, type RecallResponse, type RecallResult } from "@/lib/api/memory";
import { formatDateTime, formatRelative } from "@/lib/format";

import { episodeKindLabel, pageHref, scorePercent, sourceLabel } from "./labels";

const TOP_K = [5, 10, 20];

/**
 * Search by meaning (`POST /memory/api/memory/recall`): the memory server mixes vector and keyword
 * search and re-ranks. Results are pages and notes, best first, with a score.
 */
export function RecallSearch({
  profile,
  onOpenEpisode,
}: {
  /** Undefined: the account's own profile. */
  profile?: string;
  onOpenEpisode?: (id: number) => void;
}) {
  const [query, setQuery] = useState("");
  const [topK, setTopK] = useState(10);
  const search = useMutation({
    mutationFn: (q: string) => recall({ query: q, top_k: topK, profile }),
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const q = query.trim();
    if (q) search.mutate(q);
  };

  return (
    <div className="flex flex-col gap-3">
      <form role="search" aria-label="뜻으로 찾기" onSubmit={submit} className="flex flex-wrap items-end gap-2">
        <div className="min-w-60 flex-1">
          <TextField
            label="찾을 말"
            icon={Sparkles}
            value={query}
            placeholder="예: 배포는 어떻게 하지?"
            onChange={setQuery}
          />
        </div>
        <SelectField
          label="개수"
          value={String(topK)}
          options={TOP_K.map((n) => ({ value: String(n), label: `${n}개` }))}
          onChange={(n) => setTopK(Number(n))}
          className="w-20"
        />
        <Button type="submit" disabled={search.isPending || !query.trim()}>
          {search.isPending ? "찾는 중입니다" : "찾기"}
        </Button>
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
        <Badge variant={r.source_type === "page" ? "info" : "default"}>{sourceLabel(r.source_type)}</Badge>
        <Score result={r} />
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
      {r.evidence?.length ? <EvidenceNotes notes={r.evidence} /> : null}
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

/**
 * A score made from the rank alone (no reranking model answered) is high for unrelated results
 * too, so it is not shown as a percentage: it would read as a relevance.
 */
function Score({ result: r }: { result: RecallResult }) {
  if (r.score_kind === "rank") {
    return (
      <span className="text-xs text-fg-muted" title="재정렬 모델이 매긴 점수가 없어, 찾은 순위대로 보여 줍니다">
        순위 기준
      </span>
    );
  }
  return (
    <span className="text-xs tabular-nums text-fg-muted" aria-label={`점수 ${scorePercent(r.score)}`}>
      {scorePercent(r.score)}
    </span>
  );
}

/** The notes a page was found by. The page is a summary: the exact number or date is often only in these. */
function EvidenceNotes({ notes }: { notes: RecallEvidence[] }) {
  return (
    <ul aria-label="근거 메모" className="flex flex-col gap-1.5 border-l border-line pl-3">
      {notes.map((n) => (
        <li key={n.id} className="flex flex-col gap-0.5">
          {/* The day in the server's time zone, like every other time on screen. */}
          <span className="text-[12px] text-fg-faint">근거 메모{n.date ? ` · ${formatDateTime(n.date).slice(0, 10)}` : ""}</span>
          <span className="text-sm">{n.text}</span>
        </li>
      ))}
    </ul>
  );
}
