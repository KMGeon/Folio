import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { AgentUsage, AgentsUsage, Usage, UsageRow } from "@/lib/api/memory";
import { timeZone } from "@/lib/time-zone";

const nav = vi.hoisted(() => ({ search: new URLSearchParams() }));
vi.mock("next/navigation", () => ({ usePathname: () => "/usage", useSearchParams: () => nav.search }));

import { UsageView } from "./usage-view";

const day = (back: number) => new Date(Date.now() - back * 86_400_000).toLocaleDateString("sv-SE", { timeZone: timeZone() });
const row = (over: Partial<UsageRow>): UsageRow => ({
  day: day(0), provider: "anthropic", model: "claude", purpose: "dream", calls: 2, input_tokens: 300, output_tokens: 100, rate_limited: 0, avg_latency_ms: 900, input_usd: 3, output_usd: 1, ...over,
});
const USAGE: Usage = {
  usage: [
    row({}),
    row({ provider: "voyage", model: "voyage-3", purpose: "recall_embed", calls: 38, output_tokens: null, rate_limited: 1, avg_latency_ms: 80, input_usd: 0.002, output_usd: null }),
    row({ day: day(1), provider: "own", model: "my-own", purpose: "standup", calls: 1, input_usd: null, output_usd: null }),
  ],
  jobs: [{ kind: "dream", status: "failed", n: 1 }],
  first_day: day(1),
  dream_by_profile: [{ profile: "work", calls: 2, usd: 4 }],
};
const agent = (name: string | null, over: Partial<AgentUsage> = {}): AgentUsage => ({
  agent: name, tools: ["codex"], recalls: [0, 0], recalls_auto: 0, recalls_found: 0, saved: [0, 0], sessions: [0, 0], sessions_total: 0, hours: Array(24).fill(0),
  notes: { used: 0, kept: 0, held: 0, unread: 0 }, repos: [], letters: [0, 0], tool: null, last_seen_at: null, retired: false, ...over,
});
const AGENTS: AgentsUsage = {
  timezone: timeZone(), days: [day(1), day(0)], recalls_since: day(0),
  agents: [
    agent("laptop", { recalls: [0, 12], recalls_auto: 9, recalls_found: 11, saved: [3, 2], sessions: [1, 1], sessions_total: 1, notes: { used: 2, kept: 1, held: 1, unread: 1 }, repos: [{ repo: "folio", n: 4 }] }),
    agent("reader", { recalls: [0, 5], recalls_found: 5 }),
    agent(null, { recalls: [0, 3] }),
  ],
  letters: [{ from_agent: "me", to_agent: "laptop", n: 2 }],
};

let answers: Record<string, unknown>;
const fetchMock = vi.fn<typeof fetch>();
const asked = () => fetchMock.mock.calls.map(([input]) => String(input).replace(/^https?:\/\/[^/]+/, ""));

beforeEach(() => {
  nav.search = new URLSearchParams();
  answers = { "/api/usage": USAGE, "/api/usage/agents": AGENTS };
  fetchMock.mockImplementation(async (input) => {
    const body = answers[new URL(String(input), "https://folio.test").pathname];
    return new Response(JSON.stringify(body ?? { detail: "기억 서버가 답하지 않습니다" }), { status: body ? 200 : 502, headers: { "Content-Type": "application/json" } });
  });
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => {
  vi.unstubAllGlobals();
  fetchMock.mockReset();
});

const show = (tab?: string) => {
  if (tab) nav.search = new URLSearchParams({ tab });
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <UsageView />
    </QueryClientProvider>,
  );
};
const card = (name: string) => screen.findByRole("region", { name });
const cells = (table: HTMLElement) => within(table).getAllByRole("row").map((r) => [...r.children].map((c) => c.textContent));

test("한눈에: three findings lead to the tab that explains them", async () => {
  show();
  const says = await card("요점");
  await within(says).findByText("가장 많이 찾은 에이전트는 laptop");
  expect(within(says).getAllByRole("link").map((a) => [a.getAttribute("href"), a.textContent])).toEqual([
    ["/usage?tab=cost", "돈가장 비싼 일은 드림비용의 100%, 호출로는 5%입니다"],
    ["/usage?tab=agents", "에이전트가장 많이 찾은 에이전트는 laptop이름 있는 찾기의 71% · 살펴볼 곳: reader (찾기만 하고 안 남김)"],
    ["/usage?tab=cost", "상태실패한 일이 1개 있습니다뒤에서 기다리는 일 0개 · 속도 제한 1번"],
  ]);
  expect(screen.getByRole("link", { name: "한눈에" })).toHaveAttribute("aria-current", "page");
});

test("한눈에: the picked number is the chart, and every chart is a table too", async () => {
  show();
  const panel = await card("사용량");
  expect(within(panel).getByRole("button", { name: /^비용/ })).toHaveTextContent("$4.00이대로면 30일에 $60.03");
  // A model without a price is not free.
  expect(within(panel).getByRole("list", { name: "하는 일별" })).toHaveTextContent("그 밖단가 모름-");
  await userEvent.click(within(panel).getByRole("button", { name: /^AI 호출/ }));
  await userEvent.click(within(panel).getByRole("button", { name: "하루 AI 호출, 표로 보기" }));
  expect(cells(within(panel).getByRole("table", { name: "하루 AI 호출" }))).toEqual([
    ["날", "검색", "드림", "그 밖"],
    ["오늘", "38번", "2번", "0번"],
    [expect.stringMatching(/^\d+월 \d+일$/), "0번", "0번", "1번"],
  ]);
});

test("한눈에: searches whose maker was not kept are said to be so", async () => {
  show();
  const panel = await card("사용량");
  await within(await card("에이전트별 활동")).findByText("reader");
  await userEvent.click(within(panel).getByRole("button", { name: /^기억 찾기/ }));
  const rows = within(within(panel).getByRole("list", { name: "에이전트별" })).getAllByRole("listitem");
  expect(rows.map((r) => r.querySelector("p")?.textContent)).toEqual(["laptop12번32%", "reader5번13%", "이름 없음3번8%", "누구인지 모름18번47%"]);
});

test("한눈에: the money is still there when the agents could not be read", async () => {
  delete answers["/api/usage/agents"];
  show();
  expect(await within(await card("에이전트별 활동")).findByText("에이전트별 기록을 불러오지 못했습니다")).toBeInTheDocument();
  expect(await card("사용량")).toHaveTextContent("$4.00");
});

test("에이전트: one line each, and a pick changes the numbers", async () => {
  show("agents");
  const panel = await card("에이전트별 활동");
  // On the first day of the search record there is no line to draw yet, so what was saved comes first.
  expect(within(panel).getByRole("button", { name: /^남기기/ })).toHaveAttribute("aria-pressed", "true");
  expect(within(panel).getByRole("button", { name: /^찾기/ })).toHaveTextContent("17번");
  const roster = within(await card("누가 무엇을 하나"));
  expect(cells(roster.getByRole("table")).map((r) => [r[0], r[2], r[3], r[4], r[8]])).toEqual([
    ["에이전트", "찾기", "남기기", "대화", "살펴볼 것"],
    ["laptop", "12", "5", "1", "고르게 씀"],
    ["reader", "5", "0", "0", "찾기만 하고 안 남김"],
  ]);
  await userEvent.click(screen.getByRole("button", { name: "reader" }));
  expect(within(panel).getByRole("button", { name: /^찾기/ })).toHaveTextContent("5번");
  expect(await card("어느 일에 쓰나")).toHaveTextContent("저장소가 적힌 기억이 없습니다");
  await userEvent.click(screen.getByRole("button", { name: "모두" }));
  expect(await card("어느 일에 쓰나")).toHaveTextContent("folio");
});

test("에이전트: a day before the searches were kept is unknown, not zero", async () => {
  show("agents");
  const panel = await card("에이전트별 활동");
  await userEvent.click(within(panel).getByRole("button", { name: /^찾기/ }));
  expect(cells(within(panel).getByRole("table", { name: "에이전트별 하루 찾기" })).map((r) => r.slice(1))).toEqual([["laptop", "reader"], ["-", "-"], ["12번", "5번"]]);
  expect(panel).toHaveTextContent("이 웹 화면에서 찾았거나 이름을 밝히지 않은 3번은 뺐습니다");
});

test("AI 비용: what each use costs, what has no price, and the queue", async () => {
  show("cost");
  const models = within(await card("무엇에 얼마")).getByRole("table");
  expect(cells(models).slice(1).map((r) => [r[0], r[2], r[3], r[4]])).toEqual([
    ["드림", "$4.00", "100%", "$200"],
    ["검색어 바꾸기", "$0.01 미만", "1% 미만", "$0.01 미만"],
    ["스탠드업", "-", "", "-"],
  ]);
  expect(screen.getByText("공개 단가를 모르는 모델은 비용에서 뺐습니다: my-own")).toBeInTheDocument();
  expect(screen.getByText("AI 회사의 속도 제한에 1번 걸렸습니다")).toBeInTheDocument();
  expect(await card("드림 한 번에 드는 돈")).toHaveTextContent("AI를 2번 불러 $4.00");
  expect(cells(within(await card("뒤에서 도는 일")).getByRole("table"))).toEqual([["작업", "대기", "도는 중", "끝남", "실패"], ["드림", "0", "0", "0", "1"]]);
});

test("without any known price there is no money to draw, and the calls are still there", async () => {
  answers["/api/usage"] = { ...USAGE, usage: USAGE.usage.map((r) => ({ ...r, input_usd: null, output_usd: null })), dream_by_profile: [] };
  show();
  expect(await within(await card("요점")).findByText("비용을 어림할 수 없습니다")).toBeInTheDocument();
  const panel = await card("사용량");
  expect(within(panel).getByRole("button", { name: /^AI 호출/ })).toHaveAttribute("aria-pressed", "true");
  expect(within(panel).getByRole("button", { name: /^비용/ })).toHaveTextContent("-단가를 모릅니다");
});

test("the span is asked of both, and an empty one says so", async () => {
  show();
  await card("사용량");
  expect(asked().sort()).toEqual(["/api/usage/agents?days=30", "/api/usage?days=30"]);
  answers = { "/api/usage": { usage: [], jobs: [], first_day: null, dream_by_profile: [] }, "/api/usage/agents": { ...AGENTS, recalls_since: null, agents: [], letters: [] } };
  await userEvent.click(screen.getByRole("radio", { name: "7일" }));
  expect(await screen.findByText("이 기간에 AI 호출이 없습니다")).toBeInTheDocument();
  expect(asked().slice(-2).sort()).toEqual(["/api/usage/agents?days=7", "/api/usage?days=7"]);
});
