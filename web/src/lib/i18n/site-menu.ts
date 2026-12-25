import type { Locale } from "./locale";

/** English for the public menu, by its Korean name. The pages behind it are still Korean. */
const EN: Record<string, readonly [label: string, description: string]> = {
  문서: ["Docs", ""],
  개발자: ["Developers", ""],
  쓰임새: ["Use cases", ""],
  벤치마크: ["Benchmark", ""],
  요금: ["Pricing", ""],
  자료: ["Resources", ""],
  "전체 보기": ["All docs", "Every page on one screen"],
  시작하기: ["Get started", "Start the server and connect an agent"],
  "핵심 개념": ["Concepts", "How a chat becomes memory and comes back"],
  "에이전트 연결": ["Connect agents", "Plugins, MCP, command line, inbox"],
  "따라 하기": ["Cookbook", "Examples to follow from start to end"],
  "서버 운영": ["Run the server", "Setup, settings, accounts, backups, fixes"],
  API: ["API", "Addresses agents and scripts call with a token"],
  릴리스: ["Releases", "What changed, and how it measures up"],
  "API 문서": ["API reference", "Tokens, errors and every address"],
  "MCP 연결": ["MCP", "Add memory as tools to any MCP agent"],
  명령줄: ["Command line", "Save and find memories in a terminal"],
  "보안과 개인정보": ["Security and privacy", "Where text goes, secrets, who has access"],
  상태: ["Status", "Whether this server answers right now"],
  "이어서 코딩하기": ["Pick up where you left off", "A new session knows what you decided yesterday"],
  "여러 에이전트가 같은 기억 쓰기": ["One memory, many agents", "Tell one agent, and the others know"],
  "에이전트끼리 일 넘기기": ["Hand work between agents", "Through the inbox, without copy and paste"],
  "지난 결정 찾기": ["Find past decisions", "Why it was decided, down to earlier versions"],
  "내 앱에 기억 붙이기": ["Memory for your own app", "Save and find from Python or HTTP"],
  "빠른 시작": ["Quickstart", "Start the server and connect one agent"],
  "동작 원리": ["How it works", "How a chat becomes memory and comes back"],
  "셀프호스트 안내": ["Self-hosting", "Install, update, back up, domains"],
  "바뀐 점": ["Changelog", "What changed in each server version"],
  GitHub: ["GitHub", "Source code, issues, releases"],
};

export function menuWords(locale: Locale, label: string, description = ""): { label: string; description: string } {
  if (locale === "ko") return { label, description };
  const words = EN[label];
  if (!words) throw new Error(`No English for the menu entry: ${label}`);
  return { label: words[0], description: words[1] };
}
