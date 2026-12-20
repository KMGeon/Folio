import { describe, expect, test } from "vitest";

import type { LibraryDoc } from "@/lib/api/library";

import { principlesFrom, readingStatus, sourceBook } from "./books";
import { draftsFromFolder } from "./folder-import";
import { readFrontmatter } from "./frontmatter";
import { filterDocs, highlightParts, previewLine, tagCounts } from "./search";

function doc(over: Partial<LibraryDoc>): LibraryDoc {
  return {
    id: "1",
    title: "f-review",
    kind: "skill",
    summary: "",
    tags: [],
    files: [{ name: "SKILL.md", body: "" }],
    created_at: "",
    updated_at: "",
    author: "",
    reading_status: null,
    finished_on: null,
    source_id: null,
    source_note: "",
    ...over,
  };
}

const DOCS = [
  doc({ id: "a", title: "f-review", kind: "skill", tags: ["리뷰", "git"], files: [{ name: "SKILL.md", body: "PKCE 검증값을 본다" }] }),
  doc({ id: "b", title: "커밋 원칙", kind: "principle", tags: ["Git"], summary: "제목은 한 줄" }),
  doc({ id: "c", title: "배포 메모", kind: "note", tags: [], files: [{ name: "본문", body: "SSH로 푸시" }, { name: "부록.md", body: "롤백 방법" }] }),
];

describe("filterDocs", () => {
  test("searches title, summary, tags and every file body; all words must match", () => {
    const ids = (q: string) => filterDocs(DOCS, { q, kind: "", tag: "" }).map((d) => d.id);
    expect(ids("pkce")).toEqual(["a"]);
    expect(ids("한 줄")).toEqual(["b"]);
    expect(ids("롤백")).toEqual(["c"]);
    expect(ids("git")).toEqual(["a", "b"]);
    expect(ids("git 커밋")).toEqual(["b"]);
    expect(ids("  ")).toEqual(["a", "b", "c"]);
  });

  test("kind and tag narrow the list; tags ignore case", () => {
    expect(filterDocs(DOCS, { q: "", kind: "principle", tag: "" }).map((d) => d.id)).toEqual(["b"]);
    expect(filterDocs(DOCS, { q: "", kind: "", tag: "git" }).map((d) => d.id)).toEqual(["a", "b"]);
  });
});

describe("books and the principles taken from them", () => {
  const BOOK = doc({ id: "bk", title: "클린 코드", kind: "book", reading_status: "done" });
  const SHELF = [
    BOOK,
    doc({ id: "old", title: "옛 책", kind: "book" }),
    doc({ id: "p1", title: "한 가지 일", kind: "principle", source_id: "bk" }),
    doc({ id: "p2", title: "내 원칙", kind: "principle", source_id: null }),
    doc({ id: "p3", title: "스킬을 가리킴", kind: "principle", source_id: "a" }),
    doc({ id: "a", title: "f-review", kind: "skill" }),
    doc({ id: "n", title: "메모가 책을 가리킴", kind: "note", source_id: "bk" }),
  ];

  test("a book without a reading state is one still to read", () => {
    expect(readingStatus(BOOK)).toBe("done");
    expect(readingStatus(SHELF[1])).toBe("todo");
    expect(readingStatus(doc({ kind: "book", reading_status: null }))).toBe("todo");
  });

  test("a principle's source is the book it names, and only a book", () => {
    expect(sourceBook(SHELF[2], SHELF)).toBe(BOOK);
    expect(sourceBook(SHELF[3], SHELF)).toBeNull();
    expect(sourceBook(SHELF[4], SHELF)).toBeNull();
    expect(sourceBook(doc({ kind: "principle", source_id: "gone" }), SHELF)).toBeNull();
  });

  test("a book's principles are the principles naming it, nothing else", () => {
    expect(principlesFrom("bk", SHELF).map((d) => d.id)).toEqual(["p1"]);
    expect(principlesFrom("old", SHELF)).toEqual([]);
  });

  test("a book is found by who wrote it, a principle by where it came from", () => {
    const docs = [
      doc({ id: "bk", kind: "book", title: "클린 코드", author: "로버트 C. 마틴" }),
      doc({ id: "p", kind: "principle", title: "한 가지 일", source_note: "팀 회고에서" }),
    ];
    const ids = (q: string) => filterDocs(docs, { q, kind: "", tag: "" }).map((d) => d.id);
    expect(ids("마틴")).toEqual(["bk"]);
    expect(ids("회고")).toEqual(["p"]);
  });

  test("books can be narrowed by reading state", () => {
    const ids = (status: "todo" | "reading" | "done") =>
      filterDocs(SHELF, { q: "", kind: "book", tag: "", status }).map((d) => d.id);
    expect(ids("done")).toEqual(["bk"]);
    expect(ids("todo")).toEqual(["old"]);
    expect(ids("reading")).toEqual([]);
  });
});

test("tagCounts merges case and sorts by use", () => {
  expect(tagCounts(DOCS)).toEqual([
    { tag: "git", count: 2 },
    { tag: "리뷰", count: 1 },
  ]);
});

describe("previewLine", () => {
  test("summary first, body start otherwise", () => {
    expect(previewLine(DOCS[1], "")).toBe("제목은 한 줄");
    expect(previewLine(doc({ files: [{ name: "x", body: "---\nname: x\n---\n# 제목\n본문 **굵게**" }] }), "")).toBe("제목 본문 굵게");
  });

  test("shows where the query was found in the body", () => {
    const long = doc({ summary: "요약", files: [{ name: "x", body: `${"앞".repeat(80)} 찾는말 ${"뒤".repeat(200)}` }] });
    const line = previewLine(long, "찾는말");
    expect(line.startsWith("…")).toBe(true);
    expect(line).toContain("찾는말");
  });
});

test("highlightParts marks each query word", () => {
  expect(highlightParts("Git 커밋 git", "git")).toEqual([
    { text: "Git", hit: true },
    { text: " 커밋 ", hit: false },
    { text: "git", hit: true },
  ]);
  expect(highlightParts("a.b", ".")).toEqual([
    { text: "a", hit: false },
    { text: ".", hit: true },
    { text: "b", hit: false },
  ]);
});

test("readFrontmatter reads name and description only", () => {
  expect(readFrontmatter('---\nname: f-review\ndescription: "엄격한 리뷰"\nother: x\n---\n본문')).toEqual({
    name: "f-review",
    description: "엄격한 리뷰",
  });
  expect(readFrontmatter("---\ndescription: >\n  여러 줄\n---")).toEqual({});
  expect(readFrontmatter("# 그냥 글")).toEqual({});
});

describe("draftsFromFolder", () => {
  test("subfolders become skills, top files become notes", () => {
    const drafts = draftsFromFolder([
      { path: "skills/cua-driver/MACOS.md", text: "mac" },
      { path: "skills/cua-driver/SKILL.md", text: "---\nname: cua-driver\ndescription: GUI 조작\n---\n본문" },
      { path: "skills/cua-driver/scripts/run.py", text: "print()" },
      { path: "skills/cua-driver/ref/BROWSER.md", text: "browser" },
      { path: "skills/synced/x/SKILL.md", text: "skip" },
      { path: "skills/README.md", text: "# 안내" },
      { path: "skills/.git/HEAD", text: "ref" },
    ]);
    expect(drafts.map((d) => d.source)).toEqual(["skills/cua-driver", "skills/README.md"]);
    const skill = drafts[0].doc;
    expect(skill).toMatchObject({ title: "cua-driver", kind: "skill", summary: "GUI 조작", tags: ["skills"] });
    expect(skill.files.map((f) => f.name)).toEqual(["SKILL.md", "MACOS.md", "ref/BROWSER.md"]);
    expect(drafts[1].doc).toMatchObject({ title: "README", kind: "note", files: [{ name: "README.md", body: "# 안내" }] });
  });

  test("claude.ai synced copies and hidden folders are skipped at any depth", () => {
    expect(draftsFromFolder([{ path: "skills/synced/SKILL.md", text: "x" }])).toEqual([]);
    expect(draftsFromFolder([{ path: "skills/a/.cache/x.md", text: "x" }])).toEqual([]);
  });
});
