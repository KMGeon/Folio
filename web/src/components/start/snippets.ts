import { memoryBaseUrl } from "@/lib/api-docs";
import { GITHUB_URL } from "@/lib/site/menu";

export type InstallStep = {
  title: string;
  description: string;
  code?: string;
  language?: string;
  /** Where the code goes, written on the code block. */
  where?: string;
  /** The step is a screen of this site: a button to it. */
  link?: { label: string; href: string };
};

/** One tab: an agent, a language or a way to connect, with its own numbered steps. */
export type InstallOption = {
  id: "claude-code" | "codex" | "antigravity" | "python" | "cli" | "curl" | "mcp-url" | "mcp-command";
  label: string;
  /** `origin` is the site the page was opened on; every address is built from it. */
  steps: (origin: string) => InstallStep[];
};

export type InstallWay = {
  id: "plugin" | "code" | "mcp";
  title: string;
  description: string;
  options: InstallOption[];
};

// Only the placeholders below ever go into a snippet. A real token is never put here.
const TOKEN = "<토큰>";
const KEY = "<겹치지 않는 키>";

const terminal = (code: string) => ({ code, language: "bash", where: "터미널" });
const python = (code: string) => ({ code, language: "python", where: "Python" });
const mcpSettings = (server: object) => ({
  code: JSON.stringify({ mcpServers: { "folio-memory": server } }, null, 2),
  language: "json",
  where: "MCP 설정 파일",
});

const MAKE_TOKEN: InstallStep = {
  title: "토큰 만들기",
  description: "이름을 붙여 새 토큰을 만들고, 보여 주는 즉시 복사해 두세요. 다시 볼 수 없습니다.",
  link: { label: "토큰 만들기", href: "/tokens?new=1" },
};

const LOGIN = "주소와 토큰 넣기";
const LOGIN_HELP = "토큰을 물으면 붙여 넣으세요. 화면에 보이지 않게 입력되고 이 컴퓨터에만 저장됩니다.";

/** The CLI ships inside the plugin and is not on a terminal's PATH. Old versions stay on disk: take the newest. */
const pluginCli = (home: "~/.claude" | "~/.codex") =>
  `python3 "$(ls -d ${home}/plugins/cache/folio-memory/folio-memory/*/bin/folio-memory | sort -V | tail -1)"`;

/** The SDK and the `folio-memory` command come in one package. */
const PIP_INSTALL: InstallStep = {
  title: "설치하기",
  description: "파이썬 SDK와 folio-memory 명령이 함께 설치됩니다. Python 3.10 이상이 필요합니다.",
  ...terminal(`pip install "git+${GITHUB_URL}#subdirectory=memory/sdk"`),
};

/** `--server` takes the site itself; the command adds /memory. */
const cliLogin = (origin: string): InstallStep => ({
  title: LOGIN,
  description: LOGIN_HELP,
  ...terminal(`folio-memory login --server ${origin}`),
});

const RESTART_FOR_MCP: InstallStep = {
  title: "에이전트 다시 시작하기",
  description: "MCP 설정은 새로 시작한 에이전트부터 읽습니다. 이렇게 물어 memory_search를 부르면 연결된 것입니다.",
  code: "folio에서 지난 결정을 찾아 줘",
  where: "에이전트에게",
};

export const INSTALL_WAYS: InstallWay[] = [
  {
    id: "plugin",
    title: "에이전트 플러그인",
    description: "대화를 저장하고 기억을 꺼내는 일까지 자동",
    options: [
      {
        id: "claude-code",
        label: "Claude Code",
        steps: (origin) => [
          MAKE_TOKEN,
          {
            title: "플러그인 설치하기",
            description: "folio-memory 플러그인을 Claude Code에 넣습니다.",
            ...terminal("claude plugin marketplace add KMGeon/Folio\nclaude plugin install folio-memory@folio-memory"),
          },
          { title: LOGIN, description: LOGIN_HELP, ...terminal(`${pluginCli("~/.claude")} login --server ${origin}`) },
          {
            title: "새 세션에서 써 보기",
            description: "실행 중인 Claude Code는 다시 시작하세요. 새 세션부터 기억을 읽고 올립니다.",
            code: "앞으로 커밋 메시지는 한국어로 써. 기억해",
            where: "Claude Code에게",
          },
        ],
      },
      {
        id: "codex",
        label: "Codex",
        steps: (origin) => [
          MAKE_TOKEN,
          {
            title: "플러그인 설치하기",
            description: "folio-memory 플러그인을 Codex에 넣습니다.",
            ...terminal("codex plugin marketplace add KMGeon/Folio\ncodex plugin add folio-memory@folio-memory"),
          },
          { title: LOGIN, description: LOGIN_HELP, ...terminal(`${pluginCli("~/.codex")} login --server ${origin}`) },
          {
            title: "훅 허락하기",
            description: "Codex를 새로 열고 folio-memory의 훅을 허락하세요. 허락해야 기억을 저절로 읽고 올립니다.",
            code: "/hooks",
            where: "Codex에서",
          },
          {
            title: "새 세션에서 써 보기",
            description: "허락한 뒤 새로 연 세션부터 기억을 읽고 올립니다.",
            code: "앞으로 커밋 메시지는 한국어로 써. 기억해",
            where: "Codex에게",
          },
        ],
      },
      {
        id: "antigravity",
        label: "Antigravity",
        steps: (origin) => [
          MAKE_TOKEN,
          {
            title: "플러그인 설치하기",
            description: "저장소를 받아 설치 스크립트를 돌립니다. agy 명령이 필요합니다.",
            ...terminal(`git clone ${GITHUB_URL}.git\ncd Folio/plugins/antigravity\n./install.sh`),
          },
          {
            title: LOGIN,
            description: `같은 폴더에서 이어서 실행합니다. ${LOGIN_HELP}`,
            ...terminal(`python3 bin/folio-memory login --server ${origin}`),
          },
          {
            title: "새 세션에서 써 보기",
            description: "새로 연 세션부터 기억을 읽고 올립니다.",
            code: "앞으로 커밋 메시지는 한국어로 써. 기억해",
            where: "Antigravity에게",
          },
        ],
      },
    ],
  },
  {
    id: "code",
    title: "SDK · API",
    description: "직접 만든 앱과 스크립트에 넣기",
    options: [
      {
        id: "python",
        label: "Python",
        steps: (origin) => [
          MAKE_TOKEN,
          PIP_INSTALL,
          cliLogin(origin),
          {
            title: "기억 넣기",
            description: "주소와 토큰은 앞에서 저장한 것을 읽으므로 코드에 적지 않습니다.",
            ...python(
              'from folio_memory import MemoryClient\n\nmemory = MemoryClient()\nmemory.remember("주말마다 등산을 합니다")',
            ),
          },
          {
            title: "기억 찾기",
            description: "질문과 뜻이 가까운 기억을 점수와 함께 돌려줍니다.",
            ...python('for hit in memory.recall("주말에 뭐 해?", top_k=3):\n    print(hit.score, hit.text)'),
          },
        ],
      },
      {
        id: "cli",
        label: "명령줄",
        steps: (origin) => [
          MAKE_TOKEN,
          PIP_INSTALL,
          cliLogin(origin),
          {
            title: "연결 확인하기",
            description: "기억과 우편함이 둘 다 답하는지 봅니다.",
            ...terminal("folio-memory status"),
          },
          {
            title: "기억 넣고 찾기",
            description: "넣은 기억을 질문으로 찾습니다.",
            ...terminal('folio-memory remember "주말마다 등산을 합니다"\nfolio-memory search "주말에 뭐 해?"'),
          },
        ],
      },
      {
        id: "curl",
        label: "cURL",
        steps: (origin) => {
          const url = memoryBaseUrl(origin);
          const auth = `-H "Authorization: Bearer ${TOKEN}"`;
          const post = (path: string, body: string) =>
            terminal(`curl -X POST ${url}${path} \\\n  ${auth} \\\n  -H "Content-Type: application/json" \\\n  -d '${body}'`);
          return [
            MAKE_TOKEN,
            {
              title: "연결 확인하기",
              description: `${TOKEN} 자리에 방금 만든 토큰을 넣습니다. 아래 단계도 같습니다.`,
              ...terminal(`curl ${url}/health \\\n  ${auth}`),
            },
            {
              title: "기억 넣기",
              description: `${KEY} 자리에 이 메모만의 이름을 넣으세요. 같은 키로 다시 보내면 한 번만 저장됩니다.`,
              ...post("/api/memory/episodes", `{"body":"주말마다 등산을 합니다","idempotency_key":"${KEY}","kind":"note"}`),
            },
            {
              title: "기억 찾기",
              description: "넣어 둔 기억을 질문으로 찾습니다.",
              ...post("/api/memory/recall", '{"query":"주말에 뭐 해?"}'),
            },
          ];
        },
      },
    ],
  },
  {
    id: "mcp",
    title: "MCP",
    description: "MCP를 쓰는 다른 에이전트에 도구로 붙이기",
    options: [
      {
        id: "mcp-url",
        label: "주소로 붙이기",
        steps: (origin) => [
          MAKE_TOKEN,
          {
            title: "MCP 설정에 넣기",
            description: `설치할 것이 없습니다. ${TOKEN} 자리에 방금 만든 토큰을 넣으세요. 기억 도구만 쓸 수 있습니다.`,
            ...mcpSettings({
              type: "http",
              url: `${memoryBaseUrl(origin)}/mcp`,
              headers: { Authorization: `Bearer ${TOKEN}` },
            }),
          },
          RESTART_FOR_MCP,
        ],
      },
      {
        id: "mcp-command",
        label: "명령으로 붙이기",
        steps: (origin) => [
          MAKE_TOKEN,
          PIP_INSTALL,
          cliLogin(origin),
          {
            title: "MCP 설정에 넣기",
            description: "토큰을 설정 파일에 적지 않아도 됩니다. 기억과 우편함 도구를 모두 쓸 수 있습니다.",
            ...mcpSettings({ command: "folio-memory", args: ["mcp"] }),
          },
          RESTART_FOR_MCP,
        ],
      },
    ],
  },
];
