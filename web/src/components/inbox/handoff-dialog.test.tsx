import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, test, vi } from "vitest";

vi.mock("@/lib/api/me", () => ({ useSite: () => ({ owner_name: "사용자님", human_desk: "research-bot", timezone: "Asia/Seoul" }) }));

import { handoffDoc } from "@/lib/inbox/handoff";

import { HandoffDialog } from "./handoff-dialog";
import { AGENTS, agent } from "./test-fixtures";

const SIGNAL = "http://100.64.0.1:8788/mcp/inbox/signal";

function doc() {
  return screen.getByTestId("handoff-doc").textContent ?? "";
}

afterEach(() => {
  Object.defineProperty(navigator, "clipboard", { value: undefined, configurable: true });
});

describe("HandoffDialog", () => {
  test("starts from the picked agent with the style that suits it", () => {
    render(<HandoffDialog open onOpenChange={vi.fn()} agents={AGENTS} initialAgent="hermes" signalUrl={SIGNAL} />);
    expect(screen.getByRole("textbox", { name: "에이전트 이름" })).toHaveValue("hermes");
    expect(doc()).toContain("(hermes · 웹훅)");
    // Addresses are this site's own.
    expect(doc()).toContain(`${window.location.origin}/mcp`);
  });

  test("without a signal address the screen does not mention the pull style", () => {
    render(<HandoffDialog open onOpenChange={vi.fn()} agents={AGENTS} initialAgent="research-bot" signalUrl={null} />);
    expect(screen.queryByRole("radio", { name: "가져가기 훅" })).not.toBeInTheDocument();
    expect(screen.queryByText(/가져가기|신호|FOLIO_INBOX_SIGNAL_URL/)).not.toBeInTheDocument();
    // An unknown agent would start from the pull hook; without it the dialog starts from the first style offered.
    expect(doc()).toContain("(research-bot · Claude Code 플러그인)");
    expect(screen.getAllByRole("radio").map((r) => r.textContent)).toEqual(["Claude Code 플러그인", "Codex 플러그인", "웹훅"]);
  });

  test("picking another agent fills its name and suggested style", async () => {
    render(<HandoffDialog open onOpenChange={vi.fn()} agents={AGENTS} initialAgent={null} signalUrl={SIGNAL} />);
    await userEvent.click(screen.getByRole("button", { name: "research-bot" }));
    expect(screen.getByRole("textbox", { name: "에이전트 이름" })).toHaveValue("research-bot");
    expect(doc()).toContain("(research-bot · 가져가기 훅)");
  });

  test("with a signal address the pull style is offered", () => {
    render(<HandoffDialog open onOpenChange={vi.fn()} agents={AGENTS} initialAgent="research-bot" signalUrl={SIGNAL} />);
    expect(screen.getByRole("radio", { name: "가져가기 훅" })).toBeChecked();
  });

  test("a style read off the name is called a suggestion until one is picked by hand", async () => {
    const agents = [agent({ name: "my-codex" }), agent({ name: "laptop", tool: "codex" })];
    render(<HandoffDialog open onOpenChange={vi.fn()} agents={agents} initialAgent="my-codex" signalUrl={null} />);
    expect(screen.getByRole("radio", { name: "Codex 플러그인" })).toBeChecked();
    expect(screen.getByText(/이름을 보고 고른 추천/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("radio", { name: "웹훅" }));
    expect(screen.queryByText(/이름을 보고 고른 추천/)).not.toBeInTheDocument();
    // This one said what it runs in.
    await userEvent.click(screen.getByRole("button", { name: "laptop" }));
    expect(screen.getByRole("radio", { name: "Codex 플러그인" })).toBeChecked();
    expect(screen.queryByText(/이름을 보고 고른 추천/)).not.toBeInTheDocument();
  });

  test("starts from the program the server knows, not from the name", () => {
    render(<HandoffDialog open onOpenChange={vi.fn()} agents={[agent({ name: "laptop", tool: "claude-code" })]} initialAgent="laptop" signalUrl={SIGNAL} />);
    expect(doc()).toContain("(laptop · Claude Code 플러그인)");
  });

  test.each([
    ["antigravity", "시작하기의 Antigravity 순서 열기", "/start?tool=antigravity"],
    ["kimi", "저장소의 Kimi 안내 열기", "https://github.com/KMGeon/Folio/blob/main/integrations/kimi/README.md"],
  ])("%s has no document here: it is sent to its own steps until a style is picked", async (tool, link, href) => {
    render(<HandoffDialog open onOpenChange={vi.fn()} agents={[agent({ name: "laptop", tool })]} initialAgent="laptop" signalUrl={null} />);
    expect(screen.getByRole("link", { name: link })).toHaveAttribute("href", href);
    expect(screen.queryByTestId("handoff-doc")).not.toBeInTheDocument();
    for (const choice of screen.getAllByRole("radio")) expect(choice).not.toBeChecked();
    await userEvent.click(screen.getByRole("radio", { name: "웹훅" }));
    expect(doc()).toContain("(laptop · 웹훅)");
    expect(screen.queryByRole("link", { name: link })).not.toBeInTheDocument();
  });

  test("an agent that is switched off is not offered, even when it is the one on the screen", () => {
    const agents = [agent({ name: "laptop" }), agent({ name: "research-bot", retired: true })];
    render(<HandoffDialog open onOpenChange={vi.fn()} agents={agents} initialAgent="research-bot" signalUrl={SIGNAL} />);
    const choices = screen.getByRole("group", { name: "연결된 에이전트" });
    expect([...choices.querySelectorAll("button")].map((b) => b.textContent)).toEqual(["laptop"]);
    expect(screen.getByRole("textbox", { name: "에이전트 이름" })).toHaveValue("laptop");
  });

  test("the removed 검색 표시 style is not offered", () => {
    render(<HandoffDialog open onOpenChange={vi.fn()} agents={AGENTS} initialAgent={null} signalUrl={SIGNAL} />);
    expect(screen.queryByRole("radio", { name: "검색 표시" })).not.toBeInTheDocument();
  });

  test("a new agent's name can be typed, and the style changed", async () => {
    render(<HandoffDialog open onOpenChange={vi.fn()} agents={AGENTS} initialAgent={null} signalUrl={SIGNAL} />);
    const name = screen.getByRole("textbox", { name: "에이전트 이름" });
    await userEvent.clear(name);
    await userEvent.type(name, "home-server");
    await userEvent.click(screen.getByRole("radio", { name: "웹훅" }));
    expect(doc()).toContain("(home-server · 웹훅)");
    expect(doc()).toContain("folio-inbox");
  });

  test("a computer's Claude Code can take the plugin guide", async () => {
    render(<HandoffDialog open onOpenChange={vi.fn()} agents={AGENTS} initialAgent={null} signalUrl={SIGNAL} />);
    const name = screen.getByRole("textbox", { name: "에이전트 이름" });
    await userEvent.clear(name);
    await userEvent.type(name, "laptop");
    await userEvent.click(screen.getByRole("radio", { name: "Claude Code 플러그인" }));
    expect(doc()).toContain("(laptop · Claude Code 플러그인)");
    expect(doc()).toContain("이 컴퓨터의 Claude Code");
  });

  test("the copy button copies the whole document", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    render(<HandoffDialog open onOpenChange={vi.fn()} agents={AGENTS} initialAgent="research-bot" signalUrl={SIGNAL} />);
    await userEvent.click(screen.getByRole("button", { name: "안내문 복사" }));
    expect(writeText).toHaveBeenCalledWith(handoffDoc("pull", "research-bot", { base: window.location.origin, signalUrl: SIGNAL, owner: "사용자님", desk: "research-bot" }));
    expect(await screen.findByText("복사했습니다")).toBeInTheDocument();
  });
});
