# Folio 구현 약속 (작업자 공통)

설계는 `docs/DESIGN.md`. 이 문서는 폴더끼리 맞물리는 지점만 못 박는다. 바꾸려면 이 문서를 먼저 고친다.

## 1. DB

- PostgreSQL 17 + pgvector + pg_bigm 하나 (`memory/docker/postgres` 이미지). database `folio`.
- 스키마 `app` = server 전용 (DB 계정 `folio_server`), 스키마 `memory` = memory 전용 (DB 계정 `folio_memory`).
- 확장(vector, pg_bigm)은 `public`에 한 번 설치(`selfhost/db/init.sh`). 두 계정 다 `public` 사용만 가능.
- 각 서비스는 연결할 때 `search_path=<자기 스키마>,public`. Alembic 기록표도 자기 스키마에 둔다 (`version_table_schema`).
- 환경 변수: server `SERVER_DATABASE_URL`, memory `MEMORY_DATABASE_URL` (둘 다 `postgresql://...`).
- 두 스키마 사이 외래 키·조인 없음.

## 2. memory 서비스 인증 (server → memory)

- 직접 붙는 방식(`X-API-Key` / `Authorization: Bearer` = memory_keys, 관리자 키)은 memory만 따로 띄울 때와 시험에 쓴다.
- 서비스 방식: 머리글 `X-Folio-Service-Key: <MEMORY_SERVICE_KEY>` (상수 시간 비교)가 맞으면 아래 머리글로 Principal을 만든다.

| 머리글 | 필수 | 뜻 |
|---|---|---|
| `X-Folio-Account` | 예 | memory 쪽 계정 문자열 (server `accounts.memory_account`) |
| `X-Folio-Key-Id` | 아니오 | server 토큰 id (기록용) |
| `X-Folio-Profile-Lock` | 아니오 | 토큰이 잠긴 profile |
| `X-Folio-Agent` | 아니오 | server가 정한 에이전트 이름 (4장). 정해진 이름이 없으면 싣지 않는다 |
| `X-Folio-Reads-Shared` | 아니오 | `1`/`0` |
| `X-Folio-Inject-Briefs` | 아니오 | `1`/`0` |
| `X-Folio-Admin` | 아니오 | `1`이면 관리자 (server 권한이 admin·master일 때만 보냄) |

- 서비스 키가 틀리면(또는 memory에 `MEMORY_SERVICE_KEY`가 없으면) 401. `X-Folio-Account`가 없거나 `X-Folio-Profile-Lock` 형식이 틀려도 401. 서비스 키 없이 `X-Folio-*`만 오면 무시.
- profile은 토큰의 잠금 → 요청의 `profile` → 저장소 이름 규칙(`MEMORY_WORK_REPO_PATTERNS`) → `personal` 순서로 정한다.
- 잠긴 토큰으로 다른 profile을 `?profile=`로 읽으면 403. 예외: 브리프의 `shared`(나 프로필)는 잠긴 토큰도 받는다. `personal` 노트에서 나오지만 여러 칸에 공통인 선호이기 때문이다.
- `X-Folio-Inject-Briefs: 0`이면 `GET /brief`와 MCP `memory_brief`가 브리프 글을 비워 준다. 프로필을 주지 않으려면 이것을 끈다.
- memory는 바깥 포트를 열지 않는다 (compose 내부망만).

## 3. memory API

경로 앞에 `/api/memory`가 붙는다 (예: `GET /api/memory/episodes`). 아래 표와 "그 밖의 경로"는 이 앞부분을 뺀 이름이다.
예외: `/api/sessions/{id}/lines`, `/mcp`, `/health`는 적힌 그대로. web은 server를 거쳐 `/memory/api/memory/episodes`처럼 부른다.

| 메서드·경로 | 응답 |
|---|---|
| `GET /episodes?profile=&kind=&q=&before_id=&limit=50` | `{"episodes":[{id, profile, kind, body, repo, agent, tool, source, created_at}], "next_before_id": int|null}` 최신순. `limit` 1~200, `agent` = 에이전트 이름, `tool` = 그 에이전트가 도는 도구(모르면 null, 아래), `source` = 세션 id(없으면 null), `created_at` = 받은 시각 |
| `GET /episodes/{id}` | 위 항목 하나 + `redacted` 여부 + `occurred_at` |
| `GET /stats` | `{"episodes": n, "pages": n, "by_profile": {...}, "by_kind": {...}, "pending_cards": n, "last_dream_at": ts|null, "last_review_at": ts|null, "pages_to_review": n, "held_notes": n, "closed_held_notes": n, "skipped_notes_7d": n, "failed_jobs": n, "stale_dream_runs": n}` `last_review_at` = 마지막 돌아보기가 시작한 때, `pages_to_review` = 고쳤거나 한 번도 보지 않아 돌아보기를 기다리는 페이지, `held_notes` = 드림이 보류한 노트, `closed_held_notes` = 그 가운데 세 번 보류되어 드림이 더 읽지 않는 노트, `skipped_notes_7d` = 최근 7일 동안 추출이 버린 노트, `failed_jobs` = 실패로 끝난 작업, `stale_dream_runs` = 임대 시간(`MEMORY_JOB_LEASE_SECONDS`)보다 오래 실행 중인 드림. 잠긴 토큰에는 그 profile 것만 센다 (작업은 그 profile의 드림·지우기와, 그 profile의 줄이 있는 세션의 추출) |
| `GET /checks` | 관리자만(아니면 403). 설치 전체가 제 일을 하고 있는지: `{"checked_at", "worker": {state, seen_at}, "database": {size_bytes}, "ai": {state, llm, embed, reason, since}, "work": [{kind, state, cause, reason, last_done_at, failed_at, waiting, when}]}` (아래 "점검") |
| `GET /dream` · `/dream/pages` · `/dream/pages/{id}` · `/dream/cards` · `/dream/briefs` · `/dream/held` | 관리자만(아니면 403). 드림이 무엇을 바꿨는지 (아래 "드림 기록") |
| `GET /profiles` | `{"profiles":[{name, episodes, pages}]}` |
| `GET /standup?day=YYYY-MM-DD` | `{"day", "standup": {day, yesterday, today, blockers, episodes_read, model, generated_at, edited_at}|null}` 날짜는 설정한 시간대, 빼면 오늘. 항목 = `{text, tags, episode_ids}` |
| `POST /standup/generate?day=` | 위와 같은 모양. 어제·오늘 노트(옛 기억·가린 것 제외)와 지난 스탠드업으로 AI가 새로 쓴다 (덮어씀, 사용량 `standup`) |
| `PUT /standup?day=` | 본문 `{yesterday, today, blockers}` (칸마다 12개, 한 줄 300자). 사람이 고친 판, `edited_at` 기록 |
| `GET /worklog?day=YYYY-MM-DD&profile=` | `WorklogDay`: 그날의 한 일 (아래 "한 일"). `day`를 빼면 오늘, `profile`을 빼면 모든 칸 |
| `GET /worklog/week?day=&profile=` | `WorklogWeek`: 그날이 든 주(월요일부터)의 한 일 |
| `POST /worklog/generate?day=&profile=` | `WorklogDay`: 정리하는 작업을 넣고 기다리지 않고 답한다(작업을 넣은 뒤의 상태). 할 일(읽지 않은 대화 또는 `stale`)이 없으면 아무것도 넣지 않는다 |
| `POST /ask` | 본문 `{question, profile?}` (물음 1~500자). 기억을 한 번 찾고 AI에 한 번 물어 한 문장으로 답한다 (아래 "물어보기") |
| `GET /ask/suggestions?profile=` | `{"profile", "questions":[...]}` 지금 기억이 답할 수 있는 질문 네 개까지. AI가 없거나 실패하면 빈 배열 |
| `GET /trend?span=today\|7d\|30d\|all&profile=` | `{"span", "unit": "hour"\|"day"\|"month", "timezone", "buckets":[...], "agents":[{agent, counts, total}], "total", "searches":[...], "searches_total"}` 막대마다 쌓인 기억(옛 기억 포함, 가린 것 제외)과 검색 횟수. 빈 막대도 준다. `all`은 첫 기억부터, 62일보다 길면 달로 묶는다. 검색용 AI 없이 낱말로만 찾은 것은 세지 않는다 |
| `GET /usage?days=30` | `{"usage":[{day, provider, model, purpose, calls, input_tokens, output_tokens, cache_read_tokens, cache_write_tokens, rate_limited, avg_latency_ms, input_usd, output_usd}], "jobs":[{kind, status, n}], "first_day": day|null, "dream_by_profile":[{profile, calls, usd}]}` 하루는 설정한 시간대로 자르고 오늘을 포함해 `days`일. `*_usd`는 어림한 비용 (아래 "사용량") |
| `GET /usage/agents?days=30` | 에이전트마다 기억을 어떻게 쓰는지 (아래 "사용량"). `days` 1~366. 잠긴 토큰에는 그 profile 것만 센다 |
| `GET /activity?day=` | `{"day", "timezone": "<설정한 시간대>", "agents":[{agent, hours:[24], total}], "total"}` 그날 시간마다 에이전트별 기억 수 (옛 기억 제외) |

그 밖의 경로: `GET/PUT /brief`, `POST /recall`, `POST /related`, `POST /episodes`, `GET /pages`, `GET /pages/{id}/history`, `GET /pages/{type}/{slug}`, `POST /pages/{id}/{pin|unpin}`, `GET /cards`, `POST /cards/{id}/{approve|reject}`, `POST /episodes/{id}/redact`, `POST /api/sessions/{id}/lines`, `POST /mcp`, `GET /health`.

기억에는 꼬리표가 두 개 붙는다: `agent`(누가)와 `tool`(어떤 도구에서). server가 정한 이름(`X-Folio-Agent`)과 본문의 `agent`(플러그인이 보내는 도구 이름)로 정한다.

| `X-Folio-Agent` | 본문 `agent` | 저장되는 `agent` | 저장되는 `tool` |
|---|---|---|---|
| 있음 | 있음 | `X-Folio-Agent` | 본문 `agent` |
| 있음 | 없음 | `X-Folio-Agent` | 비움 |
| 없음 | 있음 | 본문 `agent` | 본문 `agent` |
| 없음 | 없음 | 비움 | 비움 |

- 본문 `agent`는 앞뒤 공백을 떼고, 빈 값은 없는 것으로 친다.
- 걸리는 곳: `POST /api/sessions/{id}/lines`, `POST /episodes`, MCP `memory_remember`(도구는 `mcp`), 찾기 기록. 뽑은 노트는 근거 첫 줄의 두 꼬리표를 물려받는다.
- `tool` 칸이 생기기 전에 쌓인 기억은 `tool`이 null이고 `agent`도 전에 적힌 값 그대로다. 고치지 않는다. `/trend`와 `/activity`는 저장된 `agent`로 묶는다.

### 점검 (`GET /checks`)

상태는 memory가 정하고 web은 그리기만 한다. 기억 내용, 원래 오류 글, 계정 이름은 싣지 않는다. 이 경로가 없는 옛 서버는 404를 준다.

- `worker.state`: `ok` | `stopped`. 작업자는 30초마다 신호를 남긴다. 3분 넘게 없으면 `stopped`다.
- `ai.state`: `ok` | `missing`(글을 쓰는 AI나 뜻을 찾는 AI가 설정되지 않음. 어느 쪽인지는 `llm`, `embed`) | `refused`(마지막으로 끝난 일이 AI의 거절로 실패함. `since` = 처음 거절당한 때).
- `work`: 늘 `extract`(노트 뽑기), `dream`(드림), `review`(돌아보기) 차례로 온다. 시킬 때만 도는 일(`reindex`, `switch_index`, `redact`, `purge`)은 마지막 것이 실패했을 때만 뒤에 붙는다. 한 일 정리(`worklog`)는 예약으로도 돌지만 마찬가지로 실패했을 때만 붙는다.
- `work[].state`는 위에서부터 처음 맞는 것 하나다.

| `state` | 언제 | `cause` |
|---|---|---|
| `off` | 설정에서 껐다 (`MEMORY_REVIEW_DAILY_RUNS=0`인 돌아보기) | |
| `stopped` | 작업자의 신호가 없다 | `worker` |
| `waiting` | AI가 설정되지 않았다 | `ai` |
| `stopped` | 마지막으로 끝난 작업이 AI의 거절로 실패했고, AI가 아직 거절하고 있다 | `ai` |
| `failed` | 그 밖의 까닭으로 실패했다. 이 일만 거절당한 것도 여기다 | |
| `late` | 때가 된 작업이 15분 넘게 기다린다 | |
| `running` | 지금 돌고 있다 | |
| `ok` · `never` | 끝낸 적이 있다 · 한 번도 없다 | |

- `cause`가 있으면 원인은 그쪽이다. 화면은 원인만 문제로 센다.
- `reason`: `no_credit`(잔액이 없거나 정해 둔 지출 한도에 닿음) | `key_refused`(키를 거절) | `rate_limited`(짧은 동안 너무 많이 부름) | `unreachable`(닿지 않음) | `other`. `ai.reason`에는 앞의 넷만 온다.
- `waiting`: 때가 됐거나 실패해서 쉬고 있는 작업의 수.
- `when`: 언제 도는지의 설정값. `extract`는 `{turns, quiet_seconds}`(`turns`가 0이면 대화 중에는 뽑지 않는다), `dream`은 `{after_seconds}`, `review`는 `{daily_runs}`, 뒤에 붙는 일은 null.

### 물어보기 (`POST /ask`, `GET /ask/suggestions`)

```
{"profile", "found": true, "answer": "한 문장", "detail": "두세 문장", "sources": [기억], "near": []}
{"profile", "found": false, "answer": "", "detail": "", "sources": [], "near": [기억]}
기억 = {"id": "page:12"|"episode:345", "source_type", "source_id", "page": "type/slug"|null, "title", "profile", "date", "text"}
```

- 칸은 `POST /recall`과 같은 순서로 하나를 정한다. 다른 칸의 기억은 AI에도 넘기지 않는다.
- `sources`는 AI에 실제로 넘긴 기억 가운데 셋까지다. AI가 근거를 대지 못했거나 넘기지 않은 번호만 댔으면 답을 버리고 `found`를 false로 한다.
- `near`는 답이 없을 때만 있다: 물음과 같은 대상을 다루는 페이지 둘까지. 없으면 빈 배열이다.
- 물은 말과 답은 저장하지 않는다. 찾기 기록 한 줄(찾은 말 없이)과 사용량 `answer`만 남는다. 비밀값 모양은 찾기 전에 가린다.
- 노트 뽑기에 고른 모델이 답한다. 모델이 없으면 503, 회사가 거절했거나 답이 잘렸으면 502.
- 추천 질문은 최근에 바뀐 주제 12개의 제목과 요약으로 만들어 memory 프로세스의 메모리에만 둔다. 주제가 바뀌었을 때만, 여섯 시간에 한 번까지 새로 만든다. 기억을 가리면(`redact`) 바로 버린다.

### 드림 기록 (`GET /dream…`)

드림과 돌아보기가 이미 남긴 기록(페이지 이력, 반영한 카드, 브리프 판, 보류 표시)을 모아 읽기만 한다. 따로 저장하는 것은 없다. 하루는 설정한 시간대로 자른다. 이 경로가 없는 옛 서버는 404를 준다.

| 경로 | 응답 |
|---|---|
| `GET /dream` | 오늘의 숫자와 지금 보류 중인 노트: `{"day", "timezone", "pages": {changed, created, edits}, "cards": n, "briefs": {edits, added, changed, removed}, "held": {waiting, closed}}` |
| `GET /dream/pages?before=YYYY-MM-DD` | `{"days": [{day, changed, created, edits, pages: [{id, profile, type, slug, title, pinned, change, at, edits, created}]}], "next_before"}` 하루에 여러 번 고친 페이지도 한 줄. `edits` = 그날 고친 횟수, `change`·`at` = 그날의 마지막 변경 |
| `GET /dream/pages/{id}?day=YYYY-MM-DD` | `{"id", "day", "edits": [{version, at, change, by, lines, notes}]}` 새것부터. `by` = `dream` \| `review`(돌아보기), `notes` = 그 고침의 근거 노트 `{id, body, profile, agent, at}` |
| `GET /dream/cards?before=` | `{"days": [{day, cards: [{id, kind, at, reason, source, targets}]}], "next_before"}` 반영한 합치기·나누기·이름 바꾸기·공용으로 올리기. `source`·`targets` = `{type, slug, title, profile}`. 승인을 기다리는 카드는 `GET /cards`에 있다 |
| `GET /dream/briefs?before=` | `{"days": [{day, briefs: [{id, scope, version, at, reason, lines}]}], "next_before"}` 드림이 고친 판만. 사람이나 에이전트가 직접 고친 판은 없다 |
| `GET /dream/held?before_id=&limit=50` | `{"limit": 3, "notes": [{id, body, profile, agent, at, reason, tries, held_at, reread, reread_at, page}], "next_before_id"}` 새 노트부터. `limit` 1~200. 옮겨 온 기억(`legacy`)은 없다 |

- `lines`의 한 줄은 `{before, after}`다. `before`만 있으면 뺀 줄, `after`만 있으면 더한 줄, 둘 다 있으면 고친 줄. 자리만 옮긴 줄과 빈 줄은 없다.
- `before`는 그날을 빼고 더 앞의 날을 준다. 바꾼 것이 있는 날을 `pages`는 3일씩, `cards`와 `briefs`는 14일씩 준다. 더 없으면 `next_before`가 null이다.
- `reread`: `next_dream`(다음 드림이 읽는다) | `after`(`reread_at` 뒤의 드림이 읽는다) | `never`(응답의 `limit`번 보류되어 더 읽지 않는다). `reason`은 까닭의 코드이고 옛 표시에는 null이다.
- 노트 `body`는 600자까지다. 전체는 `GET /episodes/{id}`로 읽는다.

### 한 일 (`/worklog`)

대화 원문을 AI가 읽어 정리한 하루와 주다. 시각과 걸린 시간은 AI가 아니라 근거 줄의 시각으로 정한다. 하루는 설정한 시간대(`MEMORY_TIMEZONE`)의 새벽 4시부터 다음 날 새벽 4시까지다.

```
WorklogDay  { day, today, timezone, starts_at, ends_at, state, summary: [글], minutes, entries: [WorkEntry], todos: [WorkPoint], decisions: [WorkPoint], colors: [저장소 이름] }
WorkState   { making, failed, is_due, unread, conversations, generated_at|null }
WorkEntry   { key, profile, title, detail, repo|null, sources: [{tool|null, agent|null}], start, end, minutes, blocks: [{start, end}],
              outputs: [글], is_done, steps: [{at, text}], notes: [{id, body}] }
WorkPoint   { text, day, key }                     # key = 그 말이 나온 한 일
WorklogWeek { week, today, timezone, making, summary: [글], minutes, count, days: [WorkWeekDay], projects: [WorkProject], todos, decisions, colors }
WorkWeekDay { day, starts_at, ends_at, summary: [글], minutes, count, conversations, is_made, repos: [이름], bars: [{repo|null, start, end}] }
WorkProject { repo|null, text, minutes, entries: [{day, key, title}] }
```

| `state`의 칸 | 뜻 |
|---|---|
| `making` | 이 날의 작업이 도는 중이거나, 10분 안에 돌 차례로 기다리는 중. 정리용 AI가 없으면 거짓 |
| `failed` | 만드는 중이 아니고, 이 날의 끝난 작업 가운데 마지막 것이 실패했다. 예약이 미뤄 넣은 대기 작업은 보지 않는다 |
| `unread` | 읽지 않은 줄이 있는 대화 수 (예약 실행은 빼고) |
| `is_due` | 화면이 저절로 `POST /worklog/generate`를 부를 때. 오늘이고, 할 일이 있고, 만드는 중도 실패도 아니고, 정리한 적이 없거나 마지막 정리가 30분 넘게 지났고, 정리용 AI가 있다 |
| `conversations` | 그날 셀 대화 수. 0이면 대화가 없는 날이다 |

- 할 일이 있다 = 읽지 않은 대화가 있거나, 저장된 정리가 `stale`(지금까지 읽은 것으로 다시 만들어야 함)이다.
- `profile`을 빼면 칸마다의 하루를 합친다: 한 일은 시작 시각 순, `summary`는 활동이 긴 칸부터 한 줄씩, `minutes`는 겹친 시간을 한 번만 센다.
- 칸을 합친 `state`: 한 칸이라도 만드는 중이면 `making`이고, 할 일이 남은 칸이 실패했으면 `failed`다. 둘 가운데 하나라도 참이면 `is_due`는 거짓이다. 할 일이 없는 칸의 옛 실패는 세지 않는다 (칸 하나를 골라도 같다).
- 주의 `making`: 그 주를 만드는 작업이나 그 주의 하루를 만드는 작업이 하나라도 만드는 중이면 참이다.
- `colors`: 그 주에 시간을 많이 쓴 저장소 넷을 그 주에 처음 나온 순서로. 하루와 주가 같은 색을 쓴다. 나머지는 회색이다.
- 주의 `todos`에는 그 주 안에서 나중에 끝난 남은 일이 빠진다.
- `notes`: 그 한 일의 근거 줄에서 나온 노트 (가린 것은 빼고, 넘치면 나중에 나온 5개, 글은 200자까지). 저장하지 않고 읽을 때 찾는다.
- `projects`: 시간을 많이 쓴 차례.
- `days`: 그 주의 월요일부터 오늘(지난 주면 일요일)까지 날마다 하나.
- 오류: 401 · 403 잠긴 토큰이 다른 칸을 부름 · 422 오지 않은 날, 2000년 전, 틀린 칸 이름. `POST /worklog/generate`는 503 정리용 AI가 설정되지 않음도 준다.

### 사용량 (`GET /usage`, `GET /usage/agents`)

**비용**은 모델의 공개 단가(`providers/prices.py`)에 쓴 토큰을 곱한 어림이다. 회사가 주는 무료 토큰과 할인은 빼지 않는다. 단가를 모르는 모델은 `input_usd`와 `output_usd`가 null이다.

- `input_tokens`: 그 호출들이 읽은 토큰 전체. `cache_read_tokens`와 `cache_write_tokens`는 그 가운데 회사의 캐시에서 읽은 몫과 캐시에 쓴 몫이다 (캐시를 걸지 않는 호출은 0). `input_usd`는 세 몫에 각자의 단가를 곱해 더한다: 캐시에서 읽은 것은 싸고, 캐시에 쓴 것은 비싸다.

- `first_day`: 이 계정의 첫 AI 호출이 있던 날. 화면은 그 전의 날을 0으로 그리지 않는다.
- `dream_by_profile`: 기간 안의 드림 비용을 칸별로 묶은 것. 비용이 큰 순서이고, 단가를 모르면 `usd`가 null이다. 잠긴 토큰에는 그 칸만 준다.

**찾기 기록.** `POST /recall`, `POST /ask`와 MCP `memory_search`는 한 번에 한 줄을 `memory_recalls`에 남긴다. 적는 것은 `agent`, `tool`, `auto`, 준 결과 수(`hits`), 걸린 시간(`took_ms`), 칸, 때다. **찾은 말과 찾은 기억은 적지 않는다.** 기록하지 못해도 찾기는 그대로 답한다.

- `agent`와 `tool`은 위의 꼬리표 표대로 정한다. MCP `memory_search`의 도구는 `mcp`다.
- `auto`: `min_score`가 0보다 크면 참이다. 플러그인이 말을 걸 때마다 저절로 하는 찾기만 이 기준을 보낸다.

`GET /usage/agents`의 응답:

```
{"timezone", "days": ["YYYY-MM-DD", …], "recalls_since": day|null,
 "agents": [{"agent": 이름|null, "tools": [...], "recalls": [날마다], "recalls_auto": n, "recalls_found": n,
             "saved": [날마다], "sessions": [날마다], "sessions_total": n, "hours": [24],
             "notes": {"used", "kept", "held", "unread"}, "repos": [{"repo", "n"}]}]}
```

- `days`: 오늘을 포함해 `days`일. 이 계정의 첫 자취(찾기, 남긴 기억, 대화)보다 앞선 날은 뺀다. 날마다의 배열은 이 차례를 따른다.
- `recalls_since`: 찾기 기록이 시작된 날. 그 전에 찾은 것은 누가 찾았는지 알 수 없다.
- `recalls_found`: 결과가 하나라도 나온 찾기.
- `saved`: 남긴 기억. 옮겨 온 기억(`legacy`)과 가린 것은 뺀다. `notes`는 그 기억이 간 곳이다: `used` 페이지에 들어감, `kept` 한 번 쓰고 둠, `held` 보류, `unread` 드림이 아직 읽지 않음.
- `sessions`: 그날 원문이 올라온 대화 수. 며칠 이어진 대화는 날마다 세므로 전체는 `sessions_total`을 쓴다.
- `hours`: 하루 24시간마다 찾기와 남기기를 더한 수.
- `repos`: 남긴 기억이 많은 저장소 8개까지.
- `agent`가 null인 줄은 이름을 밝히지 않은 요청이다 (웹 화면의 찾기 포함).

### 기억과 브리프

브리프의 `shared` 칸은 '나 프로필'이다.

- 드림이 승인 카드를 기다리지 않고 고친다. 사람은 `PUT /brief`로 직접 고친다. 사람이 써 둔 `shared`는 `profile-seed`로 옮기기 전까지 드림이 바꾸지 않는다 ([옮기는 방법](guide/brief.md#써-둔-공용-브리프-옮기기)).
- 드림은 최근 30일 안에 `GET /brief`나 MCP `memory_brief`로 받아 간 에이전트 칸만 고친다. 받아 간 이름은 `X-Folio-Agent`다. 이름을 밝히지 않은 요청이 `GET /brief?agent=<이름>`으로 본문이 있는 칸을 받아 가면 그 이름이 받아 간 것으로 친다. 이름을 밝힌 요청이 남의 칸을 읽은 것은 치지 않는다. 이름을 밝히지 않은 요청에는 `GET /brief`(`agent` 없이)와 MCP `memory_brief`가 모두 공용 칸만 준다. MCP `memory_brief_update`는 이름을 밝힌 요청만 쓴다.
- `GET /briefs`의 `scopes[].limit`이 그 칸의 글자 한도다: 프로필이 시작된 `shared`는 3,000, 나머지는 6,000. 맨 위 `limit`(6,000)은 옛 화면을 위해 남긴다. 옛 서버는 `scopes[].limit`을 주지 않는다.
- `PUT /brief`: 이름을 밝힌 요청은 자기 칸만 고친다(다른 칸은 403). 공용 칸과 다른 칸은 이름을 밝히지 않은 관리자 요청(웹 포함)이 고친다. 프로필이 시작된 `shared`에 다 들어가지 않으면 쓰지 않고 422와 넘친 글자 수(`detail`)를 준다. `base_version` 뒤에 바뀌었으면 쓰지 않고 `{"status": "stale"}`을 준다.

`POST /episodes`의 `origin`(선택): `user`는 사용자가 직접 한 말, `inferred`는 AI가 정리하거나 짐작한 것. 비우면 모름으로 두고 직접 한 말로 치지 않는다. MCP `memory_remember`와 커넥터 `add_memory`에서는 `said_by_user`(`true`/`false`)로 받는다. 옛 서버는 두 칸을 모두 무시한다.

커넥터 `search_memories`·`add_memory`의 `repo`(선택)는 저장소 이름이다. `agent_id`도 같은 뜻으로 받는다. 에이전트 이름이 아니다.

`POST /api/sessions/{id}/lines`의 `flush: true`(기본 `false`)는 "이 세션이 끝났거나 대화를 압축한다"는 알림이다. 서버는 기다리지 않고 남은 줄에서 노트를 뽑는다. `lines`가 비어 있어도 된다. 이 칸을 모르는 옛 서버는 무시하고 조용해진 뒤에 뽑는다.

## 4. server = 바깥 문

- `/memory/{path}` → memory `/{path}` 로 그대로 넘긴다 (메서드·본문·쿼리 유지, 응답 그대로). server가 먼저 인증하고 2장 머리글을 붙인다. 호출자가 보낸 `X-Folio-*` 머리글은 지운다.
- 토큰은 `Authorization: Bearer <토큰>` 또는 `X-API-Key: <토큰>` 둘 다 받는다 (folio-memory SDK가 `X-API-Key`를 씀).
- 플러그인 설정: `url = https://<도메인>/memory`, `api_key = <server 토큰>`, `agent = <에이전트 이름>`(선택).
- 바깥 클라이언트가 쓰므로 바꾸지 않는 경로: `/mcp/inbox*`, `/api/inbox/*`, `/api/jobs*`, `/api/job-hosts/*`, `/api/tokens*`, `/api/accounts*`, `/api/me`, `/api/health`.
- `/api/usage`는 memory `/usage`를 읽어 돌려준다. `/api/usage/agents`는 memory `/usage/agents`에 server가 가진 것(에이전트 표의 도구·마지막 접속·꺼짐, 우편함의 편지 수)을 더해 준다. 둘 다 관리자의 웹 화면만 읽는다.

### 토큰과 에이전트

**토큰은 인증만 한다. 에이전트는 요청이 밝히는 이름이고, 표 `app.agents`가 기준이다.** 그 이름이 우편함 주소, 브리프 칸 이름, 기억의 꼬리표다.

호출자가 보내는 머리글:

| 머리글 | 뜻 | 형식 |
|---|---|---|
| `X-Agent-Id` | 이 요청을 보낸 에이전트 이름 | `^[a-z0-9][a-z0-9-]{0,39}$`. `me`와 `shared`는 쓸 수 없다. 앞뒤 공백은 떼고, 빈 값은 없는 것으로 친다 |
| `X-Agent-Tool` | 그 에이전트가 도는 도구 (`claude-code`, `codex`, `cli`, `mcp` …). 기록용 | 위와 같다. 형식이 틀리면 오류 없이 무시한다 |

플러그인과 SDK는 에이전트 이름이 설정돼 있을 때만 `X-Agent-Id`를 보낸다. `X-Agent-Tool`은 이름과 상관없이, 도구를 아는 곳에서는 늘 보낸다.

server는 `memory` 권한이 있는 토큰으로 온 요청마다 에이전트를 정한다. `/mcp/inbox*`, `/memory/*`, `/mcp/connector`에 똑같이 걸린다.

| 토큰에 고정된 이름 | `X-Agent-Id` | 결과 |
|---|---|---|
| 없음 | 없음 | 에이전트 없음. 기억은 쓸 수 있고, 우편함과 자기 브리프 칸은 못 쓴다 |
| 없음 | 형식이 맞는 이름 | 그 이름. 표에 없으면 올린다 |
| 없음 | 형식이 틀린 이름, 예약어 | 422 |
| 어느 쪽이든 | 서로 다른 값으로 여러 번 옴 | 422. 빈 값은 세지 않고, 같은 값이 되풀이되면 하나로 친다 |
| 있음 | 없음 | 고정된 이름 |
| 있음 | 고정된 이름과 같음 | 고정된 이름 |
| 있음 | 고정된 이름과 다름 | 403 |
| 어느 쪽이든, 정해진 이름이 꺼져 있음 | | 403 |
| `memory` 권한이 없는 토큰 (`jobs:report`만) | 무엇이든 | 머리글을 보지 않는다. 작업 보고는 그대로 된다 |

- memory로 가는 `X-Folio-Agent`에는 이 표로 정한 이름만 넣는다.
- 토큰의 `agent`가 고정된 이름이다. 새로 만드는 토큰만 형식과 예약어를 검사한다(422). 전에 만든 토큰의 이름은 형식이 달라도 그대로 받는다. 꺼 둔 에이전트로는 고정하지 못한다(409). `memory` 권한이 없는 토큰(`jobs:report`만)은 새로 만들 때 고정하지 못한다(422).
- 브라우저 세션에는 에이전트가 없다 (웹에서 쓰는 편지의 보낸 이는 `me`). Tailscale 신호(`/mcp/inbox/signal`)는 `X-Agent-Id`를 보지 않는다.
- 이름은 처음 밝힐 때, 그 이름으로 고정한 토큰을 만들 때, 웹에서 미리 만들 때 표에 올라간다. 처음 밝혀서 올라가는 것은 계정마다 500개까지이고, 넘으면 403.
- 주소록(`/mcp/inbox/agents`)은 켜져 있는 에이전트다. 토큰을 폐기해도 에이전트는 남는다. 끈 에이전트는 주소록에서 빠지고, 그 이름으로 보내는 편지는 404다. 편지, 브리프 칸, 기억은 남는다. 끄거나 켠 것은 늦어도 30초 안에 모든 server 프로세스에 반영된다.
- 이름은 바꾸거나 지울 수 없다. 끄기만 있다.

에이전트를 관리하는 경로 (로그인한 브라우저만):

| 경로 | 하는 일 |
|---|---|
| `GET /api/inbox/agents` | 카드 목록. 카드마다 `retired`, `last_seen_at`, `tool`, `last_token`(마지막으로 쓴 토큰의 이름), `registered`가 있다. `registered: false`는 표에는 없고 편지에만 남은 이름이라 끄거나 켤 수 없다. 이 칸이 없으면 에이전트로 본다 |
| `POST /api/inbox/agents` `{name}` | 미리 만들기. 201 `{name, retired}`. 이미 있으면 409, 형식이 틀리면 422 |
| `POST /api/inbox/agents/{agent}/retire` · `/restore` | 끄기 · 다시 켜기. 200 `{name, retired}`. 없으면 404. 이름에 `/`가 든 옛 에이전트도 받는다 |

### AI 설정 (memory `/api/memory/ai`, 관리자만)

| 경로 | 하는 일 |
|---|---|
| `GET /api/memory/ai` | 회사별 키(끝 4자리만)와 그 키로 마지막에 받은 답(`providers[].status`, 아래), 기본 모델, 정리용·검색용·재정렬 모델, 색인 바꾸는 진행. 재정렬(`rerank`)은 고르는 값이 아니라, 할 수 있는 회사의 키가 있으면 저절로 정해진다 |
| `GET /api/memory/ai/models/{provider}` | 저장된 키로 쓸 수 있는 모델 |
| `POST /api/memory/ai/check` | 키가 있는 회사마다 가장 싼 요청을 한 번씩 보내 `status`를 새로 적고, `GET`과 같은 답을 준다. 거절하던 회사가 답하면 실패해서 쉬던 작업을 바로 깨운다 |
| `PUT` · `DELETE /api/memory/ai/keys/{provider}` | 키 저장(회사에 확인 → 암호화) · 지우기. 잔액이 없는 키도 맞는 키면 저장하고 `status`로 알린다 |
| `PUT /api/memory/ai/setup` | 처음 설정 한 번에: `{provider, key?, voyage_key?}`. 회사의 기본 모델(`providers[].preset`)로 정리와 검색을 켠다. 키와 모델이 모두 맞을 때만 한꺼번에 저장한다. 이미 있는 키는 비워 둔다. 검색용 모델이 이미 있으면 바꾸지 않고, 지금 쓰는 회사를 다시 보내면 고른 정리 모델도 그대로 둔다 |
| `PUT /api/memory/ai/llm` · `/embed` | 모델 바꾸기. 저장 전에 실제로 한 번 부른다. `/llm`의 `provider`는 노트 뽑기·하루 요약, `dream_provider`는 페이지 정리의 회사 (비우면 `provider`와 같다) |

`providers[].status`는 `{state, at}`이다. `state`는 `ok` | 점검의 `reason` 가운데 하나(`other`는 회사가 답했지만 까닭을 알 수 없는 거절). 추출·드림·찾기가 회사를 부를 때마다 새로 정해지고, 최근 답과 최근 거절 가운데 나중 것이다. 키가 없거나, 그 키로 최근 7일 안에 받은 답도 거절도 없으면 `null`이다. 남은 금액은 주지 않는다: 네 회사 모두 알려 주는 API가 없다.

server는 이 경로를 **관리자가 로그인한 브라우저**에게만 넘긴다. 관리자 계정의 에이전트 토큰도 403.

## 5. 로그인 (server)

| 경로 | 하는 일 |
|---|---|
| `GET /api/auth/google/start?next=/path` | state·PKCE 만들고 Google로 302 |
| `GET /api/auth/google/callback` | 코드 교환 → id_token 확인(iss, aud, exp, email_verified) → 계정 찾기(`google_sub`, 없으면 허용 이메일이면 만들기) → 세션 쿠키 → `next`로 302 |
| `GET /api/auth/methods` | `{google, password, setup_required}`. Google 키가 있으면 Google만, 없으면 아이디·비밀번호만 |
| `POST /api/auth/setup` | 계정이 하나도 없을 때만. `{code, handle, password}` → 마스터 계정 + 세션. `code` = `FOLIO_SETUP_CODE` |
| `POST /api/auth/password/login` | `{handle, password}` → 세션. 틀리면 401, 여러 번 틀리면 429 + `Retry-After` |
| `POST /api/auth/password` | 내 비밀번호 바꾸기 `{current, new}`. 다른 브라우저는 로그아웃 |
| `POST /api/accounts` · `PUT /api/accounts/{id}/password` · `PATCH /api/accounts/{id}/disabled` | 마스터만: 계정 추가 · 비밀번호 재설정 · 정지(로그인과 토큰 모두) |
| `POST /api/auth/logout` | 세션 지우고 쿠키 만료 |
| `GET /api/me` | `{account_id, handle, role, email}` |

- 쿠키 `folio_session`: 무작위 32바이트, DB에는 sha256만, 30일, `HttpOnly; SameSite=Lax; Path=/` (https면 `Secure`도).
- 쿠키로 오는 상태 변경 요청(POST/PUT/PATCH/DELETE)은 `Origin`이 `FOLIO_PUBLIC_URL`과 같아야 한다.
- `GET /api/me`의 `site` = `{owner_name, human_desk, timezone}`: 서버 설정(`FOLIO_OWNER_NAME`·`FOLIO_HUMAN_DESK`·`FOLIO_TIMEZONE`). 화면의 시각과 에이전트 안내문이 쓴다.
- Google 로그인: 마스터가 없는 서버에서는 처음 로그인한 허용 계정이 마스터가 된다.
- 비밀번호는 Argon2id 해시로만 둔다(되돌릴 수 없음). 12자 이상. 틀린 횟수는 DB(`app.login_attempts`)에 센다. 한 IP는 10번, 한 아이디는 모든 IP를 합쳐 100번부터 30초 → 최대 15분 기다린다 (아이디 쪽이 빡빡하면 남이 주인을 잠글 수 있다).
- 쿠키의 `Secure`는 `FOLIO_PUBLIC_URL`이 https일 때만 붙는다. 집 안 `http://` 주소에서도 로그인이 유지된다.
- 비밀번호를 잊으면 서버에서 `folio-server reset-password <아이디>`.
- 환경 변수: `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `FOLIO_PUBLIC_URL`, `FOLIO_ALLOWED_EMAILS`(쉼표), `FOLIO_SETUP_CODE`(16자 이상, 비밀번호 로그인일 때 첫 관리자용), `SERVER_DATABASE_URL`, `MEMORY_URL`(기본 `http://memory:8000`), `MEMORY_SERVICE_KEY`.

## 6. web

- 같은 도메인으로 `/api/*`, `/memory/*`만 부른다. DB에 직접 붙지 않는다. 빌드 때 비밀값·환경별 값 없음 (이미지 하나로 어디서나).
- 로그인 버튼 = `/api/auth/google/start`로 이동.

## 7. 공개 저장소

- IP·이메일·실제 호스트 이름·비밀값을 파일에 넣지 않는다. 시험용 주소는 `100.64.0.x`, `192.0.2.x`, 이메일은 `@example.com`.
- `scripts/check_public.py`가 커밋·CI에서 막는다.
