import { InternationalizationProvider } from "@astryxdesign/core/i18n";
import koKR from "@astryxdesign/core/locales/ko-KR.generated.js";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, test, vi } from "vitest";

import { libraryDocKey, type LibraryDoc } from "@/lib/api/library";

const mocks = vi.hoisted(() => ({
  push: vi.fn(),
  replace: vi.fn(),
  search: new URLSearchParams(),
  docs: [] as LibraryDoc[],
  /** "error": the list request failed for good (after its retry). */
  docsState: "ok" as "ok" | "error",
  /** Read one doc through the real query (and its cache) instead of the fixed list. */
  realDocHook: false,
  createLibraryDoc: vi.fn(),
  updateLibraryDoc: vi.fn(),
  deleteLibraryDoc: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: mocks.push, replace: mocks.replace }),
  usePathname: () => "/skills",
  useSearchParams: () => mocks.search,
}));
// A refetch never answers, so what a test put in the cache stays there.
vi.mock("@/lib/api/client", async (orig) => ({
  ...(await orig<typeof import("@/lib/api/client")>()),
  apiFetch: () => new Promise(() => {}),
}));
vi.mock("@/components/app/notify", () => ({ notify: { success: vi.fn(), error: vi.fn() } }));
vi.mock("@/lib/api/library", async (orig) => {
  const real = await orig<typeof import("@/lib/api/library")>();
  const ok = (data: unknown) => ({ isPending: false, isError: false, isSuccess: true, data, refetch: vi.fn() });
  const failed = { isPending: false, isError: true, isSuccess: false, data: undefined, error: new Error("x"), refetch: vi.fn() };
  return {
    ...real,
    useLibraryDocs: () => (mocks.docsState === "error" ? failed : ok(mocks.docs)),
    useLibraryDoc: (id: string) => (mocks.realDocHook ? real.useLibraryDoc(id) : ok(mocks.docs.find((d) => d.id === id))),
    createLibraryDoc: mocks.createLibraryDoc,
    updateLibraryDoc: mocks.updateLibraryDoc,
    deleteLibraryDoc: mocks.deleteLibraryDoc,
  };
});

import { DocEditor, EditDoc } from "./doc-editor";
import { DocView } from "./doc-view";
import { OldDocLink } from "./old-links";
import { ShelfView } from "./shelf-view";

function doc(over: Partial<LibraryDoc>): LibraryDoc {
  return {
    id: "a",
    title: "f-review",
    kind: "skill",
    summary: "머지 전 리뷰",
    tags: ["리뷰"],
    files: [{ name: "SKILL.md", body: "---\nname: f-review\n---\n## 언제 쓰나\n\n머지 전에.\n\n## 절차\n\nPKCE 확인" }],
    created_at: "2026-11-18T00:00:00Z",
    updated_at: "2026-11-19T00:00:00Z",
    ...over,
  };
}

function wrap(ui: ReactNode, client = new QueryClient()) {
  return render(
    <InternationalizationProvider locale="ko-KR" messages={{ "ko-KR": koKR }}>
      <QueryClientProvider client={client}>{ui}</QueryClientProvider>
    </InternationalizationProvider>,
  );
}

/** The title link of each body row, top to bottom. */
function rowTitles(table: HTMLElement = screen.getByRole("table")): (string | null)[] {
  return within(table)
    .getAllByRole("row")
    .slice(1)
    .map((row) => within(row).getAllByRole("link")[0].textContent);
}

beforeEach(() => {
  mocks.push.mockReset();
  mocks.replace.mockReset();
  mocks.createLibraryDoc.mockReset();
  mocks.updateLibraryDoc.mockReset();
  mocks.deleteLibraryDoc.mockReset();
  mocks.search = new URLSearchParams();
  mocks.docsState = "ok";
  mocks.realDocHook = false;
  mocks.docs = [
    doc({}),
    doc({
      id: "c",
      title: "cua-driver",
      summary: "",
      tags: ["리뷰", "자동화"],
      files: [
        { name: "SKILL.md", body: "# 개요" },
        { name: "MACOS.md", body: "## 권한\n\n손쉬운 사용" },
      ],
    }),
    doc({ id: "g", title: "작업 규칙", kind: "guide", summary: "", tags: [], files: [{ name: "CLAUDE.md", body: "## 지킬 것" }] }),
    doc({
      id: "n1",
      title: "클린 코드",
      kind: "note",
      summary: "읽기 좋은 코드",
      tags: ["코드"],
      files: [{ name: "본문", body: "## 한 줄 평\n\n이름이 전부다" }],
    }),
    doc({
      id: "g2",
      title: "함수는 한 가지 일만 한다",
      kind: "guide",
      summary: "",
      tags: ["코드"],
      files: [{ name: "본문", body: "## 왜 지키나\n\n읽기 쉽다" }],
    }),
    doc({
      id: "g3",
      title: "커밋 제목은 한 줄",
      kind: "guide",
      summary: "",
      tags: ["git"],
      files: [{ name: "본문", body: "제목은 한 줄" }],
    }),
  ];
});

describe("ShelfView", () => {
  test("a shelf lists only its own kind, under its own name", () => {
    wrap(<ShelfView kind="skill" />);
    expect(screen.getByRole("heading", { level: 1, name: "스킬" })).toBeInTheDocument();
    const table = screen.getByRole("table", { name: "스킬 목록" });
    expect(within(table).getAllByRole("columnheader").map((h) => h.textContent)).toEqual(["제목", "태그", "문서", "수정"]);
    expect(rowTitles(table)).toEqual(["f-review", "cua-driver"]);
    expect(within(table).getByText("머지 전 리뷰")).toBeInTheDocument();
    expect(within(table).getByText("2개")).toBeInTheDocument();
    expect(within(table).getByRole("link", { name: "f-review" })).toHaveAttribute("href", "/skills/a");
  });

  test("search reaches into bodies, inside the shelf", () => {
    mocks.search = new URLSearchParams("q=손쉬운");
    wrap(<ShelfView kind="skill" />);
    expect(rowTitles()).toEqual(["cua-driver"]);
    expect(screen.getAllByText("손쉬운", { selector: "mark" }).length).toBeGreaterThan(0);
  });

  test("a tag narrows the shelf, and only the shelf's own tags are offered", () => {
    mocks.search = new URLSearchParams("tag=코드");
    wrap(<ShelfView kind="guide" />);
    expect(rowTitles()).toEqual(["함수는 한 가지 일만 한다"]);
    const tags = within(screen.getByRole("group", { name: "태그로 거르기" }));
    expect(tags.getAllByRole("button").map((b) => b.textContent).sort()).toEqual(["#git 1", "#코드 1"]);
  });

  test("says so when nothing matches, and when the shelf is empty", () => {
    mocks.search = new URLSearchParams("q=없는말");
    wrap(<ShelfView kind="skill" />);
    expect(screen.getByText("찾는 글이 없습니다")).toBeInTheDocument();

    mocks.search = new URLSearchParams();
    mocks.docs = mocks.docs.filter((d) => d.kind !== "note");
    wrap(<ShelfView kind="note" />);
    expect(screen.getByText("아직 메모가 없습니다")).toBeInTheDocument();
  });

  test("the new button goes to that shelf's editor", async () => {
    wrap(<ShelfView kind="note" />);
    await userEvent.click(screen.getByRole("button", { name: "새 메모" }));
    expect(mocks.push).toHaveBeenCalledWith("/notes/new");
  });

  test("only the skill shelf takes in a whole folder", () => {
    const skills = wrap(<ShelfView kind="skill" />);
    expect(screen.getByRole("button", { name: "폴더 가져오기" })).toBeInTheDocument();
    skills.unmount();
    wrap(<ShelfView kind="note" />);
    expect(screen.queryByRole("button", { name: "폴더 가져오기" })).not.toBeInTheDocument();
  });
});

describe("DocView", () => {
  test("renders markdown without the frontmatter, with an outline", () => {
    wrap(<DocView id="a" kind="skill" />);
    expect(screen.getByRole("heading", { level: 1, name: "f-review" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "절차" })).toBeInTheDocument();
    expect(screen.queryByText(/name: f-review/)).not.toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "이 글의 목차" })).toBeInTheDocument();
    // cua-driver shares the 리뷰 tag
    const related = within(screen.getByRole("navigation", { name: "같은 태그의 글" }));
    expect(related.getByRole("link", { name: "cua-driver" })).toHaveAttribute("href", "/skills/c");
  });

  test("a doc with several documents shows them as tabs", async () => {
    wrap(<DocView id="c" kind="skill" />);
    expect(screen.getByRole("heading", { name: "개요" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "MACOS.md" }));
    expect(screen.getByRole("heading", { name: "권한" })).toBeInTheDocument();
  });

  test("leads back to its own shelf, and its tags search that shelf", () => {
    wrap(<DocView id="a" kind="skill" />);
    expect(screen.getByRole("link", { name: "스킬" })).toHaveAttribute("href", "/skills");
    expect(screen.getByRole("link", { name: "#리뷰" })).toHaveAttribute("href", "/skills?tag=%EB%A6%AC%EB%B7%B0");
  });

  test("a doc opened under another shelf's address moves to its own", () => {
    wrap(<DocView id="n1" kind="skill" />);
    expect(mocks.replace).toHaveBeenCalledWith("/notes/n1");
    expect(screen.queryByRole("heading", { level: 1 })).not.toBeInTheDocument();
  });

  test("edit goes to the shelf's editor", async () => {
    wrap(<DocView id="n1" kind="note" />);
    await userEvent.click(screen.getByRole("button", { name: "수정" }));
    expect(mocks.push).toHaveBeenCalledWith("/notes/n1/edit");
  });

  test("delete asks first, then goes back to the shelf", async () => {
    mocks.deleteLibraryDoc.mockResolvedValue(undefined);
    wrap(<DocView id="a" kind="skill" />);
    await userEvent.click(screen.getByRole("button", { name: "삭제" }));
    expect(mocks.deleteLibraryDoc).not.toHaveBeenCalled();
    const buttons = await screen.findAllByRole("button", { name: "삭제" });
    expect(buttons).toHaveLength(2);
    await userEvent.click(buttons[1]);
    await waitFor(() => expect(mocks.deleteLibraryDoc).toHaveBeenCalledWith("a"));
    expect(mocks.push).toHaveBeenCalledWith("/skills");
  });

});

describe("DocEditor", () => {
  test("saves a new note with cleaned tags and opens it", async () => {
    mocks.createLibraryDoc.mockResolvedValue(doc({ id: "new", kind: "note" }));
    wrap(<DocEditor kind="note" />);
    expect(screen.getByRole("heading", { level: 1, name: "새 메모" })).toBeInTheDocument();
    const save = screen.getByRole("button", { name: "저장" });
    expect(save).toHaveAttribute("aria-disabled", "true");
    await userEvent.type(screen.getByLabelText("제목"), "리뷰 원칙");
    await userEvent.type(screen.getByLabelText("태그 (쉼표로 구분)"), "#리뷰, git,, ");
    await userEvent.type(screen.getByLabelText("본문 (마크다운)"), "## 먼저 볼 것");
    expect(within(screen.getByRole("region", { name: "미리보기" })).getByRole("heading", { name: "먼저 볼 것" })).toBeInTheDocument();
    await userEvent.click(save);
    await waitFor(() => expect(mocks.createLibraryDoc).toHaveBeenCalled());
    expect(mocks.createLibraryDoc.mock.calls[0][0]).toEqual({
      title: "리뷰 원칙",
      kind: "note",
      summary: "",
      tags: ["리뷰", "git"],
      files: [{ name: "본문", body: "## 먼저 볼 것" }],
    });
    expect(mocks.push).toHaveBeenCalledWith("/notes/new");
  });

  test("a skill, a guide and a note can turn into one another", () => {
    wrap(<DocEditor kind="skill" />);
    expect(screen.getByRole("combobox", { name: /종류/ })).toHaveTextContent("스킬");
  });

  test("shows the server's reason when it refuses (a secret, for example)", async () => {
    const { ApiError } = await import("@/lib/api/client");
    mocks.updateLibraryDoc.mockRejectedValue(new ApiError(422, "본문 2번째 줄에 GitHub 토큰처럼 보이는 값이 있어 저장하지 않았습니다"));
    wrap(<DocEditor kind="guide" initial={mocks.docs.find((d) => d.id === "g")} />);
    await userEvent.click(screen.getByRole("button", { name: "저장" }));
    expect(await screen.findByText(/GitHub 토큰처럼 보이는 값/)).toHaveAttribute("role", "alert");
    expect(mocks.push).not.toHaveBeenCalled();
  });

  test("duplicate document names block saving", async () => {
    wrap(<DocEditor kind="skill" initial={mocks.docs.find((d) => d.id === "c")} />);
    const name = screen.getByLabelText("문서 이름");
    await userEvent.clear(name);
    await userEvent.type(name, "MACOS.md");
    expect(screen.getAllByText("문서 이름이 겹칩니다").length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: "저장" })).toHaveAttribute("aria-disabled", "true");
  });

  test("a doc saved as another kind opens on its new shelf, not in the editor again", async () => {
    mocks.realDocHook = true;
    const client = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: false } } });
    const skill = { ...mocks.docs[0], id: "00000000-0000-4000-9000-0000000000aa" };
    client.setQueryData(libraryDocKey(skill.id), skill);
    mocks.updateLibraryDoc.mockImplementation(async (_id: string, body: LibraryDoc) => ({ ...skill, ...body }));
    wrap(<EditDoc id={skill.id} kind="skill" />, client);

    await userEvent.click(screen.getByRole("combobox", { name: /종류/ }));
    await userEvent.click(await screen.findByRole("option", { name: "메모" }));
    await userEvent.click(screen.getByRole("button", { name: "저장" }));

    await waitFor(() => expect(mocks.push).toHaveBeenCalledWith(`/notes/${skill.id}`));
    // The saved doc reaches the cache and re-renders the editor's page after this.
    await act(() => new Promise((done) => setTimeout(done, 30)));
    expect(mocks.replace).not.toHaveBeenCalled();
  });

  test("editing under another shelf's address moves to the doc's own", () => {
    wrap(<EditDoc id="n1" kind="skill" />);
    expect(mocks.replace).toHaveBeenCalledWith("/notes/n1/edit");
    expect(screen.queryByLabelText("제목")).not.toBeInTheDocument();
  });
});

describe("old 서재 addresses (/library/…)", () => {
  test("an old doc link moves to the doc on its shelf", () => {
    wrap(<OldDocLink id="n1" />);
    expect(mocks.replace).toHaveBeenCalledWith("/notes/n1");
  });

  test("an old edit link moves to the shelf's editor", () => {
    wrap(<OldDocLink id="a" edit />);
    expect(mocks.replace).toHaveBeenCalledWith("/skills/a/edit");
  });
});
