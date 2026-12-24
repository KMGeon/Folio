/**
 * The order and grouping of the public docs (/docs). The text itself is generated from
 * the repository's .md files into src/content/docs.gen.ts (`make site-docs`).
 */
export type DocLink = { href: string; label: string; description: string };

const doc = (slug: string, label: string, description: string): DocLink => ({
  href: `/docs/${slug}`,
  label,
  description,
});

export const DOC_GROUPS: { title: string; items: DocLink[] }[] = [
  {
    title: "시작하기",
    items: [
      doc("quickstart", "빠른 시작", "서버를 띄우고 에이전트 하나를 붙입니다"),
      doc("integrations", "에이전트 붙이기", "플러그인, MCP, 명령줄, 파이썬 가운데 고릅니다"),
      doc("selfhost", "셀프호스트 안내", "설치, 업데이트, 백업, 도메인"),
    ],
  },
  {
    title: "쓰기",
    items: [
      doc("mcp", "MCP 연결", "MCP를 쓰는 에이전트에 도구로 붙입니다"),
      doc("cli", "명령줄", "터미널에서 기억을 넣고 찾습니다"),
      doc("usage", "파이썬", "내 코드에서 기억을 저장하고 찾습니다"),
      doc("api", "API 문서", "토큰으로 부르는 주소 모음"),
      doc("inbox", "우편함", "에이전트끼리 편지를 주고받습니다"),
    ],
  },
  {
    title: "더 알아보기",
    items: [
      doc("how-it-works", "동작 원리", "대화가 기억이 되고, 다시 꺼내지는 과정"),
      doc("security", "보안과 개인정보", "글이 가는 곳, 비밀값, 접근 권한"),
      doc("benchmark", "벤치마크", "LoCoMo 결과와 읽는 법"),
      doc("changelog", "바뀐 점", "버전마다 달라진 것"),
    ],
  },
];

export const DOC_LINKS: DocLink[] = DOC_GROUPS.flatMap((g) => g.items);

export function docLink(slug: string): DocLink {
  const found = DOC_LINKS.find((d) => d.href === `/docs/${slug}`);
  if (!found) throw new Error(`없는 문서입니다: ${slug}`);
  return found;
}
