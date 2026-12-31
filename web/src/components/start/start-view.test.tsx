import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

const address = vi.hoisted(() => ({ search: "" }));
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams(address.search) }));

import { StartView } from "./start-view";

const writeText = vi.fn();
const fetchSpy = vi.fn();

beforeEach(() => {
  address.search = "";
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
  test("shows the Claude Code steps first; a card changes the tabs and the steps", async () => {
    render(<StartView />);
    const plugin = screen.getByRole("button", { name: /에이전트 플러그인/ });
    const code = screen.getByRole("button", { name: /SDK · API/ });
    expect(plugin).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("radio", { name: "Claude Code" })).toBeChecked();
    expect(screen.getByRole("list", { name: "Claude Code 설치 순서" })).toBeInTheDocument();

    await userEvent.click(code);
    expect(code).toHaveAttribute("aria-pressed", "true");
    expect(plugin).toHaveAttribute("aria-pressed", "false");
    expect(screen.queryByRole("radio", { name: "Claude Code" })).not.toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Python" })).toBeChecked();
    expect(screen.getByRole("list", { name: "Python 설치 순서" })).toBeInTheDocument();
  });

  test.each([
    ["tool=antigravity", "Antigravity"],
    ["tool=hermes", "Hermes"],
    ["tool=nothing", "Claude Code"],
  ])("?%s opens on %s", (search, label) => {
    address.search = search;
    render(<StartView />);
    expect(screen.getByRole("radio", { name: label })).toBeChecked();
    expect(screen.getByRole("list", { name: `${label} 설치 순서` })).toBeInTheDocument();
  });

  test("a tab changes the steps, and picking the same card again keeps the tab", async () => {
    render(<StartView />);
    const code = screen.getByRole("button", { name: /SDK · API/ });
    await userEvent.click(code);
    await userEvent.click(screen.getByRole("radio", { name: "cURL" }));
    expect(screen.getByRole("list", { name: "cURL 설치 순서" })).toBeInTheDocument();

    await userEvent.click(code);
    expect(screen.getByRole("radio", { name: "cURL" })).toBeChecked();
  });

  test("a card is operable from the keyboard", async () => {
    render(<StartView />);
    const mcp = screen.getByRole("button", { name: /MCP/ });
    mcp.focus();
    await userEvent.keyboard("{Enter}");
    expect(mcp).toHaveAttribute("aria-pressed", "true");
  });

  test("the first step links to the new-token dialog", () => {
    render(<StartView />);
    expect(screen.getByRole("link", { name: /토큰 만들기/ })).toHaveAttribute("href", "/tokens?new=1");
  });

  test("links to the selected guide and shows the Hermes setup for this site", async () => {
    render(<StartView />);
    expect(screen.getByRole("link", { name: "Claude Code 상세 안내" })).toHaveAttribute("href", "/docs/claude-code");
    await userEvent.click(screen.getByRole("radio", { name: "Codex" }));
    expect(screen.getByRole("link", { name: "Codex 상세 안내" })).toHaveAttribute("href", "/docs/codex");
    await userEvent.click(screen.getByRole("button", { name: /MCP/ }));
    await userEvent.click(screen.getByRole("radio", { name: "Hermes" }));
    expect(screen.getByRole("link", { name: "Hermes 상세 안내" })).toHaveAttribute("href", "/docs/hermes");
    const steps = screen.getByRole("list", { name: "Hermes 설치 순서" });
    expect(steps).toHaveTextContent(`FOLIO_BASE_URL=${window.location.origin}`);
    expect(steps).toHaveTextContent("hermes mcp test folio");
  });

  test("the copy button copies that step's code and nothing is fetched", async () => {
    render(<StartView />);
    const list = screen.getByRole("list", { name: "Claude Code 설치 순서" });
    // Without the app's Korean text catalog the Astryx label is "Copy code".
    await userEvent.click(within(list).getAllByRole("button", { name: /복사|copy/i })[0]);
    expect(writeText).toHaveBeenCalledWith(
      "claude plugin marketplace add KMGeon/Folio\nclaude plugin install folio-memory@folio-memory",
    );
    expect(fetchSpy).not.toHaveBeenCalled();
  });
});
