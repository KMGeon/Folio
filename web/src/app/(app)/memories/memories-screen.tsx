"use client";

import { SegmentedControl, SegmentedControlItem } from "@astryxdesign/core/SegmentedControl";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { PageHeader } from "@/components/app/page-header";
import { EpisodesView, type EpisodeParams } from "@/components/memory/episodes-view";
import { RecallSearch } from "@/components/memory/recall-search";
import { episodeKindFrom, useMemoryStats } from "@/lib/api/memory";
import { formatNumber } from "@/lib/format";
import { useHydrated } from "@/lib/use-hydrated";

type Tab = "list" | "recall";

function readParams(search: URLSearchParams): EpisodeParams & { tab: Tab } {
  const id = Number(search.get("id"));
  return {
    tab: search.get("tab") === "recall" ? "recall" : "list",
    profile: search.get("profile") || undefined,
    kind: episodeKindFrom(search.get("kind")),
    q: search.get("q") || undefined,
    id: Number.isInteger(id) && id > 0 ? id : undefined,
  };
}

function toSearch(p: EpisodeParams & { tab: Tab }): string {
  const out = new URLSearchParams();
  if (p.tab === "recall") out.set("tab", "recall");
  if (p.profile) out.set("profile", p.profile);
  if (p.kind) out.set("kind", p.kind);
  if (p.q) out.set("q", p.q);
  if (p.id != null) out.set("id", String(p.id));
  const s = out.toString();
  return s ? `?${s}` : "";
}

/**
 * 기억: every note and event, newest first (목록), or a search by meaning (뜻으로 찾기).
 * Filters, the tab and the picked memory live in the address; the top bar picks the profile there too.
 */
export function MemoriesScreen() {
  const search = useSearchParams();
  const pathname = usePathname();
  const router = useRouter();
  const params = readParams(new URLSearchParams(search.toString()));
  const stats = useMemoryStats();
  // The server renders the header without the count. The side menu may already have the
  // count cached when this boundary hydrates, so it shows only once hydrated (no mismatch).
  const hydrated = useHydrated();
  const go = (next: EpisodeParams & { tab: Tab }) => router.replace(`${pathname}${toSearch(next)}`, { scroll: false });

  return (
    <>
      <PageHeader
        title="기억"
        description={
          <>
            {hydrated && stats.data ? <span className="tabular-nums">기억 {formatNumber(stats.data.episodes)}개 · </span> : null}
            에이전트가 남긴 메모와 세션에서 뽑은 사건입니다. 지우거나 고치지 않고 덧붙이기만 합니다.
          </>
        }
        actions={
          <SegmentedControl label="보기" size="sm" value={params.tab} onChange={(v) => go({ ...params, tab: v as Tab })}>
            <SegmentedControlItem value="list" label="목록" />
            <SegmentedControlItem value="recall" label="뜻으로 찾기" />
          </SegmentedControl>
        }
      />
      {params.tab === "recall" ? (
        <RecallSearch profile={params.profile} onOpenEpisode={(id) => go({ tab: "list", profile: params.profile, id })} />
      ) : (
        <EpisodesView params={params} onChange={(p) => go({ ...p, tab: "list" })} />
      )}
    </>
  );
}
