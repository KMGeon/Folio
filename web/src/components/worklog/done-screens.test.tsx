import { QueryClient, QueryClientProvider, focusManager } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StrictMode, type ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import type { WorkEntry, WorklogDay, WorklogWeek } from "@/lib/api/memory";
import { dayText } from "@/lib/worklog-text";

// The address is the browser's own; Next.js follows `pushState` and `replaceState` the same way.
vi.mock("next/navigation", async () => {
  const { useSyncExternalStore } = await import("react");
  const listen = (changed: () => void) => {
    window.addEventListener("popstate", changed);
    return () => window.removeEventListener("popstate", changed);
  };
  function useSearchParams() {
    return new URLSearchParams(useSyncExternalStore(listen, () => window.location.search));
  }
  return { useSearchParams, usePathname: () => "/done" };
});

import { DoneView } from "./done-view";

const DAY = "/memory/api/memory/worklog";
const WEEK = `${DAY}/week`;
const MAKE = `${DAY}/generate`;

const KST = (time: string, day = "2026-12-31") => `${day}T${time}:00+09:00`;

const entry = (key: string, over: Partial<WorkEntry> = {}): WorkEntry => ({
  key, profile: "personal", title: `한 일 ${key}`, detail: "", repo: "folio", sources: [], start: KST("09:10"), end: KST("10:30"), minutes: 80,
  blocks: [{ start: KST("09:10"), end: KST("10:30") }], outputs: [], is_done: true, steps: [], notes: [], ...over,
});

const state = (over: Partial<WorklogDay["state"]> = {}): WorklogDay["state"] => ({
  making: false, failed: false, is_due: false, unread: 0, conversations: 3, generated_at: KST("13:15"), ...over,
});

const NOT_MADE = { summary: [], minutes: 0, entries: [], state: state({ generated_at: null, unread: 3 }) };

/** Today unless told otherwise: Thursday 2026-12-31. */
const day = (over: Partial<WorklogDay> = {}): WorklogDay => ({
  day: "2026-12-31", today: "2026-12-31", timezone: "Asia/Seoul", starts_at: KST("04:00", over.day), ends_at: KST("04:00", "2027-01-01"), state: state(),
  summary: ["드림을 고치고 새 서버를 냈다"], minutes: 80, entries: [entry("a")], todos: [], decisions: [], colors: ["folio"], ...over,
});
const past = (over: Partial<WorklogDay> = {}) => day({ day: "2026-12-30", ...over });

const week = (over: Partial<WorklogWeek> = {}): WorklogWeek => ({
  week: "2026-12-28", today: "2026-12-31", timezone: "Asia/Seoul", making: false, summary: ["서버를 두 번 냈다"], minutes: 200, count: 3,
  days: [], projects: [], todos: [], decisions: [], colors: ["folio"], ...over,
});

type Call = { method: string; path: string; query: Record<string, string> };
let calls: Call[] = [];
const fetchMock = vi.fn<typeof fetch>();
const made = () => calls.filter((c) => c.method === "POST");

/** `answer` gives the body for a call, or a Response of its own. */
function serve(answer: (call: Call) => unknown) {
  fetchMock.mockImplementation(async (input, init) => {
    const url = new URL(String(input), "https://folio.test");
    const call = { method: init?.method ?? "GET", path: url.pathname, query: Object.fromEntries(url.searchParams) };
    calls.push(call);
    const body = await answer(call);
    return body instanceof Response ? body : new Response(JSON.stringify(body), { status: 200 });
  });
}

function show(search = "", wrap: (ui: ReactNode) => ReactNode = (ui) => ui) {
  window.history.replaceState(null, "", `/done${search}`);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const tree = (key: string) => wrap(<QueryClientProvider client={client}><DoneView key={key} /></QueryClientProvider>);
  const shown = render(tree("first"));
  return { ...shown, again: () => shown.rerender(tree("second")) };
}

const row = (name: RegExp, timeout?: number) => screen.findByRole("button", { name }, { timeout });
/** The names of the hours over the bars. */
const hours = (at: HTMLElement) => at.querySelector("[aria-hidden] .tabular-nums")?.textContent;
const text = (e: Element) => (e.textContent ?? "").replace(/\s+/g, " ").trim();

beforeEach(() => {
  calls = [];
  vi.stubGlobal("fetch", fetchMock);
  for (const how of ["pushState", "replaceState"] as const) {
    const real = History.prototype[how];
    vi.spyOn(window.history, how).mockImplementation((...args) => {
      real.apply(window.history, args);
      act(() => void window.dispatchEvent(new PopStateEvent("popstate")));
    });
  }
});

afterEach(() => {
  focusManager.setFocused(undefined);
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("making a day", () => {
  test("a day not made yet has a button: pressed, it asks once, says it is at work, and then shows the table", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let isMaking = false;
    let isMade = false;
    serve(({ method }) => {
      if (method === "POST") isMaking = true;
      return isMade ? past() : past({ ...NOT_MADE, state: state({ generated_at: null, unread: 3, making: isMaking }) });
    });
    show("?day=2026-12-30");

    expect(await screen.findByText("아직 정리하지 않았습니다")).toBeInTheDocument();
    expect(made()).toEqual([]); // a past day waits for a person
    await userEvent.setup({ advanceTimers: vi.advanceTimersByTime }).click(screen.getByRole("button", { name: "이 날 정리하기" }));
    expect(await screen.findByRole("status")).toHaveTextContent("대화를 읽고 정리하는 중입니다");
    expect(screen.queryByRole("button", { name: "이 날 정리하기" })).not.toBeInTheDocument();
    expect(made()).toEqual([{ method: "POST", path: MAKE, query: { day: "2026-12-30" } }]);

    isMade = true;
    await act(() => vi.advanceTimersByTimeAsync(3000));
    expect(await row(/한 일 a/)).toBeInTheDocument();
    expect(screen.queryByRole("status", { name: "" })?.textContent ?? "").not.toContain("정리하는 중");
    expect(made()).toHaveLength(1);
  });

  test("it asks again every 3 seconds while the day is made, and rests while the tab is hidden", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    serve(() => day({ state: state({ making: true }) }));
    show();
    await row(/한 일 a/); // the table it had stays
    expect(screen.getByText("대화를 읽고 정리하는 중입니다")).toBeInTheDocument();
    expect(calls).toHaveLength(1);
    await act(() => vi.advanceTimersByTimeAsync(3000));
    expect(calls).toHaveLength(2);
    act(() => focusManager.setFocused(false));
    await act(() => vi.advanceTimersByTimeAsync(9000));
    expect(calls).toHaveLength(2);
  });

  test("today is made by itself when it is due, once, however often the screen is drawn", async () => {
    let answerPost = () => {};
    const waits = new Promise<void>((done) => (answerPost = done));
    serve(async ({ method }) => {
      if (method === "GET") return day({ state: state({ is_due: true, unread: 2 }) });
      await waits;
      return day({ state: state({ making: true, unread: 2 }) });
    });
    const { again } = show("", (ui) => <StrictMode>{ui}</StrictMode>);
    await waitFor(() => expect(made()).toHaveLength(1));
    // The app draws the screen anew when it learns the server's time zone.
    again();
    await row(/한 일 a/);
    answerPost();
    expect(await screen.findByText("대화를 읽고 정리하는 중입니다")).toBeInTheDocument();
    expect(made()).toEqual([{ method: "POST", path: MAKE, query: { day: "2026-12-31" } }]);
  });

  test("the server refusing it is not asked twice, and its words are shown", async () => {
    const detail = "정리용 AI가 설정되지 않았습니다. 관리자가 설정 화면에서 회사와 모델을 골라야 합니다";
    serve(({ method, query }) => {
      if (method === "POST") return new Response(JSON.stringify({ detail }), { status: 503 });
      return query.day === "2026-12-30" ? past(NOT_MADE) : day({ ...NOT_MADE, state: state({ generated_at: null, unread: 3, is_due: true }) });
    });
    show();
    expect(await screen.findByRole("alert")).toHaveTextContent(detail);
    expect(made()).toHaveLength(1);
    // A person may still try.
    await userEvent.click(screen.getByRole("button", { name: "이 날 정리하기" }));
    await waitFor(() => expect(made()).toHaveLength(2));
    // The words were about that day only.
    await userEvent.click(screen.getByRole("button", { name: "전날" }));
    await waitFor(() => expect(screen.queryByRole("alert")).not.toBeInTheDocument());
    // Coming back to it does not ask again: the server still calls it due.
    await userEvent.click(screen.getByRole("button", { name: "다음 날" }));
    expect(await screen.findByRole("heading", { level: 1, name: "12월 31일 목요일" })).toBeInTheDocument();
    await screen.findByRole("button", { name: "이 날 정리하기" });
    expect(made()).toHaveLength(2);
  });

  test("a past day, a failed one and one with nothing new are left alone", async () => {
    for (const answer of [past(NOT_MADE), day({ state: state({ failed: true, unread: 2 }) }), day()]) {
      serve(() => answer);
      const { unmount } = show(`?day=${answer.day}`);
      await waitFor(() => expect(screen.queryByText("불러오는 중입니다")).not.toBeInTheDocument());
      expect(made()).toEqual([]);
      unmount();
    }
  });

  test("a failed day says so and can be made again; new talk since then can be added", async () => {
    serve(() => day({ state: state({ failed: true, unread: 2 }) }));
    const { unmount } = show();
    expect(await screen.findByText("정리하지 못했습니다")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "다시 정리하기" }));
    await waitFor(() => expect(made()).toHaveLength(1));
    unmount();

    serve(() => day({ state: state({ unread: 2 }) }));
    show();
    await userEvent.click(await screen.findByRole("button", { name: "새 대화 2개도 정리하기" }));
    await waitFor(() => expect(made()).toHaveLength(2));
  });

  test("a day without talk, and one whose talk held no work, are not days still to be made", async () => {
    serve(() => past({ ...NOT_MADE, state: state({ generated_at: null, conversations: 0 }) }));
    const { unmount } = show("?day=2026-12-30");
    expect(await screen.findByText("이 날은 대화가 없습니다")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /정리하기/ })).not.toBeInTheDocument();
    unmount();

    serve(() => past({ ...NOT_MADE, state: state() }));
    show("?day=2026-12-30");
    expect(await screen.findByText("한 일로 적을 만한 대화가 없었습니다")).toBeInTheDocument();
    expect(screen.queryByText("아직 정리하지 않았습니다")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /정리하기/ })).not.toBeInTheDocument();
  });

  test("the picked profile goes with every question", async () => {
    serve(({ path }) => (path === WEEK ? week() : past(NOT_MADE)));
    show("?day=2026-12-30&profile=work");
    await userEvent.click(await screen.findByRole("button", { name: "이 날 정리하기" }));
    await waitFor(() => expect(made()).toHaveLength(1));
    await userEvent.click(screen.getByRole("radio", { name: "주" }));
    await screen.findByText("서버를 두 번 냈다");
    expect(calls.map((c) => [c.path, c.query])).toEqual([DAY, MAKE, WEEK].map((path) => [path, { day: "2026-12-30", profile: "work" }]));
  });
});

describe("a screen left open past four in the morning", () => {
  const TOMORROW = { today: "2027-01-01" };

  test("a day asked for by hand is held in the address, so it stays on show while it is made", async () => {
    let turned = false;
    serve(({ method, query }) => {
      if (method === "POST") turned = true;
      if (!turned) return day(NOT_MADE);
      if (!query.day) return day({ ...NOT_MADE, ...TOMORROW, day: "2027-01-01" });
      return day({ ...TOMORROW, ...(method === "POST" ? { ...NOT_MADE, state: state({ making: true, generated_at: null }) } : {}) });
    });
    show("?open=a");
    await userEvent.click(await screen.findByRole("button", { name: "이 날 정리하기" }));
    expect(window.location.search).toBe("?day=2026-12-31&open=a");
    expect(await screen.findByText("대화를 읽고 정리하는 중입니다")).toBeInTheDocument();
    expect(await row(/한 일 a/, 5000)).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: /12월 31일 목요일$/ })).toBeInTheDocument();
    // It is yesterday by now.
    expect(screen.getByRole("button", { name: "다음 날" })).toBeEnabled();
    expect(made()).toHaveLength(1);
  }, 10_000);

  test("an answer read before the day was asked for does not end the making", async () => {
    let [answerGet, gets] = [() => {}, 0];
    const late = new Promise<void>((done) => (answerGet = done));
    serve(async ({ method, query }) => {
      if (method === "POST") return day({ ...NOT_MADE, state: state({ making: true, generated_at: null }) });
      if (query.day && gets++ === 0) await late;
      return day(NOT_MADE);
    });
    show();
    await userEvent.click(await screen.findByRole("button", { name: "이 날 정리하기" }));
    expect(await screen.findByText("대화를 읽고 정리하는 중입니다")).toBeInTheDocument();
    await act(async () => {
      answerGet();
      await new Promise((done) => setTimeout(done, 50));
    });
    expect(screen.getByText("대화를 읽고 정리하는 중입니다")).toBeInTheDocument();
  });

  test("the title is of the day on show, not of the new today", async () => {
    serve(({ method }) => (method === "POST" ? day({ ...TOMORROW, state: state({ making: true }) }) : day({ state: state({ is_due: true }) })));
    show();
    await screen.findByText("대화를 읽고 정리하는 중입니다");
    expect(screen.getByRole("heading", { level: 1, name: /12월 31일 목요일$/ })).toBeInTheDocument();
  });

  test.each([
    ["", 2],
    ["?view=week", 2],
    ["?day=2026-12-31", 1],
  ])("coming back to the browser tab reads today anew, and only today: %s", async (search, times) => {
    serve(({ path }) => (path === WEEK ? week() : day()));
    show(search);
    await screen.findByText(search.includes("week") ? /서버를 두 번 냈다/ : /새 서버를 냈다/);
    await act(async () => {
      focusManager.setFocused(false);
      focusManager.setFocused(true);
      await new Promise((done) => setTimeout(done, 50));
    });
    expect(calls).toHaveLength(times);
  });

  test("the new today is on show, and made, once the tab is back", async () => {
    let turned = false;
    serve(({ method }) => {
      if (!turned) return day();
      const over = { ...TOMORROW, day: "2027-01-01", summary: ["새해 첫 일을 했다"] };
      return day({ ...over, state: state({ is_due: method === "GET", making: method === "POST" }) });
    });
    show();
    await row(/한 일 a/);
    turned = true;
    await act(async () => {
      focusManager.setFocused(false);
      focusManager.setFocused(true);
    });
    expect(await screen.findByRole("heading", { level: 1, name: /1월 1일 금요일$/ })).toBeInTheDocument();
    await waitFor(() => expect(made().map((c) => c.query)).toEqual([{ day: "2027-01-01" }]));
  });

  test("the hours end with the day", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: new Date("2027-01-01T05:30:00+09:00") });
    serve(() => day());
    const { container } = show();
    await row(/한 일 a/);
    expect(hours(container)).toBe("08시10시");
  });
});

describe("the hours over the bars", () => {
  test("are two apart up to sixteen hours, and four apart in a longer day", async () => {
    serve(() => past({ entries: [entry("a", { blocks: [{ start: KST("14:20", "2026-12-30"), end: KST("15:35", "2026-12-30") }, { start: KST("00:40"), end: KST("03:42") }], start: KST("14:20", "2026-12-30"), end: KST("03:42") })] }));
    const { container, unmount } = show("?day=2026-12-30");
    await row(/한 일 a/);
    expect(hours(container)).toBe("14시16시18시20시22시24시02시");
    unmount();

    serve(() => past({ entries: [entry("a", { start: KST("07:40", "2026-12-30"), end: KST("23:10", "2026-12-30") })] }));
    const longer = show("?day=2026-12-30");
    await row(/한 일 a/);
    expect(hours(longer.container)).toBe("04시08시12시16시20시");
  });
});

describe("turning the days", () => {
  test("the button keeps the keyboard while the next day is read", async () => {
    let answer = () => {};
    serve(async ({ query }) => {
      if (query.day === "2026-12-30") await new Promise<void>((done) => (answer = done));
      return day({ day: query.day ?? "2026-12-31" });
    });
    show("?day=2026-12-29");
    await row(/한 일 a/);
    const next = screen.getByRole("button", { name: "다음 날" });
    await userEvent.click(next);
    expect(await screen.findByText("불러오는 중입니다")).toBeInTheDocument();
    expect(next).toBeEnabled();
    expect(next).toHaveFocus();
    await act(async () => answer());
    await row(/한 일 a/);
    expect(next).toHaveFocus();
  });
});

describe("the day as text", () => {
  test("a browser without a clipboard gets the words in a box, selected", async () => {
    vi.stubGlobal("navigator", Object.create(navigator, { clipboard: { value: undefined } }));
    serve(() => day());
    show();
    const copy = await screen.findByRole("button", { name: "글로 복사" });
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    for (let time = 0; time < 2; time++) {
      await userEvent.click(copy);
      const box = await screen.findByRole<HTMLTextAreaElement>("textbox", { name: "복사할 글" });
      expect(box).toHaveValue(dayText(day()));
      expect(box).toHaveAttribute("readonly");
      await waitFor(() => expect(box).toHaveFocus());
      expect([box.selectionStart, box.selectionEnd]).toEqual([0, box.value.length]);
    }
  });
});

describe("the line over the table", () => {
  test("the time worked, how much was done and left open, and how far the day goes", async () => {
    serve(() => day({ minutes: 80, entries: [entry("a", { start: KST("14:20"), end: KST("15:40") }), entry("b", { start: KST("14:30"), end: KST("14:40"), is_done: false }), entry("c", { start: KST("15:00") })] }));
    const { unmount } = show();
    expect(await screen.findByText("활동 1시간 20분 · 한 일 3개 · 안 끝난 일 1개 · 14:20 전에는 기록 없음 · 13:15까지")).toBeInTheDocument();
    unmount();

    // Six hours after the day begins is still early, and a finished day needs no "until".
    serve(() => past({ minutes: 60, entries: [entry("a", { start: KST("10:00", "2026-12-30") })] }));
    show("?day=2026-12-30");
    expect(await screen.findByText("활동 1시간 · 한 일 1개")).toBeInTheDocument();
  });

  test("times are told in the zone of the answer, not the browser's", async () => {
    serve(() => day({ timezone: "America/New_York", starts_at: "2026-12-31T04:00:00-05:00", ends_at: "2027-01-01T04:00:00-05:00", state: state({ generated_at: "2026-12-31T20:00:00Z" }), entries: [entry("a", { start: "2026-12-31T19:10:00Z", end: "2026-12-31T19:40:00Z" })] }));
    show();
    expect(await row(/^14:10–14:40/)).toBeInTheDocument();
    expect(screen.getByText(/14:10 전에는 기록 없음 · 15:00까지$/)).toBeInTheDocument();
  });
});

describe("a row", () => {
  test("an open row shows everything about the work", async () => {
    const detail = "페이지 전체를 다시 쓰지 않고 바뀐 줄만 고친다. ".repeat(6).trim();
    serve(() =>
      day({
        entries: [
          entry("a", {
            detail, sources: [{ tool: "claude-code", agent: "laptop" }, { tool: null, agent: "hermes" }],
            steps: [{ at: KST("09:52"), text: "PR #12 병합" }, { at: KST("10:28"), text: "PR #13 병합" }],
            notes: [{ id: 7, body: "바뀐 줄만 고친다" }],
          }),
          entry("b"),
        ],
      }),
    );
    show();
    const a = await row(/한 일 a/);
    expect(a).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(a);
    expect(a).toHaveAttribute("aria-expanded", "true");
    const more = within(a.nextElementSibling as HTMLElement);
    expect(more.getByText(detail)).toBeInTheDocument();
    expect(more.getByText("Claude Code · laptop, hermes")).toBeInTheDocument();
    expect(within(more.getByRole("list", { name: "언제" })).getAllByRole("listitem").map(text)).toEqual(["09:52PR #12 병합", "10:28PR #13 병합"]);
    expect(within(more.getByRole("list", { name: "남은 기억" })).getByRole("link", { name: "바뀐 줄만 고친다" })).toHaveAttribute("href", "/memories?id=7");

    // Another row closes the first, and says nothing of what it does not have.
    const b = await row(/한 일 b/);
    await userEvent.click(b);
    expect(a).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText("언제")).not.toBeInTheDocument();
    expect(screen.queryByText("남은 기억")).not.toBeInTheDocument();
    await userEvent.click(b);
    expect(b).toHaveAttribute("aria-expanded", "false");
  });

  test("what came out of work still open is in the warning colour and read as not finished", async () => {
    serve(() => day({ entries: [entry("a", { outputs: ["PR #12 병합"] }), entry("b", { outputs: ["PR #13 엶"], is_done: false }), entry("c", { is_done: false })] }));
    show();
    expect(text(await row(/한 일 a/))).not.toContain("안 끝남");
    expect(screen.getByText("PR #12 병합").closest(".text-caution")).toBeNull();
    for (const name of [/한 일 b/, /한 일 c/]) {
      const mark = within(await row(name)).getByText("안 끝남");
      expect(mark.closest(".text-caution")).not.toBeNull();
    }
    expect(screen.getByText("PR #13 엶").closest(".text-caution")).not.toBeNull();
  });

  test("something left to do opens the work it came from", async () => {
    serve(() => day({ entries: [entry("a"), entry("b")], todos: [{ text: "문서도 고치기", day: "2026-12-31", key: "b" }], decisions: [{ text: "이름은 짧게", day: "2026-12-31", key: "a" }] }));
    show();
    await userEvent.click(await screen.findByRole("button", { name: "문서도 고치기" }));
    expect(await row(/한 일 b/)).toHaveAttribute("aria-expanded", "true");
    expect(await row(/한 일 b/)).toHaveFocus();
    expect(window.location.search).toBe("?open=b");
    await userEvent.click(screen.getByRole("button", { name: "이름은 짧게" }));
    expect(await row(/한 일 a/)).toHaveAttribute("aria-expanded", "true");
  });

  test("a repository keeps its colour of the week; the others and none are grey", async () => {
    serve(() => day({ colors: ["shop", "folio"], entries: [entry("a"), entry("b", { repo: "docs" }), entry("c", { repo: null })] }));
    show();
    const dot = async (name: RegExp) => (await row(name)).querySelector<HTMLElement>("[data-dot]")!.style.backgroundColor;
    expect(await dot(/한 일 a/)).toBe("var(--color-chart-2)");
    expect(await dot(/한 일 b/)).toBe("var(--color-chart-rest)");
    expect(await dot(/그 밖/)).toBe("var(--color-chart-rest)");
  });
});

describe("the week", () => {
  const link = (n: number) => ({ day: `2026-12-${n}`, key: `k${n}`, title: `그날 한 일 ${n}` });
  const weekDay = (n: number, over: Partial<WorklogWeek["days"][number]> = {}): WorklogWeek["days"][number] => ({
    day: `2026-12-${n}`, starts_at: KST("04:00", `2026-12-${n}`), ends_at: KST("04:00", `2026-12-${n + 1}`), summary: [`${n}일에 서버를 냈다`],
    minutes: 90, count: 2, conversations: 3, is_made: true, repos: ["folio"], bars: [], ...over,
  });

  test("every day says what was done, or why it says nothing", async () => {
    serve(() =>
      week({
        days: [
          weekDay(28),
          weekDay(29, { summary: [], minutes: 0, count: 0, is_made: false, repos: [] }),
          weekDay(30, { summary: [], minutes: 0, count: 0, is_made: false, repos: [], conversations: 0 }),
          weekDay(31, { summary: [], minutes: 0, count: 0, repos: [] }),
        ],
      }),
    );
    show("?view=week&profile=work");
    expect(await screen.findByText("활동 3시간 20분 · 한 일 3개 · 목요일까지")).toBeInTheDocument();
    const rows = within(screen.getByRole("list", { name: "날" })).getAllByRole("link");
    expect(rows.map((r) => text(r))).toEqual([
      expect.stringMatching(/^28일 월.*28일에 서버를 냈다.*folio.*1시간 30분.*한 일 2개/),
      expect.stringContaining("아직 정리하지 않았습니다"),
      expect.stringContaining("대화가 없습니다"),
      expect.stringMatching(/^31일 목.*오늘.*한 일로 적을 만한 대화가 없었습니다/),
    ]);
    expect(rows[0]).toHaveAttribute("href", "/done?profile=work&day=2026-12-28");
  });

  test("a project opens the work it holds, each leading to its own day", async () => {
    serve(() =>
      week({
        projects: [
          { repo: "folio", text: "드림을 고치고 서버를 냈다", minutes: 120, entries: [link(28), link(30)] },
          { repo: null, text: "", minutes: 30, entries: [link(29)] },
        ],
        todos: [{ text: "남은 일 하나", day: "2026-12-30", key: "k30" }],
      }),
    );
    show("?view=week");
    const other = await row(/^그 밖/);
    // No sentence was written for it: the work itself speaks.
    expect(text(other)).toContain("그날 한 일 29");
    await userEvent.click(other);
    expect(other).toHaveAttribute("aria-expanded", "true");
    const folio = await row(/드림을 고치고 서버를 냈다/);
    await userEvent.click(folio);
    expect(other).toHaveAttribute("aria-expanded", "false");
    const inside = within(folio.nextElementSibling as HTMLElement).getAllByRole("link");
    expect(inside.map((a) => [text(a), a.getAttribute("href")])).toEqual([
      ["월그날 한 일 28", "/done?day=2026-12-28&open=k28"],
      ["수그날 한 일 30", "/done?day=2026-12-30&open=k30"],
    ]);
    expect(screen.getByRole("link", { name: "남은 일 하나" })).toHaveAttribute("href", "/done?day=2026-12-30&open=k30");
  });

  test("a name that may be cut can be read whole: by pointing at it, or in the open row", async () => {
    const repo = "example_admin_front";
    serve(() => week({ days: [weekDay(28, { repos: [repo] })], projects: [{ repo, text: "주문 화면을 고쳤다", minutes: 60, entries: [link(28)] }] }));
    show("?view=week");
    const project = await row(/주문 화면을 고쳤다/);
    const name = within(project).getByTitle(repo);
    expect(name).toHaveTextContent(repo);
    expect(within(screen.getByRole("list", { name: "날" })).getByTitle(repo)).toHaveTextContent(repo);
    await userEvent.click(project);
    expect(within(project).queryByTitle(repo)).not.toBeInTheDocument();
    expect(project).toHaveTextContent(repo);
  });

  test("steps a week at a time and stops at this one", async () => {
    serve(({ query }) => (query.day ? week({ week: "2026-12-21" }) : week()));
    show("?view=week");
    expect(await screen.findByRole("heading", { level: 1, name: "12월 28일 – 1월 3일" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "다음 주" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "지난주" }));
    expect(await screen.findByRole("heading", { level: 1, name: "12월 21일 – 12월 27일" })).toBeInTheDocument();
    expect(window.location.search).toBe("?view=week&day=2026-12-24");
    await userEvent.click(screen.getByRole("button", { name: "다음 주" }));
    // This week needs no day in the address.
    expect(window.location.search).toBe("?view=week");
  });
});
