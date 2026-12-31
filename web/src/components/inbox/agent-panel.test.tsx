import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, test, vi } from "vitest";

const http = vi.hoisted(() => vi.fn());
const spies = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn() }));
vi.mock("@/lib/api/client", async (importActual) => ({ ...(await importActual<object>()), apiFetch: http }));
vi.mock("@/components/app/notify", () => ({ notify: spies }));

import { ApiError } from "@/lib/api/client";

import { AgentPanel } from "./agent-panel";
import { HOOK, agent, letter } from "./test-fixtures";

function setup(name: string, over = {}) {
  const props = {
    onClose: vi.fn(),
    onHandoff: vi.fn(),
    onChanged: vi.fn(),
  };
  render(<AgentPanel agent={agent({ name, sent: 4, received: 5, unread: 2, ...over })} tone={0} messages={[letter({ id: 3, to_agent: "research-bot", read_at: "x", read_via: "pull" })]} {...props} />);
  return props;
}

beforeEach(() => {
  http.mockReset();
  spies.success.mockReset();
  spies.error.mockReset();
});

describe("AgentPanel", () => {
  test("shows the numbers and how letters reach the agent", () => {
    setup("research-bot");
    expect(screen.getByRole("region", { name: "research-bot 자세히" })).toBeInTheDocument();
    expect(screen.getByText("안 읽은 편지").nextSibling).toHaveTextContent("2");
    expect(screen.getByText("보낸 편지").nextSibling).toHaveTextContent("4");
    expect(screen.getByText("받은 편지").nextSibling).toHaveTextContent("5");
    expect(screen.getByText("웹훅 꺼짐")).toBeInTheDocument();
    expect(screen.getByText("가져감")).toBeInTheDocument();
    expect(screen.queryByText(/추천 안내문/)).not.toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "웹훅 주소" })).toBeInTheDocument();
  });

  test("the instructions are a suggestion, and one read off the name alone says so", () => {
    setup("hermes");
    expect(screen.getByText(/추천 안내문/)).toHaveTextContent("추천 안내문 (이름을 보고 짐작): 웹훅");
  });

  test("an agent that said its program is not guessed at", () => {
    setup("laptop", { tool: "hermes" });
    expect(screen.getByText(/추천 안내문/)).toHaveTextContent("추천 안내문: 웹훅");
  });

  test("an agent with a webhook says so", () => {
    setup("hermes", { webhook: HOOK });
    expect(screen.getByText("웹훅 켜짐")).toBeInTheDocument();
    expect(screen.getByText(HOOK.url)).toBeInTheDocument();
  });

  test("the buttons open the instructions and close, and there is none to write", async () => {
    const props = setup("research-bot");
    expect(screen.queryByRole("button", { name: "이 에이전트에게 쓰기" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "에이전트에 붙일 안내문" }));
    expect(props.onHandoff).toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "자세히 닫기" }));
    expect(props.onClose).toHaveBeenCalled();
  });

  test("the role can be edited, with or without a token pinned to the name", () => {
    setup("research-bot", { role: "기억 정리", token_count: 0 });
    expect(screen.getByText("기억 정리")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "하는 일 고치기" })).toBeInTheDocument();
  });

  /** Each line of the connection list: its name and its value. */
  const connection = () => {
    const list = screen.getByLabelText("접속");
    const values = [...list.querySelectorAll("dd")].map((d) => d.textContent);
    return Object.fromEntries([...list.querySelectorAll("dt")].map((t, i) => [t.textContent, values[i]]));
  };

  test("tells when it last came, in which program and with which token", () => {
    const seen = new Date(Date.now() - 3 * 3_600_000).toISOString();
    setup("laptop", { token_count: 0, last_seen_at: seen, last_used_at: seen, tool: "claude-code", last_token: "노트북" });
    expect(connection()).toEqual({ "마지막 접속": "3시간 전", 도구: "claude-code", "마지막으로 쓴 토큰": "노트북" });
  });

  test("an older server and an agent that never connected leave nothing broken", () => {
    // The fixture has none of the newer fields, as an older server answers.
    setup("laptop", { last_used_at: new Date(Date.now() - 60_000 * 5).toISOString() });
    expect(connection()).toEqual({ "마지막 접속": "5분 전", 도구: "모름", "마지막으로 쓴 토큰": "기록 없음", "이 이름에 고정한 토큰": "1개" });
  });

  test("nulls for an agent made ahead of its first request", () => {
    setup("laptop", { token_count: 0, last_seen_at: null, tool: null, last_token: null, retired: false });
    expect(connection()).toEqual({ "마지막 접속": "기록 없음", 도구: "모름", "마지막으로 쓴 토큰": "기록 없음" });
  });

  test.each(["cli", "mcp"])("%s is how a request was made, not the program: it stays unknown", (tool) => {
    setup("laptop", { tool });
    expect(connection()).toMatchObject({ 도구: "모름" });
  });

  test("switching off asks first, then posts to the agent's retire address", async () => {
    http.mockResolvedValue({ name: "research-bot", retired: true });
    const props = setup("research-bot");
    await userEvent.click(screen.getByRole("button", { name: "에이전트 끄기" }));
    const ask = screen.getByRole("alertdialog", { name: "research-bot 에이전트를 끌까요?" });
    expect(ask).toHaveTextContent("이 이름으로는 기억과 우편함을 쓸 수 없고");
    await userEvent.click(within(ask).getByRole("button", { name: "취소" }));
    expect(http).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole("button", { name: "에이전트 끄기" }));
    await userEvent.click(screen.getByRole("button", { name: "끄기" }));
    await waitFor(() => expect(props.onChanged).toHaveBeenCalledTimes(1));
    expect(http.mock.calls).toEqual([["/api/inbox/agents/research-bot/retire", { method: "POST" }]]);
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
  });

  test("a refusal to switch off stays in the window with the server's words", async () => {
    http.mockRejectedValue(new ApiError(404, "'ghost' 에이전트가 없습니다"));
    const props = setup("ghost");
    await userEvent.click(screen.getByRole("button", { name: "에이전트 끄기" }));
    await userEvent.click(screen.getByRole("button", { name: "끄기" }));
    expect(await screen.findByText("'ghost' 에이전트가 없습니다")).toBeInTheDocument();
    expect(props.onChanged).not.toHaveBeenCalled();
  });

  test("an agent that is off can only be switched on again", async () => {
    http.mockResolvedValue({ name: "research-bot", retired: false });
    const props = setup("research-bot", { retired: true, role: "기억 정리", last_token: "집 서버" });
    expect(screen.getByText("꺼짐")).toBeInTheDocument();
    expect(connection()["마지막으로 쓴 토큰"]).toBe("집 서버");
    // The server refuses these for it.
    for (const name of ["하는 일 고치기", "웹훅 켜기", "에이전트에 붙일 안내문", "에이전트 끄기"]) {
      expect(screen.queryByRole("button", { name })).not.toBeInTheDocument();
    }
    await userEvent.click(screen.getByRole("button", { name: "다시 켜기" }));
    await waitFor(() => expect(props.onChanged).toHaveBeenCalledTimes(1));
    expect(http.mock.calls).toEqual([["/api/inbox/agents/research-bot/restore", { method: "POST" }]]);
  });

  test("pressing 다시 켜기 twice asks the server once", async () => {
    let done!: (v: unknown) => void;
    http.mockReturnValue(new Promise((r) => (done = r)));
    const props = setup("research-bot", { retired: true });
    const button = screen.getByRole("button", { name: "다시 켜기" });
    fireEvent.click(button);
    fireEvent.click(button);
    expect(http).toHaveBeenCalledTimes(1);
    done({ name: "research-bot", retired: false });
    await waitFor(() => expect(props.onChanged).toHaveBeenCalledTimes(1));
  });

  test("a name left only in letters offers nothing but to make the agent", async () => {
    http.mockResolvedValue({ name: "codex", retired: false });
    const props = setup("codex", { registered: false, token_count: 0, role: "기억 정리" });
    expect(screen.getByText("편지에만 남은 이름입니다")).toBeInTheDocument();
    expect(screen.getByText("보낸 편지").nextSibling).toHaveTextContent("4");
    expect(screen.queryByLabelText("접속")).not.toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: "웹훅 주소" })).not.toBeInTheDocument();
    expect(screen.getAllByRole("button").map((b) => b.textContent || b.getAttribute("aria-label"))).toEqual(["자세히 닫기", "이 이름으로 에이전트 만들기"]);

    await userEvent.click(screen.getByRole("button", { name: "이 이름으로 에이전트 만들기" }));
    await waitFor(() => expect(props.onChanged).toHaveBeenCalledTimes(1));
    expect(http.mock.calls).toEqual([["/api/inbox/agents", { method: "POST", body: JSON.stringify({ name: "codex" }) }]]);
  });

  test("an old name of a shape the server no longer takes shows its words", async () => {
    http.mockRejectedValue(new ApiError(422, "에이전트 이름은 영어 소문자·숫자·하이픈으로 40자까지입니다"));
    const props = setup("Old Bot", { registered: false, token_count: 0 });
    await userEvent.click(screen.getByRole("button", { name: "이 이름으로 에이전트 만들기" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("에이전트 이름은 영어 소문자");
    expect(props.onChanged).not.toHaveBeenCalled();
  });

  test("a server that does not tell whether a name is registered is taken to list agents", () => {
    setup("laptop", { registered: undefined });
    expect(screen.getByRole("button", { name: "에이전트 끄기" })).toBeInTheDocument();
    expect(screen.queryByText("편지에만 남은 이름입니다")).not.toBeInTheDocument();
  });

  test("editing an old name with a slash says why it cannot be done", async () => {
    setup("team/research-bot");
    await userEvent.type(screen.getByRole("textbox", { name: "웹훅 주소" }), "https://hermes.example/x");
    await userEvent.click(screen.getByRole("button", { name: "웹훅 켜기" }));
    expect(await screen.findByText(/옛 형식의 이름/)).toBeInTheDocument();
    expect(http).not.toHaveBeenCalled();
  });

  test("a failure to switch on is told in the corner", async () => {
    http.mockRejectedValue(new ApiError(503, "잠시 뒤 다시 시도해 주세요"));
    setup("research-bot", { retired: true });
    await userEvent.click(screen.getByRole("button", { name: "다시 켜기" }));
    await waitFor(() => expect(spies.error).toHaveBeenCalledWith("다시 켜지 못했습니다", "잠시 뒤 다시 시도해 주세요"));
    expect(screen.getByRole("button", { name: "다시 켜기" })).toBeEnabled();
  });
});
