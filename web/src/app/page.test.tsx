import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render as mount, screen, within } from "@testing-library/react";
import type { ComponentType, ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import { FEED_MEMORIES } from "@/lib/landing/samples";

import LoginPage from "./login/page";
import HomePage from "./page";

const render = (page: ReactNode) => mount(<QueryClientProvider client={new QueryClient()}>{page}</QueryClientProvider>);

const PAGES: [string, ComponentType][] = [
  ["/", HomePage],
  ["/login", LoginPage],
];

describe.each(PAGES)("%s", (_path, Page) => {
  const fetchSpy = vi.fn();

  beforeEach(() => {
    fetchSpy.mockReset();
    fetchSpy.mockImplementation(async () => Response.json({ google: true, password: false, setup_required: false }));
    vi.stubGlobal("fetch", fetchSpy);
    // jsdom has no matchMedia. Every query matches, so less motion is asked for:
    // the feed shows its still list and the auto tour stays off.
    vi.stubGlobal("matchMedia", (media: string) => ({
      media,
      matches: true,
      addEventListener() {},
      removeEventListener() {},
    }));
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  test("shows the story's opening and the sign-in, asking only how to sign in", async () => {
    render(<Page />);

    expect(screen.getAllByText("folio").length).toBeGreaterThan(0);
    expect(screen.getByText("MEMORY · FOR AGENTS")).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { level: 1, name: "에이전트가 남긴 기억을 한곳에서 읽습니다." }),
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "folio 시작하기" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "로그인" })).toHaveAttribute("href", "#sign-in");

    expect(await screen.findByRole("button", { name: "Google로 로그인" })).toBeInTheDocument();
    expect(
      screen.getByText("기억은 내 서버에만 저장됩니다. 로그인하지 않으면 어떤 기억도 보이지 않습니다."),
    ).toBeInTheDocument();
    expect(
      screen.getByText("가입은 열려 있지 않습니다. 계정이 필요하면 관리자에게 문의하세요."),
    ).toBeInTheDocument();
    expect(fetchSpy.mock.calls.map(([path]) => path)).toEqual(["/api/auth/methods"]);
  });

  test("the live feed only ever shows the made-up examples", () => {
    render(<Page />);
    const rows = within(screen.getByRole("list", { name: "실시간 기억 (예시)" })).getAllByRole("listitem");
    expect(rows).toHaveLength(5);
    rows.forEach((row, i) => {
      expect(row).toHaveTextContent(FEED_MEMORIES[i].text);
      expect(row.textContent).not.toMatch(/mugeon|tbnws|folio_[A-Za-z0-9]/i);
    });
  });

  test("with less motion there is no auto tour", () => {
    render(<Page />);
    expect(screen.queryByRole("button", { name: /자동/ })).not.toBeInTheDocument();
  });
});
