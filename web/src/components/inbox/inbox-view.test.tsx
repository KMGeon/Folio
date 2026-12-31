import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, test, vi } from "vitest";

import type { InboxAgents, InboxMessage, InboxPage } from "@/lib/api/inbox";

type Query<T> = { isPending: boolean; isError: boolean; error: unknown; data: T | undefined; refetch: () => void; dataUpdatedAt: number };
type List = {
  isPending: boolean;
  isError: boolean;
  error: unknown;
  data: { pages: InboxPage[] } | undefined;
  refetch: () => void;
  hasNextPage: boolean;
  isFetchingNextPage: boolean;
  fetchNextPage: () => void;
};

const state = vi.hoisted(() => ({
  agents: {} as Query<InboxAgents>,
  recent: {} as Query<InboxPage>,
  list: {} as List,
  listAgent: [] as (string | null)[],
}));
const api = vi.hoisted(() => ({ markLetterRead: vi.fn(), retireAgent: vi.fn(), createAgent: vi.fn() }));
const spies = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn() }));

vi.mock("@/lib/api/inbox", async (importActual) => ({
  ...(await importActual<object>()),
  ...api,
  useInboxAgents: () => state.agents,
  useInboxRecent: () => state.recent,
  useInboxMessages: (agent: string | null) => {
    state.listAgent.push(agent);
    return state.list;
  },
}));
vi.mock("@/components/app/notify", () => ({ notify: spies }));
import { InboxView } from "./inbox-view";
import { AGENTS, agent, letter } from "./test-fixtures";

const LETTERS: InboxMessage[] = [
  letter({ id: 3, from_agent: "research-bot", to_agent: "me", body: "자료 정리 끝났습니다" }),
  letter({ id: 2, from_agent: "me", to_agent: "hermes", body: "배포 부탁해요", read_at: "2026-12-06T02:00:00Z", read_via: "webhook" }),
];

function query<T>(data: T | undefined): Query<T> {
  return { isPending: data === undefined, isError: false, error: null, data, refetch: vi.fn(), dataUpdatedAt: Date.parse("2026-12-06T05:00:00Z") };
}

function list(messages: InboxMessage[], hasNextPage = false): List {
  return {
    isPending: false,
    isError: false,
    error: null,
    data: { pages: [{ messages, has_more: hasNextPage }] },
    refetch: vi.fn(),
    hasNextPage,
    isFetchingNextPage: false,
    fetchNextPage: vi.fn(),
  };
}

function setup() {
  const client = new QueryClient();
  const invalidate = vi.spyOn(client, "invalidateQueries");
  const view = () => (
    <QueryClientProvider client={client}>
      <InboxView signalUrl={null} />
    </QueryClientProvider>
  );
  const { rerender } = render(view());
  return { invalidate, rerender: () => rerender(view()) };
}

beforeEach(() => {
  state.agents = query({ agents: AGENTS, links: [{ from: "me", to: "research-bot", count: 2, last_at: "" }] });
  state.recent = query({ messages: LETTERS, has_more: false });
  state.list = list(LETTERS);
  state.listAgent = [];
  api.markLetterRead.mockReset();
  spies.error.mockReset();
});

const book = () => screen.getByRole("complementary", { name: "주소록" });
const talk = (name: string) => screen.getByRole("region", { name: `${name} 대화` });

describe("InboxView", () => {
  test("the address book on the left, the conversation of every letter on the right", () => {
    setup();
    expect(screen.getByRole("heading", { level: 1, name: "우편함" })).toBeInTheDocument();
    expect(within(book()).getByText(/안 읽은 편지 2 · 연결된 에이전트 2/)).toBeInTheDocument();
    const rows = within(book()).getAllByRole("button", { pressed: false }).map((b) => b.getAttribute("aria-label"));
    expect(rows).toEqual(["hermes", "research-bot, 안 읽은 편지 2통"]);
    expect(within(book()).getByRole("button", { name: "모든 편지, 안 읽은 편지 2통" })).toHaveAttribute("aria-pressed", "true");

    const all = talk("모든 편지");
    expect(within(all).getByRole("heading", { name: "모든 편지" })).toBeInTheDocument();
    expect(within(all).getByText("에이전트 2명 · 안 읽은 편지 2통")).toBeInTheDocument();
    // Oldest first, under a line for the day.
    const today = within(all).getByRole("group", { name: "오늘" });
    const bodies = within(today).getAllByRole("listitem").map((li) => li.querySelector("p")?.textContent);
    expect(bodies).toEqual(["배포 부탁해요", "자료 정리 끝났습니다"]);
    expect(within(today).getByText("읽음 · 웹훅")).toBeInTheDocument();
    expect(within(today).getByText("안 읽음")).toBeInTheDocument();
  });

  test("picking an agent opens the conversation with it, and its details on request", async () => {
    setup();
    expect(state.listAgent.at(-1)).toBeNull();
    await userEvent.click(within(book()).getByRole("button", { name: "research-bot, 안 읽은 편지 2통" }));
    expect(state.listAgent.at(-1)).toBe("research-bot");
    expect(within(book()).getByRole("button", { name: "research-bot, 안 읽은 편지 2통" })).toHaveAttribute("aria-pressed", "true");
    const talkTo = talk("research-bot");
    expect(within(talkTo).getByText("웹훅 꺼짐")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "research-bot 자세히" })).not.toBeInTheDocument();

    await userEvent.click(within(talkTo).getByRole("button", { name: "자세히" }));
    expect(within(talkTo).getByRole("button", { name: "자세히" })).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("region", { name: "research-bot 자세히" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "자세히 닫기" }));
    expect(screen.queryByRole("region", { name: "research-bot 자세히" })).not.toBeInTheDocument();

    await userEvent.click(within(book()).getByRole("button", { name: /^모든 편지/ }));
    expect(state.listAgent.at(-1)).toBeNull();
    expect(talk("모든 편지")).toBeInTheDocument();
  });

  test("'안 읽은 것만' keeps the letters nobody has read", async () => {
    setup();
    const all = talk("모든 편지");
    await userEvent.click(within(all).getByRole("button", { name: "안 읽은 것만" }));
    expect(within(all).getByRole("button", { name: "안 읽은 것만" })).toHaveAttribute("aria-pressed", "true");
    expect(within(all).queryByText("배포 부탁해요")).not.toBeInTheDocument();
    expect(within(all).getByText("자료 정리 끝났습니다")).toBeInTheDocument();
  });

  test("with nothing unread, '안 읽은 것만' says so", async () => {
    state.list = list([LETTERS[1]]);
    setup();
    await userEvent.click(screen.getByRole("button", { name: "안 읽은 것만" }));
    expect(screen.getByText("안 읽은 편지가 없습니다")).toBeInTheDocument();
  });

  test("marking a letter read asks the server and refreshes the inbox", async () => {
    api.markLetterRead.mockResolvedValue({ ...LETTERS[0], read_at: "x", read_via: "web" });
    const { invalidate } = setup();
    await userEvent.click(screen.getByRole("button", { name: "읽음으로 표시" }));
    await waitFor(() => expect(api.markLetterRead).toHaveBeenCalledWith(3));
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ["inbox"] });
  });

  test("a failure to mark read is told in the corner", async () => {
    const { ApiError } = await import("@/lib/api/client");
    api.markLetterRead.mockRejectedValue(new ApiError(404, "편지를 찾을 수 없습니다"));
    setup();
    await userEvent.click(screen.getByRole("button", { name: "읽음으로 표시" }));
    await waitFor(() => expect(spies.error).toHaveBeenCalledWith("읽음으로 표시하지 못했습니다", "편지를 찾을 수 없습니다"));
  });

  test("a letter that arrives while the screen is open makes the conversation read again", () => {
    const { invalidate, rerender } = setup();
    expect(invalidate).not.toHaveBeenCalledWith({ queryKey: ["inbox", "messages"] });
    const arrived = letter({ id: 4, from_agent: "hermes", to_agent: "research-bot", body: "새 편지" });
    state.recent = query({ messages: [arrived, ...LETTERS], has_more: false });
    rerender();
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ["inbox", "messages"] });
  });

  test("older letters load a page at a time, at the top", async () => {
    state.list = list(LETTERS, true);
    setup();
    await userEvent.click(screen.getByRole("button", { name: "이전 편지 더 보기" }));
    expect(state.list.fetchNextPage).toHaveBeenCalled();
  });

  test("an empty inbox says how to start", () => {
    state.recent = query({ messages: [], has_more: false });
    state.list = list([]);
    setup();
    expect(screen.getByText("아직 편지가 없습니다")).toBeInTheDocument();
    expect(screen.getByText(/'에이전트에 붙일 안내문'으로 시작하세요/)).toBeInTheDocument();
  });

  test("the instructions button opens its dialog", async () => {
    setup();
    await userEvent.click(within(book()).getByRole("button", { name: "에이전트에 붙일 안내문" }));
    expect(await screen.findByTestId("handoff-doc")).toBeInTheDocument();
  });

  test("an agent that is off and a name left only in letters stand last, marked, and their letters are not counted as waiting", async () => {
    const off = agent({ name: "claude-code", retired: true, unread: 7, last_seen_at: "2026-12-01T00:00:00Z" });
    const left = agent({ name: "codex", registered: false, token_count: 0, unread: 5 });
    state.agents = query({ agents: [left, off, ...AGENTS], links: [] });
    setup();
    expect(within(book()).getByText(/안 읽은 편지 2 · 연결된 에이전트 2/)).toBeInTheDocument();
    const rows = within(book()).getAllByRole("button", { pressed: false }).map((b) => b.getAttribute("aria-label"));
    expect(rows).toEqual(["hermes", "research-bot, 안 읽은 편지 2통", "claude-code, 꺼짐", "codex, 편지에만 남은 이름"]);
    expect(screen.getByText("에이전트 2명 · 안 읽은 편지 2통")).toBeInTheDocument();

    await userEvent.click(within(book()).getByRole("button", { name: "claude-code, 꺼짐" }));
    expect(within(talk("claude-code")).getByText(/꺼 둔 에이전트입니다/)).toBeInTheDocument();
  });

  test("the address book tells when each agent was last here and what it runs in", () => {
    const seen = new Date(Date.now() - 2 * 3_600_000).toISOString();
    state.agents = query({
      agents: [agent({ name: "laptop", token_count: 0, last_seen_at: seen, tool: "claude-code" }), agent({ name: "home-server", token_count: 0 }), agent({ name: "research-bot", last_seen_at: seen, tool: "cli" })],
      links: [],
    });
    setup();
    expect(within(book()).getByRole("button", { name: "laptop" })).toHaveTextContent("2시간 전 · claude-code");
    // The command line runs beside any program: it does not say which one the agent is.
    expect(within(book()).getByRole("button", { name: "research-bot" })).not.toHaveTextContent("cli");
    expect(within(book()).getByRole("button", { name: "home-server" })).toHaveTextContent("접속 기록 없음");
  });

  test("switching an agent off reads the inbox again", async () => {
    api.retireAgent.mockResolvedValue({ name: "research-bot", retired: true });
    const { invalidate } = setup();
    await userEvent.click(within(book()).getByRole("button", { name: /^research-bot/ }));
    await userEvent.click(screen.getByRole("button", { name: "자세히" }));
    await userEvent.click(screen.getByRole("button", { name: "에이전트 끄기" }));
    expect(api.retireAgent).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "끄기" }));
    await waitFor(() => expect(invalidate).toHaveBeenCalledWith({ queryKey: ["inbox"] }));
    expect(api.retireAgent).toHaveBeenCalledWith("research-bot");
  });

  test("a new agent opens once the address book has been read again", async () => {
    api.createAgent.mockResolvedValue({ name: "home-server", retired: false });
    const { invalidate } = setup();
    await userEvent.click(within(book()).getByRole("button", { name: "새 에이전트" }));
    await userEvent.type(screen.getByRole("textbox", { name: "에이전트 이름" }), "home-server");
    await userEvent.click(screen.getByRole("button", { name: "만들기" }));
    await waitFor(() => expect(state.listAgent.at(-1)).toBe("home-server"));
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ["inbox", "agents"] });
  });

  test("a failed first load can be retried", async () => {
    state.agents = { ...query<InboxAgents>(undefined), isPending: false, isError: true, error: new Error("x") };
    setup();
    await userEvent.click(screen.getByRole("button", { name: "다시 시도" }));
    expect(state.agents.refetch).toHaveBeenCalled();
  });
});
