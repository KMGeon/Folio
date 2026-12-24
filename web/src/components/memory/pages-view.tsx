"use client";

import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { pixel, proportional, Table, type TableColumn } from "@astryxdesign/core/Table";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Clock, FolderGit2, GitCommitVertical, Hash, Layers, Search, Shapes, Type, UserRound } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { ColumnLabel, TABLE_LOOK, TableFrame, useRowClick } from "@/components/app/data-table";
import { Pager } from "@/components/app/pager";
import { PageHeader } from "@/components/app/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/app/states";
import {
  BRIEF_LIMIT,
  episodeKindFrom,
  useBriefs,
  briefTitle,
  useEpisodes,
  useMemoryStats,
  usePages,
  useProfiles,
  type EpisodeKind,
  type PageSummary,
} from "@/lib/api/memory";
import { formatNumber, formatRelative } from "@/lib/format";
import { useHydrated } from "@/lib/use-hydrated";
import { cn } from "@/lib/utils";

import { SELECT_CLASS, episodeKindLabel, pageHref, profileLabel } from "./labels";

/** Korean names for page types. Unknown types keep their code. */
const TYPE_NAME: Record<string, string> = {
  work: "작업",
  playbook: "방법서",
  entity: "인물·대상",
  topic: "주제",
  person: "사람",
};
const typeName = (type: string) => (Object.hasOwn(TYPE_NAME, type) ? TYPE_NAME[type] : type);

type Floor = "notes" | "pages" | "brief";
const PAGE_SIZE = 50;
const DAY_MS = 24 * 60 * 60 * 1000;

/** How many pages changed in the last `ms` milliseconds. */
function changedWithin(pages: PageSummary[], ms: number): number {
  const since = Date.now() - ms;
  return pages.filter((p) => Date.parse(p.updated_at) >= since).length;
}

/**
 * The three layers of memory on one admin screen. Tiles on top count each layer and pick
 * which one the table below shows: 1층 메모 (raw notes), 2층 페이지 (topic pages the
 * dream keeps) and 3층 브리프 (shared + per-agent briefs every session starts with).
 */
export function PagesView() {
  // The side menu may already hold the counts and the briefs when this screen hydrates; the server HTML never does.
  return useHydrated() ? <Floors /> : <LoadingState />;
}

function Floors() {
  const profiles = useProfiles();
  const [profile, setProfile] = useState("");
  const [floor, setFloor] = useState<Floor>("pages");
  const pages = usePages({ profile: profile || undefined });
  const stats = useMemoryStats();
  const brief = useBriefs();

  const all = pages.data?.pages ?? [];
  // Only once the pages have loaded: never while the page is prerendered.
  const changedToday = pages.data ? changedWithin(all, DAY_MS) : 0;
  const pinned = all.filter((p) => p.pinned).length;
  // Pages resolve an empty choice to one profile; notes would read it as "every profile".
  // Use the profile the pages answer names so both tables and the counts show the same one.
  const shownProfile = profile || pages.data?.profile || "";
  const byProfile = stats.data?.by_profile ?? {};
  const singleProfile = Object.keys(byProfile).length <= 1;
  const noteCount = stats.data ? (shownProfile && !singleProfile ? (byProfile[shownProfile] ?? 0) : stats.data.episodes) : null;
  const briefScopes = brief.data?.scopes ?? [];
  const briefChars = brief.data ? (briefScopes.find((s) => s.scope === "shared")?.body ?? "").length : null;
  const agentBriefs = briefScopes.filter((s) => s.scope !== "shared" && s.body.trim()).length;

  return (
    <>
      <PageHeader
        title="페이지"
        description="기억이 쌓이는 세 층을 한 화면에서 봅니다. 메모(1층)를 드림이 페이지(2층)로 정리하고, 그중 꼭 필요한 것만 브리프(3층)에 올립니다."
        actions={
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
        }
      />

      <div role="tablist" aria-label="기억 층" className="mb-5 grid gap-2.5 sm:grid-cols-3">
        <FloorTile
          active={floor === "notes"}
          onClick={() => setFloor("notes")}
          level="1층 · 메모"
          value={noteCount == null ? "…" : formatNumber(noteCount)}
          unit="장"
          note={
            stats.data?.last_dream_at
              ? `대화에서 뽑은 원본 · 마지막 드림 ${formatRelative(stats.data.last_dream_at)}`
              : "대화에서 뽑은 원본"
          }
          next="→ 드림"
        />
        <FloorTile
          active={floor === "pages"}
          onClick={() => setFloor("pages")}
          level="2층 · 페이지"
          value={pages.data ? formatNumber(all.length) : "…"}
          unit="권"
          note={pages.data ? `오늘 바뀜 ${formatNumber(changedToday)} · 고정 ${formatNumber(pinned)}` : "드림이 주제별로 정리"}
          next="→ 브리프"
        />
        <FloorTile
          active={floor === "brief"}
          onClick={() => setFloor("brief")}
          level="3층 · 브리프"
          value={briefChars == null ? "…" : formatNumber(briefChars)}
          unit={`/ ${formatNumber(BRIEF_LIMIT)}자`}
          note={`공용 + 에이전트 ${formatNumber(agentBriefs)}칸, CLAUDE.md처럼 읽음`}
        />
      </div>

      <div role="tabpanel" aria-label={floor === "notes" ? "1층 메모" : floor === "pages" ? "2층 페이지" : "3층 브리프"}>
        {floor === "pages" ? (
          <PagesTable key={profile} pages={pages} all={all} />
        ) : floor === "notes" ? (
          <NotesTable
            key={shownProfile}
            profile={shownProfile}
            // Kind counts are for the whole account: shown only when that is this one profile.
            byKind={singleProfile ? stats.data?.by_kind : undefined}
            kindCodes={Object.keys(stats.data?.by_kind ?? {})}
            total={noteCount ?? undefined}
          />
        ) : (
          <BriefTable brief={brief} />
        )}
      </div>
    </>
  );
}

function FloorTile({
  active,
  onClick,
  level,
  value,
  unit,
  note,
  next,
}: {
  active: boolean;
  onClick: () => void;
  level: string;
  value: string;
  unit: string;
  note: string;
  next?: string;
}) {
  return (
    <button
      type="button"
      role="tab"
      aria-selected={active}
      onClick={onClick}
      className={cn(
        "relative flex flex-col items-start rounded-xl border bg-surface px-4 py-3.5 text-left outline-none transition-colors focus-visible:ring-2 focus-visible:ring-brand",
        active ? "border-brand shadow-[inset_0_0_0_1px_var(--color-brand)]" : "border-line hover:border-line-strong",
      )}
    >
      <span className="text-xs text-fg-muted">{level}</span>
      <span className="mt-1 text-[26px] leading-tight font-bold tabular-nums">
        {value}
        <span className="ml-1 text-sm font-medium text-fg-muted">{unit}</span>
      </span>
      <span className="text-xs text-fg-muted">{note}</span>
      {next ? <span className="absolute top-3.5 right-4 text-[11px] text-fg-faint">{next}</span> : null}
    </button>
  );
}

function FilterChip({ label, count, active, onClick }: { label: string; count?: number; active: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={cn(
        "inline-flex h-7 items-center gap-1.5 rounded-full border px-3 text-[13px] whitespace-nowrap outline-none transition-colors focus-visible:ring-2 focus-visible:ring-brand",
        active ? "border-line-strong bg-raised text-fg" : "border-line text-fg-muted hover:border-line-strong hover:text-fg",
      )}
    >
      {label}
      {count == null ? null : <span className="text-fg-faint tabular-nums">{formatNumber(count)}</span>}
    </button>
  );
}

const faint = <span className="text-fg-faint">-</span>;

// ---------- 2층 페이지 ----------

type PageRow = {
  id: number;
  href: string;
  title: string;
  summary: string;
  type: string;
  status: string;
  profile: string | null;
  repo: string | null;
  version: number;
  pinned: boolean;
  updated_at: string;
};

function PagesTable({ pages, all }: { pages: ReturnType<typeof usePages>; all: PageSummary[] }) {
  const router = useRouter();
  const [q, setQ] = useState("");
  const [type, setType] = useState("");
  const [pinnedOnly, setPinnedOnly] = useState(false);
  const [page, setPage] = useState(1);
  const rowClick = useRowClick<PageRow>((row) => router.push(row.href));

  const types = Object.entries(
    all.reduce<Record<string, number>>((acc, p) => ({ ...acc, [p.type]: (acc[p.type] ?? 0) + 1 }), {}),
  ).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  const needle = q.trim().toLowerCase();
  const shown = all
    .filter((p) => (!type || p.type === type) && (!pinnedOnly || p.pinned))
    .filter((p) => !needle || `${p.title}\n${p.summary}\n${p.slug}`.toLowerCase().includes(needle))
    .sort((a, b) => b.updated_at.localeCompare(a.updated_at));
  const pageCount = Math.max(1, Math.ceil(shown.length / PAGE_SIZE));
  const current = Math.min(page, pageCount);
  const rows: PageRow[] = shown
    .slice((current - 1) * PAGE_SIZE, current * PAGE_SIZE)
    .map((p) => ({
      id: p.id,
      href: pageHref(p.type, p.slug, p.profile),
      title: p.title,
      summary: p.summary,
      type: p.type,
      status: p.status,
      profile: p.profile,
      repo: p.repo,
      version: p.version,
      pinned: p.pinned,
      updated_at: p.updated_at,
    }));
  const narrow = (fn: () => void) => {
    fn();
    setPage(1);
  };

  const columns: TableColumn<PageRow>[] = [
    {
      key: "title",
      header: <ColumnLabel icon={Type} label="제목" />,
      width: proportional(1, { minWidth: 320 }),
      renderCell: (row) => (
        <div className="flex min-w-0 flex-col py-0.5">
          <Link href={row.href} className="truncate font-medium text-fg hover:underline">
            {row.pinned ? <span title="고정됨: 드림이 고치지 않습니다">📌 </span> : null}
            {row.title}
          </Link>
          {row.summary ? <span className="truncate text-[13px] text-fg-muted">{row.summary}</span> : null}
        </div>
      ),
    },
    {
      key: "type",
      header: <ColumnLabel icon={Shapes} label="종류" />,
      width: pixel(112),
      renderCell: (row) => (
        <span className="flex gap-1">
          <Badge label={typeName(row.type)} />
          {row.status !== "active" ? <Badge label={row.status} variant="warning" /> : null}
        </span>
      ),
    },
    {
      key: "profile",
      header: <ColumnLabel icon={UserRound} label="칸" />,
      width: pixel(104),
      renderCell: (row) => <span className="truncate text-fg-muted">{profileLabel(row.profile)}</span>,
    },
    {
      key: "repo",
      header: <ColumnLabel icon={FolderGit2} label="저장소" />,
      width: pixel(140),
      renderCell: (row) => (row.repo ? <span className="truncate text-fg-muted">{row.repo}</span> : faint),
    },
    {
      key: "version",
      header: <ColumnLabel icon={GitCommitVertical} label="판" />,
      width: pixel(72),
      renderCell: (row) => <span className="text-fg-muted tabular-nums">v{row.version}</span>,
    },
    {
      key: "updated_at",
      header: <ColumnLabel icon={Clock} label="바뀐 때" />,
      width: pixel(120),
      renderCell: (row) => <span className="whitespace-nowrap text-fg-muted">{formatRelative(row.updated_at)}</span>,
    },
  ];

  return (
    <>
      <div className="mb-3 flex flex-wrap items-end gap-2">
        <div className="min-w-60 flex-1">
          <TextInput
            type="search"
            label="제목과 요약에서 찾기"
            isLabelHidden
            width="100%"
            startIcon={Search}
            value={q}
            placeholder="제목, 요약, 주소로 찾기"
            onChange={(v) => narrow(() => setQ(v))}
          />
        </div>
      </div>
      <div role="group" aria-label="종류로 거르기" className="mb-3 flex flex-wrap gap-1.5">
        <FilterChip label="전체" count={all.length} active={!type && !pinnedOnly} onClick={() => narrow(() => (setType(""), setPinnedOnly(false)))} />
        {types.map(([t, n]) => (
          <FilterChip key={t} label={typeName(t)} count={n} active={type === t} onClick={() => narrow(() => setType(type === t ? "" : t))} />
        ))}
        <FilterChip
          label="📌 고정"
          count={all.filter((p) => p.pinned).length}
          active={pinnedOnly}
          onClick={() => narrow(() => setPinnedOnly(!pinnedOnly))}
        />
      </div>

      {pages.isPending ? (
        <LoadingState />
      ) : pages.isError ? (
        <ErrorState error={pages.error} onRetry={() => void pages.refetch()} />
      ) : all.length === 0 ? (
        <EmptyState title="아직 페이지가 없습니다" description="메모가 쌓이면 드림이 몇 분 뒤 페이지를 만듭니다." />
      ) : rows.length === 0 ? (
        <EmptyState title="맞는 페이지가 없습니다" description="검색어나 거르기를 바꿔 보세요." />
      ) : (
        <>
          <TableFrame>
            <Table data={rows} columns={columns} idKey="id" aria-label="페이지 목록" plugins={{ rowClick }} {...TABLE_LOOK} />
          </TableFrame>
          <div className="mt-3">
            <Pager page={current} pageSize={PAGE_SIZE} total={shown.length} onPage={setPage} />
          </div>
        </>
      )}
    </>
  );
}

// ---------- 1층 메모 ----------

type NoteRow = { id: number; body: string; kind: string; repo: string | null; agent: string | null; created_at: string };

function NotesTable({
  profile,
  byKind,
  kindCodes,
  total,
}: {
  profile: string;
  byKind?: Record<string, number>;
  kindCodes: string[];
  total?: number;
}) {
  const router = useRouter();
  const [draft, setDraft] = useState("");
  const [q, setQ] = useState("");
  const [kind, setKind] = useState<EpisodeKind | undefined>();
  const episodes = useEpisodes({ profile: profile || undefined, kind, q: q || undefined });
  const rowClick = useRowClick<NoteRow>((row) => router.push(`/memories?id=${row.id}`));
  const rows: NoteRow[] = (episodes.data?.pages ?? []).flatMap((p) => p.episodes);
  const kinds: [string, number | undefined][] = byKind
    ? Object.entries(byKind).sort((a, b) => b[1] - a[1])
    : kindCodes.map((k) => [k, undefined]);

  const columns: TableColumn<NoteRow>[] = [
    {
      key: "id",
      header: <ColumnLabel icon={Hash} label="번호" />,
      width: pixel(96),
      renderCell: (row) => <span className="font-mono text-xs text-fg-muted">#{row.id}</span>,
    },
    {
      key: "body",
      header: <ColumnLabel icon={Type} label="내용" />,
      width: proportional(1, { minWidth: 320 }),
      renderCell: (row) => (
        <Link href={`/memories?id=${row.id}`} className="block truncate text-fg hover:underline">
          {row.body}
        </Link>
      ),
    },
    {
      key: "kind",
      header: <ColumnLabel icon={Layers} label="종류" />,
      width: pixel(96),
      renderCell: (row) => <span className="text-fg-muted">{episodeKindLabel(row.kind)}</span>,
    },
    {
      key: "repo",
      header: <ColumnLabel icon={FolderGit2} label="저장소" />,
      width: pixel(140),
      renderCell: (row) => (row.repo ? <span className="truncate text-fg-muted">{row.repo}</span> : faint),
    },
    {
      key: "agent",
      header: <ColumnLabel icon={UserRound} label="에이전트" />,
      width: pixel(120),
      renderCell: (row) => (row.agent ? <span className="truncate text-fg-muted">{row.agent}</span> : faint),
    },
    {
      key: "created_at",
      header: <ColumnLabel icon={Clock} label="만든 때" />,
      width: pixel(120),
      renderCell: (row) => <span className="whitespace-nowrap text-fg-muted">{formatRelative(row.created_at)}</span>,
    },
  ];

  return (
    <>
      <form
        className="mb-3"
        onSubmit={(e) => {
          e.preventDefault();
          setQ(draft.trim());
        }}
      >
        <TextInput
          type="search"
          label="메모 내용에서 찾기"
          isLabelHidden
          width="100%"
          startIcon={Search}
          value={draft}
          placeholder="메모 내용으로 찾기 (Enter)"
          onChange={setDraft}
        />
      </form>
      {kinds.length ? (
        <div role="group" aria-label="종류로 거르기" className="mb-3 flex flex-wrap gap-1.5">
          <FilterChip label="전체" count={total} active={!kind} onClick={() => setKind(undefined)} />
          {kinds.map(([k, n]) => (
            <FilterChip
              key={k}
              label={episodeKindLabel(k)}
              count={n}
              active={kind === k}
              onClick={() => setKind(kind === k ? undefined : episodeKindFrom(k))}
            />
          ))}
        </div>
      ) : null}

      {episodes.isPending ? (
        <LoadingState />
      ) : episodes.isError ? (
        <ErrorState error={episodes.error} onRetry={() => void episodes.refetch()} />
      ) : rows.length === 0 ? (
        <EmptyState title={q || kind ? "맞는 메모가 없습니다" : "아직 메모가 없습니다"} description="대화가 끝나면 메모가 여기에 쌓입니다." />
      ) : (
        <>
          <TableFrame>
            <Table data={rows} columns={columns} idKey="id" aria-label="메모 목록" plugins={{ rowClick }} {...TABLE_LOOK} />
          </TableFrame>
          <div className="mt-3 flex items-center justify-between gap-2 text-[13px] text-fg-muted">
            <span className="tabular-nums">{formatNumber(rows.length)}개 보는 중</span>
            <span className="flex items-center gap-3">
              {episodes.hasNextPage ? (
                <Button
                  size="sm"
                  label={episodes.isFetchingNextPage ? "불러오는 중" : "더 불러오기"}
                  isDisabled={episodes.isFetchingNextPage}
                  onClick={() => void episodes.fetchNextPage()}
                />
              ) : null}
              <Link href="/memories" className="hover:text-fg hover:underline">
                기억 화면에서 보기 →
              </Link>
            </span>
          </div>
        </>
      )}
    </>
  );
}

// ---------- 3층 브리프 ----------

type BriefRow = { id: string; title: string; body: string; chars: number };

function BriefTable({ brief }: { brief: ReturnType<typeof useBriefs> }) {
  const router = useRouter();
  const rowClick = useRowClick<BriefRow>(() => router.push("/brief"));
  if (brief.isPending) return <LoadingState />;
  if (brief.isError) return <ErrorState error={brief.error} onRetry={() => void brief.refetch()} />;

  const limit = brief.data.limit || BRIEF_LIMIT;
  const rows: BriefRow[] = brief.data.scopes.map((s) => ({ id: s.scope, title: briefTitle(s.scope), body: s.body.trim(), chars: s.body.length }));
  const overLimit = rows.some((r) => r.chars > limit);
  const columns: TableColumn<BriefRow>[] = [
    {
      key: "title",
      header: <ColumnLabel icon={Type} label="브리프" />,
      width: pixel(220),
      renderCell: (row) => (
        <Link href="/brief" className="font-medium text-fg hover:underline">
          {row.title}
        </Link>
      ),
    },
    {
      key: "body",
      header: <ColumnLabel icon={Layers} label="첫 줄" />,
      width: proportional(1, { minWidth: 280 }),
      renderCell: (row) =>
        row.body ? <span className="block truncate text-fg-muted">{row.body.split("\n")[0]}</span> : <span className="text-fg-faint">비어 있습니다</span>,
    },
    {
      key: "chars",
      header: <ColumnLabel icon={Hash} label="글자 수" />,
      width: pixel(104),
      renderCell: (row) => <span className="text-fg-muted tabular-nums">{formatNumber(row.chars)}자</span>,
    },
  ];

  return (
    <>
      <TableFrame>
        <Table data={rows} columns={columns} idKey="id" aria-label="브리프 목록" plugins={{ rowClick }} {...TABLE_LOOK} />
      </TableFrame>
      <p className={cn("mt-3 text-[13px] tabular-nums", overLimit ? "text-danger" : "text-fg-muted")}>
        에이전트는 공용 + 자기 칸을 받습니다. 칸마다 {formatNumber(limit)}자 ·{" "}
        <Link href="/brief" className="hover:text-fg hover:underline">
          브리프 화면에서 고치기 →
        </Link>
      </p>
    </>
  );
}
