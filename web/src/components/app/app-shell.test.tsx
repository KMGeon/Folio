import { InternationalizationProvider } from "@astryxdesign/core/i18n";
import koKR from "@astryxdesign/core/locales/ko-KR.generated.js";
import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import { ApiError } from "@/lib/api/client";
import type { Me } from "@/lib/api/me";

const SITE: Me["site"] = { owner_name: "사용자님", human_desk: null, timezone: "Asia/Seoul" };

const state = vi.hoisted(() => ({
  me: undefined as Me | undefined,
  meError: null as Error | null,
  pathname: "/memories",
  search: "",
  profiles: [] as { name: string }[],
  total: 7366 as number | null,
  unread: undefined as number | undefined,
  password: false,
  sharedLimit: undefined as number | undefined,
}));

const spies = vi.hoisted(() => ({
  logout: vi.fn(),
  changePassword: vi.fn(),
  replace: vi.fn(),
  push: vi.fn(),
  refresh: vi.fn(),
  clear: vi.fn(),
  notifyError: vi.fn(),
  notifySuccess: vi.fn(),
  summary: vi.fn(),
}));

vi.mock("@/lib/api/me", () => ({
  useMe: () => state.me,
  useMeQuery: () => ({ data: state.me, isError: !!state.meError, error: state.meError, refetch: vi.fn() }),
  logout: spies.logout,
}));

vi.mock("@/lib/api/auth", () => ({
  PASSWORD_MIN: 12,
  changePassword: spies.changePassword,
  useLoginMethods: () => ({ isPending: false, isError: false, data: { google: !state.password, password: state.password, setup_required: false } }),
}));

vi.mock("@/lib/api/memory", async (original) => ({
  ...(await original<typeof import("@/lib/api/memory")>()),
  useBriefs: () => ({ data: { limit: 6000, scopes: [{ scope: "shared", body: "가".repeat(1500), limit: state.sharedLimit }] } }),
  useProfiles: () => ({ data: state.profiles }),
  useMemoryStats: () => {
    spies.summary();
    return { data: state.total === null ? undefined : { episodes: state.total, last_dream_at: null } };
  },
}));

vi.mock("@/lib/api/inbox", () => ({
  useInboxUnread: () => ({ data: state.unread }),
}));

vi.mock("next/navigation", () => ({
  usePathname: () => state.pathname,
  useSearchParams: () => new URLSearchParams(state.search),
  useRouter: () => ({ push: spies.push, replace: spies.replace, refresh: spies.refresh }),
}));

vi.mock("@/lib/api/client", async (orig) => ({
  ...(await orig<typeof import("@/lib/api/client")>()),
}));

vi.mock("@tanstack/react-query", () => ({
  useQueryClient: () => ({ clear: spies.clear }),
}));

vi.mock("@/components/app/notify", () => ({
  notify: { error: spies.notifyError, success: spies.notifySuccess },
}));

import { AppShell } from "./app-shell";
import { pickOption } from "@/test/pick-option";

function renderShell() {
  return render(
    <InternationalizationProvider locale="ko-KR" messages={{ "ko-KR": koKR }}>
      <AppShell>
        <p>화면 내용</p>
      </AppShell>
    </InternationalizationProvider>,
  );
}

function rail() {
  return within(screen.getByRole("navigation", { name: "주 메뉴" }));
}

/** The rail buttons, by name, without the folio mark at the top. */
function railNames(): string[] {
  return rail()
    .getAllByRole("link")
    .map((link) => link.textContent?.trim() ?? "")
    .filter((name) => name !== "");
}

function panel(name: string) {
  return within(screen.getByRole("navigation", { name: `${name} 메뉴` }));
}

const names = (list: HTMLElement) => within(list).getAllByRole("link").map((a) => a.textContent?.trim());

beforeEach(() => {
  state.pathname = "/memories";
  state.search = "";
  state.profiles = [{ name: "personal" }, { name: "work" }];
  state.total = 7366;
  state.unread = undefined;
});

afterEach(() => {
  state.me = undefined;
  state.meError = null;
  vi.resetAllMocks();
});

describe("AppShell", () => {
  test("the account button shows the Google photo, and the first letter when there is none or it fails", () => {
    state.me = { account_id: "a1", handle: "owner", role: "master", email: null, picture_url: "https://lh3.googleusercontent.com/a/me", site: SITE };
    const { container, unmount } = renderShell();
    const button = screen.getByRole("button", { name: "계정 owner" });
    const img = button.querySelector("img");
    expect(img?.getAttribute("src")).toBe("https://lh3.googleusercontent.com/a/me");
    expect(img?.getAttribute("referrerpolicy")).toBe("no-referrer");
    if (img) fireEvent.error(img);
    expect(container.querySelector("button img")).toBeNull();
    expect(within(button).getByText("o")).toBeTruthy();
    unmount();

    state.me = { account_id: "a1", handle: "owner", role: "master", email: null, site: SITE };
    renderShell();
    const plain = screen.getByRole("button", { name: "계정 owner" });
    expect(plain.querySelector("img")).toBeNull();
    expect(within(plain).getByText("o")).toBeTruthy();
  });

  test("renders the screen inside the main landmark", () => {
    state.me = { account_id: "a1", handle: "friend", role: "member", email: null, site: SITE };
    renderShell();
    expect(within(screen.getByRole("main")).getByText("화면 내용")).toBeInTheDocument();
  });

  test("the rail holds the five areas, each going to its first screen", () => {
    state.me = { account_id: "a1", handle: "friend", role: "member", email: null, site: SITE };
    renderShell();
    expect(railNames()).toEqual(["홈", "한 일", "에이전트", "우편함", "관리"]);
    expect(rail().getByRole("link", { name: "에이전트" })).toHaveAttribute("href", "/memories");
    expect(rail().getByRole("link", { name: "관리" })).toHaveAttribute("href", "/start");
  });

  test("the folio mark at the top of the side menu goes home", () => {
    renderShell();
    const home = screen.getByRole("link", { name: "folio 홈" });
    expect(home).toHaveAttribute("href", "/home");
    expect(home.querySelector('svg[data-brand="folio"]')).not.toBeNull();
  });

  test("on a memory screen 에이전트 is marked and its panel shows the memory screens", () => {
    state.me = { account_id: "a1", handle: "friend", role: "member", email: null, site: SITE };
    renderShell();

    expect(rail().getByRole("link", { name: "에이전트" })).toHaveAttribute("aria-current", "page");
    expect(rail().getByRole("link", { name: "홈" })).not.toHaveAttribute("aria-current");
    const agent = panel("에이전트");
    expect(agent.getByText("에이전트가 읽고 쓰는 것")).toBeInTheDocument();
    expect(names(agent.getByRole("list")).map((n) => n?.replace(/[\d,\s]+개?/g, ""))).toEqual([
      "기억",
      "페이지",
      "브리프",
    ]);
    expect(agent.getByRole("link", { name: "기억, 7,366개" })).toHaveAttribute("aria-current", "page");
  });

  test("an admin also finds the memory tools in the panel", () => {
    state.me = { account_id: "a1", handle: "owner", role: "admin", email: null, site: SITE };
    renderShell();
    const list = panel("에이전트").getByRole("list");
    expect(names(list).map((n) => n?.replace(/[\d,\s]+개?/g, ""))).toEqual(["기억", "페이지", "브리프", "드림"]);
  });

  test("an admin screen opened before the account has loaded still opens its area", () => {
    state.me = undefined;
    state.pathname = "/dream";
    renderShell();
    expect(rail().getByRole("link", { name: "에이전트" })).toHaveAttribute("aria-current", "true");
    expect(panel("에이전트").getByRole("link", { name: "기억, 7,366개" })).toBeInTheDocument();
  });

  test("a phone gets the same screens as a row under the top bar", () => {
    state.me = { account_id: "a1", handle: "friend", role: "member", email: null, site: SITE };
    state.pathname = "/pages/topic/deploy";
    state.total = null;
    renderShell();
    const row = within(screen.getByRole("navigation", { name: "에이전트 화면" }));
    expect(row.getAllByRole("link").map((a) => a.textContent)).toEqual(["기억", "페이지", "브리프"]);
    expect(row.getByRole("link", { name: "페이지" })).toHaveAttribute("aria-current", "page");
  });

  test("a skip link leads past the menus to the screen", () => {
    renderShell();
    const skip = screen.getByRole("link", { name: "본문으로 건너뛰기" });
    expect(skip).toHaveAttribute("href", "#app-main");
    expect(screen.getByRole("main")).toHaveAttribute("id", "app-main");
  });

  test("hides admin rows while the account is loading", () => {
    state.me = undefined;
    renderShell();
    expect(panel("에이전트").queryByRole("link", { name: "드림" })).not.toBeInTheDocument();
  });

  test("홈, 한 일 and 우편함 have one screen each, so they have no section of their own", () => {
    state.me = { account_id: "a1", handle: "friend", role: "member", email: null, site: SITE };
    for (const [path, area] of [
      ["/home", "홈"],
      ["/done", "한 일"],
      ["/inbox", "우편함"],
    ]) {
      state.pathname = path;
      const { unmount } = renderShell();
      expect(rail().getByRole("link", { name: area })).toHaveAttribute("aria-current", "page");
      expect(screen.queryByRole("navigation", { name: `${area} 메뉴` })).not.toBeInTheDocument();
      expect(screen.queryByRole("navigation", { name: `${area} 화면` })).not.toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "옆 메뉴 접기" })).not.toBeInTheDocument();
      unmount();
    }
  });

  test("기억 shows the memory count from the stats", () => {
    state.me = { account_id: "a1", handle: "owner", role: "admin", email: null, site: SITE };
    renderShell();
    const agent = panel("에이전트");
    expect(agent.getByRole("link", { name: "기억, 7,366개" })).toHaveAttribute("href", "/memories");
    // No count for a screen that is not a pile of things.
    expect(agent.getByRole("link", { name: "드림" })).toBeInTheDocument();
  });

  test("the 우편함 button says how many letters wait to be read", () => {
    state.me = { account_id: "a1", handle: "friend", role: "member", email: null, site: SITE };
    state.unread = 3;
    renderShell();
    expect(rail().getByRole("link", { name: /^우편함,? ?안 읽은 편지 3통$/ })).toHaveAttribute("href", "/inbox");
  });

  test("no badge while every letter has been read", () => {
    state.me = { account_id: "a1", handle: "friend", role: "member", email: null, site: SITE };
    state.unread = 0;
    renderShell();
    expect(rail().getByRole("link", { name: "우편함" })).toBeInTheDocument();
  });

  test("marks the screen of the page being read and names the area in the top bar", () => {
    state.me = { account_id: "a1", handle: "owner", role: "admin", email: null, site: SITE };
    state.pathname = "/pages/topic/deploy";
    renderShell();

    // The area is marked, but only the panel row is the current page.
    expect(rail().getByRole("link", { name: "에이전트" })).toHaveAttribute("aria-current", "true");
    expect(panel("에이전트").getByRole("link", { name: "페이지" })).toHaveAttribute("aria-current", "page");
    expect(panel("에이전트").getByRole("link", { name: "브리프" })).not.toHaveAttribute("aria-current");
    const where = within(screen.getByRole("group", { name: "현재 위치" }));
    expect(where.getByText("에이전트")).toBeInTheDocument();
    expect(where.getByText("페이지")).toBeInTheDocument();
  });

  test("관리 sits at the foot; its panel splits connecting from running screens", () => {
    state.me = { account_id: "a1", handle: "owner", role: "admin", email: null, site: SITE };
    state.pathname = "/settings";
    renderShell();

    expect(rail().getByRole("link", { name: "관리" })).toHaveAttribute("aria-current", "true");
    expect(names(panel("관리").getByRole("list", { name: "연결" }))).toEqual(["시작하기", "토큰"]);
    expect(names(panel("관리").getByRole("list", { name: "운영" }))).toEqual(["사용량", "예약 작업", "설정"]);
    expect(panel("관리").getByRole("link", { name: "설정" })).toHaveAttribute("aria-current", "page");
    const where = within(screen.getByRole("group", { name: "현재 위치" }));
    expect(where.getByText("관리")).toBeInTheDocument();
    expect(where.getByText("설정")).toBeInTheDocument();
  });

  test("a member's 관리 has only the connecting screens", () => {
    state.me = { account_id: "a1", handle: "friend", role: "member", email: null, site: SITE };
    state.pathname = "/tokens";
    renderShell();
    expect(panel("관리").getAllByRole("link").map((a) => a.textContent)).toEqual(["시작하기", "토큰"]);
  });

  test("the side menu is the only menu on a wide screen, so it cannot fold away", () => {
    state.me = { account_id: "a1", handle: "friend", role: "member", email: null, site: SITE };
    renderShell();
    expect(screen.queryByRole("button", { name: "옆 메뉴 접기" })).not.toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "에이전트 메뉴" })).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "관리 메뉴" })).toBeInTheDocument();
  });

  test("the top bar shows the area's icon before where you are", () => {
    state.me = { account_id: "a1", handle: "friend", role: "member", email: null, site: SITE };
    state.pathname = "/memories";
    renderShell();
    const where = screen.getByRole("group", { name: "현재 위치" });
    expect(where.querySelector("svg")).not.toBeNull();
    expect(within(where).getByText("에이전트")).toBeInTheDocument();
    expect(within(where).getByText("기억")).toBeInTheDocument();
  });

  test("unread letters show as a link to the inbox in the top bar, only when there are some", () => {
    state.me = { account_id: "a1", handle: "friend", role: "member", email: null, site: SITE };
    state.unread = 0;
    renderShell();
    expect(screen.queryByRole("link", { name: /^안 읽은 편지/ })).not.toBeInTheDocument();
  });

  test("with unread letters the top-bar pill says how many and goes to the inbox", () => {
    state.me = { account_id: "a1", handle: "friend", role: "member", email: null, site: SITE };
    state.unread = 2;
    renderShell();
    expect(screen.getByRole("link", { name: "안 읽은 편지 2" })).toHaveAttribute("href", "/inbox");
  });

  test("the foot of the side menu says how full the shared brief is", () => {
    state.sharedLimit = 3000;
    const { unmount } = renderShell();
    expect(screen.getByText("공용 브리프").parentElement).toHaveTextContent("50%");
    unmount();
    // An older memory server sends no limit per scope: the common one is used.
    state.sharedLimit = undefined;
    renderShell();
    expect(screen.getByText("공용 브리프").parentElement).toHaveTextContent("25%");
  });

  test("the top bar asks the memories, except on the memory screen", async () => {
    state.pathname = "/home";
    const { unmount } = renderShell();
    await userEvent.type(screen.getByRole("searchbox", { name: "기억에 물어보기" }), "배포 방법{Enter}");
    expect(spies.push).toHaveBeenCalledWith(`/memories?q=${encodeURIComponent("배포 방법")}`);
    unmount();
    state.pathname = "/memories";
    renderShell();
    expect(screen.queryByRole("searchbox", { name: "기억에 물어보기" })).not.toBeInTheDocument();
  });

  test("the top bar picks the profile, in the address, on the screens that are about one", async () => {
    state.search = "q=배포&id=7";
    const { unmount } = renderShell();
    await pickOption(screen.getByRole("combobox", { name: "칸" }), "work");
    expect(spies.replace).toHaveBeenCalledWith(`/memories?q=${encodeURIComponent("배포")}&profile=work`, { scroll: false });
    unmount();
    state.pathname = "/brief";
    renderShell();
    expect(screen.queryByRole("combobox", { name: "칸" })).not.toBeInTheDocument();
  });

  test("the picked profile goes along to the other screens that have one, and can be left", async () => {
    state.search = "profile=old";
    renderShell();
    expect(panel("에이전트").getByRole("link", { name: "페이지" })).toHaveAttribute("href", "/pages?profile=old");
    expect(within(screen.getByRole("navigation", { name: "바로 가기" })).getByRole("link", { name: "한 일" })).toHaveAttribute("href", "/done?profile=old");
    expect(panel("에이전트").getByRole("link", { name: "브리프" })).toHaveAttribute("href", "/brief");
    // A profile the list does not hold is still shown, so it can be changed.
    expect(screen.getByRole("combobox", { name: "칸" })).toHaveTextContent("old");
    // An answer comes from one profile, so leaving the choice means the account's own.
    await pickOption(screen.getByRole("combobox", { name: "칸" }), "기본 칸");
    expect(spies.replace).toHaveBeenCalledWith("/memories", { scroll: false });
  });

  test("a question from the top bar stays in the picked profile", async () => {
    state.pathname = "/home";
    window.history.replaceState(null, "", "/home?profile=work");
    renderShell();
    await userEvent.type(screen.getByRole("searchbox", { name: "기억에 물어보기" }), "배포{Enter}");
    expect(spies.push).toHaveBeenCalledWith(`/memories?profile=work&q=${encodeURIComponent("배포")}`);
    window.history.replaceState(null, "", "/");
  });

  test("no picker while there is only one profile", () => {
    state.profiles = [{ name: "personal" }];
    renderShell();
    expect(screen.queryByRole("combobox", { name: "칸" })).not.toBeInTheDocument();
  });

  test("the theme button turns the screen light and back, and this browser keeps the choice", async () => {
    renderShell();
    await userEvent.click(screen.getByRole("button", { name: "밝은 화면으로" }));
    expect(localStorage.getItem("folio-theme")).toBe("light");
    await userEvent.click(screen.getByRole("button", { name: "어두운 화면으로" }));
    expect(localStorage.getItem("folio-theme")).toBe("dark");
  });

  test("the top-bar account menu names the account and logs out", async () => {
    state.me = { account_id: "a1", handle: "owner", role: "admin", email: null, site: SITE };
    spies.logout.mockResolvedValueOnce(undefined);

    renderShell();
    const user = userEvent.setup();
    const account = screen.getByRole("button", { name: "계정 owner" });
    expect(account).toHaveTextContent("관리자");
    await user.click(account);
    expect(await screen.findByRole("menuitem", { name: "owner · 관리자" })).toBeInTheDocument();
    await user.click(screen.getByRole("menuitem", { name: "로그아웃" }));

    expect(spies.logout).toHaveBeenCalledTimes(1);
    expect(spies.clear).toHaveBeenCalledTimes(1);
    expect(spies.replace).toHaveBeenCalledWith("/login");
    expect(spies.notifyError).not.toHaveBeenCalled();
  });

  test("with password sign-in the account menu changes the password", async () => {
    state.me = { account_id: "a1", handle: "owner", role: "member", email: null, site: SITE };
    state.password = true;
    spies.changePassword.mockRejectedValueOnce(new ApiError(400, "지금 비밀번호가 맞지 않습니다")).mockResolvedValueOnce(undefined);
    try {
      renderShell();
      const user = userEvent.setup();
      await user.click(screen.getByRole("button", { name: "계정 owner" }));
      await user.click(await screen.findByRole("menuitem", { name: "비밀번호 바꾸기" }));
      await user.type(screen.getByLabelText("지금 비밀번호"), "old password");
      await user.type(screen.getByLabelText("새 비밀번호"), "new long password");
      await user.click(screen.getByRole("button", { name: "바꾸기" }));
      expect(await screen.findByRole("alert")).toHaveTextContent("지금 비밀번호가 맞지 않습니다");
      await user.click(screen.getByRole("button", { name: "바꾸기" }));
      expect(spies.changePassword).toHaveBeenLastCalledWith("old password", "new long password");
      expect(spies.notifySuccess).toHaveBeenCalledWith("비밀번호를 바꿨습니다");
      expect(screen.queryByLabelText("새 비밀번호")).not.toBeInTheDocument();
    } finally {
      state.password = false;
    }
  });

  test("logout failure shows a message and lets the user try again", async () => {
    state.me = { account_id: "a1", handle: "owner", role: "admin", email: null, site: SITE };
    spies.logout.mockRejectedValueOnce(new ApiError(500, "x")).mockResolvedValueOnce(undefined);

    renderShell();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "계정 owner" }));
    await user.click(await screen.findByRole("menuitem", { name: "로그아웃" }));

    expect(spies.notifyError).toHaveBeenCalledWith("로그아웃하지 못했습니다. 다시 시도해 주세요");
    expect(spies.replace).not.toHaveBeenCalled();
    expect(spies.clear).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "계정 owner" }));
    await user.click(await screen.findByRole("menuitem", { name: "로그아웃" }));
    expect(spies.replace).toHaveBeenCalledWith("/login");
  });

  test("a 401 on the account shows the sign-in panel instead of the screen", async () => {
    state.meError = new ApiError(401, "로그인이 필요합니다");
    state.pathname = "/pages";
    const assign = vi.fn();
    vi.stubGlobal("location", { ...window.location, search: "", assign });
    renderShell();
    expect(screen.queryByText("화면 내용")).not.toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "주 메뉴" })).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "로그인이 필요합니다" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Google로 로그인" }));
    expect(assign).toHaveBeenCalledWith("/api/auth/google/start?next=%2Fpages");
    vi.unstubAllGlobals();
  });

  test("a logout that finds the session already gone still leaves", async () => {
    state.me = { account_id: "a1", handle: "owner", role: "admin", email: null, site: SITE };
    spies.logout.mockRejectedValueOnce(new ApiError(401, "x"));
    renderShell();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "계정 owner" }));
    await user.click(await screen.findByRole("menuitem", { name: "로그아웃" }));
    expect(spies.replace).toHaveBeenCalledWith("/login");
  });

  test("a failed account load shows a notice above the screen", () => {
    state.meError = new Error("x");
    renderShell();
    expect(within(screen.getByRole("main")).getByText("계정 정보를 불러오지 못했습니다")).toBeInTheDocument();
  });
});
