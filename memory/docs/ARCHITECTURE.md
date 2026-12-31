# 구조

```
 에이전트                       SDK·플러그인 (표준 라이브러리)            server (바깥 문)        memory (folio-memory-server)                 Postgres "folio" / schema memory
 ─────────                      ─────────────────────────               ──────────────          ──────────────────────────                  ────────
 Claude Code ─훅─┐                                                                              ingest/router ── lines · episodes ────────▶ memory_raw_lines · memory_episodes
 Codex ─────훅─┼─▶ bin/folio-memory → folio_memory.hooks ─HTTP─▶ /memory/* ─서비스 키─▶     mcp/router    search/service ◀──────────── memory_chunks (HNSW+bigm)
 Antigravity ─훅─┘      (normalize / emit 만 에이전트별)                                         search/router
 (세 에이전트) ─MCP stdio─▶ folio_memory.mcp_stdio ─HTTP─▶ /memory/mcp ──────────────────▶     worker/runner ─▶ extract/service ─▶ (AI)    memory_pages(+history)
                                                                                               (memory_jobs)    pages/dream ─▶ (AI)         memory_episode_marks
                                                                                                                worklog/day · week ─▶ (AI)  memory_worklogs
 사람 ── web · folio-memory CLI ──────────────────────HTTP─▶ /memory/api/memory/* ────────▶     pages/router · pages/cards ◀─ 자동 반영     memory_cards · memory_briefs
```

## 쓰기 흐름
1. Stop 훅이 대화 기록 파일의 새 줄만 `POST /api/sessions/{id}/lines`로 올린다. 같은 uuid는 DB 유일 제약으로 한 번만 저장된다. 비밀값은 플러그인과 서버 두 곳에서 가린다. 줄에는 꼬리표가 둘 붙는다: `agent`는 server가 정한 에이전트 이름(`X-Folio-Agent`), `tool`은 플러그인이 본문의 `agent`로 보낸 도구 이름이다. 에이전트 이름이 없으면 도구 이름이 `agent`에도 들어간다.
2. 서버는 `extract` 작업을 건다. 안 뽑은 사용자 말이 5개(`MEMORY_EXTRACT_EVERY_TURNS`) 쌓였거나 글이 4만 자를 넘었거나 세션이 끝났으면(`flush`) 지금, 아니면 5분 뒤(`MEMORY_EXTRACT_QUIET_SECONDS`, 줄이 더 오면 더 미룬다)다.
3. 작업자가 설정에서 고른 AI로 노트를 뽑는다. 키는 `note:<세션>:<새 줄 가운데 근거 첫 줄 uuid>`이고, 같은 줄에서 나온 둘째 노트부터 `:<순번>`이 붙는다. 노트의 `agent`와 `tool`은 새 줄 가운데 근거 첫 줄의 것이다. 묶음마다 임베딩을 먼저 받은 뒤 노트·조각·진행 위치를 한 트랜잭션에 쓰므로, 도중에 실패해 다시 뽑아도 같은 사실이 두 번 저장되지 않는다. 그다음 `dream`을 30분 뒤(`MEMORY_DREAM_NOTES_DELAY_SECONDS`)로 예약한다. 이미 걸려 있으면 그대로 두므로 드림은 30분에 한 번 넘게 돌지 않는다. "기억해"는 그것을 5분 뒤로 앞당긴다.
   바로 넣는 기억(`POST /episodes`)의 종류는 `event`(기본) · `note` · `legacy`다. `legacy`는 옮겨 넣은 기억이라 검색은 되지만 드림과 하루 정리에 들어가지 않는다 (`dream-rules.md`).
4. 드림은 안 읽은 노트를 먼저, 보류 노트를 나중에 최대 150개 읽는다. 임베딩을 먼저 받은 뒤 한 트랜잭션에서 아래를 처리한다.
   - 페이지 version+1, 이력 남기기
   - 조각 교체
   - 노트 처리 표시(used/kept/held)
   - 나 프로필(`memory_profile_lines`)과 공용 브리프: `personal` 드림만. 올릴지는 노트의 출처와 세션 수로 코드가 정한다 (`dream-rules.md`)
   안 읽은 노트가 남았으면 바로 한 번 더 돈다.
   페이지가 15장을 넘으면 가까운 페이지를 본문으로 보여 줄 수 있는 노트까지만 읽고, 본문을 보여 주지 않은 페이지는 고치지 않는다 (`dream-rules.md`).
   안 읽은 노트가 없는 칸에서는 돌아보기(`pages/review.py`)가 돈다. 고쳤거나 아직 보지 않은 페이지 한 장과 가까운 페이지 4장을 함께 보고,
   겹친 페이지를 합치고 어긋난 줄을 바로잡는다. 하루에 칸마다 `MEMORY_REVIEW_DAILY_RUNS`번까지다 (`dream-rules.md`의 "돌아보기").
5. 한 일(`worklog/`)은 노트를 거치지 않고 원문 줄을 바로 읽는다. 작업자의 예약(`schedule`)이 어제까지의 날 가운데 읽지 않은 줄이 있는 날에(최근 7일, 켠 날부터), 화면이 오늘과 사람이 시킨 날에 `worklog` 작업을 건다. 새 줄이 생긴 대화만 다시 읽어 조각을 저장하고, 조각을 합쳐 하루를 쓴 뒤 그 주를 다시 만드는 작업을 건다. 하루는 `MEMORY_TIMEZONE`의 새벽 4시에 바뀐다 (`docs/CONTRACTS.md`의 "한 일").

## 읽기 흐름
1. 어느 칸(`profile`)을 볼지는 토큰의 잠금 → 요청의 `profile` → 저장소 이름 규칙(`MEMORY_WORK_REPO_PATTERNS`에 맞으면 `work`, 아니면 `personal`) 순서로 정한다 (`shared/profile.py`). 쓰기도 같다.
2. 검색(`POST /recall`, MCP `memory_search`)은 뜻 후보와 낱말 후보를 등수로 합치고, 같은 `repo`면 점수를 올리고 `kept` 노트면 낮춘 뒤 재정렬한다. 재정렬은 노트마다 조각을 10개까지 보고, 앞선 조각 `top_k`개를 같은 노트끼리 묶어 준다. 페이지에 반영된 노트(`used`)는 숨기고, 그 노트가 맞으면 담은 페이지가 나온다. `include_evidence`면 노트도 나온다.
3. 가까운 기억(`POST /related`, MCP `memory_related`)은 저장된 벡터의 평균으로 찾는다. 바깥 모델을 부르지 않는다.
4. 브리프(`GET /brief`)는 공용 칸과 그 에이전트의 칸을 준다. 이름을 밝히지 않은 요청에는 공용 칸만 준다 (MCP `memory_brief`도 같다). 이름을 밝힌 요청은 자기 칸만 고칠 수 있고, 모든 칸은 관리자로 웹에 로그인한 사람만 고친다. 페이지를 직접 고치는 길은 없다: 드림과 카드만 쓴다.

## 지키는 규칙 (DB가 막음)
- 에피소드·원문 줄: 덧붙이기만. 고치기는 `folio.redact`, 지우기는 `folio.purge` 설정 안에서만.
- `entity/me`은 `personal` 프로필에만 둔다(공용 승격 불가).
- 같은 (계정, 프로필) 드림은 동시에 하나만.
- 점검: `folio-memory-server doctor` (15가지, 0이면 정상). 지금 일이 돌고 있는지는 `GET /api/memory/checks`가 답한다 (`admin/checks.py`).
