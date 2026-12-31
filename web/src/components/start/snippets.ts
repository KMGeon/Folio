import type { DOC_PAGES } from "@/content/docs.gen";
import { memoryBaseUrl } from "@/lib/api-docs";
import { pluginCli } from "@/lib/plugin-cli";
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
  id: "claude-code" | "codex" | "antigravity" | "python" | "cli" | "curl" | "mcp-url" | "mcp-command" | "hermes";
  label: string;
  guide: keyof typeof DOC_PAGES;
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
/** The agent's name: each program says its own. */
const AGENT = "<이름>";
/** In a terminal command `<이름>` pasted as it is breaks the shell, so an example name stands there. */
const NAME = "laptop";
const KEY = "<겹치지 않는 키>";

const terminal = (code: string) => ({ code, language: "bash", where: "터미널" });
const python = (code: string) => ({ code, language: "python", where: "Python" });
const mcpSettings = (server: object) => ({
  code: JSON.stringify({ mcpServers: { "folio-memory": server } }, null, 2),
  language: "json",
  where: "MCP 설정 파일",
});

const MAKE_TOKEN: InstallStep = {
  title: "토큰 준비하기",
  description: "토큰은 열쇠 하나입니다. 여러 프로그램이 같이 쓰니, 토큰 화면의 '에이전트 고정'이 '안 함'인 토큰이 있으면 그것을 쓰세요. 없으면 그 칸을 비우고 하나 만듭니다. 토큰은 한 번만 보입니다.",
  link: { label: "토큰 만들기", href: "/tokens?new=1" },
};

const LOGIN = "토큰 넣고 이름 정하기";
const LOGIN_HELP = `${NAME}은 이 기기의 에이전트 이름입니다. 알아보기 쉬운 이름으로 바꾸세요. 편지 주소가 됩니다. 토큰은 터미널에서 물을 때 입력합니다.`;
/** One settings file per device: a second plugin finds the token and the name already there. */
const SHARED_SETTINGS = "이 기기의 다른 플러그인으로 이미 로그인했다면 이 단계 대신 다음 단계로 가세요.";
/** `cli`: how this program's copy of the command is called. */
const nameOnly = (cli: string): InstallStep => ({
  title: "이미 로그인한 기기라면 이름만 정하기",
  description: "토큰은 그대로 같이 씁니다. 이 기기의 이름을 정한 적이 없을 때만 하세요. 이름이 없으면 우편함을 쓸 수 없습니다.",
  ...terminal(`${cli} set-agent ${NAME}`),
});
/** `program`: what opens it, so the name goes to that program alone. */
const ownName = (program: string): InstallStep => ({
  title: "이 도구만 다른 이름 쓰기 (선택)",
  description: "한 기기의 플러그인은 이름 하나를 같이 씁니다. 이 도구만 따로 부르려면 도구를 여는 환경에 이름을 넣으세요. 토큰은 그대로입니다.",
  ...terminal(`FOLIO_MEMORY_AGENT=research-bot ${program}`),
});

/** The plugin folder the reader has just moved into. */
const ANTIGRAVITY_CLI = "python3 bin/folio-memory";

/** Where every program here runs. macOS comes with Python 3.9, which is too old. */
const PYTHON = "macOS, 리눅스, 윈도우의 WSL에서 됩니다. python3 --version이 3.10 이상이어야 합니다.";

/** The SDK and the `folio-memory` command come in one package. */
const PIP_INSTALL: InstallStep = {
  title: "설치하기",
  description: `파이썬 SDK와 folio-memory 명령이 함께 설치됩니다. ${PYTHON} 앞의 두 줄은 이것만 쓰는 파이썬 폴더를 만들고 켭니다. 새 터미널에서는 둘째 줄을 먼저 실행하세요.`,
  ...terminal(`python3 -m venv ~/.folio\n. ~/.folio/bin/activate\npython3 -m pip install "git+${GITHUB_URL}#subdirectory=memory/sdk"`),
};

/** `--server` takes the site itself; the command adds /memory. */
const cliLogin = (origin: string): InstallStep => ({
  title: LOGIN,
  description: `${LOGIN_HELP} 이미 로그인한 기기에서 이름을 정한 적이 없으면 login 대신 folio-memory set-agent ${NAME}을 하세요.`,
  ...terminal(`folio-memory login --server ${origin} --agent ${NAME}`),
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
        guide: "claude-code",
        steps: (origin) => [
          MAKE_TOKEN,
          {
            title: "플러그인 설치하기",
            description: `${PYTHON} 기억 도구와 우편함 도구가 함께 설치됩니다.`,
            ...terminal("claude plugin marketplace add KMGeon/Folio\nclaude plugin install folio-memory@folio-memory"),
          },
          {
            title: LOGIN,
            description: `${LOGIN_HELP} ${SHARED_SETTINGS}`,
            ...terminal(`${pluginCli("claude-code")} login --server ${origin} --agent ${NAME}`),
          },
          nameOnly(pluginCli("claude-code")),
          ownName("claude"),
          {
            title: "새 세션에서 써 보기",
            description: "새 세션부터 질문에 맞는 기억을 찾고 새 대화를 올립니다. 주소록의 내 이름이 맞는지 확인하세요.",
            code: "Folio에서 이 프로젝트의 최근 결정을 찾고 내 우편함 이름도 확인해 줘.",
            where: "Claude Code에게",
          },
        ],
      },
      {
        id: "codex",
        label: "Codex",
        guide: "codex",
        steps: (origin) => [
          MAKE_TOKEN,
          {
            title: "플러그인 설치하기",
            description: `${PYTHON} 설치하면 기억과 우편함 도구를 직접 부를 수 있습니다.`,
            ...terminal("codex plugin marketplace add KMGeon/Folio\ncodex plugin add folio-memory@folio-memory"),
          },
          {
            title: LOGIN,
            description: `${LOGIN_HELP} ${SHARED_SETTINGS}`,
            ...terminal(`${pluginCli("codex")} login --server ${origin} --agent ${NAME}`),
          },
          nameOnly(pluginCli("codex")),
          ownName("codex --no-daemon"),
          {
            title: "훅 허락하기",
            description: "자동 검색과 대화 업로드를 쓰려면 Codex를 새로 열고 훅을 확인해 허락하세요. 업데이트 뒤에도 다시 확인합니다.",
            code: "/hooks",
            where: "Codex에서",
          },
          {
            title: "새 세션에서 써 보기",
            description: "folio-setup이 서버 상태와 우편함 이름을 확인합니다. 검색 결과가 비어 있어도 연결은 확인할 수 있습니다.",
            code: "Folio 기억과 우편함이 연결됐는지 확인해 줘.",
            where: "Codex에게",
          },
        ],
      },
      {
        id: "antigravity",
        label: "Antigravity",
        guide: "antigravity",
        steps: (origin) => [
          MAKE_TOKEN,
          {
            title: "플러그인 설치하기",
            description: `agy와 Git이 필요합니다. ${PYTHON} 저장소가 있으면 integrations/antigravity에서 설치 스크립트만 실행하세요.`,
            ...terminal(`git clone ${GITHUB_URL}.git\ncd Folio/integrations/antigravity\n./install.sh`),
          },
          {
            title: LOGIN,
            description: `같은 폴더에서 이어서 실행합니다. ${LOGIN_HELP} ${SHARED_SETTINGS}`,
            ...terminal(`${ANTIGRAVITY_CLI} login --server ${origin} --agent ${NAME}`),
          },
          nameOnly(ANTIGRAVITY_CLI),
          ownName("agy"),
          {
            title: "새 세션에서 써 보기",
            description: "agy를 다시 엽니다. 질문할 때 기억을 찾고 새 편지를 알리며, 대답이 끝나면 새 대화를 올립니다.",
            code: "Folio에서 이 프로젝트의 지난 결정을 찾아 줘.",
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
        guide: "usage",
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
            description: "위와 같은 파이썬 세션에서 실행하세요. 기억이 페이지에 정리되기까지 몇 분 걸릴 수 있습니다.",
            ...python('for hit in memory.recall("주말에 뭐 해?", top_k=3):\n    print(hit.score, hit.text)'),
          },
        ],
      },
      {
        id: "cli",
        label: "명령줄",
        guide: "cli",
        steps: (origin) => [
          MAKE_TOKEN,
          PIP_INSTALL,
          cliLogin(origin),
          {
            title: "연결 확인하기",
            description: "서버가 정상인지, 에이전트 이름이 앞에서 정한 이름인지 봅니다. 이름만 바꾸려면 folio-memory set-agent <이름>을 씁니다.",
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
        guide: "search-memory",
        steps: (origin) => {
          const url = memoryBaseUrl(origin);
          const auth = `-H "Authorization: Bearer ${TOKEN}" \\\n  -H "X-Agent-Id: ${AGENT}"`;
          const post = (path: string, body: string) =>
            terminal(`curl -X POST ${url}${path} \\\n  ${auth} \\\n  -H "Content-Type: application/json" \\\n  -d '${body}'`);
          return [
            MAKE_TOKEN,
            {
              title: "연결 확인하기",
              description: `${TOKEN}과 ${AGENT} 자리에 토큰과 에이전트 이름(예: laptop)을 넣습니다. 이름은 이 요청을 누가 보냈는지 알려 줍니다. 아래 단계도 같습니다.`,
              ...terminal(`curl ${url}/health \\\n  ${auth}`),
            },
            {
              title: "기억 넣기",
              description: `${KEY} 자리에 이 노트만의 이름을 넣으세요. 같은 키로 다시 보내면 한 번만 저장됩니다.`,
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
        guide: "mcp",
        steps: (origin) => [
          MAKE_TOKEN,
          {
            title: "MCP 설정에 넣기",
            description: `설치할 것이 없습니다. ${TOKEN}과 ${AGENT} 자리에 토큰과 에이전트 이름(예: laptop)을 넣으세요. 기억 도구만 쓸 수 있습니다.`,
            ...mcpSettings({
              type: "http",
              url: `${memoryBaseUrl(origin)}/mcp`,
              headers: { Authorization: `Bearer ${TOKEN}`, "X-Agent-Id": AGENT },
            }),
          },
          RESTART_FOR_MCP,
        ],
      },
      {
        id: "mcp-command",
        label: "명령으로 붙이기",
        guide: "mcp",
        steps: (origin) => [
          MAKE_TOKEN,
          PIP_INSTALL,
          cliLogin(origin),
          {
            title: "MCP 설정에 넣기",
            description: "기억과 우편함 도구를 모두 씁니다. command에는 터미널의 which folio-memory가 알려 준 전체 경로를 넣으세요.",
            ...mcpSettings({ command: "folio-memory", args: ["mcp"] }),
          },
          RESTART_FOR_MCP,
        ],
      },
      {
        id: "hermes",
        label: "Hermes",
        guide: "hermes",
        steps: (origin) => [
          MAKE_TOKEN,
          {
            title: "주소, 토큰, 이름 저장하기",
            description: `Hermes가 쓰는 파일에 세 줄을 추가하고 ${TOKEN}과 ${AGENT}을 바꾸세요. 봇이 여럿이면 토큰은 같이 쓰고 이름만 봇마다 다르게 적습니다. 토큰은 채팅에 넣지 마세요.`,
            code: `FOLIO_BASE_URL=${origin}\nFOLIO_INBOX_TOKEN=${TOKEN}\nFOLIO_AGENT=${AGENT}`,
            where: "~/.hermes/.env",
          },
          {
            title: "기억 플러그인 설치하기",
            description: "질문에 관련 기억이 붙고 대화가 저장됩니다. 새 대화에서 \"Folio에서 지난 결정을 찾아 줘\"라고 해 보세요. 기억만 쓴다면 여기까지입니다.",
            ...terminal("hermes plugins install KMGeon/Folio/integrations/hermes --enable\nhermes gateway restart"),
          },
          {
            title: "우편함 도구 받기",
            description: "편지를 주고받으려면 이어서 합니다. Hermes가 실행되는 기기에 Python 3.10 이상이 필요합니다. 이미 받은 저장소가 있다면 그 폴더를 쓰세요.",
            ...terminal(`git clone ${GITHUB_URL} "$HOME/Folio"`),
          },
          {
            title: "Hermes에 도구 등록하기",
            description: "mcp_servers가 이미 있으면 folio만 더하세요. 저장소 위치가 다르면 args의 경로도 바꿉니다.",
            code: 'mcp_servers:\n  folio:\n    command: python3\n    args: ["${HOME}/Folio/integrations/hermes/folio_inbox_mcp.py"]',
            language: "yaml",
            where: "~/.hermes/config.yaml",
          },
          {
            title: "주소록과 보내기 확인하기",
            description: "inbox_agents와 inbox_send가 보이면 새 대화에서 내 우편함 이름을 확인하세요. 편지를 바로 받으려면 Hermes 상세 안내에 따라 웹훅을 켜세요.",
            ...terminal("hermes mcp test folio"),
          },
        ],
      },
    ],
  },
];
