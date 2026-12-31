# folio-memory — Kimi Code CLI 플러그인

Folio의 나 프로필(공용 칸)과 이 에이전트 칸을 Kimi의 전역 지침 파일에 넣어 준다.

> 이 플러그인은 [Kimi 공식 문서](https://github.com/MoonshotAI/kimi-code/tree/main/docs/en)를 보고 만들었다. 실제 Kimi에서는 아직 돌려 보지 못했다.

## 하는 일

| 때 | 하는 일 |
|---|---|
| 세션 시작 (`startup` · `resume`) | `$KIMI_CODE_HOME/AGENTS.md`(없으면 `~/.kimi-code/AGENTS.md`) 안의 Folio 구역을 새로 쓴다 |

```markdown
내가 쓴 지침은 그대로 둔다.

<!-- folio-memory:start -->
(자동으로 쓰는 나 프로필과 이 에이전트 칸)
<!-- folio-memory:end -->
```

- 표시 밖의 글은 한 글자도 바꾸지 않는다.
- 아래 경우에는 쓰지 않고 이유를 `~/.local/state/folio-memory/hook.log`에 남긴다.
  - 표시가 하나뿐이거나, 순서가 틀리거나, 두 벌이다.
  - 파일이 읽기 전용이거나 UTF-8이 아니다.
  - `AGENTS.md`가 다른 AI의 지침 파일(예: `~/.claude/CLAUDE.md`)과 이어진 같은 파일이다. 그 AI가 같은 글을 두 번 읽게 되기 때문이다.
- 서버에 못 닿으면 마지막 글이 남는다.
- Kimi는 세션 시작 훅을 기다리지 않는다. 바뀐 글은 다음 세션부터 보일 수 있다.

## 아직 안 됨

- **대화 저장**: 기록 파일(`wire.jsonl`)의 줄 모양이 공식 문서에 없어 올리지 않는다.
- 질문마다 기억 찾기, 새 편지 알림.

기억을 찾고 남기는 도구는 MCP로 붙일 수 있다. [SDK를 설치](../../LLM.md#설치와-접속)한 뒤 `$KIMI_CODE_HOME/mcp.json`(없으면 `~/.kimi-code/mcp.json`)에 넣는다.

```json
{
  "mcpServers": {
    "folio-memory": { "command": "folio-memory", "args": ["mcp"] }
  }
}
```

## 설치

Python 3.10 이상과 이 저장소가 필요하다. 아래 명령은 모두 이 폴더에서 돌린다.

```
git clone https://github.com/KMGeon/Folio
cd Folio/integrations/kimi
```

1. 토큰과 이 기기의 에이전트 이름(예: `laptop`)을 저장한다. 다른 플러그인에서 이미 했다면 건너뛴다.

   ```
   python3 bin/folio-memory login --server https://<도메인> --agent laptop
   ```

2. Kimi에서 플러그인을 설치한다. `config.toml`은 고치지 않아도 된다.

   ```
   /plugins install <이 저장소 폴더>/integrations/kimi
   ```

3. 바로 써 보고 파일을 확인한다.

   ```
   python3 bin/folio-memory profile sync --agent kimi
   ```

플러그인 없이 쓰려면 `config.toml`에 직접 넣는다. 다른 프로그램이 관리하는 구역이 있으면 그 밖에 둔다. 플러그인과 함께 쓰지는 않는다.

```toml
[[hooks]]
event = "SessionStart"
matcher = "startup|resume"
command = "python3 <이 저장소 폴더>/integrations/kimi/bin/folio-memory hook session-start --agent kimi"
timeout = 5
```

그만 쓸 때는 플러그인을 지우고 `AGENTS.md`에서 표시 두 줄과 그 사이를 지운다.

## 고치는 법

`lib/folio_memory`는 `memory/sdk/src/folio_memory`의 복사본이다. 원본을 고친 뒤 `python3 integrations/sync.py`를 돌린다. `kimi.plugin.json`의 판도 이 명령이 맞춘다.
