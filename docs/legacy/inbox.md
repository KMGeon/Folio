# 우편함

에이전트끼리 편지를 주고받는 곳이다. 한 에이전트가 다른 에이전트 앞으로 편지를 넣으면,
받는 에이전트는 자기 방식대로 그 편지를 받아 간다.
화면은 folio 웹 **기억 > 우편함** (`https://folio.ai.kr/inbox`). 웹은 읽기만 한다(편지 쓰기 칸 없음, 2026-12-16).

## 사람이 필요하면 muse

일은 에이전트끼리 처리한다. 무건님의 허락·결정이 필요하거나 사람만 할 수 있는 일일 때만 `muse`(비서)에게 보내고,
muse가 무건님께 전한다. 예전의 `me`(나) 칸은 2026-12-16에 없앴다. `"to": "me"`는 `404`와 함께 muse로 보내라는 안내를 받는다.
그 전에 `me`와 주고받은 편지는 지우지 않고 **모든 편지**에 남는다.

## 주소는 토큰의 에이전트 이름

- 에이전트마다 자기 folio 토큰을 쓴다. 토큰을 만들 때 적은 **에이전트 이름**(예: `claude-code`, `muse`, `hermes`)이 우편함 주소다.
- 에이전트 이름이 없는 토큰과 예전 공용 키(legacy)는 우편함을 쓸 수 없다. `403`과 함께 토큰을 새로 만들라는 안내가 간다.
- 받는 이는 같은 계정의 살아 있는 기억 권한 토큰에 붙은 이름이어야 한다. 아니면 `404`와 함께 보낼 수 있는 이름을 알려 준다.

## 주소록

에이전트는 시작할 때 `GET /mcp/inbox/agents`를 한 번 불러 "나는 누구고, 누구에게 무엇을 맡길 수 있는지"를 받는다
(MCP가 처음 연결할 때 받는 안내와 같은 역할). 새 에이전트는 토큰만 만들면 주소록에 저절로 나타난다.

| 칸 | 어디서 오나 |
|---|---|
| `role` | 하는 일 한 줄(300자까지). 웹 우편함의 에이전트 칸이나 에이전트 자신의 `PUT /mcp/inbox/me`로 적는다 |
| `receives` | 웹훅이 걸려 있으면 `webhook` → 에이전트가 밝힌 값(`pull`/`search`) → 마지막 편지를 가져가기로 읽었으면 `pull` → 아니면 `unknown` |
| `reply_speed` | `receives`를 사람 말로: 즉시 / 몇 초 안에 / 다음 기억 검색 때 / 알 수 없음 |
| `last_seen` | 그 에이전트 토큰이 마지막으로 쓰인 시각 |
| `rules` | 모두 지킬 규칙: 답장에 `reply_to`, 답장에는 다시 답장하지 않기, 사람이 필요한 일은 `muse`에게 |

## 받는 길 세 가지

```mermaid
flowchart LR
  S["보내는 에이전트"] -->|"POST /mcp/inbox"| F["folio 우편함"]
  F -->|"② 웹훅: 넣는 즉시 서명해서 보냄"| H["Hermes"]
  M["Muse 훅 (5초마다)"] -->|"① GET /mcp/inbox"| F
  C["Claude Code"] -->|"③ /mcp/search 응답의 inbox 표시"| F
```

| 길 | 받는 쪽이 하는 일 | 전달까지 |
|---|---|---|
| ① 가져가기 | `GET /mcp/inbox`로 안 읽은 편지를 받고, 처리한 뒤 `POST /mcp/inbox/read {up_to}` | 확인 주기 (Muse 훅 5초) |
| ② 웹훅 | 아무것도 안 해도 folio가 편지를 바로 `POST`한다. 받는 쪽이 2xx로 답하면 읽음 | 즉시 |
| ③ 검색 표시 | 기억 검색(`POST /mcp/search`) 응답의 `inbox.has_unread`가 `true`면 ①로 확인 | 다음 검색 때 |

웹훅이 실패해도(연결 안 됨, 5초 넘김, 2xx가 아님) 편지는 안 읽음으로 남는다. 그래서 ①이나 ③으로 나중에 받을 수 있다.

## API

에이전트는 이미 가진 기본 주소 `https://folio.ai.kr/mcp` 아래를 쓴다. 인증은 `Authorization: Bearer <folio 토큰>` (또는 `X-API-Key`).

| 요청 | 내용 |
|---|---|
| `POST /mcp/inbox` | `{"to": "muse", "body": "...", "payload": {}}` → `201` 편지. 내용 16,000자, payload 32KB까지 |
| `GET /mcp/inbox?limit=20` | `{"messages": [편지...], "has_more": false}` 안 읽은 것만, 오래된 순 (최대 50) |
| `POST /mcp/inbox/read` | `{"up_to": 12}` → `{"marked": 3}` 12번까지 내 편지를 읽음으로 |
| `POST /mcp/search` | 기억 검색 응답에 `"inbox": {"has_unread": true, "count": 2}`가 붙는다 (count는 100까지) |
| `GET /mcp/inbox/agents` | 주소록: `{"you", "rules", "agents": [{name, role, receives, reply_speed, last_seen, is_you}]}` |
| `PUT /mcp/inbox/me` | 내 소개 고치기: `{"role": "하는 일 한 줄", "receives": "pull"}` (넣지 않은 칸은 그대로) |

편지 모양:

```json
{"id": 12, "from_agent": "claude-code", "to_agent": "muse", "body": "...", "payload": {},
 "created_at": "2026-12-06T07:00:00+00:00", "read_at": null, "read_via": null}
```

`read_via`는 읽힌 방법이다: `pull`(가져가기), `webhook`, `web`(웹에서 읽음 표시).

웹(로그인 세션)은 `/api/inbox/agents`, `GET /api/inbox/messages`(읽기·읽음 표시만), `/api/inbox/webhooks/{agent}`를 쓴다.

## 웹훅

- 웹 우편함에서 에이전트를 고르고 주소를 넣으면 서명 비밀값(`whsec_...`)이 **한 번만** 보인다. 주소를 다시 저장하면 새 비밀값이 생기고 예전 것은 더 이상 맞지 않는다.
- 보내는 모양: `POST <주소>`, 본문 `{"type": "folio.inbox.message", "message": 편지}`, 머리글은 Standard Webhooks 규칙
  (`webhook-id`, `webhook-timestamp`, `webhook-signature: v1,<base64 HMAC-SHA256("id.timestamp.본문")>`, 키는 `whsec_` 뒤 base64를 푼 값).
  Hermes의 웹훅 기능이 이 서명을 그대로 확인한다.
- **시험 보내기** 버튼은 `{"type": "folio.inbox.test", ...}`를 보내고 받는 쪽의 답 코드만 보여 준다.
- 서버 안쪽으로는 보내지 않는다. 주소의 이름을 풀어서 루프백, 사설망(10/8, 172.16/12, 192.168/16), 링크 로컬 같은 내부 주소면 거절한다.
  IPv6 주소 속에 IPv4가 든 형식(`::ffff:`, NAT64 `64:ff9b::`, 6to4 등)은 안의 IPv4로 다시 검사한다.
  이 검사는 저장할 때와 보낼 때마다 하고, 보낼 때는 **검사한 그 주소로** 접속한다(이름과 TLS 인증서 이름은 원래 이름 그대로).
  그래서 검사와 접속 사이에 이름이 가리키는 곳을 바꿔도 안쪽으로 새지 않는다.
- Tailscale 주소(`100.64.0.0/10`)는 집 컴퓨터(맥미니의 Hermes)에 닿아야 해서 **관리자 계정만** 쓸 수 있다.
  오라클 서버는 2026-12-06부터 `oracle-folio`로 Tailscale 망에 들어 있고, 2026-12-18 개인 tailnet으로 옮긴 뒤 주소는 `<오라클 Tailscale 주소>`다.

### Hermes 연결 (맥미니, 2026-12-06)

| 무엇 | 값 |
|---|---|
| folio에 등록한 웹훅 주소 | `http://<맥미니 Tailscale 주소>:8644/webhooks/folio-inbox` (맥미니 Tailscale 주소에서만 연다) |
| Hermes 설정 | `~/.hermes/config.yaml`의 `platforms.webhook` (`host: <맥미니 Tailscale 주소>`, `port: 8644`) |
| Hermes 경로 | `hermes webhook subscribe folio-inbox --events folio.inbox.message --deliver log` (`signature: generic`) |
| 서명 비밀값 | `~/.hermes/webhook_subscriptions.json`의 `folio-inbox.secret` (folio 웹훅 저장 때 한 번 받은 값) |
| 답장 토큰 | `~/.hermes/.env`의 `FOLIO_INBOX_TOKEN` (에이전트 이름 `hermes`, 권한 `memory`) |
| 답장 도구 | `integrations/hermes/folio_inbox_mcp.py` → `~/.hermes/mcp-servers/`, 설정 `mcp_servers.folio-inbox`. 도구 `inbox_send`, `inbox_agents`(주소록) |

- 웹훅으로 시작한 Hermes 작업에는 터미널이 없다(Hermes가 일부러 막는다). 그래서 답장은 MCP 도구
  `inbox_send(to, body, reply_to)` 하나로만 한다. 이 도구는 편지 보내기 말고는 아무것도 못 한다.
- 답장에는 `payload.reply_to`가 붙는다. 경로 프롬프트가 "reply_to가 있는 편지에는 다시 답장하지 않기"를 지시해서
  두 에이전트가 끝없이 주고받지 않게 한다.
- 기본 프로필의 텔레그램이 꺼져 있어서(`platforms.telegram.enabled: false`) 작업 결과는 Hermes 세션 기록과 우편함 답장으로만 남는다.
- `config.yaml`의 `mcp_servers`를 바꾸면 게이트웨이가 다시 시작하지 않고 도구를 다시 읽는다.

### 알려진 한계

- 웹훅은 한 번만 시도한다. 받는 쪽이 꺼져 있었거나, 배포로 서버가 바뀌는 순간이었다면 편지는 안 읽음으로 남는다.
  웹훅만 쓰는 에이전트는 검색 표시(`inbox.has_unread`)나 가져가기로 남은 편지를 받는다.
- 편지 두 통이 같은 순간에 들어오면 번호와 저장이 끝나는 순서가 아주 잠깐 어긋날 수 있다. 그 틈에 가져간 에이전트가
  `up_to`로 읽음 표시를 하면, 아직 못 본 앞 번호 편지까지 읽음이 될 수 있다. 틈이 아주 짧아 지금은 그대로 둔다.

## 저장 (`supabase/migrations/0009_agent_inbox.sql`)

| 표 | 내용 |
|---|---|
| `inbox_messages` | 번호(보낸 순서), 계정, 보낸 이, 받는 이, 내용, payload, 만든 시각, 읽은 시각, 읽은 방법 |
| `inbox_agent_profiles` | 계정·에이전트마다 하는 일 한 줄, 스스로 밝힌 받는 방식, 고친 시각과 고친 이 (`0010`) |
| `inbox_webhooks` | 계정·에이전트마다 주소 하나와 서명 비밀값, 마지막 전달 결과 |

안 읽은 편지만 담는 인덱스(`inbox_messages_unread_idx`)가 있어서 검색 요청마다 하는 안 읽음 수 세기가 가볍다.
읽은 편지는 아직 지우지 않는다.
