import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import { stepsFor } from "./snippets";
import { StartView } from "./start-view";

const writeText = vi.fn();
const fetchSpy = vi.fn();

beforeEach(() => {
  writeText.mockReset();
  writeText.mockResolvedValue(undefined);
  Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
  vi.stubGlobal("fetch", fetchSpy);
});

afterEach(() => {
  fetchSpy.mockReset();
  vi.unstubAllGlobals();
});

describe("StartView", () => {
  test("shows the plugin steps first and switches steps when a card is picked", async () => {
    render(<StartView />);
    const plugin = screen.getByRole("button", { name: /Claude Code 플러그인/ });
    const mcp = screen.getByRole("button", { name: /MCP 서버/ });
    expect(plugin).toHaveAttribute("aria-pressed", "true");
    expect(mcp).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByText("실행 중인 Claude Code 세션을 다시 시작합니다")).toBeInTheDocument();

    await userEvent.click(mcp);
    expect(mcp).toHaveAttribute("aria-pressed", "true");
    expect(plugin).toHaveAttribute("aria-pressed", "false");
    expect(screen.queryByText("실행 중인 Claude Code 세션을 다시 시작합니다")).not.toBeInTheDocument();
    expect(screen.getByText(new RegExp(`${window.location.origin}/memory/mcp`))).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /직접 호출/ }));
    expect(screen.getAllByText(/Authorization: Bearer <토큰>/).length).toBe(3);
  });

  test("a card is operable from the keyboard", async () => {
    render(<StartView />);
    const mcp = screen.getByRole("button", { name: /MCP 서버/ });
    mcp.focus();
    await userEvent.keyboard("{Enter}");
    expect(mcp).toHaveAttribute("aria-pressed", "true");
  });

  test("the first step links to the new-token dialog", () => {
    render(<StartView />);
    const link = screen.getByRole("link", { name: /토큰 만들기/ });
    expect(link).toHaveAttribute("href", "/tokens?new=1");
  });

  test("the copy button copies that step's code and nothing is fetched", async () => {
    render(<StartView />);
    const code = stepsFor("plugin", window.location.origin).find((s) => s.code)!.code!;
    const list = screen.getByRole("list");
    // Without the app's Korean text catalog the Astryx label is "Copy code".
    await userEvent.click(within(list).getAllByRole("button", { name: /복사|copy/i })[0]);
    expect(writeText).toHaveBeenCalledWith(code);
    expect(fetchSpy).not.toHaveBeenCalled();
  });
});
