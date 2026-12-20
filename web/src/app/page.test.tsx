import { render, screen, within } from "@testing-library/react";
import type { ComponentType } from "react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

const state = vi.hoisted(() => ({ webgl: true, wide: true }));

// The real decoration needs WebGL, which jsdom does not have.
vi.mock("next/dynamic", () => ({
  default: () =>
    function DecorStub() {
      return <div data-testid="decor-scene" />;
    },
}));
vi.mock("@/components/landing/webgl", () => ({ canUseWebGL: () => state.webgl }));

import { SAMPLE_MEMORIES } from "@/lib/landing/samples";

import LoginPage from "./login/page";
import HomePage from "./page";

const PAGES: [string, ComponentType][] = [
  ["/", HomePage],
  ["/login", LoginPage],
];

describe.each(PAGES)("%s", (_path, Page) => {
  const fetchSpy = vi.fn();

  beforeEach(() => {
    state.webgl = true;
    state.wide = true;
    fetchSpy.mockReset();
    vi.stubGlobal("fetch", fetchSpy);
    // jsdom has no matchMedia; the scene loads only on wide screens.
    vi.stubGlobal("matchMedia", (media: string) => ({
      media,
      matches: state.wide,
      addEventListener() {},
      removeEventListener() {},
    }));
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  test("shows the product spine and the sign-in panel without calling fetch", async () => {
    render(<Page />);

    expect(screen.getAllByText("folio").length).toBeGreaterThan(0);
    expect(screen.getByText("MEMORY · FOR AGENTS")).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { level: 1, name: "에이전트가 남긴 기억을 한곳에서 읽습니다." }),
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "folio 시작하기" })).toBeInTheDocument();

    const samples = screen.getByRole("list", { name: "최근 기억 (예시)" });
    expect(within(samples).getAllByRole("listitem")).toHaveLength(4);
    expect(screen.getByText("기억 4개 · 프로젝트 4개")).toBeInTheDocument();

    expect(screen.getByRole("button", { name: "Google로 로그인" })).toBeInTheDocument();
    expect(
      screen.getByText("기억은 내 서버에만 저장됩니다. 로그인하지 않으면 어떤 기억도 보이지 않습니다."),
    ).toBeInTheDocument();
    expect(
      screen.getByText("가입은 열려 있지 않습니다. 계정이 필요하면 관리자에게 문의하세요."),
    ).toBeInTheDocument();

    // Wait until the decoration has loaded, then check nothing asked a server for data.
    expect(await screen.findByTestId("decor-scene")).toBeInTheDocument();
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  test("the sample rows are the fixed made-up examples", () => {
    render(<Page />);
    const rows = within(screen.getByRole("list", { name: "최근 기억 (예시)" })).getAllByRole("listitem");
    rows.forEach((row, i) => {
      const sample = SAMPLE_MEMORIES[i];
      expect(row).toHaveTextContent(String(i + 1).padStart(2, "0"));
      expect(row).toHaveTextContent(sample.text);
      expect(row).toHaveTextContent(`${sample.project} · ${sample.category}`);
      expect(row).toHaveTextContent(sample.when);
      expect(row.textContent).not.toMatch(/mugeon|tbnws|folio_[A-Za-z0-9]/i);
    });
    expect(new Set(SAMPLE_MEMORIES.map((m) => m.domain))).toEqual(
      new Set(["company", "personal-dev", "study", "life"]),
    );
  });

  test("the 3D decoration is loaded only after the first render", async () => {
    render(<Page />);
    expect(screen.queryByTestId("decor-scene")).not.toBeInTheDocument();
    expect(await screen.findByTestId("decor-scene")).toBeInTheDocument();
  });

  test("without WebGL it keeps a CSS sky and never loads the 3D decoration", async () => {
    state.webgl = false;
    const { container } = render(<Page />);
    await vi.waitFor(() => expect(container.querySelectorAll(".star").length).toBeGreaterThan(0));
    expect(screen.queryByTestId("decor-scene")).not.toBeInTheDocument();
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  test("on a narrow screen the sky is never loaded", async () => {
    state.wide = false;
    const { container } = render(<Page />);
    // Give the idle callback / timer a chance to run.
    await new Promise((resolve) => setTimeout(resolve, 300));
    expect(screen.queryByTestId("decor-scene")).not.toBeInTheDocument();
    expect(container.querySelectorAll(".star")).toHaveLength(0);
    expect(screen.getByRole("button", { name: "Google로 로그인" })).toBeInTheDocument();
  });
});
