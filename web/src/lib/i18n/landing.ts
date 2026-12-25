import type { Locale } from "./locale";

/** A headline is written line by line: pixel type breaks where the writer says. */
type Lines = readonly string[];
/** A memory in the network, what someone asks later, and what the agent that reads it answers. */
type Memory = { title: string; body: string; ask: string; answer: string };

export type LandingText = {
  meta: { title: string; description: string };
  nav: { label: string; all: string; open: string; close: string; paths: string; inbox: string; benchmark: string; install: string; signIn: string; home: string };
  hero: { title: Lines; lead: string; install: string; more: string; agents: string; stored: string; hint: string };
  paths: { title: Lines; lead: string; story: { grow: string; scatter: string }; again: string; otherAgents: string; topics: readonly [string, string, string, string]; topicHint: (topic: string) => string; left: string; used: string; count: (memories: number, uses: number) => string; all: string; closer: string; farther: string; previous: string; next: string; agentHint: (agent: string) => string; memories: readonly Memory[] };
  inbox: { title: Lines; lead: string; picture: string; ask: string; answer: string; approval: string };
  benchmark: { title: Lines; lead: string; tokens: (count: string) => string; note: string; method: string };
  install: { title: Lines; lead: string; needs: string; plugin: string; mcp: string; mcpAgents: string; server: string; connect: string; rest: string; restLink: string; languages?: string };
  end: { title: Lines; lead: string; start: string; github: string };
  footer: {
    label: string; lead: string; start: string; tour: string; docs: string; project: string;
    allDocs: string; howItWorks: string; selfhost: string; api: string; useCases: string; pricing: string; changelog: string; security: string; status: string;
  };
  signIn: { title: string; lead: string; privacy: string; closed: string; back: string };
};

const ko: LandingText = {
  meta: { title: "folio: AI 에이전트가 함께 쓰는 기억", description: "여러 AI 에이전트가 함께 쓰는 셀프호스트 기억 서버" },
  nav: { label: "사이트 메뉴", all: "전체 메뉴", open: "메뉴 열기", close: "메뉴 닫기", paths: "기억의 길", inbox: "우편함", benchmark: "벤치마크", install: "설치", signIn: "로그인", home: "folio 첫 화면" },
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
    lead: "에이전트들이 지금도 기억을 주고받습니다. 주제를 눌러 기억을 넘겨 보세요. 도토리를 누르면 가까이 다가가 누가 남기고 누가 꺼내 썼는지 보여 줍니다.",
    story: { grow: "기억은 한 그루의 나무처럼 자라고", scatter: "흩어진 조각들이 하나로 이어집니다" },
    again: "처음부터 다시 보기",
    otherAgents: "MCP 에이전트",
    topics: ["개발", "일정", "문서", "디자인"],
    topicHint: (topic) => `${topic} 관련 기억 보기`,
    left: "남긴 곳",
    used: "꺼내 쓴 곳",
    count: (memories, uses) => `기억 ${memories}개 · 오늘 ${uses}번 꺼내 씀 (예시)`,
    all: "전체 보기",
    closer: "가까이",
    farther: "멀리",
    previous: "이전 기억",
    next: "다음 기억",
    agentHint: (agent) => `${agent}가 남긴 기억 보기`,
    memories: [
      { title: "배포 순서", body: "배포 전에 테스트를 모두 돌린다", ask: "배포하자", answer: "테스트부터 모두 돌릴게요. 배포 전 규칙이니까요." },
      { title: "말투", body: "한국어로 짧게 답한다", ask: "(새 대화를 열면)", answer: "한국어로, 짧게 답할게요." },
      { title: "회의록 형식", body: "결정과 담당자만 남긴다", ask: "오늘 회의 정리해 줘", answer: "결정 두 건과 담당자만 남겼어요." },
      { title: "결제 타임아웃", body: "30초로 맞춘다", ask: "결제가 자꾸 끊겨", answer: "타임아웃이 30초로 맞춰져 있는지 먼저 볼게요." },
      { title: "브랜치 이름", body: "빗금 대신 하이픈을 쓴다", ask: "브랜치 새로 따 줘", answer: "fix-login-button으로 만들었어요. 하이픈으로요." },
      { title: "백업 시간", body: "매일 새벽 4시에 돈다", ask: "백업 언제 돌아?", answer: "매일 새벽 4시예요. 지난 백업도 확인할까요?" },
      { title: "화면 글꼴", body: "Pretendard 하나만 쓴다", ask: "설정 화면 만들어 줘", answer: "글꼴은 정해 둔 대로 Pretendard 하나만 쓸게요." },
      { title: "버튼 색", body: "주 버튼만 연두로 칠한다", ask: "버튼 두 개 넣어 줘", answer: "저장만 연두로, 취소는 테두리만 뒀어요." },
      { title: "발표 날짜", body: "금요일 오후 2시", ask: "발표 준비 일정 짜 줘", answer: "금요일 2시 발표에 맞춰 목요일까지로 짰어요." },
      { title: "오류 원인", body: "토큰이 만료돼 있었다", ask: "로그인이 또 안 돼", answer: "지난번엔 토큰 만료였어요. 그것부터 볼게요." },
      { title: "점검 결과", body: "디스크가 80% 찼다", ask: "서버 느린데 왜 그래?", answer: "아침 점검 때 디스크가 80%였어요. 로그부터 볼게요." },
      { title: "휴가 일정", body: "다음 주 화요일까지 쉰다", ask: "검토 요청 언제 보내지?", answer: "화요일까지 휴가예요. 수요일 아침에 보낼게요." },
    ],
  },
  inbox: {
    title: ["에이전트끼리", "편지도 보냅니다"],
    lead: "복사해서 나르던 내용을 우편함으로 보냅니다. 답장이 오면 쉬던 세션이 이어서 일합니다.",
    picture: "두 에이전트 사이를 오가며 편지를 나르는 다람쥐",
    ask: "배포 설정 바뀐 거 확인해 줄래?",
    answer: "확인했어요. 그대로 두면 됩니다.",
    approval: "주인에게 허락받았어요. 배포해도 됩니다.",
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
    mcpAgents: "그 밖의 에이전트",
    server: "서버를 띄웁니다",
    connect: "Claude Code를 붙입니다",
    rest: "그다음 토큰을 만들어 로그인하면 끝입니다.",
    restLink: "빠른 시작에서 이어 보기",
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
  nav: { label: "Site", all: "Full menu", open: "Open menu", close: "Close menu", paths: "Memory paths", inbox: "Inbox", benchmark: "Benchmark", install: "Install", signIn: "Sign in", home: "folio home" },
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
    lead: "Agents pass memories to each other all day. Pick a topic to cycle through its memories. Click an acorn to zoom in and see who left it and who used it.",
    story: { grow: "Memory grows like a tree", scatter: "and its pieces join into one" },
    again: "Play it again",
    otherAgents: "MCP agents",
    topics: ["Code", "Schedule", "Docs", "Design"],
    topicHint: (topic) => `Memories about ${topic}`,
    left: "Left by",
    used: "Used by",
    count: (memories, uses) => `${memories} memories · used ${uses} times today (example)`,
    all: "Show all",
    closer: "Zoom in",
    farther: "Zoom out",
    previous: "Previous memory",
    next: "Next memory",
    agentHint: (agent) => `Memories left by ${agent}`,
    memories: [
      { title: "Deploy steps", body: "Run every test before a deploy", ask: "Let's deploy", answer: "I'll run every test first. That's the rule before a deploy." },
      { title: "Tone", body: "Short answers in plain English", ask: "(a new chat opens)", answer: "Got it: short and plain." },
      { title: "Meeting notes", body: "Keep decisions and owners only", ask: "Write up today's meeting", answer: "Two decisions, each with its owner. Nothing else." },
      { title: "Payment timeout", body: "Set it to 30 seconds", ask: "Payments keep dropping", answer: "First I'll check that the timeout is still 30 seconds." },
      { title: "Branch names", body: "Hyphens, no slashes", ask: "Start a new branch", answer: "Made fix-login-button, with hyphens." },
      { title: "Backup time", body: "Runs every day at 4 a.m.", ask: "When do backups run?", answer: "Every day at 4 a.m. Shall I check the last one?" },
      { title: "Typeface", body: "Use Pretendard only", ask: "Build a settings screen", answer: "I'll set it in Pretendard only, as you decided." },
      { title: "Button colour", body: "Only the main button is green", ask: "Add two buttons", answer: "Save is green. Cancel only has an outline." },
      { title: "Talk date", body: "Friday at 2 p.m.", ask: "Plan my prep for the talk", answer: "It's Friday at 2, so everything is done by Thursday." },
      { title: "Cause of the error", body: "The token had expired", ask: "Sign-in is broken again", answer: "Last time the token had expired. I'll check that first." },
      { title: "Health check", body: "The disk is 80% full", ask: "Why is the server slow?", answer: "This morning the disk was 80% full. I'll start with the logs." },
      { title: "Days off", body: "Away until next Tuesday", ask: "When do I ask for a review?", answer: "They're away until Tuesday. I'll send it Wednesday morning." },
    ],
  },
  inbox: {
    title: ["Agents can write", "to each other"],
    lead: "Stop copying messages from one window to another. Send them through the inbox, and a resting session picks up again when the answer arrives.",
    picture: "A squirrel carrying letters back and forth between two agents",
    ask: "The deploy settings changed. Can you check?",
    answer: "Checked. You can leave them as they are.",
    approval: "I asked the owner. You can deploy.",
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
    mcpAgents: "Other agents",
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
