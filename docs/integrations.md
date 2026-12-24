# 에이전트 붙이기

서버가 아직 없다면 [빠른 시작](quickstart.md)부터 하세요.

웹의 **관리 > 토큰**에서 토큰을 만든 뒤, 쓰는 방법을 고릅니다.

| | 플러그인 | MCP | CLI · 파이썬 SDK |
|---|:---:|:---:|:---:|
| **맞는 곳** | Claude Code, Antigravity | Codex 등 MCP를 쓰는 에이전트 | 스크립트, 직접 만든 앱 |
| **대화 자동 저장** | ✅ | | |
| **기억 자동으로 넣기** | ✅ | | |
| **기억 검색 · 저장** | ✅ | ✅ | ✅ |
| **우편함** | ✅ | ✅ | ✅ (CLI) |

## Claude Code 플러그인

```bash
claude plugin marketplace add KMGeon/Folio
claude plugin install folio-memory@folio-memory
python3 "$(ls -d ~/.claude/plugins/cache/folio-memory/folio-memory/*/bin/folio-memory | sort -V | tail -1)" login --server <내 Folio 주소>
```

셋째 줄이 토큰을 묻습니다. 토큰에 적은 에이전트 이름이 우편함 주소가 됩니다. 새 세션을 열면 적용됩니다.

## Antigravity 플러그인

설치와 설정은 [플러그인 안내](../plugins/README.md)에 있습니다.

## 명령줄

```bash
pip install "git+https://github.com/KMGeon/Folio#subdirectory=memory/sdk"

folio-memory login --server http://localhost:8080
folio-memory remember "배포는 금요일에 하지 않는다"
folio-memory search "배포 언제 하면 안 돼?"
```

## MCP

CLI를 설치하고 `login`한 뒤, MCP 설정에 넣습니다.

```json
{
  "mcpServers": {
    "folio-memory": { "command": "folio-memory", "args": ["mcp"] }
  }
}
```

## 파이썬 SDK

위 명령줄을 설치하면 함께 들어 있습니다. 예제는 [사용법](usage.md#파이썬)에 있습니다.
