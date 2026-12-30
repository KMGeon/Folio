# 연결 규격 — 새 folio 메모리 API · MCP · 플러그인 (2026-12-20, 최종 확정판)

지금은 플러그인이 mem0 흉내 주소(`/v3/memories/add`, `/v3/memories/search`, `/v2/memories`, `/v1/event`)를 부르고,
`folio-api`가 받아 mem0 서버(`/memories`, `/search`)로 넘긴다. 새로 만들면서 **mem0 흉내를 끊고 우리 규격으로 바꾼다.**
플러그인(`integrations/`)은 우리 것이므로 고친다.

## 인증과 `profile` 결정 규칙 (API KEY 1개 기본 + 선택 잠금)
평소에는 mem0처럼 **API KEY 1개**(또는 기기당 1개)로 요청에 `profile`(선택) · `repo`(선택) · `agent`(선택)를 보낸다.
서버(`folio-api`)가 `profile`을 결정하는 우선순위:
1. **잠금 토큰 (`api_tokens.profile IS NOT NULL`)**: 요청의 `profile`을 무시하고 토큰의 `profile`로 강제 고정 (격리가 꼭 필요한 봇·기기용).
2. **일반 토큰 (`api_tokens.profile IS NULL`, 기본)**: 요청에 `profile`이 있으면 형식 검증 후 사용 (예: Hermes `hermes-botsmith`).
3. **요청에 `profile`이 없으면**: 서버의 `repo → profile` 규칙표(기존 `domain_rules.py` 방식: `MEMORY_WORK_REPO_PATTERNS`(JSON glob 목록, 예 `["acme-*"]`)에 맞는 저장소 → `work`, 나머지 → `personal`)로 자동 판정.

## REST (`folio-api`, API KEY 필수)
| 주소 | 하는 일 | 대신하는 것 |
|---|---|---|
| `GET /api/memory/brief?agent=A` | 1계층 브리프 `{shared, agent, agent_body, agent_version}`: 공용 + 그 에이전트 칸 (칸마다 ≤6,000자, `agent`가 없으면 키·토큰의 에이전트(예: `macbook`), `inject_briefs=false`면 빈 값). 토큰의 에이전트가 받아 가면 그 이름 칸이 생긴다(`memory_brief_agents`). 이름 없는 토큰이 `agent`로 본문 있는 칸을 받아 가도 받아 간 것으로 적는다. 드림은 30일 안에 받아 간 에이전트의 칸만 고친다 | 없음 (새로) |
| `GET /api/memory/briefs` · `PUT /api/memory/brief {scope, body, base_version?}` | 브리프 칸 전부 보기(30일 안에 받아 간 에이전트 · 키에 적힌 에이전트 · 본문이 있는 칸, `edited_by`: person·dream·에이전트 이름) · 칸 하나 고치기. 사람(에이전트 이름 없는 관리자 세션)은 모든 칸, **에이전트 토큰은 자기 칸만**(공용·남의 칸은 403). `shared`(나 프로필)는 드림이 고치고, 프로필 줄이 생긴 뒤 사람이 고치면 줄에 맞춰 다시 적는다. 3,000자에 다 들어가지 않으면 쓰지 않고 422(`detail`에 넘는 글자 수). 보기의 `scopes[].limit`이 칸마다의 한도(줄이 있는 `shared`는 3,000, 나머지는 6,000)이고, 맨 위 `limit`(6,000)은 옛 화면용이다. `base_version`이 지금 판과 다르면 `stale` | 없음 (새로) |
| MCP `memory_brief` · `memory_brief_update {body, base_version}` | 에이전트가 자기 칸을 CLAUDE.md처럼 읽고 고친다. 브리프 받기(`inject_briefs`)가 꺼진 키에는 `/brief`처럼 빈 값을 준다 (server 커넥터는 `get_brief` · `update_brief`) | 없음 (새로) |
| `POST /api/memory/recall` | 매 프롬프트 검색 `{query, top_k≤5, session_id, profile?, repo?, agent?}` → `[{text, page/episode, 날짜, 출처, repo, 점수}]` (같은 `repo` 가점 · `kept` 감점) | `/v3/memories/search` |
| `POST /api/memory/related` | 기억 하나와 뜻이 가까운 기억 `{id: "page:3" | "episode:12"}` 또는 `{type, slug}`, `top_k≤20`, `profile?`, `include_evidence?` → `{source, results, profile}` (저장된 벡터 평균으로 찾는다, 바깥 모델 호출 없음) | 없음 (새로) |
| `POST /api/memory/episodes` | 짧은 기록 저장 `{body, idempotency_key, occurred_at, session_id, profile?, repo?, agent?, origin?}` (허용 목록 무관). `origin`: `user`(사용자가 직접 말함) · `inferred`(AI의 짐작), 없으면 모름. 본문의 `agent`는 도구 이름이고 `tool`에 저장된다. 저장되는 `agent`는 토큰의 에이전트 이름이고, 없으면 도구 이름이다 | `/v3/memories/add` |
| `GET /api/memory/episodes` · `/episodes/{id}` | 기록 목록(최신순) · 한 건. 꼬리표는 `agent`(에이전트 이름)와 `tool`(도구 이름, 모르면 null) | 없음 (새로) |
| `PUT /api/sessions/{device}/{session_id}/g/{generation}/chunks/{start}` | 세션 원문 업로드 (기존 그대로 · `repo`/메타데이터로 서버가 `profile` 자동 판정) | 그대로 |
| `GET /api/memory/pages` · `/pages/{type}/{slug}` · `/pages/{id}/history` | 페이지 보기·이력 (`profile?`, `repo?` 선택) | `/v2/memories`, `/memories/{id}/history` |
| `GET /api/memory/usage` | 사용량 | `/api/usage` (mem0 파일 읽기) |

## MCP 도구 (`/mcp`)
| 도구 | 입력 | 설명 |
|---|---|---|
| `memory_search` | `query`, `top_k(≤20)`, `profile?`, `type?`, `repo?`, `include_evidence?` | 깊은 검색. 기본은 페이지+미반영/일회성 노트 |
| `memory_related` | `id`(검색 결과의 id) 또는 `type`+`slug`, `top_k(≤20)`, `profile?`, `repo?`, `include_evidence?` | 이 기억과 뜻이 가까운 다른 기억 |
| `memory_page` | `type`, `slug`, `profile?` | 페이지 전체 + 최근 `history` |
| `memory_remember` | `text`, `said_by_user?`, `profile?`, `repo?` | "기억해"·"틀렸어, 이제 X" → `event` 에피소드(허용 목록 무관) + 해당 프로필 드림을 몇 분 뒤로 예약. `said_by_user`가 참이면 `origin=user`, 거짓이면 `inferred` |
| `memory_history` | `type`, `slug`, `profile?`, `version?` | "예전엔?" 질문 |
| (기존) `inbox_*` | | 그대로 |

에이전트는 페이지를 직접 고치지 못한다 (쓰는 쪽은 드림 하나).

## 플러그인 훅 (Claude Code · Codex · Antigravity)
- **토큰 1개 사용**: 클라이언트 다중 토큰 매핑 없음. 지금처럼 API KEY 1개만 저장하고 요청마다 `repo`·`agent`를 실어 보낸다 (`profile`은 서버 규칙이 자동 판정).
- **병행 기간 (확정 C5)**: P4~P6 동안 새 folio API와 기존 mem0에 동시 쓰기(dual-write) 후 시험지(96.7%) 비교 통과 시 mem0 쓰기 중단.

| 훅 | 지금 | 바뀐 뒤 |
|---|---|---|
| `SessionStart` | 없음/안내 | `GET /api/memory/brief` (칸은 토큰의 에이전트, 이름 없는 예전 키면 `?agent=<플러그인>`) → AI가 스스로 읽는 자리에 쓴다: Claude Code·Antigravity는 rules 파일(`folio-profile.md`), Kimi는 `AGENTS.md`의 우리 구역. Claude Code의 CLAUDE.md가 브리프 파일을 `@경로`로 가져오면 그 길만 쓴다. Codex와, 파일에 쓸 수 없을 때는 대화에 넣는다 (자리마다의 표는 `sdk`의 `brief_file.py`) |
| `UserPromptSubmit` | `/v3/memories/search`, 상위 5, 0.5 이상 | `POST /api/memory/recall` (`repo`·`agent` 전달), 결과에 "N일 전 · 출처" |
| `PostToolUse` · `Stop` | 5턴마다 `/v3/memories/add` (Haiku 추출) | 세션 원문 업로드만 (허용 저장소). 추출은 서버 작업자가 |
| MCP | `search_memories` 등 4개 | 위 MCP 도구 (`memory_remember`는 허용 목록 무관) |

## 다른 에이전트
| 에이전트 | 지금 | 바뀐 뒤 | 확인 필요 |
|---|---|---|---|
| Codex | mem0 MCP 검색만 (11/18 기록) | 플러그인 `integrations/codex` (훅 + stdio MCP, `agent="codex"`) | |
| Hermes (프로필 6개+) | 키 1개 + `user_id=owner-*` | **API KEY 1개**(`inject_briefs=false`) + 요청에 `profile="hermes-*"`, `agent="hermes"` (격리 필요한 봇만 잠금 토큰 선택 발급) | Hermes 쪽 mem0 연결 코드 확인 안 함 |
| Aside | MCP 연결, 23:30 복사 루틴(일시정지) | folio MCP 검색만, 복사 영구 중단 (C3=A) | |
