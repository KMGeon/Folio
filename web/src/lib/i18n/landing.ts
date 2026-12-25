import type { Locale } from "./locale";

/** A headline is written line by line: pixel type breaks where the writer says. */
type Lines = readonly string[];
type Act = { title: string; body: string; sample: string };

export type LandingText = {
  meta: { title: string; description: string };
  nav: { label: string; how: string; inbox: string; benchmark: string; install: string; docs: string; signIn: string; home: string };
  hero: { title: Lines; lead: string; install: string; more: string; noteBy: (agent: string) => string; notes: readonly { agent: string; text: string }[] };
  how: { title: Lines; lead: string; picture: string; acts: readonly [Act, Act, Act] };
  inbox: { title: Lines; lead: string; picture: string; ask: string; answer: string };
  benchmark: { title: Lines; lead: string; tokens: (count: string) => string; note: string; method: string };
  install: { title: Lines; lead: string; needs: string; plugin: string; mcp: string; mcpAgents: string; server: string; connect: string; rest: string; restLink: string; languages?: string };
  end: { title: Lines; lead: string; start: string; github: string };
  footer: { label: string; license: string; docs: string; useCases: string; security: string; status: string };
  signIn: { title: string; lead: string; privacy: string; closed: string; back: string };
};

const ko: LandingText = {
  meta: { title: "folio: AI 에이전트가 함께 쓰는 기억", description: "여러 AI 에이전트가 함께 쓰는 셀프호스트 기억 서버" },
  nav: { label: "사이트 메뉴", how: "작동 방식", inbox: "우편함", benchmark: "벤치마크", install: "설치", docs: "문서", signIn: "로그인", home: "folio 첫 화면" },
  hero: {
    title: ["에이전트는 잊어도", "기억은 자랍니다"],
    lead: "여러 AI 에이전트가 함께 쓰는 기억 한 그루. 일하는 동안 떨어진 사실을 주워 정리하고, 다음 대화에 필요한 만큼만 건넵니다.",
    install: "내 서버에 심기",
    more: "어떻게 자라는지 보기",
    noteBy: (agent) => `${agent}의 메모 (예시)`,
    notes: [
      { agent: "Claude Code", text: "배포 전에는 테스트를 모두 돌린다" },
      { agent: "Codex", text: "새 기능은 작은 단위로 나눠 올린다" },
      { agent: "Hermes", text: "토마토 모종은 사흘에 한 번 물을 준다" },
      { agent: "Antigravity", text: "회의록은 결정과 담당자만 남긴다" },
      { agent: "Codex", text: "결제 API 타임아웃은 30초로 맞춘다" },
    ],
  },
  how: {
    title: ["대화가 잠잠해지면", "다람쥐가 일을 시작합니다"],
    lead: "따로 저장하거나 정리할 필요가 없습니다. 메모가 페이지가 되고, 페이지가 다음 대화의 첫 장이 됩니다.",
    picture: "저녁에는 에이전트가 일하는 동안 떨어진 잎을 다람쥐가 줍고, 밤에는 다람쥐들이 잎을 책으로 엮고, 아침에는 다람쥐가 에이전트에게 한 장을 건넨다",
    acts: [
      { title: "메모를 줍고", body: "대화에서 사실과 결정만 뽑아 한 줄씩 적습니다. 원문은 직접 지우지 않는 한 그대로 남습니다.", sample: "“배포 전에는 테스트를 모두 돌린다”" },
      { title: "페이지로 엮고", body: "비슷한 메모를 모아 주제마다 한 장으로 고쳐 씁니다. 이 일을 드림이라고 부르고, 옛 버전은 그대로 남습니다.", sample: "메모 4개가 “작업 방식” 페이지로" },
      { title: "브리프로 건넵니다", body: "새 대화가 열리면 나와 지금 하는 일을 한 장으로 줄여 먼저 건넵니다.", sample: "합쳐서 4,000자 안" },
    ],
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
  footer: { label: "바닥 메뉴", license: "folio는 Apache 2.0 라이선스의 오픈소스입니다.", docs: "문서", useCases: "쓰임새", security: "보안과 개인정보", status: "상태" },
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
  nav: { label: "Site", how: "How it works", inbox: "Inbox", benchmark: "Benchmark", install: "Install", docs: "Docs", signIn: "Sign in", home: "folio home" },
  hero: {
    title: ["Agents forget.", "Memory grows."],
    lead: "One memory tree for all your AI agents. Folio gathers the facts they drop while they work, sorts them, and hands each new chat only what it needs.",
    install: "Plant it on your server",
    more: "See how it grows",
    noteBy: (agent) => `Note from ${agent} (example)`,
    notes: [
      { agent: "Claude Code", text: "Run every test before a deploy" },
      { agent: "Codex", text: "Ship new features in small pieces" },
      { agent: "Hermes", text: "Water the tomato seedlings every three days" },
      { agent: "Antigravity", text: "Meeting notes: decisions and owners only" },
      { agent: "Codex", text: "Set the payment API timeout to 30 seconds" },
    ],
  },
  how: {
    title: ["When the chat quiets,", "squirrels get to work"],
    lead: "There is nothing to save or tidy up. Notes become pages, and pages become the first thing your next chat reads.",
    picture: "In the evening a squirrel gathers the leaves that fall while an agent works, at night squirrels bind the leaves into books, and in the morning a squirrel hands the agent a single page",
    acts: [
      { title: "They gather notes", body: "Facts and decisions are pulled out of each chat, one line at a time. The original text stays unless you erase it.", sample: "“Run every test before a deploy”" },
      { title: "Bind them into pages", body: "Notes on the same topic are rewritten into one page. We call this the dream. Earlier versions stay.", sample: "4 notes become the page “How we work”" },
      { title: "And hand over a brief", body: "Every new chat opens with one short page about you and what you are working on.", sample: "4,000 characters at most" },
    ],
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
  footer: { label: "Footer", license: "folio is open source under the Apache 2.0 license.", docs: "Docs", useCases: "Use cases", security: "Security and privacy", status: "Status" },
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
