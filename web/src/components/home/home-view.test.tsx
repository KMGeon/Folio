import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderToString } from "react-dom/server";
import { beforeEach, describe, expect, test, vi } from "vitest";

import type { InboxAgent, InboxAgents, InboxMessage } from "@/lib/api/inbox";
import type { Episode, MemoryStats, ProfileInfo, Trend, TrendSpan } from "@/lib/api/memory";
import type { JobsOverview, ScheduledJob } from "@/lib/api/types";

const mocks = vi.hoisted(() => ({
  episodes: undefined as Episode[] | undefined,
  episodesError: false,
  episodesQuery: vi.fn(),
  agents: undefined as InboxAgents | undefined,
  letters: undefined as InboxMessage[] | undefined,
  lettersError: false,
  role: "master" as "master" | "admin" | "member" | undefined,
  stats: undefined as MemoryStats | undefined,
  statsError: false,
  profiles: undefined as ProfileInfo[] | undefined,
  trendError: false,
  trendCalls: [] as [string, string | undefined][],
  jobs: undefined as JobsOverview | undefined,
  jobsCalls: [] as boolean[],
}));

/** Seven saved and nine looked up today; ten times that over any longer span. */
function trendOf(span: TrendSpan): Trend {
  const n = span === "today" ? 1 : 10;
  return {
    span,
    unit: span === "today" ? "hour" : "day",
    timezone: "Asia/Seoul",
    buckets: span === "today" ? ["09", "10"] : ["2026-12-23", "2026-12-24"],
    agents: [
      { agent: "antigravity", counts: [n * 4, 0], total: n * 4 },
      { agent: "claude-code", counts: [n, n * 2], total: n * 3 },
    ],
    total: n * 7,
    searches: [0, n * 9],
    searches_total: n * 9,
  };
}

vi.mock("@/lib/api/memory", () => ({
  useTrend: (span: TrendSpan, profile?: string) => {
    mocks.trendCalls.push([span, profile]);
    return { data: mocks.trendError ? undefined : trendOf(span), isError: mocks.trendError };
  },
  useEpisodes: (filter: unknown) => {
    mocks.episodesQuery(filter);
    return {
      data: mocks.episodes ? { pages: [{ episodes: mocks.episodes, next_before_id: null }] } : undefined,
      isPending: !mocks.episodes && !mocks.episodesError,
      isError: mocks.episodesError,
    };
  },
  useMemoryStats: () => ({ data: mocks.statsError ? undefined : mocks.stats, isError: mocks.statsError }),
  useProfiles: () => ({ data: mocks.statsError ? undefined : mocks.profiles, isError: mocks.statsError }),
}));
vi.mock("@/lib/api/jobs", () => ({
  useJobs: (enabled: boolean) => {
    mocks.jobsCalls.push(enabled);
    return { data: enabled ? mocks.jobs : undefined, isError: false };
  },
}));
vi.mock("@/lib/api/me", () => ({ useMe: () => (mocks.role ? { handle: "owner", role: mocks.role } : undefined) }));
vi.mock("@/lib/api/inbox", async (orig) => ({
  ...(await orig<typeof import("@/lib/api/inbox")>()),
  useInboxAgents: () => ({ data: mocks.agents }),
  useInboxRecent: () => ({
    data: mocks.letters ? { messages: mocks.letters, has_more: false } : undefined,
    isPending: !mocks.letters && !mocks.lettersError,
    isError: mocks.lettersError,
  }),
}));

vi.mock("@/components/home/standup-panel", () => ({
  StandupPanel: ({ day }: { day: string }) => <div data-testid="standup">{day}</div>,
}));

const nav = vi.hoisted(() => ({ search: "" }));
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams(nav.search) }));

import { HomeView } from "./home-view";

function agent(over: Partial<InboxAgent>): InboxAgent {
  return {
    name: "research-bot",
    is_me: false,
    role: "",
    receives: "webhook",
    reply_speed: "",
    token_count: 1,
    last_used_at: null,
    unread: 0,
    sent: 0,
    received: 0,
    webhook: null,
    ...over,
  };
}

function letter(over: Partial<InboxMessage>): InboxMessage {
  return {
    id: 1,
    from_agent: "research-bot",
    to_agent: "claude",
    body: "배포 끝났어요\n확인 부탁",
    payload: {},
    created_at: "2026-12-07T01:00:00Z",
    read_at: null,
    read_via: null,
    ...over,
  };
}

function job(over: Partial<ScheduledJob>): ScheduledJob {
  return {
    key: "dream",
    name: "드림 분석",
    host: "api",
    host_name: "folio 서버",
    schedule: "매주 일요일 03:00",
    state: "ok",
    state_since: null,
    detail: null,
    running: false,
    next_run_at: "2026-12-27T03:00:00+09:00",
    last_ok_at: null,
    runs: [],
    ...over,
  };
}

const region = (name: string) => within(screen.getByRole("region", { name }));
const number = (name: string) => within(region("요약").getByRole("group", { name }));
const card = (name: string) => region("요약").getByRole("group", { name });
const saved = () => region("쌓인 기억 흐름");
const searches = () => region("기억 검색 흐름");
beforeEach(() => {
  nav.search = "";
  mocks.episodesError = false;
  mocks.episodesQuery.mockReset();
  mocks.statsError = false;
  mocks.trendError = false;
  mocks.trendCalls = [];
  mocks.lettersError = false;
  mocks.role = "master";
  mocks.jobsCalls = [];
  mocks.stats = {
    episodes: 7452,
    pages: 38,
    by_profile: { personal: 7000, work: 452 },
    by_kind: { event: 7000, note: 400, legacy: 52 },
    pending_cards: 4,
    last_dream_at: new Date(Date.now() - 2 * 3_600_000).toISOString(),
    held_notes: 0,
    last_review_at: null,
    pages_to_review: 0,
    closed_held_notes: 0,
    skipped_notes_7d: 0,
    failed_jobs: 0,
    stale_dream_runs: 0,
  };
  mocks.profiles = [
    { name: "personal", episodes: 7000, pages: 30 },
    { name: "work", episodes: 452, pages: 8 },
  ];
  mocks.jobs = {
    checked_at: "",
    judged_at: null,
    judging: "ok",
    alerts: { enabled: true, unsent: 0 },
    hosts: [],
    jobs: [job({}), job({ key: "x", name: "X 게시", state: "failed" })],
  };
  mocks.agents = {
    agents: [
      agent({ name: "me", is_me: true, token_count: 0, unread: 1 }),
      agent({ name: "research-bot", unread: 2 }),
      agent({ name: "claude", token_count: 0 }),
    ],
    links: [],
  };
  mocks.letters = [
    letter({ id: 4, body: "내일 게시 예약 확인", to_agent: "me" }),
    letter({ id: 3, from_agent: "claude", to_agent: "research-bot", body: "확인했습니다", read_at: "2026-12-07T01:05:00Z", read_via: "webhook" }),
    letter({ id: 2 }),
    letter({ id: 1, body: "네 번째 편지" }),
  ];
  mocks.episodes = [
    { id: 2, profile: "work", kind: "note", body: "folio 배포는 main 푸시로 한다", repo: null, agent: "claude-code", source: null, created_at: "2026-11-20T01:00:00Z" },
    { id: 1, profile: "work", kind: "event", body: "기억은 episodes 표에 있다", repo: null, agent: "claude-code", source: null, created_at: "2026-11-19T01:00:00Z" },
  ];
});

describe("HomeView", () => {
  test("two numbers of the span with today's share, and a chart for each", () => {
    render(<HomeView />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/^\d+월 \d+일 .요일$/);
    expect(card("쌓인 기억")).toHaveTextContent("70개오늘 7개");
    expect(card("기억 검색")).toHaveTextContent("90번오늘 9번");
    expect(saved().getByRole("table", { name: "쌓인 기억" })).toBeInTheDocument();
    expect(searches().getByRole("table", { name: "기억 검색" })).toBeInTheDocument();
  });

  test("what stands now, each a door to its screen; the dream's cards only while some wait", () => {
    const { unmount } = render(<HomeView />);
    expect(card("정리된 페이지")).toHaveTextContent("38쪽");
    expect(number("정리된 페이지").getByRole("link", { name: "정리된 페이지" })).toHaveAttribute("href", "/pages");
    expect(card("안 읽은 편지")).toHaveTextContent("3통");
    expect(number("안 읽은 편지").getByRole("link")).toHaveAttribute("href", "/inbox");
    expect(screen.getByRole("link", { name: "검토할 드림 카드 4" })).toHaveAttribute("href", "/dream");
    unmount();
    if (mocks.stats) mocks.stats.pending_cards = 0;
    render(<HomeView />);
    expect(screen.queryByRole("link", { name: /드림 카드/ })).not.toBeInTheDocument();
    expect(card("정리된 페이지")).toHaveTextContent("마지막 드림 2시간 전");
  });

  test("the span and the profile in the address rule the numbers and the charts", async () => {
    nav.search = "profile=work";
    render(<HomeView />);
    expect(mocks.trendCalls).toContainEqual(["7d", "work"]);
    expect(card("정리된 페이지")).toHaveTextContent("8쪽");
    expect(number("쌓인 기억").getByRole("link")).toHaveAttribute("href", "/memories?profile=work");
    expect(number("정리된 페이지").getByRole("link", { name: "정리된 페이지" })).toHaveAttribute("href", "/pages?profile=work");
    await userEvent.click(screen.getByRole("radio", { name: "오늘" }));
    expect(card("쌓인 기억")).toHaveTextContent(/7개$/);
    expect(mocks.trendCalls.every(([, profile]) => profile === "work")).toBe(true);
    expect(saved().getByRole("rowheader", { name: "오전 9시" })).toBeInTheDocument();
  });

  test("the saved chart can be split by agent, in a fixed order with totals", async () => {
    render(<HomeView />);
    const chart = saved();
    expect(chart.queryByRole("list")).not.toBeInTheDocument();
    await userEvent.click(chart.getByRole("checkbox", { name: "에이전트별로 나눠 보기" }));
    const legend = within(chart.getByRole("list", { name: "쌓인 기억 범례" }));
    expect(legend.getAllByRole("listitem").map((li) => li.textContent)).toEqual(["claude-code 30", "antigravity 40"]);
  });

  test("an admin sees a red line while a job needs a look, and nothing when all is well", () => {
    const { unmount } = render(<HomeView />);
    expect(screen.getByRole("alert")).toHaveTextContent("예약 작업 1개를 살펴봐야 합니다: X 게시");
    expect(screen.getByRole("link", { name: "작업 보기" })).toHaveAttribute("href", "/jobs");
    unmount();
    if (mocks.jobs) mocks.jobs.jobs = [job({})];
    render(<HomeView />);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  test("today's standup is for today whatever the span", () => {
    render(<HomeView />);
    expect(screen.getByTestId("standup")).toHaveTextContent(/^\d{4}-\d{2}-\d{2}$/);
  });

  test("memories by profile, each a door to its memories", () => {
    render(<HomeView />);
    const profiles = within(region("칸별 기억").getByRole("list", { name: "칸별 기억 수" })).getAllByRole("link");
    expect(profiles.map((a) => a.getAttribute("href"))).toEqual(["/memories?profile=personal", "/memories?profile=work"]);
    expect(profiles[1]).toHaveTextContent("work452");
  });

  test("when the memory engine is down the numbers say so instead of showing zeros", () => {
    mocks.statsError = true;
    mocks.trendError = true;
    render(<HomeView />);
    expect(card("쌓인 기억")).toHaveTextContent("-개");
    expect(card("정리된 페이지")).toHaveTextContent("-쪽");
    expect(saved().getByText("기억 엔진에서 읽지 못했습니다")).toBeInTheDocument();
    expect(searches().getByText("기억 엔진에서 읽지 못했습니다")).toBeInTheDocument();
    expect(region("칸별 기억").getByText("칸을 불러오지 못했습니다")).toBeInTheDocument();
  });

  test("a member never asks for the jobs", () => {
    mocks.role = "member";
    render(<HomeView />);
    expect(mocks.jobsCalls).toEqual([]);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  test("the server HTML holds no numbers, since the shell may already have them cached before hydration", () => {
    const html = renderToString(<HomeView />);
    expect(html).toContain("홈");
    expect(html).not.toContain("쌓인 기억");
    expect(html).not.toContain("안 읽은 편지");
  });

  test("the newest memories, with who left them, each a door to it", () => {
    render(<HomeView />);
    expect(mocks.episodesQuery).toHaveBeenCalledWith({});
    const newest = within(region("최근 기억").getByRole("list", { name: "최근 기억" }));
    expect(newest.getAllByRole("listitem")).toHaveLength(2);
    expect(newest.getByRole("link", { name: "folio 배포는 main 푸시로 한다" })).toHaveAttribute("href", "/memories?id=2");
    expect(newest.getAllByRole("listitem")[0]).toHaveTextContent("claude-code");
  });

  test("the newest letters, who wrote to whom, and which wait to be read", () => {
    render(<HomeView />);
    const items = within(region("최근 편지").getByRole("list", { name: "최근 편지" })).getAllByRole("listitem");
    expect(items).toHaveLength(4);
    expect(items[0]).toHaveTextContent("내일 게시 예약 확인");
    expect(items[0]).toHaveTextContent(/안 읽음.*research-bot → 나/);
    expect(items[1]).toHaveTextContent("확인했습니다");
    expect(items[1]).not.toHaveTextContent("안 읽음");
    // Only the first line of a letter.
    expect(items[2]).toHaveTextContent("배포 끝났어요");
    expect(items[2]).not.toHaveTextContent("확인 부탁");
  });

  test("empty lists say so", () => {
    mocks.letters = [];
    mocks.episodes = [];
    render(<HomeView />);
    expect(region("최근 기억").getByText("아직 기억이 없습니다")).toBeInTheDocument();
    expect(region("최근 편지").getByText("아직 주고받은 편지가 없습니다")).toBeInTheDocument();
  });

  test("a part that could not be read says so, and the others still show", () => {
    mocks.episodes = undefined;
    mocks.episodesError = true;
    mocks.statsError = true;
    mocks.letters = undefined;
    mocks.lettersError = true;
    render(<HomeView />);
    expect(region("최근 기억").getByText("기억을 불러오지 못했습니다")).toBeInTheDocument();
    expect(region("최근 편지").getByText("편지를 불러오지 못했습니다")).toBeInTheDocument();
    expect(card("정리된 페이지")).toHaveTextContent("-쪽");
    expect(card("안 읽은 편지")).toHaveTextContent("3통");
  });
});
