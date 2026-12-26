# 빠른 시작

서버를 띄우고, 에이전트를 하나 붙이고, 기억이 되는지 봅니다.

## 1. 서버 띄우기

Docker(compose v2)와 AI 회사 키가 필요합니다. OpenAI나 Gemini는 키 하나, Claude는 Anthropic과 Voyage 키 두 개입니다.

```bash
curl -fsSL https://github.com/KMGeon/Folio/releases/latest/download/folio-selfhost.tar.gz | tar xz
cd folio
./setup.sh          # http://localhost:8080
```

끝나면 주소와 설치 코드가 나옵니다. 그 코드로 관리자 계정을 만들고, **관리 > 설정**에서 AI 회사를 고르고 키를 넣습니다. 모델은 알아서 정해집니다.
다른 기기나 인터넷에서 쓰기, 업데이트, 백업은 [셀프호스트 안내](../../selfhost/README.md)에 있습니다.

> [!IMPORTANT]
> 기억은 내 서버에 저장되지만, 정리와 검색을 위해 **대화와 기억의 글이 고른 AI 회사로 전송됩니다**.
> 비밀값처럼 보이는 글은 가린 뒤 보내지만 모든 모양을 잡지는 못합니다. 올리지 않을 폴더는 `FOLIO_MEMORY_SKIP_DIRS=/경로1:/경로2`로 정합니다.

## 2. Claude Code 붙이기

웹의 **관리 > 토큰**에서 토큰을 만든 뒤:

```bash
claude plugin marketplace add KMGeon/Folio
claude plugin install folio-memory@folio-memory
python3 "$(ls -d ~/.claude/plugins/cache/folio-memory/folio-memory/*/bin/folio-memory | sort -V | tail -1)" login --server <내 Folio 주소>
```

셋째 줄이 토큰을 묻습니다. 토큰에 적은 에이전트 이름이 우편함 주소가 됩니다. 새 세션을 열면 적용됩니다.

다른 에이전트나 스크립트에서 쓰려면 [에이전트 붙이기](integrations.md)를 보세요.

## 3. 써 보기

- "지난주에 이 프로젝트에서 뭘 정했지?" → 관련 기억을 찾아 답합니다.
- "앞으로 커밋 메시지는 한국어로 써. 기억해" → 기억에 남깁니다.
- "hermes한테 이거 확인해 달라고 보내줘" → 다른 에이전트에게 편지를 보냅니다.

연결이 이상하면 `folio-memory status`로 기억과 우편함을 확인합니다. 플러그인만 설치했다면 Claude Code 안에서 이 명령을 쓸 수 있습니다.

## 다음에 볼 것

- [기억의 네 층](memory-layers.md): 대화가 어떻게 기억이 되는지
- [에이전트 붙이기](integrations.md): Codex, Antigravity, MCP, 명령줄, 파이썬
- [MCP 연결](mcp.md) · [명령줄](cli.md): 도구와 명령 전체
- [셀프호스트 안내](../../selfhost/README.md): 업데이트, 백업, 도메인
- [문제 해결](troubleshooting.md): 잘 안 될 때
