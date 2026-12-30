import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test, vi } from "vitest";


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

describe("AgentPanel", () => {
  test("shows the numbers and how letters reach the agent", () => {
    setup("research-bot");
    expect(screen.getByRole("region", { name: "research-bot 자세히" })).toBeInTheDocument();
    expect(screen.getByText("안 읽은 편지").nextSibling).toHaveTextContent("2");
    expect(screen.getByText("보낸 편지").nextSibling).toHaveTextContent("4");
    expect(screen.getByText("받은 편지").nextSibling).toHaveTextContent("5");
    expect(screen.getByText("웹훅 꺼짐")).toBeInTheDocument();
    expect(screen.getByText("가져감")).toBeInTheDocument();
    expect(screen.queryByText(/어울리는 안내문/)).not.toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "웹훅 주소" })).toBeInTheDocument();
  });

  test("an agent whose name points to a way of receiving gets a hint", () => {
    setup("hermes");
    expect(screen.getByText(/어울리는 안내문/)).toHaveTextContent("웹훅");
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

  test("the user has numbers but no webhook and no letter to itself", () => {
    setup("me");
    expect(screen.getByRole("region", { name: "나 자세히" })).toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: "웹훅 주소" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "이 에이전트에게 쓰기" })).not.toBeInTheDocument();
  });

  test("the role can be edited while the agent has a token, and only read once it is gone", () => {
    setup("research-bot", { role: "기억 정리" });
    expect(screen.getByText("기억 정리")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "하는 일 고치기" })).toBeInTheDocument();
  });

  test("an agent without tokens shows its role without an edit button", () => {
    setup("ghost", { token_count: 0, role: "" });
    expect(screen.getByText("토큰이 없어 주소록에 나오지 않습니다.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "하는 일 고치기" })).not.toBeInTheDocument();
  });
});
