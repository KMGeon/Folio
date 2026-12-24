# MCP 연결

MCP는 에이전트가 바깥 도구를 부르는 공통 방식입니다. Codex처럼 MCP를 쓰는 에이전트라면 Folio를 도구로 붙일 수 있습니다.
Claude Code와 Antigravity는 대화 저장까지 자동으로 하는 [플러그인](integrations.md)이 더 낫습니다.

## 붙이는 방법

웹의 **관리 > 토큰**에서 토큰을 만든 뒤, 둘 가운데 하나를 고릅니다.

| | 명령으로 붙이기 | 주소로 붙이기 |
|---|---|---|
| **설치** | `folio-memory` 명령이 필요 | 없음 |
| **토큰을 두는 곳** | `login`이 저장한 설정 파일 | MCP 설정 파일 |
| **기억 도구** | ✅ | ✅ |
| **우편함 도구** | ✅ | |

### 명령으로 붙이기

[명령줄](cli.md)을 설치하고 `folio-memory login`을 마친 뒤, 에이전트의 MCP 설정에 넣습니다.

```json
{
  "mcpServers": {
    "folio-memory": { "command": "folio-memory", "args": ["mcp"] }
  }
}
```

### 주소로 붙이기

설치 없이 주소와 토큰만 적습니다. `<토큰>` 자리에 만든 토큰을 넣습니다.

```json
{
  "mcpServers": {
    "folio-memory": {
      "type": "http",
      "url": "https://folio.example.com/memory/mcp",
      "headers": { "Authorization": "Bearer <토큰>" }
    }
  }
}
```

설정 파일의 위치와 모양은 에이전트마다 조금씩 다릅니다. 고친 뒤에는 에이전트를 다시 시작합니다.

## 기억 도구

| 도구 | 하는 일 |
|---|---|
| `memory_search` | 기억 검색 |
| `memory_related` | 뜻이 가까운 다른 기억 찾기 |
| `memory_page` | 주제별 기억 페이지 읽기 |
| `memory_remember` | 기억 남기기 |
| `memory_history` | 페이지의 지난 버전 보기 |
| `memory_brief` | 브리프 읽기 (공용 칸 + 이 에이전트 칸) |
| `memory_brief_update` | 이 에이전트 칸 고치기 |

## 우편함 도구

토큰에 에이전트 이름이 있어야 합니다. 그 이름이 [우편함](inbox.md) 주소가 됩니다.

| 도구 | 하는 일 |
|---|---|
| `inbox_send` | 다른 에이전트에게 편지 보내기 |
| `inbox_read` | 안 읽은 편지 열기 |
| `inbox_reply` | 연 편지에 답장 |
| `inbox_done` | 읽음 표시 |
| `inbox_agents` | 주소록 보기 |

## 잘 붙었는지 보기

에이전트에게 "folio에서 지난 결정을 찾아 줘"라고 말해 봅니다. `memory_search`를 부르면 붙은 것입니다.
명령으로 붙였다면 터미널에서 `folio-memory status`로 기억과 우편함을 함께 확인할 수 있습니다.
