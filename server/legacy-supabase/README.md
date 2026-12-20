> **옛 기록이다.** server는 이제 Supabase를 쓰지 않는다. 표는 `src/folio_server/db/`(schema app)에 있고,
> 옛 자료는 `scripts/import_supabase.py`로 옮긴다. 이 폴더는 옛 표 구조를 읽기 위해서만 남긴다.

# Supabase 표

프로젝트 `folio` (`<project-ref>`). 비밀값은 Doppler `folio/dev`.

적용 (맥북에 psql 이 없어서 오라클의 postgres 컨테이너에 든 psql 을 빌려 쓴다):

```bash
doppler run --project folio --config dev -- sh -c \
  'ssh oracle "sudo docker exec -i -e U=\"$DATABASE_URL\" geon-mem0-postgres-1 sh -c '"'"'psql \"\$U\" -v ON_ERROR_STOP=1'"'"'" < supabase/migrations/0001_accounts_tokens.sql'
```

새 표를 만들 때는 같은 파일 안에서 `enable row level security` 를 반드시 켠다 (프로젝트의 자동 RLS 가 꺼져 있다).

## 드림 (`0003_dream.sql`)

토큰 권한 열(`api_tokens.scopes`)과 표 세 개(`session_chunks`, `dream_runs`, `dream_cards`),
집계 함수 두 개를 더한다. 추가만 하는 변경이라 **새 코드를 배포하기 전에** 실행한다.
기존 토큰은 `memory` 권한만 갖고, 세션 업로드 권한은 토큰을 새로 만들 때 고른다.
실행 방법은 위의 `0001`과 같고 파일 이름만 바꾼다. 전체 그림은 `docs/dream.md`.

## 드림 자동 반영 (`0008_dream_auto_apply.sql`)

열 두 개를 더한다. `accounts.dream_auto_apply`(계정마다 자동 반영을 켰는지, 기본 `false`)와
`dream_cards.decided_by`(카드를 누가 처리했는지: `owner` 사람, `auto` 자동, 예전 카드는 비어 있음).

추가만 하는 변경이라 **새 코드를 배포하기 전에** 실행한다. 지금 도는 코드는 두 열을 모르고 기본값이 있어 영향이 없다.
반대로 새 코드는 카드 상태를 바꿀 때 `decided_by`를 쓰므로, 이 파일을 실행하지 않은 채 배포하면 승인·거절이 오류를 낸다.
실행 방법은 위의 `0001`과 같고 파일 이름만 바꾼다. 무엇을 하는지는 `docs/dream.md`의 "자동 반영".

## 우편함 주소록 (`0010_inbox_agent_profiles.sql`)

표 하나(`inbox_agent_profiles`: 에이전트마다 하는 일 한 줄과 스스로 밝힌 받는 방식)와 함수 하나(`inbox_last_read_via`)를 더한다.
추가만 하는 변경이라 **새 코드를 배포하기 전에** 실행한다. 이 파일 없이 새 코드를 배포하면 주소록(`/mcp/inbox/agents`)과
웹 우편함의 에이전트 목록(`/api/inbox/agents`)이 오류를 낸다. 무엇을 하는지는 `docs/inbox.md`의 "주소록".

## 우편함 (`0009_agent_inbox.sql`)

표 두 개(`inbox_messages` 편지, `inbox_webhooks` 에이전트별 웹훅)와 집계 함수 두 개(`inbox_links`, `inbox_unread_counts`)를 더한다.
추가만 하는 변경이라 **새 코드를 배포하기 전에** 실행한다. 지금 도는 코드는 이 표를 모르니 영향이 없다.
반대로 이 파일 없이 새 코드를 배포하면 우편함 주소(`/mcp/inbox`, `/api/inbox`)가 오류를 낸다.
기억 검색(`/mcp/search`)은 우편함 조회가 실패해도 표시만 빼고 그대로 답한다.
실행 방법은 위의 `0001`과 같고 파일 이름만 바꾼다. 무엇을 하는지는 `docs/inbox.md`.

## 책과 원칙 (`0007_library_books.sql`)

서재 표(`library_docs`)의 종류에 책(`book`)을 더하고 열 다섯 개를 더한다.

| 열 | 쓰는 종류 | 내용 |
|---|---|---|
| `author` | 책 | 지은이. 120자까지, 기본값 빈 글 |
| `reading_status` | 책 | `todo`(읽을 책) · `reading`(읽는 중) · `done`(다 읽음). 책에는 반드시 있고 다른 종류에는 없다 |
| `finished_on` | 책 | 다 읽은 날. 읽기 상태가 `done`일 때만 적는다 |
| `source_id` | 원칙 | 출처로 고른 내 책. 그 책을 지우면 원칙은 남고 출처만 빈다 |
| `source_note` | 원칙 | 출처 메모(예: 3장). 200자까지, 기본값 빈 글 |

추가만 하는 변경이라 **새 코드를 배포하기 전에** 실행한다. 지금 도는 코드는 열 이름을 정해 읽고
새 열에는 기본값이 있어 영향이 없다. 반대로 새 코드는 새 열을 읽으므로, 이 파일을 실행하지 않은 채
배포하면 서재 주소(`/api/library`)가 오류를 낸다.
실행 방법은 위의 `0001`과 같고 파일 이름만 바꾼다.

## Google OAuth + RBAC 전환

역할은 `master`, `admin`, `member`이며 실제 권한은 API가 DB에서 읽어 판정한다.

| 기능 | master | admin | member |
|---|---|---|---|
| 자기 기억·토큰 관리 | 허용 | 허용 | 허용 |
| 전체 기억·엔티티·카테고리·분석·서버 설정 | 허용 | 허용 | 거부 |
| 설정 화면에서 구성원 ↔ 관리자 변경 | 허용 | 거부 | 거부 |
| 마스터 임명·교체 | DB 운영자만 별도 실행 | 거부 | 거부 |

마스터는 한 명만 허용한다. 역할 관리 API는 마스터의 세션만 허용하며,
자기 마스터 역할 제거, 다른 계정의 마스터 승격, 요청 본문의 행위자 위조를 거부한다.
기존 계정의 id/handle과 토큰 연결은 유지한다. `user_metadata`의 role/email은 신뢰하지 않는다.
웹 세션은 다음 API 요청부터 변경 역할을 적용한다. 에이전트 토큰은 변경을 처리한
프로세스에서 즉시 캐시를 비우며, 다른 프로세스는 `TOKEN_CACHE_TTL` (기본 300초) 뒤 반영한다.
기존 `LEGACY_TOKENS`는 관리자 호환 경로로 유지되며 역할 관리에는 사용할 수 없다.

### 운영 적용 순서 (DB 변경 승인 후)

1. `migrations/0002_rbac.sql`을 DB 소유자로 실행한다. 기존 데이터는 삭제하지 않는다.
2. Google Cloud에서 웹 OAuth 클라이언트를 만들고, Supabase Dashboard의 Google provider에
   Client ID/Secret을 등록한다. Google authorized redirect URI는 Dashboard에 표시되는
   Supabase `/auth/v1/callback` URL을 그대로 사용한다.
3. Supabase Auth URL 설정에 Site URL `https://<도메인>`, Redirect URL
   `https://<도메인>/auth/callback`을 등록한다. 로컬 개발이 필요하면
   `http://localhost:3000/auth/callback`도 별도로 허용한다. OAuth는 기본 로그인 scope만 요청한다.
4. 웹/API를 함께 배포하고 `owner@example.com`으로 Google 로그인을 완료한다.
   기존 이메일 계정에 연결됐는지 확인한다. 가입 제한은 유지한다. 기존 계정이 다른 이메일이면
   먼저 해당 Google 이메일의 Supabase 사용자를 운영자가 준비해야 한다.
   Folio account가 아직 없으면 이 시점의 API 403은 다음 단계에서 해소된다.
5. `operations/bootstrap_master.sql`을 DB 소유자로 실행한다. 확인된 Google identity의 전체
   이메일만 매칭하며, 일치하는 identity가 없거나 다른 마스터가 있으면 실패한다.
   로그인 후 설정 → 계정 권한에서 마스터 표시와 역할 변경을 확인한다.

Google 로그인 확인 후 Supabase의 Email provider를 비활성화하면 비밀번호 인증도 서버에서
차단된다. 이번 코드 변경은 로그인 UI를 Google로 전환하며, Dashboard 설정을 자동으로
변경하지 않는다. 기존 세션은 유지된다. 공개 가입 및 신규 구성원 자동 생성은 추가하지 않았다.

공식 설정: https://supabase.com/docs/guides/auth/social-sign-in/auth-google

### 격리 SQL 검증

`tests/rbac.sql`은 가짜 auth 스키마를 만드는 **빈 로컬 테스트 DB 전용**이다.
운영 DB에서는 실행하지 않는다. PostgreSQL 컨테이너에 이 디렉터리를 `/work`로
읽기 전용 마운트한 뒤 `psql -v ON_ERROR_STOP=1 -f /work/tests/rbac.sql`로 검증한다.

### 동시 로그인 콜백

현재 SDK의 `appendPkceFlowIdToRedirects` 옵션으로 `sb_flow_id`를 포함하고,
서버 콜백에서 `exchangeCodeForSession(code, { flowId })`에 전달한다.
이 값 없이 최근 verifier만 사용하면 여러 탭에서 시작한 로그인 중 하나가 실패한다.
운영 콜백은 Site URL과 같은 origin이므로 추가 쿼리 매개변수가 허용된다.
별도 도메인의 콜백을 추가할 때는 redirect allowlist가 쿼리까지 허용하는지 확인한다.
