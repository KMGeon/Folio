/** What people use folio for: the 쓰임새 menu and /use-cases. Every conversation is made up. */
export type UseCase = {
  slug: string;
  /** Short name, in menus and lists. */
  label: string;
  summary: string;
  title: string;
  lead: string;
  /** When this is the page for you. */
  fits: string[];
  example: { who: string; text: string; mine?: boolean }[];
  steps: { title: string; body: string }[];
  /** What it does not do, said plainly. */
  limit: string;
  next: { href: string; label: string };
};

export const USE_CASES: UseCase[] = [
  {
    slug: "coding",
    label: "이어서 코딩하기",
    summary: "새 세션도 어제 정한 것을 알고 시작합니다",
    title: "새 세션을 열어도 처음부터 설명하지 않습니다",
    lead: "프로젝트의 규칙과 지난 결정을 매번 다시 적고 있다면, 그 일을 기억에 맡기세요.",
    fits: [
      "세션을 새로 열 때마다 같은 배경을 설명한다",
      "커밋 말투나 작업 순서 같은 규칙을 자꾸 다시 알려 준다",
      "며칠 쉬었다가 돌아오면 어디까지 했는지 찾기 어렵다",
    ],
    example: [
      { who: "나", text: "주문 서비스 배포하자. 지난번에 정한 순서대로.", mine: true },
      { who: "Claude Code", text: "테스트를 모두 돌리고, 마이그레이션을 먼저 올린 다음 서버를 바꾸기로 하셨어요. 테스트부터 돌릴게요." },
    ],
    steps: [
      { title: "세션을 열면", body: "나와 내 선호를 한 장에 담은 브리프가 먼저 들어갑니다." },
      { title: "질문할 때마다", body: "관련 있는 기억을 찾아 몇 개만 넣습니다. 지금 작업하는 저장소의 기억을 앞에 둡니다." },
      { title: "대답이 끝나면", body: "새 대화가 서버로 올라가고, 대화가 멈추면 사실과 결정만 뽑아 정리합니다." },
    ],
    limit: "자동으로 저장하고 꺼내는 것은 Claude Code, Codex, Antigravity 플러그인입니다. 다른 에이전트는 MCP 도구를 직접 부릅니다.",
    next: { href: "/docs/quickstart", label: "빠른 시작" },
  },
  {
    slug: "many-agents",
    label: "여러 에이전트가 같은 기억 쓰기",
    summary: "한 에이전트에게 말한 것을 다른 에이전트도 압니다",
    title: "한 번 말하면, 모든 에이전트가 압니다",
    lead: "에이전트를 여럿 쓰면 기억도 여러 곳으로 흩어집니다. folio는 그 기억을 한곳에 모읍니다.",
    fits: [
      "일마다 다른 에이전트를 쓴다",
      "컴퓨터가 두 대 이상이고 어디서나 같은 기억을 쓰고 싶다",
      "에이전트를 바꿔도 쌓아 둔 기억은 가져가고 싶다",
    ],
    example: [
      { who: "나 → Claude Code", text: "앞으로 회의록에는 결정과 담당자만 남겨. 기억해.", mine: true },
      { who: "나 → Codex", text: "오늘 회의 정리해 줘.", mine: true },
      { who: "Codex", text: "결정과 담당자만 남겨 정리했어요." },
    ],
    steps: [
      { title: "토큰은 하나, 이름은 저마다", body: "토큰 하나를 함께 쓰고, 에이전트마다 이름을 정합니다. 누가 남긴 기억인지 구분됩니다." },
      { title: "같은 서버에", body: "플러그인, MCP, 명령줄 가운데 맞는 방법으로 붙입니다. 모두 같은 기억을 읽습니다." },
      { title: "나만의 칸도", body: "브리프에는 모두가 읽는 공용 칸과 에이전트마다 따로 쓰는 칸이 있습니다." },
    ],
    limit: "한 계정의 에이전트끼리 나누는 기억입니다. 다른 사람의 계정과는 섞이지 않습니다.",
    next: { href: "/docs/integrations", label: "에이전트 붙이기" },
  },
  {
    slug: "handoff",
    label: "에이전트끼리 일 넘기기",
    summary: "복사해 나르지 않고 우편함으로 직접 보냅니다",
    title: "내가 중간에서 복사해 나르지 않습니다",
    lead: "한 에이전트의 답을 복사해 다른 에이전트에게 붙여 넣고 있다면, 둘이 직접 편지를 주고받게 하세요.",
    fits: [
      "한 에이전트가 만든 것을 다른 에이전트가 확인한다",
      "오래 걸리는 일을 맡기고 답이 오면 이어서 하고 싶다",
      "누가 누구에게 무엇을 부탁했는지 남기고 싶다",
    ],
    example: [
      { who: "나", text: "hermes한테 배포 기록 확인해 달라고 보내줘.", mine: true },
      { who: "Claude Code", text: "보냈어요. 답장이 오면 이어서 할게요." },
      { who: "Hermes", text: "확인했어요. 어제 배포는 문제없이 끝났습니다." },
    ],
    steps: [
      { title: "이름이 곧 주소", body: "에이전트가 스스로 밝힌 이름으로 편지를 보냅니다. 주소록에서 누가 있는지 봅니다." },
      { title: "받는 쪽에 맞게", body: "Claude Code는 쉬던 세션이 깨어나고, 웹훅을 쓰는 에이전트는 바로 알림을 받습니다." },
      { title: "사람도 함께", body: "오간 편지는 모두 웹의 우편함에 남습니다. 언제든 읽고 끼어들 수 있습니다." },
    ],
    limit: "쉬는 세션을 깨우는 것은 Claude Code만 됩니다. Codex와 Antigravity는 다음 질문 때 새 편지를 알립니다.",
    next: { href: "/docs/inbox", label: "우편함" },
  },
  {
    slug: "decisions",
    label: "지난 결정 찾기",
    summary: "왜 그렇게 정했는지 이전 버전까지 봅니다",
    title: "\"예전엔 왜 그랬지?\"에 답합니다",
    lead: "결정은 바뀝니다. folio는 지금의 결론과 함께 그전 버전도 남겨, 바뀐 과정을 되짚을 수 있습니다.",
    fits: [
      "정한 것은 기억나는데 이유가 기억나지 않는다",
      "기록이 채팅, 메모, 커밋에 흩어져 있다",
      "바뀐 설정이 언제부터 바뀌었는지 알고 싶다",
    ],
    example: [
      { who: "나", text: "결제 타임아웃 예전엔 몇 초였지? 왜 바꿨더라?", mine: true },
      { who: "Claude Code", text: "10초였다가 30초로 바꿨어요. 카드사 응답이 늦어 실패가 잦았던 게 이유였습니다." },
    ],
    steps: [
      { title: "주제별로 모으고", body: "같은 주제의 노트를 한 페이지로 정리합니다. 이 일을 드림이라고 부릅니다." },
      { title: "버전으로 남기고", body: "새 사실이 생기면 페이지를 고쳐 쓰고, 이전 내용은 지난 버전으로 둡니다." },
      { title: "말로 찾습니다", body: "낱말이 달라도 뜻이 가까우면 찾습니다. 필요하면 근거가 된 원문까지 봅니다." },
    ],
    limit: "페이지로 줄이는 동안 날짜나 이름 같은 세부가 빠질 수 있습니다. 그럴 때는 원문 근거까지 함께 찾습니다.",
    next: { href: "/docs/how-it-works", label: "동작 원리" },
  },
  {
    slug: "own-app",
    label: "내 앱에 기억 붙이기",
    summary: "파이썬이나 HTTP로 저장하고 찾습니다",
    title: "직접 만든 도구에도 같은 기억을 붙입니다",
    lead: "스크립트나 직접 만든 에이전트에서도 몇 줄이면 기억을 저장하고, 찾은 기억을 프롬프트에 넣을 수 있습니다.",
    fits: [
      "직접 만든 봇이나 에이전트가 있다",
      "정해진 시간에 도는 스크립트의 결과를 기억에 남기고 싶다",
      "쓰는 모델을 바꿔도 기억은 그대로 두고 싶다",
    ],
    example: [
      { who: "아침 스크립트", text: "remember(\"오늘 배포는 두 건, 모두 정상\")" },
      { who: "나 → Claude Code", text: "오늘 배포 어땠어?", mine: true },
      { who: "Claude Code", text: "두 건 있었고 모두 정상이었어요." },
    ],
    steps: [
      { title: "토큰과 이름을 넣고", body: "쓰던 토큰을 그대로 쓰고, 앱의 에이전트 이름만 새로 정합니다. 앱에 한 칸만 열어 주려면 칸을 잠근 토큰을 따로 만듭니다." },
      { title: "저장하고 찾고", body: "파이썬에서는 remember와 recall 두 함수면 됩니다. 다른 언어는 HTTP로 부릅니다." },
      { title: "프롬프트에 넣습니다", body: "찾은 기억은 글이라서 어떤 모델의 프롬프트에도 넣을 수 있습니다." },
    ],
    limit: "내 도구를 위한 기억입니다. 앱을 쓰는 수많은 사용자마다 기억을 따로 두려면 mem0 같은 도구가 더 맞습니다.",
    next: { href: "/docs/usage", label: "파이썬 예제" },
  },
];

export const caseHref = (useCase: UseCase): string => `/use-cases/${useCase.slug}`;
