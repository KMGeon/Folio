import { InternationalizationProvider } from "@astryxdesign/core/i18n";
import koKR from "@astryxdesign/core/locales/ko-KR.generated.js";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import type { Activity, Standup } from "@/lib/api/memory";

const mocks = vi.hoisted(() => ({ notify: { success: vi.fn(), error: vi.fn() } }));
vi.mock("@/components/app/notify", () => ({ notify: mocks.notify }));

import { ActivityPanel, AgentSharePanel } from "./activity-panel";
import { StandupPanel, standupText } from "./standup-panel";

type Route = (url: URL, init: RequestInit) => unknown;
let routes: Record<string, Route> = {};
const fetchMock = vi.fn<typeof fetch>();

function serve(next: Record<string, Route>) {
  routes = next;
  fetchMock.mockImplementation(async (input, init = {}) => {
    const url = new URL(String(input), "https://folio.test");
    const route = routes[`${init.method ?? "GET"} ${url.pathname}`];
    if (!route) return new Response(JSON.stringify({ detail: "없음" }), { status: 404 });
    return new Response(JSON.stringify(route(url, init)), { status: 200, headers: { "Content-Type": "application/json" } });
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

const DAY = "2026-12-21";
const BASE = "/memory/api/memory";

function standup(over: Partial<Standup> = {}): Standup {
  return {
    day: DAY,
    yesterday: [{ text: "브리프를 공용 칸으로 나눴다", tags: ["PR #31", "claude-code"], episode_ids: [11, 12] }],
    today: [{ text: "홈 대시보드를 만든다", tags: [], episode_ids: [] }],
    blockers: [],
    episodes_read: 41,
    model: "claude-haiku-5-5",
    generated_at: "2026-12-21T00:02:00Z",
    edited_at: null,
    ...over,
  };
}

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => {
  vi.unstubAllGlobals();
  fetchMock.mockReset();
  mocks.notify.error.mockReset();
});

describe("StandupPanel", () => {
  test("shows the three columns with evidence, each line a door to its notes", async () => {
    serve({ [`GET ${BASE}/standup`]: () => ({ day: DAY, standup: standup() }) });
    wrap(<StandupPanel day={DAY} />);
    const panel = within(screen.getByRole("region", { name: "오늘 스탠드업" }));
    expect(panel.getByRole("heading", { name: "오늘, 12월 21일 스탠드업" })).toBeInTheDocument();
    await panel.findByText("브리프를 공용 칸으로 나눴다");
    const done = within(panel.getByRole("list", { name: "어제 한 일" }));
    expect(done.getByText("PR #31")).toBeInTheDocument();
    expect(done.getByRole("link", { name: "기억 2" })).toHaveAttribute("href", "/memories?id=11");
    expect(panel.getByText("막힌 일이 없습니다")).toBeInTheDocument();
    expect(panel.getByText("기억 41개를 읽고 오전 9:02에 만들었습니다")).toHaveAttribute("role", "status");
    expect(calls("POST", `${BASE}/standup/generate`)).toHaveLength(0);
    expect(calls("GET", `${BASE}/standup`)[0].url.searchParams.get("day")).toBe(DAY);
  });

  test("the first visit of the day writes it once", async () => {
    serve({
      [`GET ${BASE}/standup`]: () => ({ day: DAY, standup: null }),
      [`POST ${BASE}/standup/generate`]: () => ({ day: DAY, standup: standup() }),
    });
    wrap(<StandupPanel day={DAY} />);
    expect(await screen.findByText("브리프를 공용 칸으로 나눴다")).toBeInTheDocument();
    expect(calls("POST", `${BASE}/standup/generate`)).toHaveLength(1);
  });

  test("다시 생성 writes it again", async () => {
    serve({
      [`GET ${BASE}/standup`]: () => ({ day: DAY, standup: standup() }),
      [`POST ${BASE}/standup/generate`]: () => ({ day: DAY, standup: standup({ yesterday: [{ text: "새로 쓴 줄" }] }) }),
    });
    wrap(<StandupPanel day={DAY} />);
    await screen.findByText("브리프를 공용 칸으로 나눴다");
    await userEvent.click(screen.getByRole("button", { name: "다시 생성" }));
    expect(await screen.findByText("새로 쓴 줄")).toBeInTheDocument();
  });

  test("a line added or removed by hand is saved with the whole standup", async () => {
    const saved: unknown[] = [];
    serve({
      [`GET ${BASE}/standup`]: () => ({ day: DAY, standup: standup() }),
      [`PUT ${BASE}/standup`]: (_u, init) => {
        const body = JSON.parse(String(init.body));
        saved.push(body);
        return { day: DAY, standup: standup({ ...body, edited_at: "2026-12-21T01:00:00Z" }) };
      },
    });
    wrap(<StandupPanel day={DAY} />);
    await screen.findByText("브리프를 공용 칸으로 나눴다");
    const blockers = within(screen.getByRole("group", { name: "막힌 일" }));
    await userEvent.click(blockers.getByRole("button", { name: "진행을 막는 문제 입력" }));
    await userEvent.type(blockers.getByRole("textbox", { name: "막힌 일 새 항목" }), "R2 결정 대기{Enter}");
    expect(await blockers.findByText("R2 결정 대기")).toBeInTheDocument();
    expect(saved[0]).toMatchObject({ blockers: [{ text: "R2 결정 대기" }], today: [{ text: "홈 대시보드를 만든다" }] });

    await userEvent.click(screen.getByRole("button", { name: "오늘 할 일에서 빼기: 홈 대시보드를 만든다" }));
    await waitFor(() => expect(saved).toHaveLength(2));
    expect(saved[1]).toMatchObject({ today: [], blockers: [{ text: "R2 결정 대기" }] });
  });

  test("copies a plain text version", async () => {
    serve({ [`GET ${BASE}/standup`]: () => ({ day: DAY, standup: standup() }) });
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    wrap(<StandupPanel day={DAY} />);
    await screen.findByText("브리프를 공용 칸으로 나눴다");
    await userEvent.click(screen.getByRole("button", { name: "스탠드업 업데이트 복사" }));
    expect(writeText).toHaveBeenCalledWith(standupText(standup()));
    expect(standupText(standup())).toBe(
      "[12월 21일 스탠드업]\n\n어제 한 일\n- 브리프를 공용 칸으로 나눴다\n\n오늘 할 일\n- 홈 대시보드를 만든다\n\n막힌 일\n- 없음",
    );
    expect(await screen.findByRole("button", { name: "복사했습니다" })).toBeInTheDocument();
  });
});

describe("ActivityPanel", () => {
  const activity: Activity = {
    day: DAY,
    timezone: "Asia/Seoul",
    agents: [
      { agent: "claude-code", hours: Array.from({ length: 24 }, (_, h) => (h === 9 ? 4 : h === 10 ? 1 : 0)), total: 5 },
      { agent: "antigravity", hours: Array.from({ length: 24 }, (_, h) => (h === 14 ? 2 : 0)), total: 2 },
    ],
    total: 7,
  };

  test("one row per agent, one cell per hour, and today's totals", async () => {
    serve({ [`GET ${BASE}/activity`]: () => activity });
    wrap(<ActivityPanel day={DAY} />);
    const table = within(await screen.findByRole("table", { name: "에이전트별 시간대 기억 수" }));
    expect(table.getAllByRole("rowheader").map((r) => r.textContent)).toEqual(["claude-code", "antigravity"]);
    const first = within(table.getAllByRole("row")[0]);
    expect(first.getAllByRole("cell")).toHaveLength(24);
    expect(first.getByRole("cell", { name: "오전 9시 4" })).toHaveAttribute("title", "claude-code · 오전 9시 · 기억 4개");
    expect(screen.getByLabelText("오늘 현재까지 합계")).toHaveTextContent("claude-code 5antigravity 2");
  });

  test("an empty day says so", async () => {
    serve({ [`GET ${BASE}/activity`]: () => ({ ...activity, agents: [], total: 0 }) });
    wrap(<ActivityPanel day={DAY} />);
    expect(await screen.findByText("오늘은 아직 쌓인 기억이 없습니다")).toBeInTheDocument();
  });

  test("the agent share lists each agent with its count", async () => {
    serve({ [`GET ${BASE}/activity`]: () => activity });
    wrap(<AgentSharePanel day={DAY} />);
    const list = within(await screen.findByRole("list", { name: "에이전트별 오늘 기억 수" }));
    expect(list.getAllByRole("listitem").map((li) => li.textContent)).toEqual(["claude-code5", "antigravity2"]);
  });
});
