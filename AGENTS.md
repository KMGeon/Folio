# Folio — 작업 안내

여러 AI 에이전트가 함께 쓰는 셀프호스트 기억 서버 + 우편함. 폴더마다 따로 설치·시험하는 저장소다.
이 문서에는 저장소 전체에 걸리는 것만 둔다. 폴더 안의 규칙은 그 폴더의 `AGENTS.md`에 있다.

## 어디를 고치나

```
web ──HTTP──▶ server ──memory/sdk(HTTP)──▶ memory ──▶ PostgreSQL
integrations(에이전트 쪽) ──HTTP──▶ server   (schema app = server, schema memory = memory)
```

| 폴더 | 무엇 | 고치기 전에 읽을 것 |
|---|---|---|
| `server/` | 바깥 문: 로그인·토큰·우편함·예약 작업 (Python) | `server/AGENTS.md` |
| `memory/` | 기억 엔진: 받기·추출·검색·드림 (Python, 바깥 포트 없음) | `memory/AGENTS.md` |
| `memory/sdk/` | memory를 부르는 클라이언트. 플러그인과 server가 쓴다 | `memory/sdk/AGENTS.md` |
| `web/` | 화면만 (Next.js, DB에 직접 붙지 않음) | `web/AGENTS.md`, 모양은 `docs/design-system.md` |
| `integrations/` | 에이전트 연동 전부: Claude Code · Codex · Antigravity 플러그인, Hermes 우편함 도구 | `integrations/AGENTS.md` |
| `selfhost/` | 설치 스크립트와 compose | `selfhost/README.md` |
| `bench/` | LoCoMo 성능 측정 | `bench/README.md` |

## 폴더 사이의 약속

- 폴더끼리 맞물리는 지점(경로, 머리글, 스키마, 인증)은 `docs/CONTRACTS.md`가 정한다. 바꾸려면 그 문서를 먼저 고친다. 전체 설계는 `docs/DESIGN.md`.
- server와 memory는 서로의 코드를 import하지 않고, 상대 스키마를 조인하지 않는다. 겹치는 작은 코드는 각자 둔다.
- 한 곳을 고치면 같이 다시 만들어야 하는 것:

| 고친 것 | 저장소 루트에서 | 생기는 것 (손으로 고치지 않는다) |
|---|---|---|
| server·memory의 API 모양 | `make api-types` | `web/src/lib/api/*.gen.ts` |
| `memory/sdk` | `make sync` | `integrations/*/lib/` |
| `docs/*.md` · `selfhost/README.md` · `CHANGELOG.md` | `make site-docs` | `web/src/content/docs.gen.ts` · `web/public/docs/` (공개 화면 `/docs`) |

## 명령 (저장소 루트에서)

| 할 일 | 명령 |
|---|---|
| 처음 설치 + git 훅 | `make setup` |
| 고친 폴더만 검사 (push 때 훅이 바뀐 폴더를 돌린다) | `make check-memory` · `make check-server` · `make check-web` · `make check-api-types` · `make check-repo` |
| 전체 검사 | `make check` |
| 공개 저장소 검사 | `make public` |

server·memory 시험은 실제 PostgreSQL 컨테이너를 띄우므로 Docker가 켜져 있어야 한다. 이미지가 없으면:
`docker build -t folio-memory-postgres:0.8.7-bigm memory/docker/postgres`

## 지킬 것

- **공개 저장소다.** 실제 IP·이메일·호스트 이름·개인 경로·비밀값을 파일에도 커밋 작성자에도 넣지 않는다. 예시는 `192.0.2.x` · `example.com`. CI는 커밋 이메일이 GitHub 가림 주소가 아니면 실패한다.
- 누구나 자기 서버에 설치한다. 주인 이름·도메인·시간대처럼 설치마다 다른 값은 코드에 쓰지 않고 설정으로 읽는다.
- 기억의 원문은 지우지 않고 덧붙이기만 한다. 유일한 예외는 `memory/src/folio_memory_server/privacy/`의 가리기·지우기다.
- 마이그레이션은 추가만 하는 방식으로 쓴다. 이미 돌고 있는 서버의 자료가 그대로 남아야 한다.
- 문서와 화면 문구는 쉬운 한국어로 쓴다.

## 커밋과 PR

- 커밋 제목은 `feat(memory): …한다`처럼 갈래(폴더) + 한국어 한 문장. 한 커밋에는 한 가지 이유만, 바꾼 파일만 지정해 담는다.
- 훅과 워크플로가 무엇을 언제 보는지, 새 검사를 어디에 더하는지는 `CONTRIBUTING.md`에 있다.
- 훅이 실패하면 원인을 고친다. `--no-verify`로 넘기지 않는다.
- PR은 `.github/pull_request_template.md`의 칸을 `.claude/skills/pr-craft/SKILL.md`대로 채우고, 실제로 돌린 시험 결과만 적는다.
- 병합: 맡은 일의 PR은 자동 검사(CI)가 모두 통과하면 묻지 않고 merge commit으로 병합한다. 남이나 다른 세션이 연 PR, 주인이 "PR까지만"이라고 한 일은 병합하지 않는다.
- `main` 병합은 배포가 아니다. 배포는 버전 태그로 만드는 릴리스와 서버 업데이트이고, 하기 전에 주인에게 묻는다.
