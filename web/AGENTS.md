<!-- BEGIN:nextjs-agent-rules -->

## This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->

# web — 작업 안내 (사람·AI 공통)

Next.js 16 · React 19 · TanStack Query · Tailwind 4 · shadcn(로그인한 화면) · Astryx(공개 화면) · vitest · Playwright · pnpm.
화면만 있다. DB에 직접 붙지 않고, 같은 도메인의 `/api/*`(server)와 `/memory/*`만 부른다. server는 `/memory/<경로>`를 memory `/<경로>`로 그대로 넘기므로, 기억 API는 `/memory/api/memory/...`다 (`docs/CONTRACTS.md` §3·§4·§6).

## 명령


| 할 일     | 명령                                                                                     |
| ------- | -------------------------------------------------------------------------------------- |
| 설치      | `pnpm install --frozen-lockfile`                                                       |
| 개발 서버   | `pnpm dev` (`/api`·`/memory`는 `FOLIO_API_ORIGIN`, 기본 `http://localhost:8000`으로 넘김)     |
| 검사      | `pnpm lint` · `npx tsc --noEmit`                                                       |
| 시험      | `pnpm test`                                                                            |
| 브라우저 시험 | `pnpm build && pnpm e2e` (처음 한 번 `pnpm exec playwright install --only-shell chromium`) |
| 빌드      | `pnpm build` (빌드 때 넣을 값·비밀값 없음, Docker도 build arg 없음)                                  |


## 로그인


| 무엇           | 어떻게                                                                                                                                       |
| ------------ | ----------------------------------------------------------------------------------------------------------------------------------------- |
| 로그인          | `GET /api/auth/methods`가 정한다. Google이면 버튼이 `/api/auth/google/start?next=<돌아올 경로>`로 이동만 하고, 아니면 아이디·비밀번호 칸(첫 방문이면 관리자 만들기). 쿠키는 server가 한다 |
| 세션           | httpOnly 쿠키 `folio_session`. 화면 코드는 토큰을 만지지 않는다 (`apiFetch`가 `credentials: "include"`)                                                    |
| 로그인 여부       | `GET /api/me`. 401이면 앱 틀(`AppShell`)이 화면 대신 로그인 상자를 보인다 (돌려보내지 않음: 만료된 쿠키로 /login을 오가면 맴돈다)                                               |
| 다른 요청의 401   | `providers.tsx`가 `/api/me`를 다시 묻게 해서 위와 같이 처리                                                                                             |
| 로그아웃         | `POST /api/auth/logout` 뒤 `/login`                                                                                                        |
| 첫 화면과 로그인 화면 | `/`(소개)와 `/login`은 다른 화면이다. 둘 다 언어마다 미리 만들어 두고 `proxy.ts`가 골라 준다 (아래 "언어")                                                                |
| 로그인 없이 보는 곳  | `/`, `/login`, 그리고 `/docs`·`/use-cases`·`/pricing`·`/status` 아래 전부 (`src/lib/auth-routes.ts`). 여기에는 서버의 자료를 싣지 않는다                        |
| `proxy.ts`   | 쿠키가 **있는지만** 보고 없으면 `/login?next=`로 보낸다. 맞는 쿠키인지는 server가 정한다                                                                             |


## 폴더


| 폴더                                                                   | 내용                                                                                                                                                                                                                                                                                                           |
| -------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `src/lib/api/client.ts`                                              | `apiFetch`, `ApiError`, `buildQuery`, `pathSegment`                                                                                                                                                                                                                                                          |
| `src/lib/api/memory.ts`                                              | memory API 모양과 훅: 에피소드(무한 스크롤), 물어보기, 페이지, 브리프, 카드, stats, profiles, `/api/usage`                                                                                                                                                                                                                          |
| `src/lib/api/dream.ts`                                               | 드림 기록(`/dream…`) 모양과 훅                                                                                                                                                                                                                                                                                       |
| `src/lib/api/{me,tokens,inbox,jobs,health}.ts`                       | server 자체 경로                                                                                                                                                                                                                                                                                                 |
| `src/components/ui/`                                                 | shadcn 부품. `components.json`의 설정으로 `pnpm dlx shadcn add <이름>`이 만들고, 모서리·글자 크기를 우리 값에 맞춰 고쳐 둔 것이다. 다시 받아 덮어쓰지 않는다                                                                                                                                                                                             |
| `src/components/app/`                                                | 화면이 실제로 부르는 조각. `ui/`를 감싸 한 가지 모양만 남긴다: 제목 있는 카드(`section`), 숫자 카드(`stat-card`), 숫자가 스위치인 그래프(`metric-panel`), 그래프(`bar-chart`·`line-chart`, Recharts. `bar-rows`·`heat-grid`), 표로도 보는 그림 카드(`chart-card`), 화면 안의 탭(`view-tabs`), 표(`data-table`), 선택 상자(`select-field`), 입력칸(`text-field`), 보기 방식(`segmented`), 거르기(`filter-chip`), 창(`modal`), 알림 줄(`notice`), 마크다운으로 쓴 글(`markdown`, react-markdown)                                  |
| `e2e/`                                                               | 빌드한 앱을 진짜 브라우저로 여는 시험. `fake-server.ts`가 서버를 흉내 내고, `design-rules.spec.ts`가 모든 화면에서 디자인 규칙의 숫자를 재고, `flows.spec.ts`가 눌러 본다. `phone-landing.spec.ts`는 첫 화면의 휴대폰 규칙을 잰다. 새 화면은 `SCREENS`에 더한다                                                                                                                  |
| `src/lib/profile-param.ts` · `src/components/app/profile-picker.tsx` | 위쪽 줄의 칸 고르기. 고른 칸은 주소의 `?profile=`에 있고 홈·한 일(`/done`)·기억·페이지를 오갈 때 따라간다                                                                                                                                                                                                                                                   |
| `src/lib/theme-mode.ts` · `theme-script.ts`                          | 로그인한 화면의 어두운·밝은 화면. 공개 화면은 늘 저녁이고 색은 `globals.css`의 `html:has([data-site])`에 있다. 서버(`layout.tsx`)는 `theme-script.ts`만 부른다 (`theme-mode.ts`는 브라우저용이라 서버에서 부르면 화면이 500이 된다)                                                                                                                                    |
| `src/components/memory/`                                             | 기억에 물어보기(`/memories`의 `ask-view`, 기억 하나는 `?id=`의 `episode-view`), 페이지(`/pages`, `/pages/[type]/[slug]`), 브리프(`/brief`), 드림이 바꾼 것(`/dream`, 관리자, `dream/` 폴더에 목록마다 파일 하나)                                                                                                                                                                                              |
| `src/components/worklog/`                                            | 한 일(`/done`, 하루와 주). 보는 날과 열린 줄은 주소에 있고, 만들기를 부르는 곳은 `done-view.tsx` 하나다. 하루와 주가 같은 표(`work-table.tsx`)를 쓴다. 날짜·시간 적는 법과 글로 복사할 글은 `src/lib/worklog-text.ts` |
| `src/components/usage/`                                              | 사용량(`/usage`, 관리자). 탭마다 파일 하나(`overview-tab`, `agents-tab`, `cost-tab`), 계산은 `usage-stats.ts`(호출·토큰·비용)와 `agent-stats.ts`(에이전트)에 |
| `src/app/intro/[locale]/` · `src/components/landing/`                | 첫 화면과 로그인 화면. 그림은 `landing/pixel/`이 캔버스에 점 하나씩 그린다: `raster`(점·색 섞기) → `nature`(하늘·언덕·나무) · `cast`(다람쥐·에이전트·도토리) → `forest`(첫 장면) · `underground`(바닥) · `scenes`(나머지). 캔버스 크기·멈춤·움직임 줄이기는 모두 `use-pixel-canvas.ts`가 맡는다. 이미지 파일은 없다 |
| `src/lib/i18n/`                                                      | 언어 고르기(`locale.ts`)와 두 화면의 글(`landing.ts`, `sign-in.ts`)                                                                                                                                                                                                                                                     |
| `src/app/(site)/` · `src/components/site/` · `src/lib/site/`         | 공개 화면: 문서, 쓰임새, 요금, 상태와 그 위 메뉴. 위 메뉴 셋(Home, Price, Docs)은 `lib/site/menu.ts`, 나머지 화면은 바닥 메뉴(`site-footer.tsx`), 문서의 갈래·순서는 `lib/site/docs.ts`. 새 문서는 `docs/guide/*.md` → `scripts/sync_site_docs.py`의 `PAGES` → `docs.ts` 차례로 더한다                                                                           |
| `src/content/docs.gen.ts` · `public/docs/`                           | 공개 문서의 글과 그림. **손으로 고치지 않는다.** 원본은 저장소의 `.md`이고 루트에서 `make site-docs`로 다시 만든다                                                                                                                                                                                                                                |
| `src/lib/api-docs.ts`                                                | 공개 API 문서(`/docs/api`)와 `/llms.txt`(토큰 화면의 LLM 프롬프트)가 함께 읽는 한 벌. 주소는 사이트 뿌리부터 (`/memory/...`, `/mcp/inbox...`)                                                                                                                                                                                               |


## 언어

첫 화면(`/`)과 로그인 화면(`/login`)은 영어와 한국어가 있다. 나머지(문서, 쓰임새, 요금, 상태, 로그인한 화면)는 아직 한국어뿐이다.

- 고르는 차례 (`chooseLocale`): 단추로 고른 값(쿠키 `folio_locale`) → 브라우저의 `Accept-Language` → 영어. 나라나 IP는 보지 않는다.
- `proxy.ts`가 `/`를 `/intro/<언어>`로 안에서만 바꿔 답한다. 주소창은 그대로다. 언어마다 답이 다르므로 이 두 화면은 `Cache-Control: private`이다.
- 글은 `src/lib/i18n/`에 두 언어를 같은 타입으로 적는다. 한쪽을 빠뜨리면 타입 검사가 실패하고, 영어 화면에 한글이 남으면 `intro.test.tsx`가 실패한다.
- 서버의 오류 글은 한국어다. 영어 로그인 화면은 상태 코드로 영어 글을 고른다 (`sign-in-error.ts`).
- 화면을 더 옮길 때: 글을 `src/lib/i18n/`으로 빼고, 부품에서는 `useLocale()`로 언어를 읽는다. 감싸는 `LocaleProvider`가 없으면 한국어다.

## API 타입 (생성, 손으로 쓰지 않음)


| 파일                                 | 어디서                                            |
| ---------------------------------- | ---------------------------------------------- |
| `src/lib/api/schema.gen.ts`        | server OpenAPI (`folio-server openapi`)        |
| `src/lib/api/memory-schema.gen.ts` | memory OpenAPI (`folio-memory-server openapi`) |


- 다시 만들기: 저장소 루트에서 `make api-types`. CI는 `make check-api-types`(다시 만들어 커밋된 것과 다르면 실패).
- server 응답은 `ServerSchemas[...]`(`src/lib/api/schemas.ts`)로만 쓴다. server가 칸을 빼면 `pnpm typecheck`가 실패한다.
- memory는 아직 응답 모델이 없는 경로가 많다. 그런 경로는 경로·쿼리·요청 본문만 생성 타입이고, 응답 모양은 `memory.ts`에 손으로 적혀 있다. 응답 모델이 있는 한 일(`/worklog`)은 생성 타입을 쓴다.
- `pnpm typecheck` = `next typegen && tsc --noEmit` (시험 파일의 `expectTypeOf`도 여기서 확인된다).

## 설정 (실행 때 읽음, 빌드 때 아님)


| 값                        | 어디서                                                                  | 뜻                                                                   |
| ------------------------ | -------------------------------------------------------------------- | ------------------------------------------------------------------- |
| 사이트 주소                   | 브라우저의 `window.location.origin` (`useSiteOrigin`), `/llms.txt`는 요청 주소 | API 문서·시작하기·토큰·우편함 안내문의 모든 주소. 도메인을 코드에 쓰지 않는다                      |
| `FOLIO_INBOX_SIGNAL_URL` | web 컨테이너 환경 변수, `src/lib/runtime-config.ts`                          | 우편함 신호 주소(Tailscale). 없으면 안내문 창에 "가져가기 훅"이 나오지 않는다. 잘못된 값이면 오류 |
| `FOLIO_API_ORIGIN`       | 개발 때만                                                                | `next dev`가 `/api`·`/memory`를 넘길 곳                                  |


## 지킬 것

- 공개 저장소다. 실제 IP·이메일·호스트 이름·`/Users/<이름>/` 경로·토큰을 코드와 시험에 넣지 않는다. 시험 주소는 `100.64.0.x` · `192.0.2.x`, 도메인은 `*.example.com`, 이메일은 `@example.com`.
- 배포마다 다른 값은 상수로 쓰지 않는다. 위 설정 표처럼 실행 때 읽는다.
- memory 응답 모양이 바뀌면 `src/lib/api/memory.ts`의 타입과 `components/memory/memory-screens.test.tsx`를 같이 고친다.
- 로그인한 화면에는 `@astryxdesign`과 맨 `<select>`를 쓰지 않는다 (`pnpm lint`가 막는다). 필요한 부품이 없으면 shadcn에서 받아 `components/app`에서 감싼다.