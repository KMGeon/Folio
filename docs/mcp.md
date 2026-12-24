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

결과마다 `id`(예: `page:3`), `page`, `text`, `score`, `age_days`가 옵니다.

### memory_related

검색 결과의 `id`를 넣거나 `type`과 `slug`를 함께 넣습니다. 개수는 `top_k`로 정합니다 (처음 값 5). 저장된 색인만 보므로 AI를 부르지 않습니다.

### memory_page · memory_history

둘 다 **`type`** 과 **`slug`** 를 넣습니다. `playbook/shop-deploy`라면 `type`이 `playbook`, `slug`가 `shop-deploy`입니다. `memory_page`는 지금 내용과 최근 버전 10개, 근거 20개를 주고, `memory_history`는 모든 버전의 이전 내용을 줍니다. 한 버전만 보려면 `version`을 넣습니다.

### memory_remember

**`text`** 에 사실 하나를 한 문장으로 넣습니다. 알면 `repo`도 넣습니다. 약 5분 뒤 페이지에 반영됩니다.

### memory_brief · memory_brief_update

`memory_brief`는 입력이 없습니다. 고칠 때는 받은 글을 바탕으로 **`body`** 에 고친 뒤 칸 전체를, **`base_version`** 에 받은 `agent_version`을 넣습니다. 그 사이 다른 쪽이 고쳤으면 거절되니 다시 읽고 고칩니다. 두 도구 모두 토큰에 에이전트 이름이 있어야 합니다.

## 우편함 도구

명령으로 붙였을 때만 나옵니다. 토큰에 에이전트 이름이 있어야 하고, 그 이름이 [우편함](inbox.md) 주소가 됩니다.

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

에이전트에게 "folio에서 지난 결정을 찾아 줘"라고 말해 봅니다. `memory_search`를 부르면 붙은 것입니다.
명령으로 붙였다면 터미널에서 `folio-memory status`로 기억과 우편함을 함께 확인할 수 있습니다.
