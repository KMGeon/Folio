"use client";

import { Badge } from "@astryxdesign/core/Badge";
import Link from "next/link";
import { useState } from "react";

import { PageHeader } from "@/components/app/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/app/states";
import { usePages, useProfiles, type PageSummary } from "@/lib/api/memory";
import { formatNumber, formatRelative } from "@/lib/format";

import { SELECT_CLASS, pageHref, profileLabel } from "./labels";

/**
 * Topic pages the dream keeps up to date from new notes. Old text is never lost:
 * every change is a version in the page's history.
 */
export function PagesView() {
  const profiles = useProfiles();
  const [profile, setProfile] = useState("");
  const [type, setType] = useState("");
  const pages = usePages({ profile: profile || undefined });
  const all = pages.data?.pages ?? [];
  const types = [...new Set(all.map((p) => p.type))].sort();
  const shown = type ? all.filter((p) => p.type === type) : all;

  return (
    <>
      <PageHeader
        title="페이지"
        description={
          <>
            {pages.data ? <span className="tabular-nums">페이지 {formatNumber(all.length)}개 · </span> : null}
            드림이 새 메모를 읽고 주제별로 정리한 글입니다. 바뀔 때마다 버전이 남습니다.
          </>
        }
      />
      <div className="mb-4 flex flex-wrap items-end gap-2">
        <label className="flex flex-col gap-1 text-xs text-fg-muted">
          칸
          <select className={SELECT_CLASS} value={profile} onChange={(e) => setProfile(e.target.value)}>
            <option value="">기본 칸</option>
            {(profiles.data ?? []).map((p) => (
              <option key={p.name} value={p.name}>
                {p.name} ({formatNumber(p.pages)})
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-xs text-fg-muted">
          종류
          <select className={SELECT_CLASS} value={type} onChange={(e) => setType(e.target.value)}>
            <option value="">모든 종류</option>
            {types.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </label>
      </div>

      {pages.isPending ? (
        <LoadingState />
      ) : pages.isError ? (
        <ErrorState error={pages.error} onRetry={() => void pages.refetch()} />
      ) : shown.length === 0 ? (
        <EmptyState title="아직 페이지가 없습니다" description="메모가 쌓이면 드림이 몇 분 뒤 페이지를 만듭니다." />
      ) : (
        <ul aria-label="페이지 목록" className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {shown.map((p) => (
            <PageCard key={p.id} page={p} />
          ))}
        </ul>
      )}
    </>
  );
}

function PageCard({ page: p }: { page: PageSummary }) {
  return (
    <li>
      <Link
        href={pageHref(p.type, p.slug, p.profile)}
        className="flex h-full flex-col gap-2 rounded-lg border border-line bg-surface p-4 outline-none transition-colors hover:border-line-strong hover:bg-raised focus-visible:ring-2 focus-visible:ring-brand"
      >
        <span className="flex flex-wrap items-center gap-1.5">
          <Badge label={p.type} />
          {p.status !== "active" ? <Badge label={p.status} variant="warning" /> : null}
          <span className="ml-auto text-[12px] text-fg-faint">v{p.version}</span>
        </span>
        <span className="text-[15px] font-semibold">{p.title}</span>
        {p.summary ? <span className="line-clamp-3 text-sm text-fg-muted">{p.summary}</span> : null}
        <span className="mt-auto text-[12px] text-fg-faint">
          {[profileLabel(p.profile), p.repo, `${formatRelative(p.updated_at)} 바뀜`].filter(Boolean).join(" · ")}
        </span>
      </Link>
    </li>
  );
}
