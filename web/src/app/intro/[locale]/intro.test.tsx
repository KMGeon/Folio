import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import { LandingPage } from "@/components/landing/landing-page";
import { SignInScreen } from "@/components/landing/sign-in-screen";
import { landingText } from "@/lib/i18n/landing";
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

  test.each([
    ["en", "Click anywhere to drop an acorn", "Memories kept (example)"],
    ["ko", "화면을 눌러 도토리를 떨어뜨려 보세요", "보관한 기억 (예시)"],
  ] as const)("%s: the forest opens without a hint or counter", (locale, hint, counter) => {
    show(locale, <LandingPage locale={locale} />);
    expect(screen.queryByText(hint)).not.toBeInTheDocument();
    expect(screen.queryByText(counter)).not.toBeInTheDocument();
  });

  test("the English page has no Korean left but the button that switches to it", () => {
    const { container } = show("en", <LandingPage locale="en" />);
    // One in the header, one in the phone menu.
    for (const button of screen.getAllByRole("button", { name: "한국어", hidden: true })) button.remove();
    expect(container.innerHTML).not.toMatch(HANGUL);
  });

  test("each letter in the inbox comes with the face of the agent that wrote it", () => {
    const { container } = show("en", <LandingPage locale="en" />);
    const faces = [...container.querySelectorAll("#inbox [data-face]")].map((face) => face.getAttribute("data-face"));
    expect(faces).toEqual(["Claude Code", "Hermes", "Muse"]);
    expect(screen.getByText(landingText("en").inbox.approval)).toBeInTheDocument();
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

describe("installing", () => {
  test("a command is copied whole, and a refusal is said", async () => {
    const user = userEvent.setup();
    show("en", <LandingPage locale="en" />);
    const copy = screen.getByRole("button", { name: "Copy: Connect Claude Code" });
    await user.click(copy);
    expect(copy).toHaveTextContent("Copied");
    expect(await navigator.clipboard.readText()).toBe(screen.getByRole("region", { name: "Connect Claude Code" }).textContent);
    vi.spyOn(navigator.clipboard, "writeText").mockRejectedValue(new Error("refused"));
    await user.click(copy);
    expect(copy).toHaveTextContent("Could not copy");
  });

  test("a phone hands the quickstart to its share sheet, or copies the address without one", async () => {
    const user = userEvent.setup();
    show("en", <LandingPage locale="en" />);
    const send = screen.getByRole("button", { name: "Send to my computer" });
    await user.click(send);
    expect(await navigator.clipboard.readText()).toBe("https://folio.test/docs/quickstart");
    expect(screen.getByText("Link copied. Open it on your computer.")).toBeInTheDocument();
    const share = vi.fn(async () => {});
    vi.stubGlobal("navigator", Object.assign(Object.create(navigator), { share }));
    await user.click(send);
    expect(share).toHaveBeenCalledWith({ title: "folio", url: "https://folio.test/docs/quickstart" });
  });
});

describe("the memory network", () => {
  const board = () => {
    const { container } = show("en", <LandingPage locale="en" />);
    const section = container.querySelector<HTMLElement>("#paths")!;
    const press = (name: string | RegExp) => fireEvent.click(within(section).getByRole("button", { name }));
    const lit = () => [...section.querySelectorAll("[data-room][data-lit=true]")].map((el) => el.textContent);
    const story = () => section.querySelector("[aria-live]")!;
    return { section, press, lit, story };
  };

  test("picking a memory lights the path and announces it without a conversation panel", () => {
    const { section, press, lit, story } = board();
    press("Payment timeout");
    expect(section).not.toHaveTextContent("Set it to 30 seconds");
    expect(section).not.toHaveTextContent("Payments keep dropping");
    expect(within(section).queryByRole("button", { name: /^(Previous|Next) memory$/ })).toBeNull();
    expect(story()).toHaveClass("sr-only");
    expect(story()).toHaveTextContent("Codex shared Payment timeout with Claude Code.");
    expect(lit()).toEqual(["Claude Code", "Codex"]);
    expect(section).toHaveTextContent("2.4×");
  });

  test("an agent's room goes through the memories it left", () => {
    const { press, story } = board();
    const seen = [1, 2, 3].map(() => {
      press("Memories left by Codex");
      return story().textContent;
    });
    expect(new Set(seen).size).toBe(3);
    for (const words of seen) expect(words).toMatch(/^Codex shared /);
  });

  test("zooming in selects a memory and Escape restores the full network", () => {
    const { section, press, story } = board();
    press("Zoom in");
    expect(section).toHaveTextContent("1.6×");
    fireEvent.keyDown(section, { key: "Escape" });
    expect(section).toHaveTextContent("1×");
    expect(story()).toHaveAttribute("aria-live", "off");
  });

  test("goes through the memories by itself, silently, until the visitor picks one", () => {
    vi.useFakeTimers();
    const { press, story } = board();
    const first = story().textContent;
    act(() => vi.advanceTimersByTime(3300));
    expect(story().textContent).toBe(first);
    act(() => vi.advanceTimersByTime(50));
    expect(story().textContent).not.toBe(first);
    expect(story()).toHaveAttribute("aria-live", "off");
    press("Typeface");
    act(() => vi.advanceTimersByTime(20_000));
    expect(story()).toHaveTextContent("Typeface");
    expect(story()).toHaveAttribute("aria-live", "polite");
  });

  test("stands still for visitors who asked for less motion", () => {
    vi.useFakeTimers();
    calm = true;
    const { story } = board();
    act(() => vi.advanceTimersByTime(20_000));
    expect(story()).toHaveTextContent("Talk date");
  });

  test("the four illustrated topics cover all twelve memories and stop automatic turns", () => {
    vi.useFakeTimers();
    const { section, press, story } = board();
    const seen = new Set<string>();
    for (const topic of ["Code", "Schedule", "Docs", "Design"]) {
      const label = "Memories about " + topic;
      const button = within(section).getByRole("button", { name: label });
      expect(button.querySelector("svg")).not.toBeNull();
      for (let i = 0; i < 5; i++) {
        press(label);
        expect(button).toHaveAttribute("aria-pressed", "true");
        seen.add(story().textContent!);
      }
    }
    expect(seen.size).toBe(12);
    const last = story().textContent;
    act(() => vi.advanceTimersByTime(10_000));
    expect(story().textContent).toBe(last);
    press("Show all");
    expect(story()).toHaveAttribute("aria-live", "off");
  });

  test("both languages have words for the same memories", () => {
    expect(landingText("en").paths.memories).toHaveLength(12);
    expect(landingText("ko").paths.memories).toHaveLength(12);
  });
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
