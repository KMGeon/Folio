import { memoryBaseUrl } from "@/lib/api-docs";

export type StartMethod = "plugin" | "mcp" | "curl";

export const START_METHODS: { id: StartMethod; title: string; description: string }[] = [
  {
    id: "plugin",
    title: "Claude Code 플러그인",
    description: "folio-memory 플러그인으로 Claude Code에 folio를 잇습니다.",
  },
  {
    id: "mcp",
    title: "MCP 서버",
    description: "MCP를 지원하는 에이전트에 주소와 토큰으로 잇습니다.",
  },
  {
    id: "curl",
    title: "직접 호출 (curl)",
    description: "주소로 직접 요청을 보내 기억을 넣고 찾습니다.",
  },
];

export type StartStep = {
  title: string;
  description: string;
  code?: string;
  language?: string;
  href?: string;
};

// Only the placeholder below ever goes into a snippet. A real token is never put here.
const TOKEN = "<토큰>";
const KEY = "<겹치지 않는 키>";

const MAKE_TOKEN: StartStep = {
  title: "토큰 만들기",
  description: "토큰 화면에서 이름을 붙여 새 토큰을 만들고, 보여 주는 즉시 복사해 두세요.",
  href: "/tokens?new=1",
};

/** The CLI ships inside the plugin and is not on a terminal's PATH. Old versions stay on disk: take the newest. */
const CLI = 'python3 "$(ls -d ~/.claude/plugins/cache/folio-memory/folio-memory/*/bin/folio-memory | sort -V | tail -1)"';

const PLUGIN_INSTALL = `claude plugin marketplace add KMGeon/Folio
claude plugin install folio-memory@folio-memory`;

/** `--server` takes the site itself; the plugin adds /memory. */
const pluginLogin = (origin: string) => `${CLI} login --server ${origin}`;

const mcpConfig = (url: string) => `{
  "mcpServers": {
    "folio-memory": {
      "type": "http",
      "url": "${url}/mcp",
      "headers": { "Authorization": "Bearer ${TOKEN}" }
    }
  }
}`;

const curlPing = (url: string) => `curl ${url}/health \\
  -H "Authorization: Bearer ${TOKEN}"`;

const curlAdd = (url: string) => `curl -X POST ${url}/api/memory/episodes \\
  -H "Authorization: Bearer ${TOKEN}" \\
  -H "Content-Type: application/json" \\
  -d '{"body":"주말마다 등산을 합니다","idempotency_key":"${KEY}","kind":"note"}'`;

const curlSearch = (url: string) => `curl -X POST ${url}/api/memory/recall \\
  -H "Authorization: Bearer ${TOKEN}" \\
  -H "Content-Type: application/json" \\
  -d '{"query":"주말에 뭐 해?"}'`;

/**
 * Numbered steps for a method. `<토큰>` marks where the user pastes their own token.
 * `origin` is the site the page was opened on; the memory address is built from it.
 */
export function stepsFor(method: StartMethod, origin: string): StartStep[] {
  const url = memoryBaseUrl(origin);
  switch (method) {
    case "plugin":
      return [
        MAKE_TOKEN,
        {
          title: "플러그인 설치",
          description: "folio-memory 플러그인을 Claude Code에 넣습니다.",
          code: PLUGIN_INSTALL,
          language: "bash",
        },
        {
          title: "주소와 토큰 넣기",
          description: "터미널에 붙여 넣으면 토큰을 묻습니다. 화면에 보이지 않게 입력되고 이 컴퓨터에만 저장됩니다.",
          code: pluginLogin(origin),
          language: "bash",
        },
        {
          title: "실행 중인 Claude Code 세션을 다시 시작합니다",
          description: "새 세션부터 기억을 읽고 올립니다.",
        },
      ];
    case "mcp":
      return [
        MAKE_TOKEN,
        {
          title: "MCP 설정에 넣기",
          description: "에이전트의 MCP 설정 파일에 붙여 넣으세요. <토큰> 자리에 방금 만든 토큰을 넣습니다.",
          code: mcpConfig(url),
          language: "json",
        },
        {
          title: "에이전트 다시 시작하기",
          description: "MCP 설정은 새로 시작하는 에이전트부터 읽습니다.",
        },
      ];
    case "curl":
      return [
        MAKE_TOKEN,
        {
          title: "연결 확인",
          description: "토큰과 주소가 맞는지 확인합니다.",
          code: curlPing(url),
          language: "bash",
        },
        {
          title: "기억 추가",
          description: "<겹치지 않는 키> 자리에 이 메모만의 이름을 넣으세요. 같은 키로 다시 보내면 한 번만 저장됩니다.",
          code: curlAdd(url),
          language: "bash",
        },
        {
          title: "기억 검색",
          description: "넣어 둔 기억을 질문으로 찾습니다.",
          code: curlSearch(url),
          language: "bash",
        },
      ];
  }
}
