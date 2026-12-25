import { render, screen, within } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";

import { DOC_LINKS } from "@/lib/site/docs";

import { SiteFooter } from "./site-footer";

beforeEach(() => {
  // jsdom cannot draw: the picture stays blank here.
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
});

test.each([
  ["ko", "바닥 메뉴", ["둘러보기", "문서", "프로젝트"]],
  ["en", "Footer", ["Tour", "Docs", "Project"]],
] as const)("%s: three groups of links, and every document they lead to exists", (locale, label, titles) => {
  render(<SiteFooter locale={locale} />);
  const menu = within(screen.getByRole("navigation", { name: label }));
  expect(menu.getAllByRole("heading").map((h) => h.textContent)).toEqual(titles);

  const documents = screen
    .getAllByRole("link")
    .map((link) => link.getAttribute("href"))
    .filter((href) => href?.startsWith("/docs/"));
  expect(documents.length).toBeGreaterThan(0);
  const known = DOC_LINKS.map((doc) => doc.href);
  for (const href of documents) expect(known).toContain(href);
});
