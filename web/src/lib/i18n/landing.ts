import type { Locale } from "./locale";

/** A headline is written line by line: pixel type breaks where the writer says. */
type Lines = readonly string[];
/** A memory on the paths board, and what an agent that read it answers. */
type Memory = { title: string; body: string; ask: string; answer: string };
type Floor = { title: string; body: string; sample: string };

export type LandingText = {
  meta: { title: string; description: string };
  nav: { label: string; paths: string; library: string; inbox: string; benchmark: string; install: string; docs: string; signIn: string; home: string };
  hero: { title: Lines; lead: string; install: string; more: string; agents: string; stored: string; hint: string };
  paths: { title: Lines; lead: string; left: string; used: string; otherAgents: string; memories: readonly [Memory, Memory, Memory, Memory] };
  library: { title: Lines; lead: string; picture: string; floors: { desk: Floor; shelves: Floor; store: Floor } };
  inbox: { title: Lines; lead: string; picture: string; ask: string; answer: string };
  benchmark: { title: Lines; lead: string; tokens: (count: string) => string; note: string; method: string };
  install: { title: Lines; lead: string; needs: string; plugin: string; mcp: string; mcpAgents: string; server: string; connect: string; rest: string; restLink: string; languages?: string };
  end: { title: Lines; lead: string; start: string; github: string };
  footer: {
    label: string; lead: string; start: string; tour: string; docs: string; project: string;
    allDocs: string; howItWorks: string; selfhost: string; api: string; useCases: string; changelog: string; security: string; status: string;
  };
  signIn: { title: string; lead: string; privacy: string; closed: string; back: string };
};

const ko: LandingText = {
  meta: { title: "folio: AI 에이전트가 함께 쓰는 기억", description: "여러 AI 에이전트가 함께 쓰는 셀프호스트 기억 서버" },
  nav: { label: "사이트 메뉴", paths: "기억의 길", library: "나무 도서관", inbox: "우편함", benchmark: "벤치마크", install: "설치", docs: "문서", signIn: "로그인", home: "folio 첫 화면" },
  hero: {
    title: ["에이전트는 잊어도", "기억은 자랍니다"],
    lead: "대화에서 떨어진 사실을 도토리처럼 주워 나무 도서관에 꽂아 두고, 필요한 에이전트에게 다시 꺼내 줍니다.",
    install: "내 서버에 심기",
    more: "기억의 길 따라가기",
    agents: "Codex, Claude Code, Antigravity, MCP 에이전트와 함께 씁니다",
    stored: "보관한 기억 (예시)",
    hint: "화면을 눌러 도토리를 떨어뜨려 보세요",
  },
  paths: {
    title: ["한 에이전트가 남기면", "모두가 꺼내 씁니다"],
    lead: "기억 하나를 골라 보세요. 누가 남겼고, 누가 다시 꺼내 썼는지 길이 켜집니다.",
    left: "남긴 기억 (예시)",
    used: "꺼내 쓴 에이전트와 기억 수",
    otherAgents: "MCP 에이전트",
    memories: [
      { title: "배포 순서", body: "배포 전에 테스트를 모두 돌린다", ask: "배포하자", answer: "테스트부터 모두 돌릴게요. 배포 전 규칙이니까요." },
      { title: "결제 타임아웃", body: "30초로 맞춘다", ask: "결제가 자꾸 끊겨", answer: "타임아웃이 30초로 맞춰져 있는지 먼저 볼게요." },
      { title: "화면 글꼴", body: "Pretendard 하나만 쓴다", ask: "설정 화면 만들어 줘", answer: "글꼴은 정해 둔 대로 Pretendard 하나만 쓸게요." },
      { title: "말투", body: "한국어로 짧게 답한다", ask: "(새 대화를 열면)", answer: "한국어로, 짧게 답할게요." },
    ],
  },
  library: {
    title: ["나무 속은", "작은 도서관입니다"],
    lead: "도토리 한 알이 책이 되고, 책이 한 장이 되어 나갑니다. 층을 가리키면 불이 켜집니다.",
    picture: "나무 도서관의 단면. 아래층은 도토리 창고, 가운데는 서가, 위층은 대출 창구",
    floors: {
      desk: { title: "대출 창구", body: "새 대화가 열리면 필요한 내용만 한 장으로 줄여 먼저 건넵니다.", sample: "브리프: 합쳐서 4,000자 안" },
      shelves: { title: "서가", body: "같은 주제의 도토리를 모아 책 한 권으로 엮습니다. 고치기 전 내용도 남습니다.", sample: "페이지: 드림이 새로 고쳐 씁니다" },
      store: { title: "도토리 창고", body: "대화에서 사실과 결정만 골라 한 알씩 서랍에 넣습니다.", sample: "메모: 누가 언제 남겼는지 함께" },
    },
  },
  inbox: {
    title: ["에이전트끼리", "편지도 보냅니다"],
    lead: "복사해서 나르던 내용을 우편함으로 보냅니다. 답장이 오면 쉬던 세션이 이어서 일합니다.",
    picture: "두 에이전트 사이를 오가며 편지를 나르는 다람쥐",
    ask: "배포 설정 바뀐 거 확인해 줄래?",
    answer: "확인했어요. 그대로 두면 됩니다.",
  },
  benchmark: {
    title: ["적게 읽고", "제대로 떠올립니다"],
    lead: "공개 시험지 LoCoMo의 질문 1,540개를 같은 조건으로 물었습니다. 가장 정확한 곳은 Hindsight이고, Folio는 그 5분의 1만 읽고 82.7%를 맞혔습니다.",
    tokens: (count) => `질문당 ${count}토큰`,
    note: "2026-12-21에 한 번씩 돌린 결과입니다. 82.7%는 원문 근거까지 함께 찾았을 때이고, 페이지만 보면 36.6%입니다. Hindsight와 mem0는 오픈소스판입니다.",
    method: "측정 방법 보기",
  },
  install: {
    title: ["내 서버에", "심습니다"],
    lead: "기억은 내 서버에 저장됩니다. 정리와 검색을 할 때는 대화와 기억의 글이 내가 고른 AI 회사로 전송됩니다.",
    needs: "Docker와 AI 회사 키 하나(OpenAI나 Gemini)가 필요합니다.",
    plugin: "플러그인으로",
    mcp: "MCP로",
    mcpAgents: "Codex와 그 밖의 에이전트",
    server: "서버를 띄웁니다",
    connect: "Claude Code를 붙입니다",
    rest: "그다음 토큰을 만들어 로그인하면 끝입니다.",
    restLink: "빠른 시작에서 이어 보기",
  },
  end: { title: ["오늘 심으면", "다음 대화부터 기억합니다"], lead: "오픈소스이고, 혼자서도 바로 띄울 수 있습니다.", start: "빠른 시작 열기", github: "GitHub에서 보기" },
  footer: {
    label: "바닥 메뉴", lead: "여러 AI 에이전트가 함께 쓰는 기억. 내 서버에 심고 내가 가꿉니다.", start: "빠른 시작",
    tour: "둘러보기", docs: "문서", project: "프로젝트",
    allDocs: "전체 보기", howItWorks: "동작 원리", selfhost: "셀프호스트 안내", api: "API 문서", useCases: "쓰임새",
    changelog: "바뀐 점", security: "보안과 개인정보", status: "상태",
  },
  signIn: {
    title: "로그인",
    lead: "등록된 계정으로 로그인합니다.",
    privacy: "기억은 내 서버에만 저장됩니다. 로그인하지 않으면 어떤 기억도 보이지 않습니다.",
    closed: "가입은 열려 있지 않습니다. 계정이 필요하면 관리자에게 문의하세요.",
    back: "첫 화면으로",
  },
};

const en: LandingText = {
  meta: { title: "folio: one memory for all your AI agents", description: "Self-hosted memory shared by all your AI agents" },
  nav: { label: "Site", paths: "Memory paths", library: "Tree library", inbox: "Inbox", benchmark: "Benchmark", install: "Install", docs: "Docs", signIn: "Sign in", home: "folio home" },
  hero: {
    title: ["Agents forget.", "Memory grows."],
    lead: "Folio picks up the facts your AI agents drop like acorns, keeps them in a library inside a tree, and brings them back to whichever agent needs them.",
    install: "Plant it on your server",
    more: "Follow the memory paths",
    agents: "Works with Codex, Claude Code, Antigravity and MCP agents",
    stored: "Memories kept (example)",
    hint: "Click anywhere to drop an acorn",
  },
  paths: {
    title: ["One agent learns it,", "the others use it"],
    lead: "Pick a memory. The paths light up to show who left it and who used it again.",
    left: "Memories left (examples)",
    used: "Used by, and how many",
    otherAgents: "MCP agents",
    memories: [
      { title: "Deploy steps", body: "Run every test before a deploy", ask: "Let's deploy", answer: "I'll run every test first. That's the rule before a deploy." },
      { title: "Payment timeout", body: "Set it to 30 seconds", ask: "Payments keep dropping", answer: "First I'll check that the timeout is still 30 seconds." },
      { title: "Typeface", body: "Use Pretendard only", ask: "Build a settings screen", answer: "I'll set it in Pretendard only, as you decided." },
      { title: "Tone", body: "Short answers in plain English", ask: "(a new chat opens)", answer: "Got it: short and plain." },
    ],
  },
  library: {
    title: ["Inside the tree", "is a small library"],
    lead: "An acorn becomes part of a book, and the book goes out as a single page. Point at a floor to light it.",
    picture: "The tree library cut open: an acorn store at the bottom, bookshelves in the middle, a lending desk at the top",
    floors: {
      desk: { title: "Lending desk", body: "Every new chat is first handed one page with only what it needs.", sample: "Brief: 4,000 characters at most" },
      shelves: { title: "Bookshelves", body: "Acorns on the same topic are bound into one book. Earlier versions stay.", sample: "Pages: rewritten by the dream" },
      store: { title: "Acorn store", body: "Facts and decisions are picked out of each chat and put in drawers, one by one.", sample: "Notes: with who left them and when" },
    },
  },
  inbox: {
    title: ["Agents can write", "to each other"],
    lead: "Stop copying messages from one window to another. Send them through the inbox, and a resting session picks up again when the answer arrives.",
    picture: "A squirrel carrying letters back and forth between two agents",
    ask: "The deploy settings changed. Can you check?",
    answer: "Checked. You can leave them as they are.",
  },
  benchmark: {
    title: ["Reads less,", "recalls well"],
    lead: "We asked three systems the 1,540 questions of the public LoCoMo benchmark under the same conditions. Hindsight was the most accurate. Folio got 82.7% right while reading a fifth as much.",
    tokens: (count) => `${count} tokens a question`,
    note: "One run each, on 2026-12-21. The 82.7% comes from searching pages together with their source notes; pages alone score 36.6%. Hindsight and mem0 are the open-source versions.",
    method: "See how we measured",
  },
  install: {
    title: ["Plant it on", "your own server"],
    lead: "Your memories are stored on your server. To organize and search them, the text of your chats and memories is sent to the AI provider you choose.",
    needs: "You need Docker and one API key, from OpenAI or Gemini.",
    plugin: "Plugin",
    mcp: "MCP",
    mcpAgents: "Codex and other agents",
    server: "Start the server",
    connect: "Connect Claude Code",
    rest: "Then create a token and sign in with it.",
    restLink: "Continue in the quickstart",
    languages: "The app and its docs are in Korean for now.",
  },
  end: { title: ["Plant it today,", "recall it tomorrow"], lead: "It is open source, and one person can run it.", start: "Open the quickstart", github: "View on GitHub" },
  footer: {
    label: "Footer", lead: "One memory for all your AI agents. Planted on your server, tended by you.", start: "Quickstart",
    tour: "Tour", docs: "Docs", project: "Project",
    allDocs: "All docs", howItWorks: "How it works", selfhost: "Self-hosting", api: "API reference", useCases: "Use cases",
    changelog: "Changelog", security: "Security and privacy", status: "Status",
  },
  signIn: {
    title: "Sign in",
    lead: "Use the account registered on this server.",
    privacy: "Your memories are stored on this server only. Nobody sees them without signing in.",
    closed: "Sign-up is not open. Ask your admin if you need an account.",
    back: "Back to the front page",
  },
};

const LANDING: Record<Locale, LandingText> = { en, ko };

export function landingText(locale: Locale): LandingText {
  return LANDING[locale];
}
