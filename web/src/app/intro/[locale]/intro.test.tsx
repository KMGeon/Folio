import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import { LandingPage } from "@/components/landing/landing-page";
import { SignInScreen } from "@/components/landing/sign-in-screen";
import type { Locale } from "@/lib/i18n/locale";
import { LocaleProvider } from "@/lib/i18n/locale-context";

const HANGUL = /[가-힣]/;
const fetchSpy = vi.fn();
const reload = vi.fn();

/** Whether the visitor asked for less motion. */
let calm = false;

const show = (locale: Locale, page: ReactNode) =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <LocaleProvider locale={locale}>{page}</LocaleProvider>
    </QueryClientProvider>,
  );

beforeEach(() => {
  // jsdom cannot draw: the scenes stay blank here.
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
  fetchSpy.mockReset();
  fetchSpy.mockImplementation(async () => Response.json({ google: false, password: true, setup_required: false }));
  vi.stubGlobal("fetch", fetchSpy);
  calm = false;
  vi.stubGlobal("matchMedia", () => Object.assign(new EventTarget(), { matches: calm }));
  vi.stubGlobal("location", { origin: "https://folio.test", search: "", assign: vi.fn(), reload });
});
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  reload.mockReset();
  document.cookie = "folio_locale=; max-age=0; path=/";
});

describe("the landing page", () => {
  test.each([
    ["en", "Agents forget. Memory grows.", "Sign in"],
    ["ko", "에이전트는 잊어도 기억은 자랍니다", "로그인"],
  ] as const)("%s: opens with its headline, leads to sign-in, and asks the server nothing", (locale, headline, signIn) => {
    show(locale, <LandingPage locale={locale} />);
    expect(screen.getByRole("heading", { level: 1, name: headline })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: signIn })).toHaveAttribute("href", "/login");
    expect(document.documentElement.lang).toBe(locale);
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  test("the English page has no Korean left but the button that switches to it", () => {
    const { container } = show("en", <LandingPage locale="en" />);
    screen.getByRole("button", { name: "한국어" }).remove();
    expect(container.innerHTML).not.toMatch(HANGUL);
  });

  test("the benchmark says plainly who came first", () => {
    show("en", <LandingPage locale="en" />);
    expect(screen.getByText(/Hindsight was the most accurate/)).toBeInTheDocument();
    for (const score of ["88.4%", "82.7%", "61.0%"]) expect(screen.getByText(score)).toBeInTheDocument();
  });

  test.each([
    ["en", "한국어", "ko"],
    ["ko", "English", "en"],
  ] as const)("%s: the language button keeps the other language and asks for the page again", async (locale, name, next) => {
    show(locale, <LandingPage locale={locale} />);
    await userEvent.click(screen.getByRole("button", { name }));
    expect(document.cookie).toContain(`folio_locale=${next}`);
    expect(reload).toHaveBeenCalledOnce();
  });
});

describe("the memory paths", () => {
  const board = () => {
    const { container } = show("en", <LandingPage locale="en" />);
    const section = container.querySelector<HTMLElement>("#paths")!;
    const card = (name: RegExp) => within(section).getByRole("button", { name });
    const lit = () => [...section.querySelectorAll("[data-lit=true]")].map((el) => el.textContent?.trim());
    return { section, card, lit };
  };

  test("a memory lights the agents that used it", () => {
    const { section, card, lit } = board();
    fireEvent.click(card(/^Payment timeout/));
    expect(lit()).toEqual(["Payment timeoutSet it to 30 seconds", "Claude Code 2"]);
    expect(section).toHaveTextContent("Payments keep dropping");
  });

  test("an agent lights every memory it used, and is the one that answers", () => {
    const { section, card, lit } = board();
    fireEvent.click(card(/^MCP agents/));
    expect(lit()).toEqual(["ToneShort answers in plain English", "MCP agents 1"]);
    expect(section.querySelector("[aria-live]")).toHaveTextContent("MCP agentsGot it: short and plain.");
    fireEvent.click(card(/^Codex/));
    expect(lit()).toHaveLength(4);
    expect(card(/^Codex/)).toHaveAttribute("aria-pressed", "true");
  });

  test("goes through the memories by itself, silently, until the visitor picks one", () => {
    vi.useFakeTimers();
    const { section, card, lit } = board();
    const live = section.querySelector("[aria-live]");
    act(() => vi.advanceTimersByTime(4600));
    expect(lit()[0]).toMatch(/^Payment timeout/);
    expect(live).toHaveAttribute("aria-live", "off");
    fireEvent.click(card(/^Typeface/));
    act(() => vi.advanceTimersByTime(20_000));
    expect(lit()[0]).toMatch(/^Typeface/);
    expect(live).toHaveAttribute("aria-live", "polite");
  });

  test("stands still for visitors who asked for less motion", () => {
    vi.useFakeTimers();
    calm = true;
    const { lit } = board();
    act(() => vi.advanceTimersByTime(20_000));
    expect(lit()[0]).toMatch(/^Deploy steps/);
  });
});

test("the tree library: a floor picked by its words stays lit", () => {
  vi.useFakeTimers();
  show("ko", <LandingPage locale="ko" />);
  const shelves = screen.getByRole("button", { name: /^서가/ });
  fireEvent.click(shelves);
  act(() => vi.advanceTimersByTime(20_000));
  expect(shelves).toHaveAttribute("aria-pressed", "true");
  expect(screen.getByRole("button", { name: /^대출 창구/ })).toHaveAttribute("aria-pressed", "false");
});

describe("the sign-in screen", () => {
  test("only asks how to sign in, and says it in Korean", async () => {
    show("ko", <SignInScreen locale="ko" />);
    expect(await screen.findByLabelText("아이디")).toBeInTheDocument();
    expect(screen.getByText("가입은 열려 있지 않습니다. 계정이 필요하면 관리자에게 문의하세요.")).toBeInTheDocument();
    expect(fetchSpy.mock.calls.map(([path]) => path)).toEqual(["/api/auth/methods"]);
  });

  test("English: the server's Korean refusal becomes English", async () => {
    const { container } = show("en", <SignInScreen locale="en" />);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Username"), "alice");
    await user.type(screen.getByLabelText("Password"), "wrong password");
    fetchSpy.mockResolvedValueOnce(Response.json({ detail: "아이디나 비밀번호가 맞지 않습니다" }, { status: 401 }));
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("That username or password is not right");
    screen.getByRole("button", { name: "한국어" }).remove();
    expect(container.innerHTML).not.toMatch(HANGUL);
  });

  test("English: a server that does not answer is said in English too", async () => {
    fetchSpy.mockRejectedValue(new TypeError("network"));
    show("en", <SignInScreen locale="en" />);
    expect(await screen.findByText("The server did not answer. Try again in a moment")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });
});
