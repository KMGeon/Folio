# 에이전트 붙이기

서버가 아직 없다면 [빠른 시작](quickstart.md)부터 하세요.

웹의 **관리 > 토큰**에서 토큰을 만든 뒤, 쓰는 방법을 고릅니다.

| | 플러그인 | MCP | CLI · 파이썬 SDK |
|---|:---:|:---:|:---:|
| **맞는 곳** | Claude Code, Codex, Antigravity | MCP를 쓰는 그 밖의 에이전트 | 스크립트, 직접 만든 앱 |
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
설정과 업데이트는 [Claude Code](claude-code.md)에 있습니다.

## Codex 플러그인

```bash
codex plugin marketplace add KMGeon/Folio
codex plugin add folio-memory@folio-memory
```

설치한 뒤 Codex에서 훅을 한 번 허락해야 저절로 돕니다. 순서는 [Codex](codex.md)에 있습니다.

## Antigravity 플러그인

저장소를 받아 설치합니다. 순서는 [Antigravity](antigravity.md)에 있습니다.

## 명령줄

```bash
pip install "git+https://github.com/KMGeon/Folio#subdirectory=memory/sdk"
folio-memory login --server http://localhost:8080
```

명령 전체는 [명령줄](cli.md)에 있습니다.

## MCP

명령을 설치해 붙이거나, 주소와 토큰만으로 붙입니다. 설정 예와 도구 목록은 [MCP 연결](mcp.md)에 있습니다.

## 파이썬 SDK

위 명령줄을 설치하면 함께 들어 있습니다. 예제는 [파이썬](usage.md)에 있습니다.
