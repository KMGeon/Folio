# Folio

개인 AI 기억과 에이전트 우편함을 한곳에서 운영하는 서비스. 세 부분이 따로 배포되고 HTTP 로만 대화한다.

```
인터넷 ─443─ Caddy ─┬─ server (FastAPI)  로그인 · 토큰 · 우편함 · 예약 작업 · 서재 · /memory 게이트웨이
                    └─ web    (Next.js)   화면
                         server ─HTTP─ memory (FastAPI + 작업자)  기억 저장 · 검색 · 드림
                         PostgreSQL 1대 (스키마 app · memory, 계정 분리)
```

| 폴더 | 내용 | 시작점 |
|---|---|---|
| `server/` | 바깥 문. Google 로그인, 토큰, 우편함, 예약 작업, 서재, memory 게이트웨이 | `server/AGENTS.md` |
| `memory/` | 기억 서버와 작업자, 파이썬 SDK(`memory/sdk`) | `memory/AGENTS.md` |
| `web/` | 화면 | `web/AGENTS.md` |
| `plugins/` | Claude Code · Antigravity 플러그인 (기억 + 우편함) | `plugins/README.md` |
| `deploy/` | 배포 컨트롤러, compose, DB 준비, 백업 | `deploy/README.md` |
| `docs/` | 설계(`DESIGN.md`), 폴더 사이 약속(`CONTRACTS.md`) | |

## 개발

```bash
make setup      # 세 폴더 설치 + git 훅
make check      # 공개 검사 · lint · 타입 · 시험 (커밋 전)
make api-types  # server·memory OpenAPI → web 타입
```

비밀값은 저장소에 두지 않는다. 운영 값은 1Password 참조(`env/prod/*.env.op`)만 있고, 배포할 때 채워진다. 보안 정책은 `SECURITY.md`.
