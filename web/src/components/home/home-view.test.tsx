import { render, screen, within } from "@testing-library/react";
import { renderToString } from "react-dom/server";
import { beforeEach, describe, expect, test, vi } from "vitest";

import type { InboxAgent, InboxAgents, InboxMessage } from "@/lib/api/inbox";
import type { LibraryDoc } from "@/lib/api/library";
import type { Episode, MemoryStats, ProfileInfo } from "@/lib/api/memory";
import type { JobsOverview, ScheduledJob } from "@/lib/api/types";

const mocks = vi.hoisted(() => ({
  search: new URLSearchParams(),
  docs: [] as LibraryDoc[],
  docsState: "ok" as "ok" | "pending" | "error",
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
  jobs: undefined as JobsOverview | undefined,
  jobsCalls: [] as boolean[],
}));

vi.mock("next/navigation", () => ({
  usePathname: () => "/home",
  useSearchParams: () => mocks.search,
}));
vi.mock("@/lib/api/library", async (orig) => {
  const real = await orig<typeof import("@/lib/api/library")>();
  return {
    ...real,
    useLibraryDocs: () => ({
      isPending: mocks.docsState === "pending",
      isError: mocks.docsState === "error",
      error: mocks.docsState === "error" ? new Error("x") : null,
      data: mocks.docsState === "ok" ? mocks.docs : undefined,
      refetch: vi.fn(),
    }),
  };
});
vi.mock("@/lib/api/memory", () => ({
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
vi.mock("@/lib/api/me", () => ({ useMe: () => (mocks.role ? { handle: "mugeon", role: mocks.role } : undefined) }));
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
vi.mock("@/components/home/activity-panel", () => ({
  ActivityPanel: ({ day }: { day: string }) => <div data-testid="activity">{day}</div>,
  AgentSharePanel: () => <div data-testid="agent-share" />,
}));

import { HomeView } from "./home-view";

function agent(over: Partial<InboxAgent>): InboxAgent {
  return {
    name: "hermes",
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
    from_agent: "hermes",
    to_agent: "claude",
    body: "배포 끝났어요\n확인 부탁",
    payload: {},
    created_at: "2026-12-07T01:00:00Z",
    read_at: null,
    read_via: null,
    ...over,
  };
}

function doc(over: Partial<LibraryDoc>): LibraryDoc {
  return {
    id: "a",
    title: "f-review",
    kind: "skill",
    summary: "머지 전 리뷰",
    tags: ["리뷰"],
    files: [{ name: "SKILL.md", body: "PKCE 확인" }],
    created_at: "2026-11-18T00:00:00Z",
    updated_at: "2026-11-19T00:00:00Z",
    author: "",
    reading_status: null,
    finished_on: null,
    source_id: null,
    source_note: "",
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
const tiles = () => region("한눈에 보는 숫자");
const links = (list: HTMLElement) =>
  within(list)
    .getAllByRole("link")
    .map((a) => [a.textContent, a.getAttribute("href")]);

beforeEach(() => {
  mocks.search = new URLSearchParams();
  mocks.docsState = "ok";
  mocks.episodesError = false;
  mocks.episodesQuery.mockReset();
  mocks.statsError = false;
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
      agent({ name: "hermes", unread: 2 }),
      agent({ name: "claude", token_count: 0 }),
    ],
    links: [],
  };
  mocks.letters = [
    letter({ id: 4, body: "내일 게시 예약 확인", to_agent: "me" }),
    letter({ id: 3, from_agent: "claude", to_agent: "hermes", body: "확인했습니다", read_at: "2026-12-07T01:05:00Z", read_via: "webhook" }),
    letter({ id: 2 }),
    letter({ id: 1, body: "네 번째 편지" }),
  ];
  mocks.episodes = [
    { id: 2, profile: "work", kind: "note", body: "folio 배포는 main 푸시로 한다", repo: null, agent: "claude-code", source: null, created_at: "2026-11-20T01:00:00Z" },
    { id: 1, profile: "work", kind: "event", body: "서재 글은 library_docs 표에 있다", repo: null, agent: "claude-code", source: null, created_at: "2026-11-19T01:00:00Z" },
  ];
  mocks.docs = [
    doc({}),
    doc({ id: "c", title: "cua-driver", summary: "", updated_at: "2026-11-20T00:00:00Z" }),
    doc({ id: "g", title: "작업 규칙", kind: "guide", summary: "", tags: [], updated_at: "2026-11-17T00:00:00Z" }),
    doc({
      id: "bk1",
      title: "클린 코드",
      kind: "book",
      summary: "읽기 좋은 코드",
      tags: ["코드"],
      author: "로버트 C. 마틴",
      reading_status: "done",
      finished_on: "2026-10-27",
      updated_at: "2026-11-10T00:00:00Z",
    }),
    doc({
      id: "bk2",
      title: "이펙티브 자바",
      kind: "book",
      summary: "",
      tags: [],
      author: "조슈아 블로크",
      reading_status: "reading",
      updated_at: "2026-11-12T00:00:00Z",
    }),
    doc({
      id: "p1",
      title: "함수는 한 가지 일만 한다",
      kind: "principle",
      summary: "",
      tags: ["코드"],
      source_id: "bk1",
      updated_at: "2026-11-15T00:00:00Z",
    }),
  ];
});

describe("HomeView", () => {
  test("a row of numbers, each a door to the screen it comes from", () => {
    render(<HomeView />);
    expect(screen.getByRole("heading", { level: 1, name: "홈" })).toBeInTheDocument();
    const door = (name: string) => tiles().getByRole("link", { name });
    expect(door("전체 기억 7,452")).toHaveAttribute("href", "/memories");
    expect(door("전체 기억 7,452")).toHaveTextContent("페이지 38개");
    expect(door("안 읽은 편지 3")).toHaveAttribute("href", "/inbox");
    expect(door("안 읽은 편지 3")).toHaveTextContent("연결된 에이전트 1개");
    expect(door("드림 · 검토할 카드 4")).toHaveAttribute("href", "/dream");
    expect(door("드림 · 검토할 카드 4")).toHaveTextContent("마지막 드림 2시간 전");
    expect(door("자료 3")).toHaveAttribute("href", "/skills");
    expect(door("자료 3")).toHaveTextContent("스킬 2 · 지침 1 · 메모 0");
    expect(door("배움 3")).toHaveAttribute("href", "/books");
    expect(door("배움 3")).toHaveTextContent("책 2 · 원칙 1");
  });

  test("an admin also sees the jobs", () => {
    render(<HomeView />);
    const door = (name: string) => tiles().getByRole("link", { name });
    // The job switched off does not count; the failed one is named.
    expect(door("예약 작업 1 / 2")).toHaveAttribute("href", "/jobs");
    expect(door("예약 작업 1 / 2")).toHaveTextContent("살펴볼 작업 1개 · X 게시");
  });

  test("today's standup and activity sit between the numbers and the recent lists", () => {
    render(<HomeView />);
    expect(screen.getByTestId("standup")).toHaveTextContent(/^\d{4}-\d{2}-\d{2}$/);
    expect(screen.getByTestId("activity")).toHaveTextContent(screen.getByTestId("standup").textContent ?? "");
    expect(screen.getByTestId("agent-share")).toBeInTheDocument();
  });

  test("memories by profile, each a door to its memories", () => {
    render(<HomeView />);
    const profiles = within(region("칸별 기억").getByRole("list", { name: "칸별 기억 수" })).getAllByRole("link");
    expect(profiles.map((a) => a.getAttribute("href"))).toEqual(["/memories?profile=personal", "/memories?profile=work"]);
    expect(profiles[1]).toHaveTextContent("work452페이지 8");
  });

  test("when the memory engine is down the numbers say so instead of showing zeros", () => {
    mocks.statsError = true;
    render(<HomeView />);
    expect(tiles().getByRole("link", { name: "전체 기억 -" })).toHaveTextContent("기억 엔진에서 읽지 못했습니다");
    expect(region("칸별 기억").getByText("칸을 불러오지 못했습니다")).toBeInTheDocument();
  });

  test("a member never asks for the jobs", () => {
    mocks.role = "member";
    render(<HomeView />);
    expect(mocks.jobsCalls.every((on) => !on)).toBe(true);
    expect(tiles().queryByRole("link", { name: /예약 작업/ })).not.toBeInTheDocument();
    expect(tiles().getByRole("link", { name: "전체 기억 7,452" })).toBeInTheDocument();
  });

  test("the server HTML holds no numbers, since the shell may already have them cached before hydration", () => {
    const html = renderToString(<HomeView />);
    expect(html).toContain("홈에서 찾기");
    expect(html).not.toContain("전체 기억");
    expect(html).not.toContain("안 읽은 편지");
  });

  test("the newest memories, with who left them, each a door to it", () => {
    render(<HomeView />);
    expect(mocks.episodesQuery).toHaveBeenCalledWith({});
    const newest = within(region("최근 기억").getByRole("list", { name: "최근 기억" }));
    expect(newest.getAllByRole("listitem")).toHaveLength(2);
    expect(newest.getByRole("link", { name: "folio 배포는 main 푸시로 한다" })).toHaveAttribute("href", "/memories?id=2");
    expect(newest.getAllByText(/claude-code/).length).toBe(2);
  });

  test("the docs changed last across every shelf, each a link to the doc", () => {
    render(<HomeView />);
    expect(links(region("최근에 고친 글").getByRole("list", { name: "최근에 고친 글" }))).toEqual([
      ["cua-driver", "/skills/c"],
      ["f-review", "/skills/a"],
      ["작업 규칙", "/guides/g"],
      ["함수는 한 가지 일만 한다", "/principles/p1"],
      ["이펙티브 자바", "/books/bk2"],
    ]);
    const reading = within(region("최근에 고친 글").getByRole("group", { name: "읽는 중인 책" }));
    expect(reading.getByRole("link", { name: "이펙티브 자바" })).toHaveAttribute("href", "/books/bk2");
    expect(reading.queryByRole("link", { name: "클린 코드" })).not.toBeInTheDocument();
  });

  test("the newest letters, who wrote to whom, and which wait to be read", () => {
    render(<HomeView />);
    const items = within(region("최근 편지").getByRole("list", { name: "최근 편지" })).getAllByRole("listitem");
    expect(items).toHaveLength(4);
    expect(items[0]).toHaveTextContent("내일 게시 예약 확인");
    expect(items[0]).toHaveTextContent(/hermes → 나 · .* · 안 읽음/);
    expect(items[1]).toHaveTextContent("확인했습니다");
    expect(items[1]).not.toHaveTextContent("안 읽음");
    // Only the first line of a letter.
    expect(items[2]).toHaveTextContent("배포 끝났어요");
    expect(items[2]).not.toHaveTextContent("확인 부탁");
  });

  test("empty lists say so and offer the first thing to put in", () => {
    mocks.docs = [];
    mocks.letters = [];
    mocks.episodes = [];
    render(<HomeView />);
    expect(region("최근 기억").getByText("아직 기억이 없습니다")).toBeInTheDocument();
    expect(region("최근 편지").getByText("아직 주고받은 편지가 없습니다")).toBeInTheDocument();
    expect(region("최근에 고친 글").getByRole("link", { name: "첫 스킬 담기" })).toHaveAttribute("href", "/skills/new");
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
    expect(tiles().getByRole("link", { name: "전체 기억 -" })).toHaveAttribute("href", "/memories");
    expect(tiles().getByRole("link", { name: "자료 3" })).toBeInTheDocument();
  });

  test("searching finds docs on every shelf at once, grouped by shelf", () => {
    mocks.search = new URLSearchParams("q=코드");
    render(<HomeView />);
    const found = within(screen.getByRole("region", { name: "찾은 글" }));
    expect(links(found.getByRole("list", { name: "책 1개" }))).toEqual([["클린 코드", "/books/bk1"]]);
    expect(links(found.getByRole("list", { name: "원칙 1개" }))).toEqual([
      ["함수는 한 가지 일만 한다", "/principles/p1"],
    ]);
    expect(found.queryByRole("list", { name: /스킬/ })).not.toBeInTheDocument();
    // The dashboard gives way to what was found.
    expect(screen.queryByRole("region", { name: "한눈에 보는 숫자" })).not.toBeInTheDocument();
  });

  test("a search also offers to look for the same words among the memories", () => {
    mocks.search = new URLSearchParams("q=코드 리뷰");
    render(<HomeView />);
    expect(screen.getByRole("link", { name: "기억에서 “코드 리뷰” 찾기" })).toHaveAttribute(
      "href",
      "/memories?q=%EC%BD%94%EB%93%9C%20%EB%A6%AC%EB%B7%B0",
    );
  });

  test("says so when no doc matches", () => {
    mocks.search = new URLSearchParams("q=없는말");
    render(<HomeView />);
    expect(screen.getByText("자료와 배움의 글에서는 찾지 못했습니다")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "기억에서 “없는말” 찾기" })).toBeInTheDocument();
  });
});
