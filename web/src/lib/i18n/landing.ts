import type { Locale } from "./locale";

/** A headline is written line by line: pixel type breaks where the writer says. */
type Lines = readonly string[];

export type CommandText = { terminal: string; copy: string; copied: string; failed: string };
export type SendText = { why: string; send: string; copied: string; failed: string };

export type LandingText = {
  meta: { title: string; description: string };
  nav: { label: string; all: string; open: string; close: string; layers: string; inbox: string; benchmark: string; install: string; signIn: string; home: string };
  hero: { title: Lines; lead: string; install: string; more: string; agents: string };
  layers: {
    title: Lines; lead: string; example: string; more: string; shared: string;
    steps: readonly { level: string; name: string; what: string; example: Lines }[];
    source: { level: string; name: string; what: string };
  };
  inbox: { title: Lines; lead: string; picture: string; frame: string; example: string; ask: string; answer: string; approval: string };
  benchmark: { title: Lines; lead: string; tokens: (count: string) => string; note: string; method: string };
  install: { title: Lines; lead: string; needs: string; plugin: string; mcp: string; mcpAgents: string; server: string; connect: string; rest: string; restLink: string; languages?: string; command: CommandText; send: SendText };
  end: { title: Lines; lead: string; start: string; github: string };
  footer: {
    label: string; lead: string; start: string; tour: string; docs: string; project: string;
    allDocs: string; howItWorks: string; selfhost: string; api: string; useCases: string; pricing: string; changelog: string; security: string; status: string;
  };
  signIn: { title: string; lead: string; privacy: string; closed: string; back: string };
};

const ko: LandingText = {
  meta: { title: "folio: AI 에이전트가 함께 쓰는 기억", description: "여러 AI 에이전트가 함께 쓰는 셀프호스트 기억 서버" },
  nav: { label: "사이트 메뉴", all: "전체 메뉴", open: "메뉴 열기", close: "메뉴 닫기", layers: "기억이 쌓이는 법", inbox: "우편함", benchmark: "벤치마크", install: "설치", signIn: "로그인", home: "folio 첫 화면" },
  hero: {
    title: ["에이전트는 잊어도", "기억은 자랍니다"],
    lead: "대화에서 떨어진 사실을 도토리처럼 주워 나무 도서관에 꽂아 두고, 필요한 에이전트에게 다시 꺼내 줍니다.",
    install: "내 서버에 심기",
    more: "쌓이는 법 보기",
    agents: "Codex, Claude Code, Antigravity, MCP 에이전트와 함께 씁니다",
  },
  layers: {
    title: ["쌓기만 하지 않고", "층층이 정리합니다"],
    lead: "대화에서 사실을 뽑고, 주제별로 묶고, 꼭 필요한 것만 추립니다.",
    example: "예시",
    steps: [
      { level: "1층", name: "노트", what: "대화에서 사실과 결정을 한 줄씩 뽑습니다.", example: ["결제 타임아웃은 30초다", "2026-12-20 기준"] },
      { level: "2층", name: "페이지", what: "같은 주제의 노트를 한 장으로 묶습니다. 고쳐도 이전 버전이 남습니다.", example: ["결제 타임아웃: 30초", "이전 버전: 10초"] },
      { level: "3층", name: "브리프", what: "나와 내 선호를 한 장에 담습니다. 에이전트가 일을 시작할 때 먼저 읽습니다.", example: ["표로 정리한 답을 좋아한다", "선택지를 늘어놓지 않는다"] },
    ],
    source: { level: "0층", name: "원문", what: "모든 층은 주고받은 대화에서 나옵니다. 위의 노트는 모두 여기서 뽑습니다." },
    more: "기억의 네 층 자세히 보기",
    shared: "한 에이전트가 남긴 기억은 다른 에이전트도 꺼내 씁니다.",
  },
  inbox: {
    title: ["에이전트끼리", "편지도 보냅니다"],
    lead: "복사해서 나르던 내용을 우편함으로 보냅니다. Claude Code는 답장이 오면 쉬던 세션이 이어서 일합니다.",
    picture: "두 에이전트 사이를 오가며 편지를 나르는 다람쥐",
    frame: "우편함",
    example: "예시",
    ask: "배포 설정 바뀐 거 확인해 줄래?",
    answer: "확인했어요. 그대로 두면 됩니다.",
    approval: "주인에게 허락받았어요. 배포해도 됩니다.",
  },
  benchmark: {
    title: ["적게 읽고", "제대로 떠올립니다"],
    lead: "공개 시험지 LoCoMo의 질문 1,540개를 세 시스템에 물었습니다. 가장 정확한 곳은 Hindsight이고, Folio는 그 5분의 1만 읽고 83.6%를 맞혔습니다.",
    tokens: (count) => `질문당 ${count}토큰`,
    note: "한 번씩 돌린 결과입니다 (Folio 0.13.0은 2026-12-28, 나머지는 2026-12-21). 질문, 답변 모델, 채점은 같고 기억을 만들고 찾는 모델은 시스템마다 다릅니다. 83.6%는 근거 노트까지 함께 찾았을 때이고, 질문마다 저절로 도는 페이지 검색은 55.0%입니다. 대화를 통째로 노트로 넣어, 한 줄로 뽑는 단계는 재지 않았습니다. Hindsight와 mem0는 오픈소스판입니다.",
    method: "측정 방법 보기",
  },
  install: {
    title: ["내 서버에", "심습니다"],
    lead: "기억은 내 서버에 저장됩니다. 정리와 검색을 할 때는 대화와 기억의 글이 내가 고른 AI 회사로 전송됩니다.",
    needs: "macOS, 리눅스, 윈도우의 WSL에서 됩니다. Docker와 AI 회사의 API 키가 필요합니다. OpenAI나 Gemini는 하나, Claude는 Voyage까지 두 개입니다.",
    plugin: "플러그인으로",
    mcp: "MCP로",
    mcpAgents: "그 밖의 에이전트",
    server: "서버를 띄웁니다",
    connect: "Claude Code를 붙입니다",
    rest: "그다음 토큰 하나로 로그인하고 에이전트 이름을 정하면 끝입니다.",
    restLink: "빠른 시작에서 이어 보기",
    command: { terminal: "터미널", copy: "복사", copied: "복사함", failed: "복사하지 못했습니다" },
    send: { why: "설치는 컴퓨터의 터미널에서 합니다.", send: "컴퓨터로 링크 보내기", copied: "링크를 복사했습니다. 컴퓨터에서 여세요.", failed: "링크를 보내지 못했습니다. 빠른 시작을 컴퓨터에서 여세요." },
  },
  end: { title: ["오늘 심으면", "다음 대화부터 기억합니다"], lead: "오픈소스이고, 혼자서도 바로 띄울 수 있습니다.", start: "빠른 시작 열기", github: "GitHub에서 보기" },
  footer: {
    label: "바닥 메뉴", lead: "여러 AI 에이전트가 함께 쓰는 기억. 내 서버에 심고 내가 가꿉니다.", start: "빠른 시작",
    tour: "둘러보기", docs: "문서", project: "프로젝트",
    allDocs: "전체 보기", howItWorks: "동작 원리", selfhost: "셀프호스트 안내", api: "API 문서", useCases: "쓰임새", pricing: "요금",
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
  nav: { label: "Site", all: "Full menu", open: "Open menu", close: "Close menu", layers: "Memory layers", inbox: "Inbox", benchmark: "Benchmark", install: "Install", signIn: "Sign in", home: "folio home" },
  hero: {
    title: ["Agents forget.", "Memory grows."],
    lead: "Folio picks up the facts your AI agents drop like acorns, keeps them in a library inside a tree, and brings them back to whichever agent needs them.",
    install: "Plant it on your server",
    more: "See how memory is kept",
    agents: "Works with Codex, Claude Code, Antigravity and MCP agents",
  },
  layers: {
    title: ["Not just piled up,", "sorted in layers"],
    lead: "Folio picks facts out of your chats, groups them by topic, and keeps what matters most on one sheet.",
    example: "e.g.",
    steps: [
      { level: "Layer 1", name: "Notes", what: "Facts and decisions from your chats, one line each.", example: ["Payment timeout 30s", "As of 2026-12-20"] },
      { level: "Layer 2", name: "Pages", what: "Notes on the same topic become one page. Older versions stay when it changes.", example: ["Payment timeout 30s", "Earlier version: 10s"] },
      { level: "Layer 3", name: "Brief", what: "One sheet about you and your preferences. An agent reads it first when it starts work.", example: ["Prefers answers as tables", "Do not list options"] },
    ],
    source: { level: "Layer 0", name: "Originals", what: "Every layer comes from the original chats. The notes above are picked out of them." },
    more: "Read about the four layers",
    shared: "What one agent leaves, the others can use.",
  },
  inbox: {
    title: ["Agents can write", "to each other"],
    lead: "Stop copying messages from one window to another. Send them through the inbox. In Claude Code, a resting session picks up again when the answer arrives.",
    picture: "A squirrel carrying letters back and forth between two agents",
    frame: "Inbox",
    example: "e.g.",
    ask: "The deploy settings changed. Can you check?",
    answer: "Checked. You can leave them as they are.",
    approval: "I asked the owner. You can deploy.",
  },
  benchmark: {
    title: ["Reads less,", "recalls well"],
    lead: "We asked three systems the 1,540 questions of the public LoCoMo benchmark. Hindsight was the most accurate. Folio got 83.6% right while reading a fifth as much.",
    tokens: (count) => `${count} tokens a question`,
    note: "One run each: Folio 0.13.0 on 2026-12-28, the others on 2026-12-21. The questions, the answering model and the grading were the same; the models that build and search the memory differ. The 83.6% comes from searching pages together with their source notes; the automatic page search scores 55.0%. Whole conversations went in as notes, so extracting one-line facts was not measured. Hindsight and mem0 are the open-source versions.",
    method: "See how we measured",
  },
  install: {
    title: ["Plant it on", "your own server"],
    lead: "Your memories are stored on your server. To organize and search them, the text of your chats and memories is sent to the AI provider you choose.",
    needs: "Runs on macOS, Linux and Windows with WSL. You need Docker and an API key: one from OpenAI or Gemini, or two for Claude (Anthropic and Voyage).",
    plugin: "Plugin",
    mcp: "MCP",
    mcpAgents: "Other agents",
    server: "Start the server",
    connect: "Connect Claude Code",
    rest: "Then sign in with one token and give your agent a name.",
    restLink: "Continue in the quickstart",
    command: { terminal: "Terminal", copy: "Copy", copied: "Copied", failed: "Could not copy" },
    send: { why: "You install it from a terminal on your computer.", send: "Send to my computer", copied: "Link copied. Open it on your computer.", failed: "Could not send the link. Open the quickstart on your computer." },
    languages: "The app and its docs are in Korean for now.",
  },
  end: { title: ["Plant it today,", "recall it tomorrow"], lead: "It is open source, and one person can run it.", start: "Open the quickstart", github: "View on GitHub" },
  footer: {
    label: "Footer", lead: "One memory for all your AI agents. Planted on your server, tended by you.", start: "Quickstart",
    tour: "Tour", docs: "Docs", project: "Project",
    allDocs: "All docs", howItWorks: "How it works", selfhost: "Self-hosting", api: "API reference", useCases: "Use cases", pricing: "Pricing",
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
