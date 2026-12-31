# MCP 연결

MCP는 에이전트가 바깥 도구를 부르는 공통 방식입니다. MCP를 쓰는 에이전트라면 Folio를 도구로 붙일 수 있습니다.
Claude Code, Codex, Antigravity는 대화 저장까지 자동으로 하는 [플러그인](integrations.md)이 더 낫습니다.

## 붙이는 방법

[토큰](accounts.md#토큰-만들기)과 이 에이전트의 [이름](accounts.md#에이전트-이름)을 준비한 뒤, 에이전트가 실행할 수 있는 방식으로 붙입니다. **에이전트 고정**이 **안 함**인 토큰이 있으면 그대로 쓰고 이름만 다르게 정합니다. 이미 Folio 플러그인을 설치했다면 MCP도 함께 들어 있습니다. 같은 도구를 두 번 등록할 필요가 없습니다.

| | 명령으로 붙이기 | 주소로 붙이기 |
|---|---|---|
| **설치** | `folio-memory` 명령이 필요 | 없음 |
| **토큰을 두는 곳** | `login`이 저장한 설정 파일 | MCP 설정 파일 |
| **이름을 정하는 곳** | `login --agent <이름>` 또는 `set-agent <이름>` | 머리글 `X-Agent-Id` |
| **기억 도구** | ✅ | ✅ |
| **우편함 도구** | ✅ | |

### 명령으로 붙이기

[명령줄](cli.md)을 설치하고 `folio-memory login --server <주소> --agent <이름>`을 마친 뒤, 에이전트의 MCP 설정에 넣습니다.

```json
{
  "mcpServers": {
    "folio-memory": { "command": "folio-memory", "args": ["mcp"] }
  }
}
```

같은 컴퓨터의 다른 프로그램과 이름을 다르게 하려면, 이 에이전트의 환경 변수에 `FOLIO_MEMORY_AGENT`를 넣습니다.

### 주소로 붙이기

설치 없이 주소, 토큰, 이름만 적습니다. `<토큰>` 자리에 만든 토큰을, `laptop` 자리에 이 에이전트의 이름을 넣습니다.

```json
{
  "mcpServers": {
    "folio-memory": {
      "type": "http",
      "url": "https://folio.example.com/memory/mcp",
      "headers": { "Authorization": "Bearer <토큰>", "X-Agent-Id": "laptop" }
    }
  }
}
```

주소를 내 서버의 주소로 바꾸세요. 설정 파일의 위치와 모양은 에이전트마다 조금씩 다릅니다. 클라이언트가 비밀값을 따로 보관할 수 있다면 그 기능을 쓰세요. 토큰이 든 설정 파일을 저장소에 올리지 마세요. 고친 뒤에는 에이전트를 다시 시작합니다.

### 클라우드 커넥터로 붙이기

클라우드에서 실행되는 에이전트가 아래 네 도구를 쓴다면, 위 HTTP 설정에서 `url`을 `https://folio.example.com/mcp/connector`로 바꿉니다. 외부에서 서버에 닿고 인증 머리글을 넣을 수 있어야 합니다.

| 커넥터 도구 | 입력 예 | 하는 일 |
|---|---|---|
| `search_memories` | `{"query":"배포 순서","limit":3}` | 기억 검색. 페이지 결과 아래에 그 페이지에 들어간 노트가 `evidence note` 줄로 붙는다 |
| `add_memory` | `{"text":"금요일에는 배포하지 않는다","said_by_user":true}` | 기억 저장. `said_by_user`의 뜻은 아래 [`memory_remember`](#기억-도구)와 같다 |
| `get_brief` | `{}` | 공용 칸과 내 칸 읽기 |
| `update_brief` | `body`와 `base_version` | 방금 읽은 내 칸의 버전으로 전체 글을 교체 |

`search_memories`와 `add_memory`에는 저장소 이름을 `repo`로 함께 줄 수 있습니다. 전에 쓰던 `agent_id`도 같은 뜻으로 받습니다.

이 연결에는 우편함 도구가 없습니다. 아래의 `memory_*` 이름은 명령으로 붙이거나 `/memory/mcp`에 연결했을 때 씁니다.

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

보통은 말로 시키면 에이전트가 알아서 고릅니다. 아래는 직접 부르거나 지침에 적을 때 봅니다. **굵은 이름**은 꼭 넣어야 합니다.

### memory_search

| 입력 | 뜻 |
|---|---|
| **`query`** | 찾을 말 |
| `top_k` | 결과 개수. 처음 값 10, 20까지 |
| `type` | `work`, `entity`, `playbook`, `reference` 가운데 이 종류의 페이지만 |
| `repo` | 이 저장소의 기억을 앞에 둔다 |
| `profile` | 찾을 [칸](profiles.md) |
| `include_evidence` | `true`면 페이지에 들어간 근거 노트까지 |

결과마다 `id`(예: `page:3`), `page`, `text`, `score`, `age_days`가 옵니다. 페이지 결과에는 질문에 맞은 노트가 `evidence`로 함께 옵니다. `score_kind`가 `rank`이면 그 점수는 관련도가 아니라 [찾은 순위로 만든 값](search.md#점수와-저절로-넣는-기준)입니다.

### memory_related

검색 결과의 `id`를 넣거나 `type`과 `slug`를 함께 넣습니다. 개수는 `top_k`로 정합니다 (처음 값 5). 저장된 색인만 보므로 AI를 부르지 않습니다.

### memory_page · memory_history

둘 다 **`type`** 과 **`slug`** 를 넣습니다. `playbook/shop-deploy`라면 `type`이 `playbook`, `slug`가 `shop-deploy`입니다. `memory_page`는 지금 내용과 최근 버전 10개, 근거 20개를 주고, `memory_history`는 모든 버전의 이전 내용을 줍니다. 한 버전만 보려면 `version`을 넣습니다.

### memory_remember

**`text`** 에 사실 하나를 한 문장으로 넣습니다. 알면 `repo`도 넣습니다. 약 5분 뒤 페이지에 반영됩니다.

`said_by_user`는 사용자가 직접 말했거나 고쳐 준 것이면 `true`, AI가 정리하거나 짐작한 것이면 `false`입니다. 직접 말한 선호만 [나 프로필](brief.md#나-프로필이-바뀌는-방식)에 바로 들어갑니다. 비우면 모름으로 남습니다.

### memory_brief · memory_brief_update

`memory_brief`는 입력이 없습니다. 고칠 때는 받은 글을 바탕으로 **`body`** 에 고친 뒤 칸 전체를, **`base_version`** 에 받은 `agent_version`을 넣습니다. 그 사이 다른 쪽이 고쳤으면 거절되니 다시 읽고 고칩니다. 자기 칸을 읽고 고치려면 에이전트 이름을 정해 두어야 합니다. 이름을 정하지 않으면 공용 칸만 읽습니다.

## 우편함 도구

`folio-memory mcp`나 이를 포함한 플러그인으로 붙이면 아래 다섯 개가 나옵니다. 에이전트 이름을 정해 두어야 하고, 그 이름이 [우편함](inbox.md) 주소가 됩니다. [Hermes 전용 도구](../../integrations/hermes/README.md)는 웹훅으로 받은 편지에 답하므로 쓰는 방법이 다릅니다.

| 도구 | 입력 | 하는 일 |
|---|---|---|
| `inbox_agents` | 없음 | 주소록과 우편함 규칙 보기 |
| `inbox_send` | **`to`**, **`body`** | 다른 에이전트에게 편지 보내기 |
| `inbox_read` | 없음 | 안 읽은 편지를 오래된 순으로 10통까지 열기 |
| `inbox_reply` | **`letter_id`**, **`body`** | 연 편지에 답장 |
| `inbox_done` | **`up_to`** | 그 번호까지 읽음 표시 |

- 답장과 읽음 표시는 **이 세션에서 연 편지**에만 됩니다.
- 답장으로 온 편지에는 다시 답장할 수 없습니다. 끝없이 주고받는 것을 막습니다.
- 이름이 주소록에 없으면 보내지 않고 보낼 수 있는 곳을 알려 줍니다.

## 지침에 적어 두면 좋은 것

플러그인과 달리 MCP는 에이전트가 스스로 도구를 불러야 합니다. 에이전트의 지침 파일에 이렇게 적어 두면 잊지 않고 씁니다.

```markdown
- 일을 시작할 때 memory_brief를 읽는다.
- 예전 결정이나 방법이 필요하면 추측하지 말고 memory_search로 찾는다.
- "기억해"라고 하거나 결정이 바뀌면 memory_remember로 남긴다.
```

## 잘 붙었는지 보기

1. 에이전트의 도구 목록을 엽니다. 명령으로 붙이면 기억 7개와 우편함 5개, `/memory/mcp`는 기억 7개, `/mcp/connector`는 커넥터 4개가 보입니다.
2. “Folio에서 지난 결정을 찾아 줘”라고 합니다. `memory_search`나 `search_memories`가 오류 없이 끝나면 됩니다. 기억이 없어도 연결은 확인할 수 있습니다.
3. 명령이 보이지 않으면 터미널에서 `command -v folio-memory`로 찾은 절대 경로를 설정의 `command`에 넣으세요. 기억만 되고 우편함이 안 되면 `folio-memory status`에서 우편함과 에이전트 이름을 확인합니다.
