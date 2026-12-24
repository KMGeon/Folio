import { createMarkdownHeadingLinks } from "@astryxdesign/core/Markdown/plugins";
import { parseOutlineFromMarkdown } from "@astryxdesign/core/Outline";

import { DOC_PAGES } from "@/content/docs.gen";
import { API_SECTIONS } from "@/lib/api-docs";

import { DOC_LINKS } from "./docs";
import { plainText, type SearchEntry } from "./search";

const PLUGINS = [createMarkdownHeadingLinks()];

/**
 * Every doc cut at its headings, in reading order. It carries the text of all docs, so the
 * search box loads this file only once it is opened (docs-search.tsx).
 */
export function buildSearchIndex(): SearchEntry[] {
  return DOC_LINKS.flatMap((link) => {
    const slug = link.href.replace("/docs/", "");
    const section = API_SECTIONS.find((s) => slug === `api/${s.id}`);
    if (section) {
      return [
        { href: link.href, page: link.label, heading: null, text: link.description },
        ...section.endpoints.map((e) => ({
          href: `${link.href}#${e.id}`,
          page: link.label,
          heading: `${e.method} ${e.path}`,
          text: [e.summary, e.description, ...[...(e.query ?? []), ...(e.body ?? [])].map((p) => p.name)].filter(Boolean).join(" "),
        })),
      ];
    }
    const body = Object.hasOwn(DOC_PAGES, slug) ? DOC_PAGES[slug as keyof typeof DOC_PAGES].body : "";
    return [...cutAtHeadings(link.href, link.label, link.description, body)];
  });
}

function* cutAtHeadings(href: string, page: string, description: string, body: string): Generator<SearchEntry> {
  const ids = parseOutlineFromMarkdown(body, { plugins: PLUGINS }).map((h) => h.id);
  let heading: string | null = null;
  let id = "";
  let lines: string[] = [];
  let seen = 0;
  let inCode = false;
  const entry = (): SearchEntry => ({
    href: id ? `${href}#${id}` : href,
    page,
    heading,
    text: plainText(heading ? lines.join("\n") : `${description}\n${lines.join("\n")}`),
  });
  for (const line of body.split("\n")) {
    if (line.startsWith("```")) inCode = !inCode;
    const found = inCode ? null : /^#{1,6}\s+(.+)$/.exec(line);
    if (!found) {
      lines.push(line);
      continue;
    }
    yield entry();
    heading = plainText(found[1]);
    id = ids[seen++] ?? "";
    lines = [];
  }
  yield entry();
}
