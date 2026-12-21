"use client";

import { TextInput } from "@astryxdesign/core/TextInput";
import {
  ArrowRight,
  CalendarClock,
  FolderOpen,
  GraduationCap,
  Mail,
  MoonStar,
  NotebookText,
  Plus,
  Search,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { useSyncExternalStore, type ReactNode } from "react";

import { PageHeader } from "@/components/app/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/app/states";
import { problemJobs } from "@/components/jobs/job-stats";
import { Highlight, KindBadge } from "@/components/library/kind-badge";
import { episodeKindLabel } from "@/components/memory/labels";
import { useInboxAgents, useInboxRecent } from "@/lib/api/inbox";
import { useJobs } from "@/lib/api/jobs";
import { useLibraryDocs, type LibraryDoc } from "@/lib/api/library";
import { useMe } from "@/lib/api/me";
import { useEpisodes, useMemoryStats, useProfiles, type MemoryStats, type ProfileInfo } from "@/lib/api/memory";
import { formatNumber, formatRelative } from "@/lib/format";
import { displayName, firstLine, summarize } from "@/lib/inbox/letters";
import { readingStatus } from "@/lib/library/books";
import { filterDocs, previewLine } from "@/lib/library/search";
import { ROOMS, SHELF_LIST, SHELVES, docPath, newPath, type RoomKey } from "@/lib/library/shelves";
import { permits } from "@/lib/rbac";
import { cn } from "@/lib/utils";

/** How many recent things each activity list shows. */
const RECENT = 5;

/** The search words live in the address so going back from a doc keeps them. */
function useSearchWords() {
  const search = useSearchParams();
  const pathname = usePathname();
  const q = search.get("q") ?? "";
  const setQ = (next: string) => {
    const p = new URLSearchParams(search.toString());
    if (next) p.set("q", next);
    else p.delete("q");
    const qs = p.toString();
    window.history.replaceState(null, "", qs ? `${pathname}?${qs}` : pathname);
  };
  return { q, setQ };
}

const noSubscribe = () => () => {};

/** "12월 7일 (일)", Korean time. */
function today(): string {
  return new Date().toLocaleDateString("ko-KR", {
    month: "long",
    day: "numeric",
    weekday: "short",
    timeZone: "Asia/Seoul",
  });
}

/**
 * 홈: a dashboard of the whole library. A row of numbers (each a door to its screen),
 * then for admins how the memories grew and what they are about, then what came in
 * last: memories, letters and docs. Typing in the search box swaps the dashboard for
 * the docs found on every shelf at once.
 */
export function HomeView() {
  const docs = useLibraryDocs();
  const { q, setQ } = useSearchWords();
  const words = q.trim();
  // The app shell has often fetched the account, the letters and the docs before this
  // screen hydrates, and the server never has them: the numbers would differ from the
  // server HTML. Show the loading frame until hydration is done, then the real screen.
  const hydrated = useSyncExternalStore(noSubscribe, () => true, () => false);

  return (
    <>
      <PageHeader title="홈" description={`${today()} · 기억, 편지, 드림, 자료가 지금 어떤지 한눈에 봅니다.`} />
      <div className="mb-5">
        <TextInput
          type="search"
          label="홈에서 찾기"
          isLabelHidden
          width="100%"
          startIcon={Search}
          value={q}
          placeholder="스킬, 지침, 메모, 책, 원칙에서 한 번에 찾기"
          onChange={setQ}
        />
      </div>

      {!hydrated ? <LoadingState /> : words ? <Found q={words} docs={docs} /> : <Dashboard docs={docs} />}
    </>
  );
}

type Docs = ReturnType<typeof useLibraryDocs>;

function Dashboard({ docs }: { docs: Docs }) {
  // Jobs are admin only; a member never asks for them.
  const admin = permits(useMe()?.role, "system:manage");
  const stats = useMemoryStats();
  const profiles = useProfiles();
  const jobs = useJobs(admin);
  const episodes = useEpisodes({});
  const s = stats.data;

  return (
    <div className="flex flex-col gap-4">
      <section
        aria-label="한눈에 보는 숫자"
        className={cn("grid grid-cols-2 gap-3", admin ? "lg:grid-cols-3 xl:grid-cols-6" : "md:grid-cols-3 xl:grid-cols-5")}
      >
        <Tile
          href="/memories"
          icon={NotebookText}
          tone="brand"
          label="전체 기억"
          value={s ? formatNumber(s.episodes) : null}
          sub={stats.isError ? "기억 엔진에서 읽지 못했습니다" : s ? `페이지 ${formatNumber(s.pages)}개` : undefined}
          alert={stats.isError}
        />
        <DreamTile stats={s} />
        {admin ? <JobsTile jobs={jobs.data?.jobs} failed={jobs.isError} /> : null}
        <InboxTile />
        <ShelfTile room="docs" icon={FolderOpen} docs={docs} />
        <ShelfTile room="study" icon={GraduationCap} docs={docs} />
      </section>

      <div className="grid gap-4 xl:grid-cols-[2fr_1fr]">
        <Panel title="칸별 기억" href="/memories" more="기억 보기">
          {profiles.isError ? (
            <Quiet>칸을 불러오지 못했습니다</Quiet>
          ) : !profiles.data ? (
            <Quiet>불러오는 중입니다</Quiet>
          ) : (
            <ProfileShare profiles={profiles.data} />
          )}
        </Panel>
        <Panel title="종류별 기억" href="/memories" more="기억 보기">
          {stats.isError ? (
            <Quiet>숫자를 불러오지 못했습니다</Quiet>
          ) : !s ? (
            <Quiet>불러오는 중입니다</Quiet>
          ) : (
            <KindShare byKind={s.by_kind} />
          )}
        </Panel>
      </div>

      <div className="grid items-start gap-4 lg:grid-cols-3">
        <MemoryFeed episodes={episodes} />
        <LetterFeed />
        <DocFeed docs={docs} />
      </div>
    </div>
  );
}

// ---------- the row of numbers ----------

type Tone = "brand" | "notice" | "study" | "quiet";
const TONE: Record<Tone, string> = {
  brand: "bg-brand-muted text-brand",
  notice: "bg-notice-muted text-notice",
  study: "bg-study-muted text-study",
  quiet: "bg-raised text-fg",
};

/**
 * One number, a door to the screen it comes from. `value` null: not known yet.
 * `alert` turns the note red (errors, failed jobs).
 */
function Tile({
  href,
  icon: Icon,
  tone,
  label,
  value,
  sub,
  alert = false,
}: {
  href: string;
  icon: LucideIcon;
  tone: Tone;
  label: string;
  value: string | null;
  sub?: string;
  alert?: boolean;
}) {
  return (
    <Link
      href={href}
      aria-label={`${label} ${value ?? "-"}`}
      className="group flex min-w-0 flex-col gap-2 rounded-xl border border-line bg-surface p-4 transition-colors outline-none hover:border-line-strong hover:bg-raised focus-visible:ring-2 focus-visible:ring-brand"
    >
      <span className="flex items-center gap-2 text-[13px] text-fg-muted group-hover:text-fg">
        <span aria-hidden className={cn("flex size-6 shrink-0 items-center justify-center rounded-md", TONE[tone])}>
          <Icon className="size-3.5" />
        </span>
        <span className="truncate">{label}</span>
      </span>
      <span className="flex items-end justify-between gap-2">
        <span className="text-2xl leading-tight font-semibold tabular-nums">
          {value ?? <span className="text-fg-faint">-</span>}
        </span>
      </span>
      {sub ? <span className={cn("truncate text-xs", alert ? "text-danger" : "text-fg-muted")}>{sub}</span> : null}
    </Link>
  );
}

function JobsTile({ jobs, failed }: { jobs: Parameters<typeof problemJobs>[0] | undefined; failed: boolean }) {
  const all = jobs ?? [];
  const problems = problemJobs(all);
  return (
    <Tile
      href="/jobs"
      icon={CalendarClock}
      tone="quiet"
      label="예약 작업"
      value={jobs ? `${formatNumber(all.length - problems.length)} / ${formatNumber(all.length)}` : null}
      sub={
        failed && !jobs
          ? "상태를 불러오지 못했습니다"
          : !jobs
            ? undefined
            : problems.length
              ? `살펴볼 작업 ${formatNumber(problems.length)}개 · ${problems[0].name}`
              : "모두 정상"
      }
      alert={problems.length > 0 || (failed && !jobs)}
    />
  );
}

function InboxTile() {
  const agents = useInboxAgents();
  const summary = summarize(agents.data);
  return (
    <Tile
      href="/inbox"
      icon={Mail}
      tone="notice"
      label="안 읽은 편지"
      value={summary ? formatNumber(summary.unread) : null}
      sub={summary ? `연결된 에이전트 ${formatNumber(summary.connected)}개` : undefined}
    />
  );
}

function DreamTile({ stats }: { stats: MemoryStats | undefined }) {
  return (
    <Tile
      href="/dream"
      icon={MoonStar}
      tone="brand"
      label="드림 · 검토할 카드"
      value={stats ? formatNumber(stats.pending_cards) : null}
      sub={
        !stats
          ? undefined
          : stats.last_dream_at
            ? `마지막 드림 ${formatRelative(stats.last_dream_at)}`
            : "아직 드림이 돌지 않았습니다"
      }
    />
  );
}

/** All the docs of one room, and how many sit on each of its shelves. */
function ShelfTile({ room, icon, docs }: { room: RoomKey; icon: LucideIcon; docs: Docs }) {
  const info = ROOMS[room];
  const mine = (docs.data ?? []).filter((d) => info.kinds.includes(d.kind));
  return (
    <Tile
      href={SHELVES[info.kinds[0]].path}
      icon={icon}
      tone={room === "study" ? "study" : "brand"}
      label={info.label}
      value={docs.data ? formatNumber(mine.length) : null}
      sub={
        docs.data
          ? info.kinds
              .map((kind) => `${SHELVES[kind].label} ${formatNumber(mine.filter((d) => d.kind === kind).length)}`)
              .join(" · ")
          : undefined
      }
    />
  );
}

// ---------- pictures ----------

/** Each profile with its notes and pages, a bar for its share of the notes; a door to its memories. */
function ProfileShare({ profiles }: { profiles: ProfileInfo[] }) {
  const sum = profiles.reduce((n, p) => n + p.episodes, 0);
  if (!profiles.length) return <Quiet>아직 기억이 없습니다</Quiet>;
  return (
    <ul aria-label="칸별 기억 수" className="flex flex-col gap-1">
      {profiles.map((p) => (
        <li key={p.name}>
          <Link
            href={`/memories?profile=${encodeURIComponent(p.name)}`}
            className="flex items-center gap-3 rounded-md px-2 py-1.5 text-sm hover:bg-raised"
          >
            <span className="w-28 shrink-0 truncate">{p.name}</span>
            <span aria-hidden className="h-2 min-w-0 flex-1 overflow-hidden rounded-full bg-raised">
              <span className="block h-full rounded-full bg-olive" style={{ width: `${sum ? (100 * p.episodes) / sum : 0}%` }} />
            </span>
            <span className="w-16 text-right tabular-nums">{formatNumber(p.episodes)}</span>
            <span className="w-20 text-right text-xs text-fg-muted tabular-nums">페이지 {formatNumber(p.pages)}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

function KindShare({ byKind }: { byKind: Record<string, number> }) {
  const entries = Object.entries(byKind).sort(([, a], [, b]) => b - a);
  if (!entries.length) return <Quiet>아직 기억이 없습니다</Quiet>;
  return (
    <ul aria-label="종류별 기억 수" className="flex flex-col gap-1">
      {entries.map(([kind, n]) => (
        <li key={kind}>
          <Link
            href={`/memories?kind=${encodeURIComponent(kind)}`}
            className="flex items-center gap-2 rounded-md px-2 py-1.5 text-sm hover:bg-raised"
          >
            <span className="min-w-0 flex-1 truncate">{episodeKindLabel(kind)}</span>
            <span className="tabular-nums">{formatNumber(n)}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

// ---------- what came in last ----------

function Panel({
  title,
  href,
  more,
  children,
}: {
  title: string;
  href: string;
  more: string;
  children: ReactNode;
}) {
  return (
    <section aria-label={title} className="flex min-w-0 flex-col gap-3 rounded-xl border border-line bg-surface p-5">
      <header className="flex items-center justify-between gap-3">
        <h2 className="text-[15px] font-semibold">{title}</h2>
        <Link href={href} className="inline-flex shrink-0 items-center gap-1 text-[13px] text-fg-muted hover:text-fg">
          {more}
          <ArrowRight aria-hidden className="size-3.5" />
        </Link>
      </header>
      {children}
    </section>
  );
}

function Quiet({ children }: { children: ReactNode }) {
  return <p className="text-[13px] text-fg-muted">{children}</p>;
}

function Feed({ label, children }: { label: string; children: ReactNode }) {
  return (
    <ul aria-label={label} className="flex flex-col divide-y divide-line">
      {children}
    </ul>
  );
}

function MemoryFeed({ episodes }: { episodes: ReturnType<typeof useEpisodes> }) {
  const newest = episodes.data?.pages[0]?.episodes.slice(0, RECENT) ?? [];
  return (
    <Panel title="최근 기억" href="/memories" more="모두 보기">
      {episodes.isError ? (
        <Quiet>기억을 불러오지 못했습니다</Quiet>
      ) : episodes.isPending ? (
        <Quiet>불러오는 중입니다</Quiet>
      ) : newest.length === 0 ? (
        <Quiet>아직 기억이 없습니다</Quiet>
      ) : (
        <Feed label="최근 기억">
          {newest.map((m) => (
            <li key={m.id} className="flex flex-col gap-0.5 py-2.5 first:pt-0">
              <Link href={`/memories?id=${m.id}`} className="line-clamp-2 text-sm hover:underline">
                {m.body}
              </Link>
              <span className="text-[12px] text-fg-faint">
                {[episodeKindLabel(m.kind), m.agent, formatRelative(m.created_at)].filter(Boolean).join(" · ")}
              </span>
            </li>
          ))}
        </Feed>
      )}
    </Panel>
  );
}

function LetterFeed() {
  const recent = useInboxRecent();
  const letters = (recent.data?.messages ?? []).slice(0, RECENT);
  return (
    <Panel title="최근 편지" href="/inbox" more="우편함 열기">
      {recent.isError ? (
        <Quiet>편지를 불러오지 못했습니다</Quiet>
      ) : recent.isPending ? (
        <Quiet>불러오는 중입니다</Quiet>
      ) : letters.length === 0 ? (
        <Quiet>아직 주고받은 편지가 없습니다</Quiet>
      ) : (
        <Feed label="최근 편지">
          {letters.map((m) => (
            <li key={m.id} className="flex min-w-0 flex-col gap-0.5 py-2.5 first:pt-0">
              <span className={cn("truncate text-sm", !m.read_at && "font-semibold")}>{firstLine(m.body)}</span>
              <span className="text-[12px] text-fg-faint">
                {displayName(m.from_agent)} → {displayName(m.to_agent)} · {formatRelative(m.created_at)}
                {m.read_at ? "" : " · 안 읽음"}
              </span>
            </li>
          ))}
        </Feed>
      )}
    </Panel>
  );
}

/** Every doc on every shelf, the ones changed last first, and the books being read now. */
function DocFeed({ docs }: { docs: Docs }) {
  const all = docs.data ?? [];
  const recent = [...all].sort((a, b) => b.updated_at.localeCompare(a.updated_at)).slice(0, RECENT);
  const reading = all.filter((d) => d.kind === "book" && readingStatus(d) === "reading");
  const first = SHELVES[ROOMS.docs.kinds[0]];

  return (
    <Panel title="최근에 고친 글" href={first.path} more="자료 보기">
      {reading.length ? (
        <div role="group" aria-label="읽는 중인 책" className="flex flex-wrap items-baseline gap-x-3 gap-y-1 text-sm">
          <span aria-hidden className="text-[12px] text-fg-faint">
            읽는 중
          </span>
          {reading.map((book) => (
            <Link key={book.id} href={docPath(book)} className="text-fg underline-offset-2 hover:underline">
              {book.title}
            </Link>
          ))}
        </div>
      ) : null}
      {docs.isError ? (
        <Quiet>글을 불러오지 못했습니다</Quiet>
      ) : docs.isPending ? (
        <Quiet>불러오는 중입니다</Quiet>
      ) : all.length === 0 ? (
        <div className="flex flex-col items-start gap-2">
          <Quiet>아직 담은 글이 없습니다</Quiet>
          <Link href={newPath(first.kind)} className="inline-flex items-center gap-1 text-sm text-brand hover:underline">
            <Plus aria-hidden className="size-3.5" />첫 {first.label} 담기
          </Link>
        </div>
      ) : (
        <Feed label="최근에 고친 글">
          {recent.map((d) => (
            <li key={d.id} className="flex items-center gap-2 py-2.5 first:pt-0">
              <Link href={docPath(d)} className="min-w-0 flex-1 truncate text-sm hover:underline">
                {d.title}
              </Link>
              <KindBadge kind={d.kind} />
              <span className="w-14 shrink-0 text-right text-[12px] text-fg-faint tabular-nums">
                {formatRelative(d.updated_at)}
              </span>
            </li>
          ))}
        </Feed>
      )}
    </Panel>
  );
}

/** What the search words found among the docs, shelf by shelf, and a way on into the memories. */
function Found({ q, docs }: { q: string; docs: Docs }) {
  const hits = filterDocs(docs.data ?? [], { q, kind: "", tag: "" });
  const groups = SHELF_LIST.map((shelf) => ({ shelf, found: hits.filter((d) => d.kind === shelf.kind) })).filter(
    (g) => g.found.length > 0,
  );

  return (
    <>
      <p className="mb-4 text-sm">
        <Link
          href={`/memories?q=${encodeURIComponent(q)}`}
          className="inline-flex items-center gap-1.5 text-brand hover:underline"
        >
          <NotebookText aria-hidden className="size-4" />
          기억에서 “{q}” 찾기
        </Link>
      </p>
      {docs.isPending ? (
        <LoadingState />
      ) : docs.isError ? (
        <ErrorState error={docs.error} onRetry={() => void docs.refetch()} />
      ) : groups.length === 0 ? (
        <EmptyState
          title="자료와 배움의 글에서는 찾지 못했습니다"
          description="검색어를 바꾸거나, 위의 링크로 기억에서 찾아보세요."
        />
      ) : (
        <section aria-label="찾은 글" className="flex flex-col gap-5">
          {groups.map(({ shelf, found }) => (
            <div key={shelf.kind}>
              <p aria-hidden className="mb-1.5 flex items-center gap-1.5 text-[13px] text-fg-muted">
                <shelf.icon className="size-3.5" />
                {shelf.label}
                <span className="text-fg-faint tabular-nums">{formatNumber(found.length)}</span>
              </p>
              <ul
                aria-label={`${shelf.label} ${formatNumber(found.length)}개`}
                className="flex flex-col divide-y divide-line rounded-lg border border-line bg-surface"
              >
                {found.map((d) => (
                  <FoundRow key={d.id} doc={d} q={q} />
                ))}
              </ul>
            </div>
          ))}
        </section>
      )}
    </>
  );
}

function FoundRow({ doc, q }: { doc: LibraryDoc; q: string }) {
  const preview = previewLine(doc, q);
  return (
    <li className="flex min-w-0 flex-col gap-0.5 px-4 py-2.5">
      <Link href={docPath(doc)} className="truncate font-medium text-fg hover:underline">
        <Highlight text={doc.title} q={q} />
      </Link>
      {preview ? (
        <span className="truncate text-[13px] text-fg-muted">
          <Highlight text={preview} q={q} />
        </span>
      ) : null}
    </li>
  );
}
