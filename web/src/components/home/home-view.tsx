"use client";

import {
  ArrowRight,
  CalendarClock,
  Mail,
  MoonStar,
  NotebookText,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { PageHeader } from "@/components/app/page-header";
import { ActivityPanel, AgentSharePanel } from "@/components/home/activity-panel";
import { StandupPanel } from "@/components/home/standup-panel";
import { LoadingState } from "@/components/app/states";
import { problemJobs } from "@/components/jobs/job-stats";
import { episodeKindLabel } from "@/components/memory/labels";
import { useInboxAgents, useInboxRecent } from "@/lib/api/inbox";
import { useJobs } from "@/lib/api/jobs";
import { useMe } from "@/lib/api/me";
import { useEpisodes, useMemoryStats, useProfiles, type MemoryStats, type ProfileInfo } from "@/lib/api/memory";
import { formatNumber, formatRelative } from "@/lib/format";
import { displayName, firstLine, summarize } from "@/lib/inbox/letters";
import { permits } from "@/lib/rbac";
import { useHydrated } from "@/lib/use-hydrated";
import { cn } from "@/lib/utils";
import { timeZone } from "@/lib/time-zone";

/** How many recent things each activity list shows. */
const RECENT = 5;

/** "12월 7일 (일)", the server's time zone. */
function today(): string {
  return new Date().toLocaleDateString("ko-KR", {
    month: "long",
    day: "numeric",
    weekday: "short",
    timeZone: timeZone(),
  });
}

/** Today, by the server's clock, as `YYYY-MM-DD` (the day the standup and the activity belong to). */
function todayKey(): string {
  return new Date().toLocaleDateString("sv-SE", { timeZone: timeZone() });
}

/**
 * 홈: a dashboard of everything folio holds. A row of numbers (each a door to its screen), today's
 * standup written from the agents' notes, when and by whom memories came in today, then what
 * came in last: memories and letters.
 */
export function HomeView() {
  // The app shell has often fetched the account and the letters before this
  // screen hydrates, and the server never has them: the numbers would differ from the
  // server HTML. Show the loading frame until hydration is done, then the real screen.
  const hydrated = useHydrated();

  return (
    <>
      <PageHeader title="홈" description={`${today()} · 기억, 편지, 드림이 지금 어떤지 한눈에 봅니다.`} />
      {hydrated ? <Dashboard /> : <LoadingState />}
    </>
  );
}

function Dashboard() {
  // Jobs are admin only; a member never asks for them.
  const admin = permits(useMe()?.role, "system:manage");
  const stats = useMemoryStats();
  const profiles = useProfiles();
  const jobs = useJobs(admin);
  const episodes = useEpisodes({});
  const s = stats.data;
  const day = todayKey();

  return (
    <div className="flex flex-col gap-4">
      <section
        aria-label="한눈에 보는 숫자"
        className={cn("grid grid-cols-2 gap-3", admin ? "lg:grid-cols-4" : "md:grid-cols-3")}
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
      </section>

      <StandupPanel day={day} />

      <div className="grid items-start gap-4 xl:grid-cols-[2fr_1fr]">
        <ActivityPanel day={day} />
        <div className="flex min-w-0 flex-col gap-4">
          <AgentSharePanel day={day} />
          <Panel title="칸별 기억" href="/memories" more="기억 보기">
            {profiles.isError ? (
              <Quiet>칸을 불러오지 못했습니다</Quiet>
            ) : !profiles.data ? (
              <Quiet>불러오는 중입니다</Quiet>
            ) : (
              <ProfileShare profiles={profiles.data} />
            )}
          </Panel>
        </div>
      </div>

      <div className="grid items-start gap-4 lg:grid-cols-2">
        <MemoryFeed episodes={episodes} />
        <LetterFeed />
      </div>
    </div>
  );
}

// ---------- the row of numbers ----------

type Tone = "brand" | "notice" | "quiet";
const TONE: Record<Tone, string> = {
  brand: "bg-brand-muted text-brand",
  notice: "bg-notice-muted text-notice",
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
