/**
 * The order and grouping of the public docs (/docs): tabs, the groups in each tab's side
 * list, and the pages in them. The text itself is generated from the repository's .md
 * files into src/content/docs.gen.ts (`make site-docs`).
 */
import { API_SECTIONS } from "@/lib/api-docs";

export type DocLink = { href: string; label: string; description: string };
export type DocGroup = { title: string; items: DocLink[] };
export type DocTab = { key: string; label: string; description: string; groups: DocGroup[] };

const doc = (slug: string, label: string, description: string): DocLink => ({
  href: `/docs/${slug}`,
  label,
  description,
});

export const DOC_TABS: DocTab[] = [
  {
    key: "start",
    label: "시작하기",
    description: "서버를 띄우고 에이전트 하나를 붙입니다",
    groups: [
      {
        title: "처음이라면",
        items: [
          doc("introduction", "Folio 소개", "무엇이 달라지고, 누구에게 맞는지 봅니다"),
          doc("agent-install", "에이전트에게 설치 맡기기", "글 한 줄을 붙여 넣으면 Claude Code나 Codex가 설치합니다"),
          doc("quickstart", "빠른 시작", "서버를 띄우고 에이전트 하나를 붙입니다"),
          doc("integrations", "에이전트 붙이기", "자동 저장, 기억 검색, 편지 받기에 맞춰 연결하고 확인합니다"),
          doc("faq", "자주 묻는 질문", "비용, 기억, 에이전트에 대해 많이 묻는 것"),
          doc("glossary", "용어 모음", "문서와 화면에 나오는 말의 뜻"),
        ],
      },
    ],
  },
  {
    key: "concepts",
    label: "핵심 개념",
    description: "대화가 기억이 되고 다시 꺼내지는 과정",
    groups: [
      {
        title: "원리",
        items: [
          doc("how-it-works", "동작 원리", "대화가 기억이 되고, 다시 꺼내지는 과정"),
          doc("memory-layers", "기억의 네 층", "원문, 노트, 페이지, 브리프가 하는 일"),
          doc("dream", "드림", "새 노트로 페이지와 브리프를 고치는 작업"),
          doc("search", "검색이 도는 방식", "뜻과 낱말로 찾고 순위를 매기는 순서"),
          doc("brief", "브리프", "에이전트가 세션마다 먼저 읽는 나 프로필"),
          doc("profiles", "기억 칸", "회사 기억과 개인 기억을 나눕니다"),
        ],
      },
      {
        title: "기억 다루기",
        items: [
          doc("add-memory", "기억 넣기", "말, 명령줄, 파이썬, HTTP로 남깁니다"),
          doc("search-memory", "기억 찾기", "말, 명령줄, 파이썬, HTTP로 찾습니다"),
          doc("update-memory", "기억 고치기", "바뀐 사실을 알리고 예전 내용을 봅니다"),
          doc("delete-memory", "기억 가리기", "남으면 안 되는 문구를 가립니다"),
        ],
      },
    ],
  },
  {
    key: "agents",
    label: "에이전트 연결",
    description: "플러그인, MCP, 명령줄, 우편함",
    groups: [
      {
        title: "플러그인",
        items: [
          doc("claude-code", "Claude Code", "설치하면 기억을 저절로 넣고 꺼냅니다"),
          doc("codex", "Codex", "설치하고 훅을 허락하면 저절로 됩니다"),
          doc("antigravity", "Antigravity", "Antigravity 명령줄에 붙입니다"),
        ],
      },
      {
        title: "직접 부르기",
        items: [
          doc("mcp", "MCP 연결", "MCP를 쓰는 에이전트에 도구로 붙입니다"),
          doc("cli", "명령줄", "터미널에서 기억을 넣고 찾습니다"),
          doc("usage", "파이썬", "내 코드에서 기억을 저장하고 찾습니다"),
        ],
      },
      {
        title: "우편함",
        items: [
          doc("inbox", "우편함", "에이전트끼리 편지를 주고받습니다"),
          doc("inbox-webhook", "웹훅으로 편지 받기", "편지가 오면 내 주소로 바로 받습니다"),
          doc("hermes", "Hermes에 Folio 붙이기", "기억 플러그인을 켜고, 웹훅과 MCP 도구로 편지를 주고받습니다"),
        ],
      },
    ],
  },
  {
    key: "cookbook",
    label: "따라 하기",
    description: "처음부터 끝까지 그대로 해 보는 예제",
    groups: [
      {
        title: "쓰는 사람",
        items: [
          doc("cookbook-two-computers", "회사와 집 컴퓨터에서 같이 쓰기", "기억은 함께, 회사 일과 개인 일은 따로"),
          doc("cookbook-import-notes", "가지고 있던 메모 옮기기", "마크다운 폴더를 기억으로 넣습니다"),
        ],
      },
      {
        title: "만드는 사람",
        items: [
          doc("cookbook-chatbot", "내 챗봇에 기억 붙이기", "찾고, 답하고, 대화를 올리는 파이썬 코드"),
          doc("cookbook-daily-script", "매일 도는 스크립트의 결과 남기기", "백업과 점검 결과를 기억에 남깁니다"),
          doc("cookbook-two-agents", "두 에이전트가 일 나눠 하기", "편지로 일을 맡기고 결과를 받습니다"),
        ],
      },
    ],
  },
  {
    key: "selfhost",
    label: "서버 운영",
    description: "설치, 설정, 계정, 백업, 문제 해결",
    groups: [
      {
        title: "설치와 설정",
        items: [
          doc("selfhost", "셀프호스트 안내", "설치, 업데이트, 백업, 도메인"),
          doc("ai-models", "AI 모델 고르기", "정리와 검색에 쓸 회사와 모델"),
          doc("configuration", "서버 설정값", ".env에 적는 값과 뜻"),
        ],
      },
      {
        title: "관리",
        items: [
          doc("accounts", "계정과 토큰", "사람과 에이전트가 들어오는 방법"),
          doc("security", "보안과 개인정보", "글이 가는 곳, 비밀값, 접근 권한"),
          doc("troubleshooting", "문제 해결", "증상별로 무엇을 볼지"),
        ],
      },
    ],
  },
  {
    key: "api",
    label: "API",
    description: "에이전트와 스크립트가 토큰으로 부르는 주소",
    groups: [
      { title: "기본", items: [doc("api", "API 문서", "인증, 오류, 주소 전체 목록")] },
      { title: "주소", items: API_SECTIONS.map((s) => doc(`api/${s.id}`, s.title, s.summary)) },
    ],
  },
  {
    key: "releases",
    label: "릴리스",
    description: "버전마다 달라진 것과 측정 결과",
    groups: [
      {
        title: "바뀐 점",
        items: [
          doc("changelog", "바뀐 점", "서버 버전마다 달라진 것"),
          doc("plugin-changelog", "플러그인 바뀐 점", "에이전트 플러그인 버전마다 달라진 것"),
        ],
      },
      { title: "성능", items: [doc("benchmark", "벤치마크", "LoCoMo 결과와 읽는 법")] },
    ],
  },
];

/** Every page once, in reading order. */
export const DOC_LINKS: DocLink[] = DOC_TABS.flatMap(tabLinks);

export function tabLinks(tab: DocTab): DocLink[] {
  return tab.groups.flatMap((g) => g.items);
}

export function docLink(slug: string): DocLink {
  const found = DOC_LINKS.find((d) => d.href === `/docs/${slug}`);
  if (!found) throw new Error(`없는 문서입니다: ${slug}`);
  return found;
}

/** Where a docs address sits: its tab, its group, and the pages before and after it. Null for /docs itself. */
export function locateDoc(
  pathname: string,
): { tab: DocTab; group: DocGroup; link: DocLink; previous?: DocLink; next?: DocLink } | null {
  for (const tab of DOC_TABS) {
    for (const group of tab.groups) {
      const link = group.items.find((item) => item.href === pathname);
      if (!link) continue;
      const at = DOC_LINKS.indexOf(link);
      return { tab, group, link, previous: DOC_LINKS[at - 1], next: DOC_LINKS[at + 1] };
    }
  }
  return null;
}
