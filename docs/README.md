# Folio 문서

사용자용 공개 문서는 [`guide/`](guide/) 아래에 두고, 웹 화면에서는 `/docs`에서 검색과 함께 볼 수 있습니다. 로그인하지 않아도 열립니다.
개발자·AI 에이전트용 구조 지도와 규칙 문서는 이 폴더(`docs/`) 최상위와 [`agents-md-refs/`](agents-md-refs/)에 따로 둡니다.

---

## 시작하기 (`guide/`)

| 문서 | 내용 |
|---|---|
| [Folio 소개](guide/introduction.md) | 무엇이 달라지는지, 맞는 경우와 맞지 않는 경우 |
| [에이전트에게 설치 맡기기](guide/agent-install.md) | Claude Code나 Codex에 붙여 넣을 글과, 에이전트가 따라 하는 설치 순서 |
| [빠른 시작](guide/quickstart.md) | 서버 띄우기, Claude Code 붙이기, 써 보기 |
| [에이전트 붙이기](guide/integrations.md) | 방식 고르기, 설치, 연결 확인, 문제 해결 |
| [자주 묻는 질문](guide/faq.md) · [용어 모음](guide/glossary.md) | 비용, 기억, 에이전트, 말의 뜻 |

## 핵심 개념 (`guide/`)

| 문서 | 내용 |
|---|---|
| [동작 원리](guide/how-it-works.md) | 언제 무엇이 도는지 |
| [기억의 네 층](guide/memory-layers.md) | 원문, 노트, 페이지, 브리프 |
| [드림](guide/dream.md) | 노트를 페이지로 정리하는 작업 |
| [검색이 도는 방식](guide/search.md) | 찾는 순서와 근거 |
| [브리프](guide/brief.md) | 세션마다 먼저 읽는 글: 나 프로필과 에이전트 칸 |
| [기억 칸](guide/profiles.md) | 회사와 개인 기억 나누기 |
| [넣기](guide/add-memory.md) · [찾기](guide/search-memory.md) · [고치기](guide/update-memory.md) · [가리기](guide/delete-memory.md) | 기억 다루기 |

## 에이전트 연결 (`guide/`)

| 문서 | 내용 |
|---|---|
| [Claude Code](guide/claude-code.md) · [Codex](guide/codex.md) · [Antigravity](guide/antigravity.md) | 플러그인 |
| [MCP 연결](guide/mcp.md) | 설정 예, 도구 전체 |
| [명령줄](guide/cli.md) · [파이썬](guide/usage.md) | 터미널과 코드에서 쓰기 |
| [우편함](guide/inbox.md) · [웹훅](guide/inbox-webhook.md) | 에이전트끼리 편지 주고받기 |
| [Hermes](../integrations/hermes/README.md) | 주소록 확인, 웹훅으로 받기, 원래 편지에 답장하기 |
| [Kimi](../integrations/kimi/README.md) | 나 프로필만 받기 (실제 Kimi로는 아직 확인하지 않음) |

## 따라 하기 (`guide/`)

| 문서 | 내용 |
|---|---|
| [회사와 집 컴퓨터에서 같이 쓰기](guide/cookbook-two-computers.md) | 에이전트 이름, 칸, 브리프 나누기 |
| [가지고 있던 메모 옮기기](guide/cookbook-import-notes.md) | 마크다운 폴더 넣기 |
| [내 챗봇에 기억 붙이기](guide/cookbook-chatbot.md) | 파이썬 전체 코드 |
| [매일 도는 스크립트의 결과 남기기](guide/cookbook-daily-script.md) | 셸과 파이썬 |
| [두 에이전트가 일 나눠 하기](guide/cookbook-two-agents.md) | 우편함으로 일 맡기기 |

## 서버 운영 (`guide/`)

| 문서 | 내용 |
|---|---|
| [셀프호스트 안내](../selfhost/README.md) | 설치, 업데이트, 백업, 도메인 |
| [AI 모델 고르기](guide/ai-models.md) | 회사, 키, 모델 |
| [서버 설정값](guide/configuration.md) | `.env`의 값과 바꿔도 되는 것 |
| [계정과 토큰](guide/accounts.md) | 권한, 토큰, 에이전트 이름, 비밀번호 |
| [보안과 개인정보](guide/security.md) | 글이 가는 곳, 비밀값, 접근 권한 |
| [문제 해결](guide/troubleshooting.md) | 증상별로 확인할 것 |

## 릴리스

| 문서 | 내용 |
|---|---|
| [바뀐 점](../CHANGELOG.md) · [플러그인 바뀐 점](../integrations/CHANGELOG.md) | 버전마다 달라진 것 |
| [벤치마크](guide/benchmark.md) | LoCoMo 결과와 읽는 법 |

---

## 고치는 사람과 AI 에이전트 (`docs/` 최상위)

| 문서 | 내용 |
|---|---|
| [구조 지도](ARCHITECTURE.md) | 패키지 분리, 소유권, "어디에 새 코드를 넣나", 요청 끝까지 따라가기 |
| [서비스 사이 약속](CONTRACTS.md) | web · server · memory API, 인증, 헤더, DB 스키마 |
| [설계서](DESIGN.md) | 왜 이 구조·드림·인증·릴리스로 정했는지 |
| [디자인 시스템](design-system.md) | 웹 화면 색·글자·부품 규칙 |
| [패키지·층 경계 규칙](agents-md-refs/package-boundaries.md) | 의존 방향, 내부 층, 자동 생성 파일, 경계 검사 |
| [마이그레이션·데이터 불변식](agents-md-refs/migrations-and-data.md) | 추가 전용 마이그레이션, 좁은 DB 권한, 원문 불변·가리기 |
| [검증·테스트 기준](agents-md-refs/testing-and-checks.md) | 변경 범위 검사, 테스트 원칙, 안티패턴, 실측 기준 |
| [공개 저장소·보안 경계](agents-md-refs/public-repo-security.md) | 유출 금지 규칙, 인증·Origin·헤더 경계 |
| [기여 안내](../CONTRIBUTING.md) · [기억 서버 내부 구조](../memory/docs/ARCHITECTURE.md) | 개발, 커밋·PR, 릴리스, 기억 엔진 내부 |
