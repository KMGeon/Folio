import type { Locale } from "@/lib/i18n/locale";
import { menuWords } from "@/lib/i18n/site-menu";

import { DOC_TABS, docLink, tabLinks, type DocLink } from "./docs";
import { USE_CASES, caseHref } from "./use-cases";

export const GITHUB_URL = "https://github.com/KMGeon/Folio";

/** One entry of the public header: a menu that opens, or a plain link. */
export type SiteMenu = { label: string; items: DocLink[] } | { label: string; href: string };

export const SITE_MENUS: SiteMenu[] = [
  {
    label: "문서",
    items: [
      { href: "/docs", label: "전체 보기", description: "모든 문서를 한 화면에서 훑어봅니다" },
      // One entry per tab of the docs: it opens the tab's first page.
      ...DOC_TABS.map((tab) => ({ href: tabLinks(tab)[0].href, label: tab.label, description: tab.description })),
    ],
  },
  {
    label: "개발자",
    items: [
      docLink("api"),
      docLink("mcp"),
      docLink("cli"),
      docLink("security"),
      { href: "/status", label: "상태", description: "이 서버가 지금 답하는지 봅니다" },
    ],
  },
  {
    label: "쓰임새",
    items: USE_CASES.map((u) => ({ href: caseHref(u), label: u.label, description: u.summary })),
  },
  { label: "벤치마크", href: "/docs/benchmark" },
  { label: "요금", href: "/pricing" },
  {
    label: "자료",
    items: [
      docLink("quickstart"),
      docLink("how-it-works"),
      docLink("selfhost"),
      docLink("changelog"),
      { href: GITHUB_URL, label: "GitHub", description: "소스 코드, 이슈, 릴리스" },
    ],
  },
];

/** The same menu in the visitor's language. */
export function siteMenus(locale: Locale): SiteMenu[] {
  return SITE_MENUS.map((menu) => {
    const { label } = menuWords(locale, menu.label);
    if ("href" in menu) return { label, href: menu.href };
    return { label, items: menu.items.map((item) => ({ ...item, ...menuWords(locale, item.label, item.description) })) };
  });
}
