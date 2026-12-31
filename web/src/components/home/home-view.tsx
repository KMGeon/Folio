"use client";

import { CircleAlert } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState, type ReactNode } from "react";

import { BarChart } from "@/components/app/bar-chart";
import { PixelIcon } from "@/components/app/pixel-icon";
import { PixelPicture } from "@/components/app/pixel-picture";
import { Quiet, Section } from "@/components/app/section";
import { Segmented } from "@/components/app/segmented";
import { StatCard } from "@/components/app/stat-card";
import { LoadingState } from "@/components/app/states";
import { Checkbox } from "@/components/ui/checkbox";
import { Progress } from "@/components/ui/progress";
import { StandupPanel } from "@/components/home/standup-panel";
import { problemJobs } from "@/components/jobs/job-stats";
import { useInboxAgents, useInboxRecent } from "@/lib/api/inbox";
import { useJobs } from "@/lib/api/jobs";
import { useMe } from "@/lib/api/me";
import {
  useEpisodes,
  useMemoryStats,
  useProfiles,
  useTrend,
  type ProfileInfo,
  type Trend,
  type TrendSpan,
} from "@/lib/api/memory";
import { formatNumber, formatRelative } from "@/lib/format";
import { displayName, firstLine, summarize } from "@/lib/inbox/letters";
import { PROFILE_PARAM } from "@/lib/profile-param";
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
 * 홈: what needs a look first, four numbers, how the memories of the picked span came in and were
 * looked up, today's standup, and what came in last. The span and the profile (the top bar's
 * picker) rule the numbers and the charts; the standup is always today's.
 */
export function HomeView() {
  // The app shell has often fetched the account and the letters before this
  // screen hydrates, and the server never has them: the numbers would differ from the
  // server HTML. Show the loading frame until hydration is done, then the real screen.
  const hydrated = useHydrated();
  const profile = useSearchParams().get(PROFILE_PARAM) ?? "";
  const [span, setSpan] = useState<TrendSpan>("7d");

  return (
    <>
      <Welcome profile={profile || undefined}>
        {hydrated ? <Segmented label="기간" value={span} onChange={setSpan} options={SPANS} /> : null}
      </Welcome>
      {hydrated ? <Dashboard span={span} profile={profile || undefined} /> : <LoadingState />}
    </>
  );
}

/** The first row of the home screen, under the evening sky: today, what the squirrel brought in, and the span. */
function Welcome({ profile, children }: { profile: string | undefined; children: ReactNode }) {
  const hydrated = useHydrated();
  const saved = useTrend("today", profile).data?.total;
  return (
    <header className="relative isolate mb-3 grid h-36 grid-cols-[minmax(0,1fr)_auto] content-start items-start gap-x-3 overflow-hidden rounded-lg bg-forest px-4 py-3">
      <PixelPicture name="home" className="absolute inset-0 -z-10 size-full" />
      <h1 className="truncate font-pixel text-2xl leading-8 font-bold text-paper max-sm:text-[18px]">{hydrated ? today() : "홈"}</h1>
      {children}
      {hydrated && saved != null ? (
        <p className="col-span-2 truncate text-[13px] text-paper">
          {saved ? `다람쥐가 오늘 기억 ${formatNumber(saved)}개를 주워 왔습니다` : "오늘은 아직 주운 기억이 없습니다"}
        </p>
      ) : null}
    </header>
  );
}

function Dashboard({ span, profile }: { span: TrendSpan; profile: string | undefined }) {
  // Jobs and the AI usage are admin only; a member never asks for them.
  const admin = permits(useMe()?.role, "system:manage");
  const profiles = useProfiles();
  const episodes = useEpisodes({});
  const trend = useTrend(span, profile);

  return (
    <div className="flex flex-col gap-3">
      {admin ? <JobsAlert /> : null}
      <Numbers span={span} profile={profile} trend={trend.data} profiles={profiles.data} />
      <div className="grid gap-3 lg:grid-cols-2">
        <SavedChart trend={trend.data} failed={trend.isError} />
        <SearchChart trend={trend.data} failed={trend.isError} />
      </div>
      <StandupPanel day={todayKey()} />
      <div className="grid items-start gap-3 lg:grid-cols-2 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_260px]">
        <MemoryFeed episodes={episodes} />
        <LetterFeed />
        <Section title="칸별 기억" className="lg:max-xl:col-span-2">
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
  );
}

// ---------- what needs a look ----------

/** A red line while a scheduled job has failed, was missed or is stuck; nothing when all is well. */
function JobsAlert() {
  const jobs = useJobs(true);
  const problems = problemJobs(jobs.data?.jobs ?? []);
  if (!problems.length && !jobs.isError) return null;
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3 rounded-lg bg-danger-muted py-1.5 pr-1.5 pl-4">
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

// ---------- the numbers ----------

/** Two numbers of the span, then two that stand now, each a door to its screen. */
function Numbers({
  span,
  profile,
  trend,
  profiles,
}: {
  span: TrendSpan;
  profile: string | undefined;
  trend: Trend | undefined;
  profiles: ProfileInfo[] | undefined;
}) {
  const day = useTrend("today", profile).data;
  const stats = useMemoryStats().data;
  const letters = summarize(useInboxAgents().data);
  // On 오늘 the note would only repeat the number.
  const today = span === "today" ? undefined : day;
  const pages = profile ? profiles?.find((p) => p.name === profile)?.pages : stats?.pages;
  const count = (n: number | undefined) => (n == null ? null : formatNumber(n));
  const memories = profile ? `/memories?${PROFILE_PARAM}=${encodeURIComponent(profile)}` : "/memories";

  return (
    <section aria-label="요약" className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      <StatCard
        picture={<PixelIcon name="acorn" />}
        label="쌓인 기억"
        value={count(trend?.total)}
        unit="개"
        note={today && `오늘 ${formatNumber(today.total)}개`}
        href={memories}
      />
      <StatCard
        picture={<PixelIcon name="glass" />}
        label="기억 검색"
        value={count(trend?.searches_total)}
        unit="번"
        note={today && `오늘 ${formatNumber(today.searches_total)}번`}
      />
      <StatCard
        picture={<PixelIcon name="book" />}
        label="정리된 페이지"
        value={count(pages)}
        unit="쪽"
        note={
          stats?.pending_cards ? (
            <Link href="/dream?tab=cards" className="text-brand hover:underline">
              검토할 드림 카드 {formatNumber(stats.pending_cards)}
            </Link>
          ) : stats?.last_dream_at ? (
            `마지막 드림 ${formatRelative(stats.last_dream_at)}`
          ) : null
        }
        href={profile ? `/pages?${PROFILE_PARAM}=${encodeURIComponent(profile)}` : "/pages"}
      />
      <StatCard picture={<PixelIcon name="letter" />} label="안 읽은 편지" value={count(letters?.unread)} unit="통" note="모든 에이전트" href="/inbox" />
    </section>
  );
}

// ---------- the charts ----------

function trendLabels(t: Trend): string[] {
  const labels = t.buckets.map((b) => bucketLabel(b, t.unit));
  // The newest bar is still filling up.
  if (t.unit === "day") labels[labels.length - 1] = "오늘";
  return labels;
}

type ChartProps = { trend: Trend | undefined; failed: boolean };

function NoChart({ failed }: { failed: boolean }) {
  return (
    <div className="h-44">
      <Quiet>{failed ? "기억 엔진에서 읽지 못했습니다" : "불러오는 중입니다"}</Quiet>
    </div>
  );
}

function SavedChart({ trend: t, failed }: ChartProps) {
  const [byAgent, setByAgent] = useState(false);
  const canSplit = (t?.agents.length ?? 0) > 1;
  return (
    <Section
      title="쌓인 기억 흐름"
      action={
        canSplit ? (
          <label className="inline-flex shrink-0 cursor-pointer items-center gap-1.5 text-[12px] text-fg-muted hover:text-fg">
            <Checkbox checked={byAgent} onCheckedChange={(on) => setByAgent(on === true)} />
            에이전트별로 나눠 보기
          </label>
        ) : null
      }
    >
      {t ? (
        <BarChart
          title="쌓인 기억"
          labels={trendLabels(t)}
          unit="개"
          isLow
          series={byAgent && canSplit ? agentSeries(t) : [{ name: "기억", color: "var(--color-olive)", values: totals(t) }]}
        />
      ) : (
        <NoChart failed={failed} />
      )}
    </Section>
  );
}

function SearchChart({ trend: t, failed }: ChartProps) {
  return (
    <Section title="기억 검색 흐름">
      {t ? (
        <BarChart
          title="기억 검색"
          labels={trendLabels(t)}
          unit="번"
          isLow
          series={[{ name: "검색", color: "var(--color-olive)", values: t.searches }]}
        />
      ) : (
        <NoChart failed={failed} />
      )}
    </Section>
  );
}

// ---------- where the memories are ----------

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
            className="group block rounded-sm py-1.5 outline-none focus-visible:ring-2 focus-visible:ring-fg"
          >
            <span className="flex items-baseline justify-between gap-3">
              <span className="truncate text-[13px] text-fg-muted group-hover:text-fg">{p.name}</span>
              <span className="font-semibold tabular-nums">{formatNumber(p.episodes)}</span>
            </span>
            <Progress aria-hidden className="mt-1.5" value={sum ? (100 * p.episodes) / sum : 0} />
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
    <li className="flex items-baseline gap-4 py-2">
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
    <Section title="최근 기억" href="/memories" more="기억에 물어보기">
      {episodes.isError ? (
        <Quiet>기억을 불러오지 못했습니다</Quiet>
      ) : episodes.isPending ? (
        <Quiet>불러오는 중입니다</Quiet>
      ) : newest.length === 0 ? (
        <Quiet>아직 기억이 없습니다</Quiet>
      ) : (
        <ul aria-label="최근 기억" className="divide-y divide-line">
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
        <ul aria-label="최근 편지" className="divide-y divide-line">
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
