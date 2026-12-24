"use client";

import { SegmentedControl, SegmentedControlItem } from "@astryxdesign/core/SegmentedControl";
import { CircleAlert } from "lucide-react";
import Link from "next/link";
import { useState, type ReactNode } from "react";

import { BarChart } from "@/components/app/bar-chart";
import { MetricPanel } from "@/components/app/metric-panel";
import { PageHeader } from "@/components/app/page-header";
import { Quiet, Section } from "@/components/app/section";
import { LoadingState } from "@/components/app/states";
import { StandupPanel } from "@/components/home/standup-panel";
import { problemJobs } from "@/components/jobs/job-stats";
import { SELECT_CLASS } from "@/components/memory/labels";
import { useInboxAgents, useInboxRecent } from "@/lib/api/inbox";
import { useJobs } from "@/lib/api/jobs";
import { useMe } from "@/lib/api/me";
import {
  useEpisodes,
  useMemoryStats,
  useProfiles,
  useTrend,
  type MemoryStats,
  type ProfileInfo,
  type TrendSpan,
} from "@/lib/api/memory";
import { formatNumber, formatRelative } from "@/lib/format";
import { displayName, firstLine, summarize } from "@/lib/inbox/letters";
import { permits } from "@/lib/rbac";
import { timeZone } from "@/lib/time-zone";
import { useHydrated } from "@/lib/use-hydrated";
import { cn } from "@/lib/utils";

import { agentSeries, bucketLabel, totals } from "./trend-series";

const SPANS: { value: TrendSpan; label: string }[] = [
  { value: "today", label: "오늘" },
  { value: "7d", label: "7일" },
  { value: "30d", label: "30일" },
  { value: "all", label: "전체" },
];

/** How many recent things each activity list shows. */
const RECENT = 5;

/** "12월 7일 일요일", the server's time zone. */
function today(): string {
  return new Date().toLocaleDateString("ko-KR", {
    month: "long",
    day: "numeric",
    weekday: "long",
    timeZone: timeZone(),
  });
}

/** Today, by the server's clock, as `YYYY-MM-DD` (the day the standup and the activity belong to). */
function todayKey(): string {
  return new Date().toLocaleDateString("sv-SE", { timeZone: timeZone() });
}

/**
 * 홈: what needs a look first, then the memories of the picked span as one large chart with what
 * stands now beside it, today's standup, and what came in last. The span and the profile rule the
 * chart; the standup is always today's.
 */
export function HomeView() {
  // The app shell has often fetched the account and the letters before this
  // screen hydrates, and the server never has them: the numbers would differ from the
  // server HTML. Show the loading frame until hydration is done, then the real screen.
  const hydrated = useHydrated();
  const [span, setSpan] = useState<TrendSpan>("7d");
  const [profile, setProfile] = useState("");

  return (
    <>
      <PageHeader
        title={hydrated ? today() : "홈"}
        actions={
          hydrated ? (
            <>
              <ProfilePicker value={profile} onChange={setProfile} />
              <SegmentedControl label="기간" value={span} onChange={(v) => setSpan(v as TrendSpan)}>
                {SPANS.map((s) => (
                  <SegmentedControlItem key={s.value} value={s.value} label={s.label} />
                ))}
              </SegmentedControl>
            </>
          ) : null
        }
      />
      {hydrated ? <Dashboard span={span} profile={profile || undefined} /> : <LoadingState />}
    </>
  );
}

/** Which profile the numbers and charts are about. Hidden while there is only one to pick. */
function ProfilePicker({ value, onChange }: { value: string; onChange: (profile: string) => void }) {
  const profiles = useProfiles().data ?? [];
  if (profiles.length < 2) return null;
  return (
    <select aria-label="칸" className={SELECT_CLASS} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">전체 칸</option>
      {profiles.map((p) => (
        <option key={p.name} value={p.name}>
          {p.name}
        </option>
      ))}
    </select>
  );
}

function Dashboard({ span, profile }: { span: TrendSpan; profile: string | undefined }) {
  // Jobs and the AI usage are admin only; a member never asks for them.
  const admin = permits(useMe()?.role, "system:manage");
  const stats = useMemoryStats();
  const profiles = useProfiles();
  const episodes = useEpisodes({});

  return (
    <div className="flex flex-col gap-10">
      <div className="flex flex-col gap-5">
        {admin ? <JobsAlert /> : null}
        <div className="grid gap-x-10 gap-y-8 xl:grid-cols-[minmax(0,1fr)_280px]">
          <MemoryChart span={span} profile={profile} />
          <div className="grid content-start gap-8 sm:grid-cols-2 xl:grid-cols-1">
            <Now profile={profile} stats={stats.data} profiles={profiles.data} />
            <Section title="칸별 기억">
              {profiles.isError ? (
                <Quiet>칸을 불러오지 못했습니다</Quiet>
              ) : !profiles.data ? (
                <Quiet>불러오는 중입니다</Quiet>
              ) : (
                <ProfileShare profiles={profiles.data} />
              )}
            </Section>
          </div>
        </div>
      </div>
      <StandupPanel day={todayKey()} />
      <div className="grid items-start gap-x-12 gap-y-10 lg:grid-cols-2">
        <MemoryFeed episodes={episodes} />
        <LetterFeed />
      </div>
    </div>
  );
}

// ---------- what needs a look ----------

/** A red line while a scheduled job has failed, was missed or is stuck; nothing when all is well. */
function JobsAlert() {
  const jobs = useJobs(true);
  const problems = problemJobs(jobs.data?.jobs ?? []);
  if (!problems.length && !jobs.isError) return null;
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3 rounded-lg bg-danger-muted py-2 pr-2 pl-4">
      <CircleAlert aria-hidden className="size-4 shrink-0 text-danger" />
      <p className="min-w-0 flex-1 text-sm">
        {problems.length
          ? `예약 작업 ${formatNumber(problems.length)}개를 살펴봐야 합니다: ${problems.map((j) => j.name).join(", ")}`
          : "예약 작업 상태를 불러오지 못했습니다"}
      </p>
      <Link
        href="/jobs"
        className="inline-flex h-8 shrink-0 items-center rounded-md px-3 text-[13px] font-semibold text-danger outline-none hover:bg-danger-muted focus-visible:ring-2 focus-visible:ring-fg"
      >
        작업 보기
      </Link>
    </div>
  );
}

// ---------- the chart ----------

type Shown = "saved" | "searches";

/** What was saved and what was looked up over the span: two numbers, one chart. */
function MemoryChart({ span, profile }: { span: TrendSpan; profile: string | undefined }) {
  const trend = useTrend(span, profile);
  const day = useTrend("today", profile).data;
  const [shown, setShown] = useState<Shown>("saved");
  const [byAgent, setByAgent] = useState(false);
  const t = trend.data;
  const labels = t?.buckets.map((b) => bucketLabel(b, t.unit)) ?? [];
  // The newest bar is still filling up.
  if (t?.unit === "day") labels[labels.length - 1] = "오늘";
  // On 오늘 the note would only repeat the number.
  const today = span === "today" ? undefined : day;
  const canSplit = shown === "saved" && (t?.agents.length ?? 0) > 1;

  return (
    <MetricPanel<Shown>
      label="기억 흐름"
      picked={shown}
      onPick={setShown}
      action={
        canSplit ? (
          <label className="inline-flex cursor-pointer items-center gap-2 text-[13px] text-fg-muted hover:text-fg">
            <input type="checkbox" checked={byAgent} onChange={(e) => setByAgent(e.target.checked)} className="size-4 accent-olive" />
            에이전트별로 나눠 보기
          </label>
        ) : null
      }
      metrics={[
        { key: "saved", label: "쌓인 기억", value: t ? formatNumber(t.total) : null, unit: "개", note: today && `오늘 ${formatNumber(today.total)}개` },
        {
          key: "searches",
          label: "기억 검색",
          value: t ? formatNumber(t.searches_total) : null,
          unit: "번",
          note: today && `오늘 ${formatNumber(today.searches_total)}번`,
        },
      ]}
    >
      {!t ? (
        <div className="h-52">
          <Quiet>{trend.isError ? "기억 엔진에서 읽지 못했습니다" : "불러오는 중입니다"}</Quiet>
        </div>
      ) : shown === "searches" ? (
        <BarChart title="기억 검색" labels={labels} unit="번" series={[{ name: "검색", color: "var(--color-olive)", values: t.searches }]} />
      ) : (
        <BarChart
          title="쌓인 기억"
          labels={labels}
          unit="개"
          series={byAgent && canSplit ? agentSeries(t) : [{ name: "기억", color: "var(--color-olive)", values: totals(t) }]}
        />
      )}
    </MetricPanel>
  );
}

// ---------- what stands now ----------

/** Counts that have no history: each row is a door to its screen. */
function Now({ profile, stats, profiles }: { profile: string | undefined; stats: MemoryStats | undefined; profiles: ProfileInfo[] | undefined }) {
  const letters = summarize(useInboxAgents().data);
  const pages = profile ? profiles?.find((p) => p.name === profile)?.pages : stats?.pages;
  return (
    <Section title="지금">
      <ul className="divide-y divide-line">
        <NowRow href="/pages" label="정리된 페이지" value={pages} />
        <NowRow href="/inbox" label="안 읽은 편지" value={letters?.unread} />
        {stats?.pending_cards ? <NowRow href="/dream" label="검토할 드림 카드" value={stats.pending_cards} /> : null}
      </ul>
    </Section>
  );
}

function NowRow({ href, label, value }: { href: string; label: string; value: number | undefined }) {
  return (
    <li>
      <Link
        href={href}
        aria-label={`${label} ${formatNumber(value)}`}
        className="group flex items-baseline justify-between gap-3 rounded-sm py-2 outline-none focus-visible:ring-2 focus-visible:ring-fg"
      >
        <span className="text-[13px] text-fg-muted group-hover:text-fg">{label}</span>
        <span className="text-lg font-bold tabular-nums">{formatNumber(value)}</span>
      </Link>
    </li>
  );
}

/** Each profile with its share of the notes as a bar; a door to its memories. */
function ProfileShare({ profiles }: { profiles: ProfileInfo[] }) {
  const sum = profiles.reduce((n, p) => n + p.episodes, 0);
  if (!profiles.length) return <Quiet>아직 기억이 없습니다</Quiet>;
  return (
    <ul aria-label="칸별 기억 수">
      {profiles.map((p) => (
        <li key={p.name}>
          <Link
            href={`/memories?profile=${encodeURIComponent(p.name)}`}
            className="group block rounded-sm py-2 outline-none focus-visible:ring-2 focus-visible:ring-fg"
          >
            <span className="flex items-baseline justify-between gap-3">
              <span className="truncate text-[13px] text-fg-muted group-hover:text-fg">{p.name}</span>
              <span className="font-semibold tabular-nums">{formatNumber(p.episodes)}</span>
            </span>
            <span aria-hidden className="mt-1.5 block h-1 overflow-hidden rounded-full bg-raised">
              <span className="block h-full rounded-full bg-olive" style={{ width: `${sum ? (100 * p.episodes) / sum : 0}%` }} />
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

// ---------- what came in last ----------

/** One line per thing: what it says, then who and when in columns of their own. */
function FeedRow({ who, at, children }: { who: string | null; at: string; children: ReactNode }) {
  return (
    <li className="flex items-baseline gap-4 py-2.5">
      <div className="min-w-0 flex-1">
        {children}
        <p className="mt-0.5 truncate text-[12px] text-fg-muted sm:hidden">{who}</p>
      </div>
      <span className="hidden max-w-44 shrink-0 truncate text-[12px] text-fg-muted sm:block">{who}</span>
      <span className="w-14 shrink-0 text-right text-[12px] text-fg-faint">{formatRelative(at)}</span>
    </li>
  );
}

function MemoryFeed({ episodes }: { episodes: ReturnType<typeof useEpisodes> }) {
  const newest = episodes.data?.pages[0]?.episodes.slice(0, RECENT) ?? [];
  return (
    <Section title="최근 기억" href="/memories" more="모두 보기">
      {episodes.isError ? (
        <Quiet>기억을 불러오지 못했습니다</Quiet>
      ) : episodes.isPending ? (
        <Quiet>불러오는 중입니다</Quiet>
      ) : newest.length === 0 ? (
        <Quiet>아직 기억이 없습니다</Quiet>
      ) : (
        <ul aria-label="최근 기억" className="divide-y divide-line border-t border-line">
          {newest.map((m) => (
            <FeedRow key={m.id} who={m.agent} at={m.created_at}>
              <Link href={`/memories?id=${m.id}`} className="line-clamp-1 text-sm underline-offset-4 hover:underline">
                {m.body}
              </Link>
            </FeedRow>
          ))}
        </ul>
      )}
    </Section>
  );
}

function LetterFeed() {
  const recent = useInboxRecent();
  const letters = (recent.data?.messages ?? []).slice(0, RECENT);
  return (
    <Section title="최근 편지" href="/inbox" more="우편함 열기">
      {recent.isError ? (
        <Quiet>편지를 불러오지 못했습니다</Quiet>
      ) : recent.isPending ? (
        <Quiet>불러오는 중입니다</Quiet>
      ) : letters.length === 0 ? (
        <Quiet>아직 주고받은 편지가 없습니다</Quiet>
      ) : (
        <ul aria-label="최근 편지" className="divide-y divide-line border-t border-line">
          {letters.map((m) => (
            <FeedRow key={m.id} who={`${displayName(m.from_agent)} → ${displayName(m.to_agent)}`} at={m.created_at}>
              <p className={cn("flex items-center gap-2 text-sm", !m.read_at && "font-semibold")}>
                {m.read_at ? null : (
                  <span className="size-1.5 shrink-0 rounded-full bg-olive">
                    <span className="sr-only">안 읽음</span>
                  </span>
                )}
                <span className="truncate">{firstLine(m.body)}</span>
              </p>
            </FeedRow>
          ))}
        </ul>
      )}
    </Section>
  );
}
