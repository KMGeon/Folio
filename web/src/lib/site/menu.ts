import { docLink, type DocLink } from "./docs";
import { USE_CASES, caseHref } from "./use-cases";

export const GITHUB_URL = "https://github.com/KMGeon/Folio";

/** One entry of the public header: a menu that opens, or a plain link. */
export type SiteMenu = { label: string; items: DocLink[] } | { label: string; href: string };

export const SITE_MENUS: SiteMenu[] = [
  {
    label: "개발자",
    items: [
      { href: "/docs", label: "문서", description: "설치부터 사용법까지 한곳에서 봅니다" },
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
