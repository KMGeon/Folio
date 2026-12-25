import { existsSync } from "node:fs";
import { parseOutlineFromMarkdown } from "@astryxdesign/core/Outline";
import { createMarkdownHeadingLinks } from "@astryxdesign/core/Markdown/plugins";
import { describe, expect, test } from "vitest";

import { DOC_PAGES } from "@/content/docs.gen";

import { API_SECTIONS } from "@/lib/api-docs";

import { parseBenchmark } from "./benchmark";
import { DOC_LINKS, locateDoc } from "./docs";
import { SITE_MENU } from "./menu";
import { searchDocs } from "./search";
import { buildSearchIndex } from "./search-index";
import { parseSequence } from "./sequence";
import { USE_CASES, caseHref } from "./use-cases";

const plugins = [createMarkdownHeadingLinks()];
const docPaths = Object.keys(DOC_PAGES).map((slug) => `/docs/${slug}`);
const apiPaths = ["/docs/api", ...API_SECTIONS.map((s) => `/docs/api/${s.id}`)];
const PAGES = new Set(["/", "/docs", ...apiPaths, "/pricing", "/status", "/use-cases", ...docPaths, ...USE_CASES.map(caseHref)]);
const headingIds = (path: string) => {
  const page = Object.entries(DOC_PAGES).find(([slug]) => path === `/docs/${slug}`)?.[1];
  return page ? parseOutlineFromMarkdown(page.body, { plugins }).map((h) => h.id) : [];
};

describe("public site links", () => {
  test("every menu entry and every use case's next step opens a page that exists", () => {
    const hrefs = [
      ...SITE_MENU.map((m) => m.href),
      ...USE_CASES.map((u) => u.next.href),
    ].filter((href) => href.startsWith("/"));
    expect(hrefs.filter((href) => !PAGES.has(href))).toEqual([]);
  });

  test("every doc is listed once, and nothing else is", () => {
    expect(DOC_LINKS.map((d) => d.href).sort()).toEqual([...apiPaths, ...docPaths].sort());
  });

  test.each(Object.entries(DOC_PAGES))("links, headings and pictures inside %s exist", (slug, { body }) => {
    for (const [, target] of body.matchAll(/\]\((\/[^)\s]*|#[^)\s]*)\)/g)) {
      if (target.startsWith("/docs/assets/")) {
        expect(existsSync(`public${target}`), target).toBe(true);
        continue;
      }
      const [path, hash] = target.split("#");
      const page = path || `/docs/${slug}`;
      expect(PAGES, target).toContain(page);
      if (hash) expect(headingIds(page), target).toContain(decodeURIComponent(hash));
    }
  });
});

describe("locateDoc", () => {
  test("knows the tab, and the page before and after across tabs", () => {
    const here = locateDoc("/docs/how-it-works");
    expect(here?.tab.label).toBe("핵심 개념");
    expect(here?.previous?.href).toBe("/docs/glossary");
    expect(here?.next?.href).toBe("/docs/memory-layers");
    expect(locateDoc(DOC_LINKS[0].href)?.previous).toBeUndefined();
    expect(locateDoc("/docs")).toBeNull();
  });
});

describe("docs search", () => {
  const index = buildSearchIndex();
  const top = (query: string) => searchDocs(index, query)[0]?.href;

  test("every entry opens a heading that exists", () => {
    for (const { href } of index) {
      const [path, hash] = href.split("#");
      expect(PAGES, href).toContain(path);
      if (hash && !path.startsWith("/docs/api")) expect(headingIds(path), href).toContain(hash);
    }
  });

  test("a page's name comes first, a heading leads to its place", () => {
    expect(top("브리프")).toBe("/docs/brief");
    expect(top("Hermes")).toBe("/docs/hermes");
    expect(top("백업에서 되살리기")).toBe("/docs/selfhost#백업에서-되살리기");
    expect(top("/recall")).toBe("/docs/api/read#recall");
  });

  test("every word must match, and nothing typed finds nothing", () => {
    expect(searchDocs(index, "웹훅 서명").every((e) => /서명/.test(`${e.heading}${e.text}`))).toBe(true);
    expect(searchDocs(index, "웹훅 없는낱말")).toEqual([]);
    expect(searchDocs(index, "  ")).toEqual([]);
  });
});

describe("parseBenchmark", () => {
  test("reads the numbers of the benchmark doc", () => {
    const code = /```benchmark\n([\s\S]*?)```/.exec(DOC_PAGES.benchmark.body)?.[1] ?? "";
    expect(parseBenchmark(code)?.rows).toHaveLength(5);
  });

  test("gives up on anything else", () => {
    expect(parseBenchmark("그림")).toBeNull();
    expect(parseBenchmark('{"title":"가","rows":[]}')).toBeNull();
    expect(parseBenchmark('{"title":"가","rows":[{"system":"나","accuracy":1}]}')).toBeNull();
  });
});

describe("parseSequence", () => {
  test("reads people and arrows", () => {
    expect(
      parseSequence("sequenceDiagram\n  participant A as 가\n  participant B as 나\n  A->>B: 보내기\n  B-->>A: 답장\n"),
    ).toEqual({
      people: ["가", "나"],
      messages: [
        { from: 0, to: 1, text: "보내기", dashed: false },
        { from: 1, to: 0, text: "답장", dashed: true },
      ],
    });
  });

  test("gives up on what it cannot draw in full", () => {
    expect(parseSequence("graph TD\n A-->B")).toBeNull();
    expect(parseSequence("sequenceDiagram\n participant A as 가\n A->>Z: 없는 사람")).toBeNull();
    expect(parseSequence("sequenceDiagram\n participant A as 가\n loop 계속\n end")).toBeNull();
  });

  test("draws every diagram in the docs", () => {
    const diagrams = Object.values(DOC_PAGES).flatMap((p) => [...p.body.matchAll(/```mermaid\n([\s\S]*?)```/g)]);
    expect(diagrams.length).toBeGreaterThan(0);
    for (const [, code] of diagrams) expect(parseSequence(code)).not.toBeNull();
  });
});
