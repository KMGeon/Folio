"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, History, Pin, PinOff } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { notify } from "@/components/app/notify";
import { PageHeader } from "@/components/app/page-header";
import { Section } from "@/components/app/section";
import { ErrorState, LoadingState, errorMessage } from "@/components/app/states";
import { memoryKeys, setPagePinned, usePage, usePageHistory, type Page, type PageDetail } from "@/lib/api/memory";
import { formatDateTime, formatRelative } from "@/lib/format";

import { episodeKindLabel, pageTypeLabel, profileLabel } from "./labels";

/** PageView with `?profile=` from the address. */
export function PageFromAddress({ type, slug }: { type: string; slug: string }) {
  const profile = useSearchParams().get("profile") || undefined;
  return <PageView type={type} slug={slug} profile={profile} />;
}

/**
 * One topic page (`GET /memory/api/memory/pages/{type}/{slug}`): what it says now, its latest
 * versions and the notes it was built from. "모든 버전" loads the full history with
 * the text each version replaced.
 */
export function PageView({ type, slug, profile }: { type: string; slug: string; profile?: string }) {
  const page = usePage(type, slug, profile);

  return (
    <>
      <div className="mb-3">
        <Link href="/pages" className="inline-flex items-center gap-1 text-[13px] text-fg-muted hover:text-fg">
          <ArrowLeft aria-hidden className="size-3.5" />
          페이지 목록
        </Link>
      </div>
      {page.isPending ? (
        <>
          <PageHeader title={slug} showTitle />
          <LoadingState />
        </>
      ) : page.isError ? (
        <>
          <PageHeader title={slug} showTitle />
          <ErrorState error={page.error} onRetry={() => void page.refetch()} />
        </>
      ) : (
        <Loaded detail={page.data} />
      )}
    </>
  );
}

function Loaded({ detail }: { detail: PageDetail }) {
  const { page, history, evidence } = detail;
  const [showAll, setShowAll] = useState(false);

  return (
    <>
      <PageHeader
        title={page.title}
        showTitle
        description={page.summary || undefined}
        actions={
          <span className="flex flex-wrap items-center gap-1.5">
            <Badge>{pageTypeLabel(page.type)}</Badge>
            <Badge>{profileLabel(page.profile)}</Badge>
            {page.status !== "active" ? <Badge variant="warning">{page.status}</Badge> : null}
            <PinButton page={page} />
          </span>
        }
      />
      <div className="grid items-start gap-3 xl:grid-cols-[minmax(0,1fr)_340px]">
        <article aria-label="지금 내용" className="flex min-w-0 flex-col gap-2 rounded-lg border border-line bg-surface px-4 py-3">
          <p className="text-[12px] text-fg-faint">
            v{page.version} · {formatDateTime(page.updated_at)}에 바뀜{page.repo ? ` · ${page.repo}` : ""}
          </p>
          <div className="text-sm leading-relaxed whitespace-pre-wrap break-words">{page.current}</div>
        </article>

        <div className="flex min-w-0 flex-col gap-3">
          <Section
            title="버전"
            action={
              showAll ? null : (
                <Button variant="outline" size="sm" onClick={() => setShowAll(true)}>
                  <History aria-hidden />
                  모든 버전
                </Button>
              )
            }
          >
            {showAll ? (
              <FullHistory page={page} />
            ) : (
              <ol className="flex flex-col gap-1 text-[13px]">
                {history.map((h) => (
                  <li key={h.version} className="flex gap-2">
                    <span className="w-8 shrink-0 tabular-nums text-fg-muted">v{h.version}</span>
                    <span className="min-w-0 flex-1 truncate">{h.change}</span>
                    <span className="shrink-0 text-fg-faint">{formatRelative(h.created_at)}</span>
                  </li>
                ))}
              </ol>
            )}
          </Section>

          <Section title="근거 메모">
            {evidence.length === 0 ? (
              <p className="text-[13px] text-fg-muted">연결된 메모가 없습니다</p>
            ) : (
              <ul className="flex flex-col divide-y divide-line">
                {evidence.map((e) => (
                  <li key={e.id} className="flex flex-col gap-0.5 py-2 first:pt-0">
                    <Link href={`/memories?id=${e.id}`} className="line-clamp-3 text-sm hover:underline">
                      {e.body}
                    </Link>
                    <span className="text-[12px] text-fg-faint">
                      {episodeKindLabel(e.kind)} · {formatRelative(e.at)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Section>
        </div>
      </div>
    </>
  );
}

/** Pin keeps the dream and its cards off this page (like mem0's immutable). Admin only on the server. */
function PinButton({ page }: { page: Page }) {
  const queryClient = useQueryClient();
  const toggle = useMutation({
    mutationFn: () => setPagePinned(page.id, !page.pinned),
    onSuccess: async (r) => {
      notify.success(r.pinned ? "고정했습니다. 드림이 이 페이지를 고치지 않습니다" : "고정을 풀었습니다");
      await queryClient.invalidateQueries({ queryKey: memoryKeys.all });
    },
    onError: (e) => notify.error(errorMessage(e)),
  });
  return (
    <Button
      variant="outline"
      size="sm"
      disabled={toggle.isPending}
      onClick={() => toggle.mutate()}
    >
      {page.pinned ? <PinOff aria-hidden /> : <Pin aria-hidden />}
      {page.pinned ? "고정 풀기" : "고정"}
    </Button>
  );
}

/** Every version, newest first, each with the text it replaced (folded). */
function FullHistory({ page }: { page: Page }) {
  const history = usePageHistory(page.id);
  if (history.isPending) return <LoadingState />;
  if (history.isError) return <ErrorState error={history.error} onRetry={() => void history.refetch()} />;
  return (
    <ol aria-label="모든 버전" className="flex flex-col gap-2 text-[13px]">
      {history.data.history.map((h) => (
        <li key={h.version} className="flex flex-col gap-1">
          <span className="flex gap-2">
            <span className="w-8 shrink-0 tabular-nums text-fg-muted">v{h.version}</span>
            <span className="min-w-0 flex-1">{h.change}</span>
            <span className="shrink-0 text-fg-faint">{formatDateTime(h.created_at)}</span>
          </span>
          {h.previous_current ? (
            <details className="ml-10">
              <summary className="cursor-pointer text-fg-muted">이전 내용</summary>
              <p className="mt-1 whitespace-pre-wrap break-words text-fg-muted">{h.previous_current}</p>
            </details>
          ) : null}
        </li>
      ))}
    </ol>
  );
}
