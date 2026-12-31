import { InternationalizationProvider } from "@astryxdesign/core/i18n";
import koKR from "@astryxdesign/core/locales/ko-KR.generated.js";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState, type ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import type { DreamBrief, DreamOverview, DreamPage, DreamPageEdit, HeldNote } from "@/lib/api/dream";
import type { Card, Episode, MemoryStats, PageDetail } from "@/lib/api/memory";

const mocks = vi.hoisted(() => ({
  role: "admin" as "admin" | "member",
  replace: vi.fn(),
  search: new URLSearchParams(),
  notify: { success: vi.fn(), error: vi.fn() },
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: mocks.replace, push: vi.fn() }),
  usePathname: () => "/memories",
  useSearchParams: () => mocks.search,
}));
vi.mock("@/lib/api/me", () => ({ useMe: () => ({ account_id: "a1", handle: "owner", role: mocks.role, email: null }) }));
vi.mock("@/components/app/notify", () => ({ notify: mocks.notify }));

import { BriefView } from "./brief-view";
import { DreamView, type DreamTab } from "./dream/dream-view";
import { EpisodesView, type EpisodeParams } from "./episodes-view";
import { PageView } from "./page-view";
import { PagesView } from "./pages-view";
import { RecallSearch } from "./recall-search";
import { dayRange, totalsByModel, workSeries } from "./usage-stats";
import { UsageView } from "./usage-view";
import { pickOption } from "@/test/pick-option";

type Route = (url: URL, init: RequestInit) => unknown;
let routes: Record<string, Route> = {};
const fetchMock = vi.fn<typeof fetch>();

/** Answers `METHOD /path` from `routes`; anything else is a 404. Every call is kept for checks. */
function serve(next: Record<string, Route>) {
  routes = next;
  fetchMock.mockImplementation(async (input, init = {}) => {
    const url = new URL(String(input), "https://folio.test");
    const route = routes[`${init.method ?? "GET"} ${url.pathname}`];
    if (!route) return new Response(JSON.stringify({ detail: "없음" }), { status: 404 });
    const body = route(url, init);
    if (body instanceof Response) return body;
    return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
  });
}

const calls = (method: string, path: string) =>
  fetchMock.mock.calls
    .map(([input, init]) => ({ url: new URL(String(input), "https://folio.test"), init: init ?? {} }))
    .filter((c) => (c.init.method ?? "GET") === method && c.url.pathname === path);

function wrap(ui: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <InternationalizationProvider locale="ko-KR" messages={{ "ko-KR": koKR }}>
      <QueryClientProvider client={client}>{ui}</QueryClientProvider>
    </InternationalizationProvider>,
  );
}

function episode(id: number, over: Partial<Episode> = {}): Episode {
  return {
    id,
    profile: "personal",
    kind: "note",
    body: `노트 ${id}`,
    repo: null,
    agent: "claude-code",
    source: null,
    created_at: "2026-12-20T01:00:00Z",
    ...over,
  };
}

/** What `GET /stats` answers for an empty, healthy store; `over` sets what a test is about. */
function stats(over: Partial<MemoryStats> = {}): MemoryStats {
  return {
    episodes: 0,
    pages: 0,
    by_profile: {},
    by_kind: {},
    pending_cards: 0,
    last_dream_at: null,
    held_notes: 0,
    last_review_at: null,
    pages_to_review: 0,
    closed_held_notes: 0,
    skipped_notes_7d: 0,
    failed_jobs: 0,
    stale_dream_runs: 0,
    ...over,
  };
}

const PROFILES = { profiles: [{ name: "personal", episodes: 120, pages: 4 }, { name: "work", episodes: 30, pages: 2 }] };

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
  mocks.role = "admin";
  mocks.search = new URLSearchParams();
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.resetAllMocks();
});

describe("EpisodesView", () => {
  function show(params: EpisodeParams = {}) {
    const onChange = vi.fn();
    wrap(<EpisodesView params={params} onChange={onChange} />);
    return onChange;
  }

  test("lists the newest first and loads the older ones with before_id", async () => {
    serve({
      "GET /memory/api/memory/profiles": () => PROFILES,
      "GET /memory/api/memory/episodes": (url) =>
        url.searchParams.get("before_id") === "3"
          ? { episodes: [episode(2), episode(1)], next_before_id: null }
          : { episodes: [episode(4), episode(3)], next_before_id: 3 },
    });
    show({ profile: "work", kind: "note", q: "배포" });

    const list = await screen.findByRole("region", { name: "기억 목록" });
    expect(await within(list).findByText("노트 4")).toBeInTheDocument();
    const first = calls("GET", "/memory/api/memory/episodes")[0].url.searchParams;
    expect(Object.fromEntries(first)).toEqual({ profile: "work", kind: "note", q: "배포", limit: "50" });
    expect(calls("GET", "/memory/api/memory/episodes")[0].init.credentials).toBe("include");

    await userEvent.click(within(list).getByRole("button", { name: "더 보기" }));
    expect(await within(list).findByText("노트 1")).toBeInTheDocument();
    expect(calls("GET", "/memory/api/memory/episodes")[1].url.searchParams.get("before_id")).toBe("3");
    expect(within(list).getByText("마지막 기억입니다")).toBeInTheDocument();
    expect(within(list).queryByRole("button", { name: "더 보기" })).not.toBeInTheDocument();
  });

  test("filters go back through onChange, and typing waits for Enter", async () => {
    serve({ "GET /memory/api/memory/profiles": () => PROFILES, "GET /memory/api/memory/episodes": () => ({ episodes: [], next_before_id: null }) });
    const onChange = show({ profile: "work", id: 9 });
    expect(await screen.findByText("맞는 기억이 없습니다")).toBeInTheDocument();

    await pickOption(screen.getByRole("combobox", { name: "종류" }), "직접 남긴 기억");
    expect(onChange).toHaveBeenLastCalledWith({ profile: "work", kind: "event", q: undefined, id: undefined });

    onChange.mockClear();
    await userEvent.type(screen.getByRole("searchbox", { name: "내용에 든 글자" }), "토큰");
    expect(onChange).not.toHaveBeenCalled();
    await userEvent.keyboard("{Enter}");
    expect(onChange).toHaveBeenLastCalledWith({ profile: "work", kind: undefined, q: "토큰", id: undefined });
  });

  test("picking one opens it beside the list, with whether it was redacted", async () => {
    serve({
      "GET /memory/api/memory/profiles": () => PROFILES,
      "GET /memory/api/memory/episodes": () => ({ episodes: [episode(7, { body: "비밀 노트" })], next_before_id: null }),
      "GET /memory/api/memory/episodes/7": () => ({ ...episode(7, { body: "비밀 [가림]", repo: "folio" }), redacted: true }),
    });
    const onChange = show();
    await userEvent.click(await screen.findByRole("button", { name: /비밀 노트/ }));
    expect(onChange).toHaveBeenLastCalledWith({ id: 7 });

    wrap(<EpisodesView params={{ id: 7 }} onChange={vi.fn()} />);
    const detail = await screen.findByRole("complementary", { name: "기억 자세히" });
    expect(await within(detail).findByText("비밀 [가림]")).toBeInTheDocument();
    expect(within(detail).getByText("가려짐")).toBeInTheDocument();
    expect(within(detail).getByText("folio")).toBeInTheDocument();
  });

  test("a failed list says why and can retry", async () => {
    serve({
      "GET /memory/api/memory/profiles": () => PROFILES,
      "GET /memory/api/memory/episodes": () => new Response(JSON.stringify({ detail: "기억 엔진이 응답하지 않습니다" }), { status: 502 }),
    });
    show();
    expect(await screen.findByText("기억 엔진이 응답하지 않습니다")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "다시 시도" })).toBeInTheDocument();
  });
});

describe("RecallSearch", () => {
  test("posts the query and shows pages and notes with their scores", async () => {
    serve({
      "GET /memory/api/memory/profiles": () => PROFILES,
      "POST /memory/api/memory/recall": () => ({
        profile: "personal",
        timing_ms: { embed: 10, db: 5, total: 42.4 },
        results: [
          { id: "page:1", source_type: "page", source_id: 1, text: "main에 머지하면 배포", page: "topic/deploy", title: "배포", episode_kind: null, kept: null, profile: "personal", repo: null, agent: null, date: null, age_days: null, score: 0.91 },
          { id: "episode:5", source_type: "episode", source_id: 5, text: "배포 키는 금고 앱에 둔다", page: null, title: null, episode_kind: "note", kept: true, profile: "personal", repo: "folio", agent: "claude-code", date: null, age_days: null, score: 0.5 },
        ],
      }),
    });
    const open = vi.fn();
    wrap(<RecallSearch onOpenEpisode={open} />);
    await userEvent.type(screen.getByRole("textbox", { name: "찾을 말" }), "배포 어떻게 해");
    await pickOption(screen.getByRole("combobox", { name: "개수" }), "5개");
    await userEvent.click(screen.getByRole("button", { name: "찾기" }));

    const found = await screen.findByRole("region", { name: "찾은 기억" });
    expect(JSON.parse(String(calls("POST", "/memory/api/memory/recall")[0].init.body))).toEqual({ query: "배포 어떻게 해", top_k: 5 });
    expect(within(found).getByText("personal 칸에서 2개를 찾았습니다 · 42ms")).toBeInTheDocument();
    expect(within(found).getByRole("link", { name: "배포" })).toHaveAttribute("href", "/pages/topic/deploy?profile=personal");
    expect(within(found).getByLabelText("점수 91%")).toBeInTheDocument();
    await userEvent.click(within(found).getByRole("button", { name: "기억 #5" }));
    expect(open).toHaveBeenCalledWith(5);
  });

  test("a page shows the notes behind it, where the exact detail is; a result without any shows none", async () => {
    const page = { source_type: "page", episode_kind: null, kept: false, profile: "personal", repo: null, agent: null, date: null, age_days: null };
    serve({
      "GET /memory/api/memory/profiles": () => PROFILES,
      "POST /memory/api/memory/recall": () => ({
        profile: "personal",
        results: [
          {
            ...page, id: "page:1", source_id: 1, text: "결제 타임아웃을 조정했다", page: "work/pay", title: "결제", score: 0.99,
            evidence: [
              // 16:30 UTC is already the next day in the server's zone (Asia/Seoul).
              { id: "episode:7", text: "결제 타임아웃은 3월 7일 장애 때문에 30초에서 47초로 바꿨다", date: "2026-03-07T16:30:00+00:00" },
              { id: "episode:9", text: "결제 재시도는 3번까지", date: null },
            ],
          },
          { ...page, id: "page:2", source_id: 2, text: "배포 절차를 정리했다", page: "work/deploy", title: "배포", score: 0.7, evidence: [] },
          // An older memory server sends no `evidence` at all.
          { ...page, id: "page:3", source_id: 3, text: "검색 설정을 모았다", page: "work/search", title: "검색", score: 0.6 },
        ],
      }),
    });
    wrap(<RecallSearch />);
    await userEvent.type(screen.getByRole("textbox", { name: "찾을 말" }), "결제 타임아웃 몇 초");
    await userEvent.click(screen.getByRole("button", { name: "찾기" }));

    const found = await screen.findByRole("region", { name: "찾은 기억" });
    const rows = within(found).getAllByRole("listitem").filter((li) => li.parentElement?.tagName === "OL");
    expect(rows).toHaveLength(3);
    const notes = within(within(rows[0]).getByRole("list", { name: "근거 노트" })).getAllByRole("listitem");
    expect(notes.map((n) => n.textContent)).toEqual([
      "근거 노트 · 2026-03-08결제 타임아웃은 3월 7일 장애 때문에 30초에서 47초로 바꿨다",
      "근거 노트결제 재시도는 3번까지",
    ]);
    expect(within(rows[1]).queryByRole("list", { name: "근거 노트" })).toBeNull();
    expect(within(rows[2]).queryByRole("list", { name: "근거 노트" })).toBeNull();
  });

  test("a score made from the rank alone is not shown as a percentage", async () => {
    const note = { source_type: "episode", page: null, title: null, episode_kind: "note", kept: false, profile: "personal", repo: null, agent: null, date: null, age_days: null };
    serve({
      "GET /memory/api/memory/profiles": () => PROFILES,
      "POST /memory/api/memory/recall": () => ({
        profile: "personal",
        reranked: false,
        results: [
          // No reranking model answered: 0.6667 is only "first by rank", whatever the note says.
          { ...note, id: "episode:1", source_id: 1, text: "고양이 사료는 하루 두 번 준다", score: 0.6667, score_kind: "rank", similarity: 0.02, keyword_hits: 0, keyword_terms: 3 },
          { ...note, id: "episode:2", source_id: 2, text: "배포는 금요일에 하지 않는다", score: 0.91, score_kind: "rerank", similarity: 0.71, keyword_hits: 1, keyword_terms: 3 },
        ],
      }),
    });
    wrap(<RecallSearch />);
    await userEvent.type(screen.getByRole("textbox", { name: "찾을 말" }), "배포는 언제 하지");
    await userEvent.click(screen.getByRole("button", { name: "찾기" }));

    const found = await screen.findByRole("region", { name: "찾은 기억" });
    const [byRank, byRelevance] = within(found).getAllByRole("listitem");
    expect(within(byRank).getByText("순위 기준")).toBeInTheDocument();
    expect(within(byRank).queryByText("67%")).toBeNull();
    expect(within(byRelevance).getByLabelText("점수 91%")).toHaveTextContent("91%");
    expect(within(byRelevance).queryByText("순위 기준")).toBeNull();
  });

  test("an empty answer and an error both say so", async () => {
    serve({ "GET /memory/api/memory/profiles": () => PROFILES, "POST /memory/api/memory/recall": () => ({ profile: "personal", results: [] }) });
    wrap(<RecallSearch />);
    await userEvent.type(screen.getByRole("textbox", { name: "찾을 말" }), "없는 말");
    await userEvent.click(screen.getByRole("button", { name: "찾기" }));
    expect(await screen.findByText("맞는 기억이 없습니다")).toBeInTheDocument();

    routes["POST /memory/api/memory/recall"] = () => new Response(JSON.stringify({ detail: "검색이 잠시 막혔습니다" }), { status: 503 });
    await userEvent.click(screen.getByRole("button", { name: "찾기" }));
    expect(await screen.findByText("검색이 잠시 막혔습니다")).toHaveAttribute("role", "alert");
  });
});

describe("pages", () => {
  test("the pages table links each page by type and slug and narrows by type", async () => {
    serve({
      "GET /memory/api/memory/profiles": () => PROFILES,
      "GET /memory/api/memory/pages": () => ({
        profile: "personal",
        pages: [
          { id: 1, profile: "personal", type: "topic", slug: "deploy", repo: null, title: "배포", summary: "main 푸시", status: "active", version: 3, pinned: false, updated_at: "2026-12-20T00:00:00Z" },
          { id: 2, profile: null, type: "person", slug: "alice", repo: null, title: "앨리스", summary: "", status: "active", version: 1, pinned: true, updated_at: "2026-12-19T00:00:00Z" },
        ],
      }),
    });
    wrap(<PagesView />);
    const table = await screen.findByRole("table", { name: "페이지 목록" });
    expect(within(table).getByRole("link", { name: /배포/ })).toHaveAttribute("href", "/pages/topic/deploy?profile=personal");
    expect(within(table).getByRole("link", { name: /앨리스/ })).toHaveAttribute("href", "/pages/person/alice");
    expect(within(table).getByText("공용")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /사람/ }));
    expect(within(table).queryByRole("link", { name: /배포/ })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /사람/ }));
    await userEvent.type(screen.getByRole("searchbox", { name: "제목과 요약에서 찾기" }), "푸시");
    expect(within(table).queryByRole("link", { name: /앨리스/ })).not.toBeInTheDocument();
    expect(within(table).getByRole("link", { name: /배포/ })).toBeInTheDocument();
  });

  test("the tiles count each layer and switch the table to notes or the brief", async () => {
    serve({
      "GET /memory/api/memory/profiles": () => PROFILES,
      "GET /memory/api/memory/pages": () => ({ profile: "personal", pages: [] }),
      "GET /memory/api/memory/briefs": () => ({
        limit: 7000,
        scopes: [
          { scope: "shared", body: "한국어로 답한다", version: 1, approved_at: null, edited_by: "person", limit: 3000 },
          { scope: "laptop", body: "", version: 0, approved_at: null, edited_by: null },
        ],
      }),
      "GET /memory/api/memory/stats": () => stats({ episodes: 1234, by_profile: { personal: 1000, work: 234 }, by_kind: { note: 1000, legacy: 234 } }),
      "GET /memory/api/memory/episodes": () => ({ episodes: [episode(7, { body: "배포는 Actions로 바꿈" })], next_before_id: null }),
    });
    wrap(<PagesView />);
    // The pages answer names the profile; the notes tile and table follow it.
    const notesTab = await screen.findByRole("tab", { name: /1층 · 노트\s*1,000/ });
    expect(screen.getByRole("tab", { name: /3층 · 브리프\s*8/ })).toBeInTheDocument();

    await userEvent.click(notesTab);
    const notes = await screen.findByRole("table", { name: "노트 목록" });
    expect(within(notes).getByRole("link", { name: /배포는 Actions로 바꿈/ })).toHaveAttribute("href", "/memories?id=7");
    expect(new URLSearchParams(calls("GET", "/memory/api/memory/episodes").at(-1)!.url.search).get("profile")).toBe("personal");

    await userEvent.click(screen.getByRole("tab", { name: /3층 · 브리프/ }));
    const brief = await screen.findByRole("table", { name: "브리프 목록" });
    expect(within(brief).getByText("한국어로 답한다")).toBeInTheDocument();
    expect(within(brief).getByText("비어 있습니다")).toBeInTheDocument();
    expect(within(brief).getByRole("link", { name: /공용/ })).toHaveAttribute("href", "/brief?scope=shared");
    expect(screen.getByRole("tab", { name: /3층 · 브리프/ })).toHaveTextContent("/ 3,000자");
    expect(within(brief).getByText("8 / 3,000자")).toBeInTheDocument();
    // An older memory server sends no limit per scope: the common one is used.
    expect(within(brief).getByText("0 / 7,000자")).toBeInTheDocument();
  });

  test("one page shows its text, versions and evidence, and loads the full history on demand", async () => {
    const detail: PageDetail = {
      page: { id: 1, profile: "personal", type: "topic", slug: "deploy", repo: null, title: "배포", summary: "main 푸시", status: "active", version: 2, pinned: false, updated_at: "2026-12-20T00:00:00Z", current: "main에 머지하면 Actions가 배포한다", merged_into: null, created_at: "2026-12-01T00:00:00Z" },
      history: [
        { version: 2, change: "Actions 추가", created_at: "2026-12-20T00:00:00Z" },
        { version: 1, change: "처음", created_at: "2026-12-01T00:00:00Z" },
      ],
      evidence: [{ id: 5, kind: "note", body: "배포는 Actions로 바꿈", at: "2026-12-19T00:00:00Z" }],
    };
    serve({
      "GET /memory/api/memory/pages/topic/deploy": () => detail,
      "GET /memory/api/memory/pages/1/history": () => ({
        page: detail.page,
        history: [{ version: 2, change: "Actions 추가", previous_current: "손으로 배포한다", fact_changed_at: null, run_id: null, card_id: null, created_at: "2026-12-20T00:00:00Z" }],
      }),      "POST /memory/api/memory/pages/1/pin": () => ({ id: 1, pinned: true }),
    });
    wrap(<PageView type="topic" slug="deploy" profile="personal" />);
    expect(await screen.findByRole("heading", { level: 1, name: "배포" })).toBeInTheDocument();
    expect(calls("GET", "/memory/api/memory/pages/topic/deploy")[0].url.search).toBe("?profile=personal");
    expect(screen.getByText("main에 머지하면 Actions가 배포한다")).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "근거 노트" })).getByRole("link")).toHaveAttribute("href", "/memories?id=5");

    await userEvent.click(screen.getByRole("button", { name: "모든 버전" }));
    const all = await screen.findByRole("list", { name: "모든 버전" });
    expect(within(all).getByText("손으로 배포한다")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "고정" }));
    await waitFor(() => expect(calls("POST", "/memory/api/memory/pages/1/pin")).toHaveLength(1));
    expect(mocks.notify.success).toHaveBeenCalledWith("고정했습니다. 드림이 이 페이지를 고치지 않습니다");
  });

  test("a missing page says so", async () => {
    serve({ "GET /memory/api/memory/pages/topic/nope": () => new Response(JSON.stringify({ detail: "page not found" }), { status: 404 }) });
    wrap(<PageView type="topic" slug="nope" />);
    expect(await screen.findByText("page not found")).toBeInTheDocument();
  });
});

describe("BriefView", () => {
  const scopes = (shared: string, claude = "") => ({
    limit: 6000,
    scopes: [
      { scope: "shared", body: shared, version: 1, approved_at: "2026-12-21T08:40:00Z", edited_by: "person" },
      { scope: "home-server", body: "", version: 0, approved_at: null, edited_by: null },
      { scope: "laptop", body: claude, version: claude ? 4 : 0, approved_at: claude ? "2026-12-21T09:10:00Z" : null, edited_by: claude ? "laptop" : null },
    ],
  });

  /** The screen with its address: picking a scope changes what it is given. */
  function Screen({ start }: { start?: string }) {
    const [scope, setScope] = useState(start);
    return <BriefView scope={scope} onPick={setScope} />;
  }
  const pick = async (name: RegExp) =>
    userEvent.click(within(await screen.findByRole("navigation", { name: "브리프 칸" })).getByRole("button", { name }));

  test("opens the shared brief, another scope is picked from the list, and an admin edits it", async () => {
    serve({
      "GET /memory/api/memory/briefs": () => scopes("한국어로 답한다", "context7로 문서를 찾는다"),
      "PUT /memory/api/memory/brief": () => ({ status: "applied", brief_version: 2 }),
    });
    wrap(<Screen />);
    const shared = await screen.findByRole("region", { name: "공용" });
    expect(within(shared).getByText("한국어로 답한다")).toBeInTheDocument();
    expect(within(shared).getByText(/^모든 에이전트가 읽습니다 · 마지막 수정: 나 · .* · 1판$/)).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "laptop" })).not.toBeInTheDocument();

    await pick(/^home-server 비어 있음$/);
    expect(within(screen.getByRole("region", { name: "home-server" })).getByText(/비어 있습니다/)).toBeInTheDocument();

    await pick(/^laptop laptop 에이전트 · /);
    const claude = screen.getByRole("region", { name: "laptop" });
    expect(within(claude).getByText("context7로 문서를 찾는다")).toBeInTheDocument();
    // The screen says who wrote the latest version.
    expect(within(claude).getByText(/^laptop만 읽습니다 · 마지막 수정: laptop 에이전트 · .* · 4판$/)).toBeInTheDocument();

    await userEvent.click(within(claude).getByRole("button", { name: "고치기" }));
    const box = within(claude).getByRole("textbox", { name: "laptop 내용" });
    await userEvent.clear(box);
    await userEvent.type(box, "표로 보여 준다");
    expect(within(claude).getByText(`${"표로 보여 준다".length} / 6,000자`)).toBeInTheDocument();
    await userEvent.click(within(claude).getByRole("button", { name: "저장" }));

    await waitFor(() => expect(calls("PUT", "/memory/api/memory/brief")).toHaveLength(1));
    expect(JSON.parse(String(calls("PUT", "/memory/api/memory/brief")[0].init.body))).toEqual({ scope: "laptop", body: "표로 보여 준다", base_version: 4 });
    expect(mocks.notify.success).toHaveBeenCalledWith("laptop 칸을 저장했습니다");
  });

  test("an edit does not overwrite what the dream wrote meanwhile", async () => {
    let version = 1;
    serve({
      "GET /memory/api/memory/briefs": () => {
        const answer = scopes(version === 1 ? "표를 좋아한다" : "드림이 더한 줄");
        answer.scopes[0].version = version;
        return answer;
      },
      "PUT /memory/api/memory/brief": () => {
        version = 2;
        return { status: "stale" };
      },
    });
    wrap(<Screen />);
    const shared = await screen.findByRole("region", { name: "공용" });
    await userEvent.click(within(shared).getByRole("button", { name: "고치기" }));
    const box = within(shared).getByRole("textbox", { name: "공용 내용" });
    await userEvent.type(box, "!");
    await userEvent.click(within(shared).getByRole("button", { name: "저장" }));
    expect(await within(shared).findByRole("alert")).toHaveTextContent("저장하지 않았습니다");
    expect(box).toHaveValue("표를 좋아한다!");
    // The screen now holds version 2, but this text still started from version 1.
    await waitFor(() => expect(within(shared).getByText(/· 2판$/)).toBeInTheDocument());
    await userEvent.click(within(shared).getByRole("button", { name: "저장" }));
    await waitFor(() => expect(calls("PUT", "/memory/api/memory/brief")).toHaveLength(2));
    expect(JSON.parse(String(calls("PUT", "/memory/api/memory/brief")[1].init.body)).base_version).toBe(1);
    await waitFor(() => expect(within(shared).getByRole("button", { name: "취소" })).toBeEnabled());
    await userEvent.click(within(shared).getByRole("button", { name: "취소" }));
    expect(await within(shared).findByText("드림이 더한 줄")).toBeInTheDocument();
  });

  test("too long cannot be saved", async () => {
    serve({ "GET /memory/api/memory/briefs": () => scopes("x".repeat(5995)) });
    wrap(<Screen />);
    const shared = await screen.findByRole("region", { name: "공용" });
    await userEvent.click(within(shared).getByRole("button", { name: "고치기" }));
    await userEvent.type(within(shared).getByRole("textbox", { name: "공용 내용" }), "123456");
    expect(within(shared).getByText("6,001 / 6,000자")).toBeInTheDocument();
    expect(within(shared).getByRole("button", { name: "저장" })).toBeDisabled();
  });

  test("the profile has its own limit, and the server's reason is shown when the text does not fit", async () => {
    const detail = "나 프로필은 3,000자까지라 120자 넘습니다";
    const answer = scopes("x".repeat(2999), "표로");
    serve({
      "GET /memory/api/memory/briefs": () => ({
        ...answer,
        scopes: answer.scopes.map((s) => ({ ...s, limit: s.scope === "shared" ? 3000 : 6000 })),
      }),
      "PUT /memory/api/memory/brief": () => new Response(JSON.stringify({ detail }), { status: 422 }),
    });
    wrap(<Screen />);
    const shared = await screen.findByRole("region", { name: "공용" });
    await userEvent.click(within(shared).getByRole("button", { name: "고치기" }));
    const box = within(shared).getByRole("textbox", { name: "공용 내용" });
    await userEvent.type(box, "12");
    expect(within(shared).getByText("3,001 / 3,000자")).toBeInTheDocument();
    expect(within(shared).getByRole("button", { name: "저장" })).toBeDisabled();
    await userEvent.type(box, "{Backspace}");
    await userEvent.click(within(shared).getByRole("button", { name: "저장" }));
    expect(await within(shared).findByRole("alert")).toHaveTextContent(detail);
    expect(box).toHaveValue(`${"x".repeat(2999)}1`);

    // Looking at another scope keeps the unsaved text, and the list says so.
    await pick(/^laptop /);
    const own = screen.getByRole("region", { name: "laptop" });
    await userEvent.click(within(own).getByRole("button", { name: "고치기" }));
    expect(within(own).getByText("2 / 6,000자")).toBeInTheDocument();
    await pick(/^공용 고치는 중$/);
    expect(screen.getByRole("textbox", { name: "공용 내용" })).toHaveValue(`${"x".repeat(2999)}1`);
  });

  test("the address picks the scope, and a name that is not there opens the shared one", async () => {
    serve({ "GET /memory/api/memory/briefs": () => scopes("a", "b") });
    const { unmount } = wrap(<Screen start="laptop" />);
    expect(await screen.findByRole("region", { name: "laptop" })).toBeInTheDocument();
    unmount();
    wrap(<Screen start="gone" />);
    expect(await screen.findByRole("region", { name: "공용" })).toBeInTheDocument();
  });

  test("a member reads but has no edit button", async () => {
    mocks.role = "member";
    serve({ "GET /memory/api/memory/briefs": () => scopes("a") });
    wrap(<Screen />);
    expect(await screen.findByText("a")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "고치기" })).not.toBeInTheDocument();
  });
});

describe("DreamView", () => {
  const DAY = "2026-12-20";
  const overview = (over: Partial<DreamOverview> = {}): DreamOverview => ({
    day: DAY,
    timezone: "Asia/Seoul",
    pages: { changed: 2, created: 1, edits: 4 },
    cards: 1,
    briefs: { edits: 2, added: 1, changed: 1, removed: 0 },
    held: { waiting: 2, closed: 1 },
    ...over,
  });
  const page = (id: number, over: Partial<DreamPage> = {}): DreamPage => ({
    id, profile: "personal", type: "work", slug: `page-${id}`, title: `페이지 ${id}`, pinned: false, created: false, edits: 1, change: "추가: 한 줄", at: "2026-12-20T03:00:00Z", ...over,
  });
  const card = (over: Partial<Card>): Card => ({
    id: "c1",
    profile: "personal",
    run_id: null,
    kind: "brief_edit",
    title: "laptop 브리프 정리",
    reason: "지난 프로젝트가 끝남",
    payload: { scope: "laptop", body: "새 브리프", evidence_episode_ids: [1, 2, 3, 4, 5] },
    base_version: null,
    status: "pending",
    created_at: "2026-12-20T00:00:00Z",
    decided_at: null,
    ...over,
  });
  const base = {
    "GET /memory/api/memory/stats": () => stats(),
    "GET /memory/api/memory/cards": () => ({ cards: [] }),
    "GET /memory/api/memory/dream": () => overview(),
    "GET /memory/api/memory/dream/pages": () => ({ days: [], next_before: null }),
    "GET /memory/api/memory/dream/cards": () => ({ days: [], next_before: null }),
    "GET /memory/api/memory/dream/briefs": () => ({ days: [], next_before: null }),
    "GET /memory/api/memory/dream/held": () => ({ limit: 3, notes: [], next_before_id: null }),
  };
  function Screen({ start = "pages" }: { start?: DreamTab }) {
    const [tab, setTab] = useState<DreamTab>(start);
    return <DreamView tab={tab} onTab={setTab} />;
  }
  const painted = (el: HTMLElement) => [...el.querySelectorAll("mark")].map((m) => m.textContent);

  test("the four numbers pick the list under them", async () => {
    serve(base);
    wrap(<Screen />);
    expect(await screen.findByRole("tab", { name: /오늘 고친 페이지 ?2장/ })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tab", { name: /오늘 고친 페이지/ })).toHaveTextContent("새 페이지 1 · 모두 4번 고침");
    expect(screen.getByRole("tab", { name: /오늘 큰 변경 ?1건/ })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /오늘 브리프 ?2번/ })).toHaveTextContent("1줄 더함 · 1줄 고침");
    expect(await screen.findByText("드림이 고친 페이지가 없습니다")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: /못 넣은 노트 ?3개/ }));
    expect(await screen.findByText("못 넣은 노트가 없습니다")).toBeInTheDocument();
    expect(screen.queryByText("드림이 고친 페이지가 없습니다")).not.toBeInTheDocument();
  });

  test("a page edited many times a day is one line with its count, and older days follow", async () => {
    serve({
      ...base,
      "GET /memory/api/memory/dream/pages": (url) =>
        url.searchParams.get("before") === DAY
          ? { days: [{ day: "2026-12-18", changed: 1, created: 0, edits: 1, pages: [page(3)] }], next_before: null }
          : { days: [{ day: DAY, changed: 2, created: 1, edits: 4, pages: [page(1, { edits: 3, change: "화요일 → 목요일" }), page(2, { created: true })] }], next_before: DAY },
    });
    wrap(<Screen />);
    const list = await screen.findByRole("list", { name: "2026-12-20에 고친 페이지" });
    const rows = within(list).getAllByRole("button");
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveTextContent("3번 고침페이지 1화요일 → 목요일12:00");
    expect(rows[1]).toHaveTextContent("새 페이지페이지 2");
    await userEvent.click(screen.getByRole("button", { name: "더 앞의 날 보기" }));
    expect(await screen.findByRole("list", { name: "2026-12-18에 고친 페이지" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "더 앞의 날 보기" })).not.toBeInTheDocument();
  });

  test("a long day shows its first pages and the rest on request", async () => {
    const pages = Array.from({ length: 25 }, (_, i) => page(i + 1));
    serve({ ...base, "GET /memory/api/memory/dream/pages": () => ({ days: [{ day: DAY, changed: 25, created: 0, edits: 25, pages }], next_before: null }) });
    wrap(<Screen />);
    const list = await screen.findByRole("list", { name: "2026-12-20에 고친 페이지" });
    expect(within(list).getAllByRole("listitem")).toHaveLength(10);
    await userEvent.click(screen.getByRole("button", { name: "이날 고친 페이지 15장 더 보기" }));
    expect(within(list).getAllByRole("listitem")).toHaveLength(25);
  });

  test("an open line shows each edit's words, painted, and the notes it came from", async () => {
    const edit = (over: Partial<DreamPageEdit>): DreamPageEdit => ({ version: 2, at: "2026-12-20T03:00:00Z", change: "화요일 → 목요일", by: "dream", lines: [], notes: [], ...over });
    serve({
      ...base,
      "GET /memory/api/memory/dream/pages": () => ({ days: [{ day: DAY, changed: 1, created: 0, edits: 2, pages: [page(1, { edits: 2 })] }], next_before: null }),
      "GET /memory/api/memory/dream/pages/1": (url) => ({
        id: 1,
        day: url.searchParams.get("day"),
        edits: [
          edit({ version: 3, at: "2026-12-20T04:00:00Z", change: "겹친 줄을 뺐다", by: "review", lines: [{ before: "- 태그로 배포한다", after: null }] }),
          edit({
            lines: [
              { before: "- 배포는 화요일에 한다", after: "- 배포는 목요일에 한다" },
              { before: null, after: "- 배포 전에 덤프를 만든다" },
            ],
            notes: [{ id: 7, body: "배포를 목요일로 옮겼다", profile: "personal", agent: "laptop", at: "2026-12-20T02:00:00Z" }],
          }),
        ],
      }),
      "POST /memory/api/memory/pages/1/pin": () => ({ id: 1, pinned: true }),
    });
    wrap(<Screen />);
    const row = await screen.findByRole("button", { name: /페이지 1/ });
    expect(row).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(row);
    expect(row).toHaveAttribute("aria-expanded", "true");
    const first = await screen.findByRole("region", { name: "12:00 화요일 → 목요일" });
    expect(painted(first)).toEqual(["화요일에", "목요일에"]);
    expect(within(first).getByText("전").parentElement).toHaveTextContent("전배포는 화요일에 한다");
    expect(within(first).getByText("후").parentElement).toHaveTextContent("후배포는 목요일에 한다");
    expect(within(first).getByText("더함").parentElement).toHaveTextContent("더함배포 전에 덤프를 만든다");
    const review = screen.getByRole("region", { name: "13:00 겹친 줄을 뺐다" });
    expect(within(review).getByText("돌아보기")).toBeInTheDocument();
    expect(within(review).getByText("뺌").parentElement).toHaveTextContent("뺌태그로 배포한다");

    const notes = screen.getByRole("list", { name: "근거 노트" });
    expect(within(notes).getAllByRole("listitem")).toHaveLength(1);
    expect(within(notes).getByRole("link", { name: "배포를 목요일로 옮겼다" })).toHaveAttribute("href", "/memories?id=7");
    expect(notes).toHaveTextContent("12:00 고침");
    expect(calls("GET", "/memory/api/memory/dream/pages/1")[0].url.searchParams.get("day")).toBe(DAY);
    expect(screen.getByRole("link", { name: "페이지 열기" })).toHaveAttribute("href", "/pages/work/page-1?profile=personal");
    await userEvent.click(screen.getByRole("button", { name: "고정" }));
    await waitFor(() => expect(calls("POST", "/memory/api/memory/pages/1/pin")).toHaveLength(1));
  });

  test("cards that wait are on top of the big changes, to approve or reject", async () => {
    let waiting = [
      card({}),
      card({ id: "c2", kind: "page_merge", title: "합치기", payload: { source: { type: "work", slug: "a" }, target: { type: "work", slug: "b" } } }),
    ];
    serve({
      ...base,
      "GET /memory/api/memory/stats": () => stats({ pending_cards: 2 }),
      "GET /memory/api/memory/cards": (url) => ({ cards: url.searchParams.get("status") === "pending" ? waiting : [] }),
      "POST /memory/api/memory/cards/c1/approve": () => ((waiting = waiting.filter((c) => c.id !== "c1")), { status: "applied" }),
      "POST /memory/api/memory/cards/c2/reject": () => ((waiting = []), { status: "rejected" }),
      "GET /memory/api/memory/dream/cards": () => ({
        days: [
          {
            day: DAY,
            cards: [
              { id: "m1", kind: "page_split", at: "2026-12-20T03:00:00Z", reason: "주제가 둘이다", source: ref("big"), targets: [ref("one"), ref("two")] },
              { id: "m2", kind: "page_edit", at: "2026-12-20T02:00:00Z", reason: "이름이 내용과 다르다", source: ref("old"), targets: [ref("new")] },
            ],
          },
        ],
        next_before: null,
      }),
    });
    wrap(<Screen />);
    const tile = await screen.findByRole("tab", { name: /오늘 큰 변경/ });
    await waitFor(() => expect(tile).toHaveTextContent("기다리는 카드 2"));
    await userEvent.click(tile);
    const list = await screen.findByRole("list", { name: "승인을 기다리는 카드" });
    const done = await screen.findByRole("list", { name: "2026-12-20의 큰 변경" });
    expect(list.compareDocumentPosition(done) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(within(done).getAllByRole("listitem").map((x) => x.textContent)).toEqual(["나누기big → one, two주제가 둘이다12:00", "이름 바꾸기old → new이름이 내용과 다르다11:00"]);
    expect(within(done).getByRole("link", { name: "one" })).toHaveAttribute("href", "/pages/work/one?profile=personal");

    const [first, second] = within(list).getAllByRole("listitem");
    expect(within(first).getByText("laptop 브리프를 이렇게 바꿉니다 (근거 노트 5개)")).toBeInTheDocument();
    expect(within(first).getByText("새 브리프")).toBeInTheDocument();
    expect(within(second).getByText("work/a를 work/b에 합칩니다")).toBeInTheDocument();
    await userEvent.click(within(first).getByRole("button", { name: "승인" }));
    await waitFor(() => expect(calls("POST", "/memory/api/memory/cards/c1/approve")).toHaveLength(1));
    expect(mocks.notify.success).toHaveBeenCalledWith("승인했습니다");
    await userEvent.click(await screen.findByRole("button", { name: "거절" }));
    await waitFor(() => expect(calls("POST", "/memory/api/memory/cards/c2/reject")).toHaveLength(1));
    await waitFor(() => expect(screen.queryByRole("list", { name: "승인을 기다리는 카드" })).not.toBeInTheDocument());
  });
  const ref = (slug: string) => ({ type: "work", slug, title: null, profile: "personal" });

  test("a waiting card the page has moved past says so", async () => {
    serve({
      ...base,
      "GET /memory/api/memory/cards": () => ({ cards: [card({})] }),
      "POST /memory/api/memory/cards/c1/approve": () => ({ status: "stale" }),
    });
    wrap(<Screen start="cards" />);
    await userEvent.click(await screen.findByRole("button", { name: "승인" }));
    await waitFor(() => expect(mocks.notify.error).toHaveBeenCalledWith("페이지가 그 사이 바뀌어 이 카드는 지난 제안이 되었습니다"));
  });

  test("brief lines the dream added, reworded and took out, each with its scope", async () => {
    const brief = (over: Partial<DreamBrief>): DreamBrief => ({ id: 1, scope: "shared", version: 4, at: "2026-12-20T03:00:00Z", reason: "새 노트에서 고침", lines: [], ...over });
    serve({
      ...base,
      "GET /memory/api/memory/dream/briefs": () => ({
        days: [
          {
            day: DAY,
            briefs: [
              brief({ lines: [{ before: "- 답은 길게", after: "- 답은 짧게" }, { before: null, after: "- 표를 좋아한다" }] }),
              brief({ id: 2, scope: "laptop", at: "2026-12-20T02:00:00Z", lines: [{ before: "- 옛 경로", after: null }] }),
            ],
          },
        ],
        next_before: null,
      }),
    });
    wrap(<Screen start="briefs" />);
    const rows = within(await screen.findByRole("list", { name: "2026-12-20에 고친 브리프" })).getAllByRole("listitem");
    expect(rows.map((r) => r.textContent)).toEqual(["고침답은 길게답은 짧게공용12:00", "더함표를 좋아한다공용12:00", "뺌옛 경로laptop11:00"]);
    expect(painted(rows[0])).toEqual(["길게", "짧게"]);
    expect(within(rows[2]).getByRole("link", { name: "laptop" })).toHaveAttribute("href", "/brief?scope=laptop");
  });

  test("held notes say why, and when they are read again or that they are not", async () => {
    const held = (id: number, over: Partial<HeldNote>): HeldNote => ({
      id, body: `노트 ${id}`, profile: "personal", agent: null, at: "2026-12-20T01:00:00Z", reason: "unsure", tries: 1, held_at: "2026-12-20T01:00:00Z", reread: "after", reread_at: new Date(Date.now() + 5.5 * 3_600_000).toISOString(), page: null, ...over,
    });
    serve({
      ...base,
      "GET /memory/api/memory/dream/held": (url) =>
        url.searchParams.get("before_id")
          ? { limit: 3, notes: [held(5, { reason: null })], next_before_id: null }
          : {
              limit: 3,
              notes: [held(9, {}), held(8, { reason: "page_full", tries: 2, reread: "next_dream", reread_at: null, page: { ...ref("big"), title: "큰 페이지" } }), held(7, { tries: 3, reread: "never", reread_at: null })],
              next_before_id: 7,
            },
    });
    wrap(<Screen start="held" />);
    const list = await screen.findByRole("list", { name: "못 넣은 노트" });
    const [soon, next, never] = within(list).getAllByRole("listitem");
    expect(soon).toHaveTextContent("5시간 뒤 · 1/3번");
    expect(next).toHaveTextContent("다음 드림 · 2/3번");
    expect(within(next).getByRole("link", { name: "큰 페이지" })).toBeInTheDocument();
    expect(never).toHaveTextContent("더 읽지 않음");
    expect(screen.getByText(/3번 읽어도 못 넣은 노트는 더 읽지 않습니다/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "더 불러오기" }));
    await waitFor(() => expect(within(list).getAllByRole("listitem")).toHaveLength(4));
  });
});

describe("usage", () => {
  const rows = [
    { day: "2026-12-19", provider: "voyage", model: "voyage-3", purpose: "embed", calls: 10, input_tokens: 1000, output_tokens: null, rate_limited: 0, avg_latency_ms: 80 },
    { day: "2026-12-20", provider: "voyage", model: "voyage-3", purpose: "embed", calls: 5, input_tokens: 500, output_tokens: null, rate_limited: 1, avg_latency_ms: 90 },
    { day: "2026-12-20", provider: "anthropic", model: "claude", purpose: "dream", calls: 2, input_tokens: 300, output_tokens: 100, rate_limited: 0, avg_latency_ms: 900 },
  ];

  test("sums by model and by day", () => {
    expect(totalsByModel(rows).map((t) => [t.provider, t.calls, t.input, t.limited])).toEqual([
      ["voyage", 15, 1500, 1],
      ["anthropic", 2, 300, 0],
    ]);
    // Weighted by calls: (10×80 + 5×90) / 15.
    expect(totalsByModel(rows)[0].latency).toBeCloseTo(83.3, 1);
  });

  test("every day of the span is a bar, also the days without calls and across a month", () => {
    expect(dayRange("2026-03-01", 3)).toEqual(["2026-02-27", "2026-02-28", "2026-03-01"]);
    const days = dayRange("2026-12-21", 4);
    const values = (measure: "calls" | "tokens") => workSeries(rows, days, measure).map((s) => [s.name, s.values]);
    expect(values("tokens")).toEqual([
      ["색인", [0, 1000, 500, 0]],
      ["정리", [0, 0, 400, 0]],
    ]);
    expect(values("calls")).toEqual([
      ["색인", [0, 10, 5, 0]],
      ["정리", [0, 0, 2, 0]],
    ]);
  });

  test("the screen reads /api/usage for the picked span", async () => {
    serve({ "GET /api/usage": () => ({ usage: rows, jobs: [{ kind: "dream", status: "failed", n: 1 }] }) });
    wrap(<UsageView />);
    expect(await screen.findByRole("button", { name: /^AI 호출/ })).toHaveTextContent("17번");
    expect(screen.getByText("AI 회사의 속도 제한에 1번 걸렸습니다")).toBeInTheDocument();
    expect(calls("GET", "/api/usage")[0].url.search).toBe("?days=30");
    const queue = within(screen.getByRole("region", { name: "작업 대기줄" })).getAllByRole("row");
    expect(queue.map((r) => r.textContent)).toEqual(["작업대기도는 중끝남실패", "드림0001"]);
    await userEvent.click(screen.getByRole("radio", { name: "7일" }));
    await waitFor(() => expect(calls("GET", "/api/usage").at(-1)?.url.search).toBe("?days=7"));
  });
});
