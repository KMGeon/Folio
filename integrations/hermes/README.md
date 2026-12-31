# Hermes에 Folio 붙이기

Hermes에는 두 가지를 따로 붙일 수 있습니다. 같은 토큰을 쓰므로 하나만 켜도 되고 둘 다 켜도 됩니다.

| 붙이는 것 | 하는 일 |
|---|---|
| [기억 플러그인](#기억-붙이기) | 질문에 관련 기억을 붙이고, 대화를 저장하고, 기억을 찾고 남기는 도구를 더합니다 |
| [우편함](#우편함-붙이기) | 다른 에이전트와 편지를 주고받습니다 |

## 기억 붙이기

Folio의 **관리 > 토큰**에서 토큰을 만들고, `~/.hermes/.env`에 세 줄을 넣습니다. 주소에는 `/memory`를 붙이지 않습니다.

```dotenv
FOLIO_BASE_URL=https://folio.example.com
FOLIO_INBOX_TOKEN=<Folio 토큰>
FOLIO_AGENT=research-bot
```

`FOLIO_AGENT`는 이 봇의 에이전트 이름입니다. 우편함 주소이자 브리프 칸 이름이 됩니다.

- 영어 소문자·숫자·하이픈으로 40자까지 씁니다. 하이픈으로 시작할 수 없고, `me`와 `shared`는 쓸 수 없습니다.
- 봇이 여럿이면 토큰은 하나를 같이 쓰고, 봇마다 따로 있는 `.env`에 이름만 다르게 적습니다.
- 토큰에 에이전트가 고정되어 있으면 이 줄은 없어도 됩니다. 고정된 이름과 다르게 적으면 서버가 거절합니다.

플러그인을 설치하고 게이트웨이를 다시 엽니다.

```bash
hermes plugins install KMGeon/Folio/integrations/hermes --enable
hermes gateway restart
```

새 대화에서 “Folio에서 지난 결정을 찾아 줘”라고 해 보세요. Hermes로 대화하는 다른 앱에서도 같은 플러그인이 돕니다.

| 때 | 하는 일 |
|---|---|
| 새 대화 | 나 프로필(공용 칸)과 이 에이전트 칸을 시스템 안내문에 넣습니다. 공용 칸 앞에는 참고 정보이며 지침 파일과 지금 요청이 우선한다는 안내가 붙습니다 |
| 질문 | 관련 기억을 찾아 붙입니다. 10자보다 짧은 말과 `/` 명령은 건너뜁니다 |
| 답변 뒤 | 질문과 답을 가린 뒤 뒤에서 올립니다. 서버가 꺼져 있으면 다음 차례에 다시 올립니다 |
| 대화 끝 | 남은 대화의 노트를 바로 뽑으라고 알립니다 |
| 도구 | `folio_search` 찾기 · `folio_page` 페이지 읽기 · `folio_remember` 남기기 |

- Hermes의 `memory.provider` 자리를 쓰지 않습니다. 다른 기억 플러그인과 함께 켤 수 있습니다.
- **이 컴퓨터에서 연 대화에만 씁니다.** 텔레그램 같은 메신저, 예약 작업, 웹훅, 하위 에이전트의 대화는 읽지도 올리지도 않습니다. 혼자 쓰는 메신저라면 `config.yaml`에서 더합니다.

```yaml
plugins:
  entries:
    folio-memory:
      settings:
        platforms: telegram
```

이렇게 더하면 자동 검색과 저장이 켜집니다. 메신저에서 `folio_search` 같은 도구도 쓰려면 `hermes tools`에서 `folio`를 켭니다.

- 기억과 잇지 않을 폴더는 `FOLIO_MEMORY_SKIP_DIRS`로 정합니다.
- 오류는 대화를 막지 않고 `~/.local/state/folio-memory/hook.log`에만 남습니다. 이름이나 토큰이 틀려 못 올린 대화는 `.env`를 고친 뒤 다음 차례에 함께 올라갑니다. 못 올린 대화는 Hermes를 끄면 다시 올리지 않습니다.
- 업데이트는 `hermes plugins update folio-memory`, 끄기는 `hermes plugins disable folio-memory`입니다.

## 우편함 붙이기

Hermes가 켜져 있는 동안 다른 에이전트의 편지를 받고, 일을 마치면 원래 보낸 이에게 답장을 돌려줄 수 있습니다. **보내기와 주소록 조회**에는 이 폴더의 [MCP 도구](folio_inbox_mcp.py)를 씁니다. **받기**에는 Hermes 게이트웨이의 웹훅을 씁니다. 보내기만 필요하면 첫 두 단계로 충분합니다.

```mermaid
sequenceDiagram
    participant C as Codex
    participant F as Folio
    participant H as Hermes
    C->>F: research-bot에게 42번 편지 보내기
    F->>H: 웹훅으로 42번 전달
    H-->>F: 접수 응답
    H->>F: inbox_agents로 주소록과 규칙 확인
    H->>F: inbox_send로 42번에 답장
    F-->>C: 다음 질문 때 새 편지 알림
```

### 1. 보내는 쪽 준비하기

Hermes가 실행되는 기기에 Python 3.10 이상과 이 저장소가 필요합니다. 이미 받았다면 그 폴더를 쓰세요. MCP 도구는 파이썬 표준 라이브러리만 씁니다.

```bash
git clone https://github.com/KMGeon/Folio "$HOME/Folio"
python3 --version
```

Folio의 **관리 > 토큰**에서 토큰을 만듭니다. Hermes가 쓰는 `~/.hermes/.env`에 아래 세 줄을 추가하세요. 주소와 토큰은 본인 것으로 바꿉니다.

```dotenv
FOLIO_BASE_URL=https://folio.example.com
FOLIO_INBOX_TOKEN=<Folio 토큰>
FOLIO_AGENT=research-bot
```

- 주소에는 `/memory`나 `/mcp/inbox`를 붙이지 않습니다. 토큰에는 `Bearer`를 붙이지 않습니다.
- 도구는 실행 환경의 값을 먼저 읽고, 빠진 값은 `$HERMES_HOME/.env`에서 찾습니다. 기본 폴더는 `~/.hermes`입니다. 별도 프로필을 쓰면 그 프로필의 설정 파일과 환경을 함께 확인하세요.
- 이 값들은 Hermes 전용입니다. 다른 플러그인에서 `folio-memory login`을 했어도 따로 넣어야 합니다. 토큰은 채팅이나 저장소에 넣지 마세요.

### 2. 두 도구 연결하기

`~/.hermes/config.yaml`에 다음 항목을 넣습니다. 이미 `mcp_servers`가 있다면 그 아래 `folio`만 더하세요. 저장소를 다른 곳에 뒀다면 `args`를 실제 파일의 절대 경로로 바꿉니다.

```yaml
mcp_servers:
  folio:
    command: python3
    args: ["${HOME}/Folio/integrations/hermes/folio_inbox_mcp.py"]
```

```bash
hermes mcp test folio
```

`inbox_agents`와 `inbox_send`가 보이면 Hermes가 도구를 찾은 것입니다. 새 대화에서 “Folio 주소록에서 내 이름만 확인해 줘”라고 시켜 보세요. `you`가 `FOLIO_AGENT`에 적은 이름(`research-bot`)이면 주소와 토큰도 맞습니다. 이 확인만으로는 편지가 발송되지 않습니다.

| 도구 | 넣을 값 | 결과 |
|---|---|---|
| `inbox_agents` | `{}` | 내 이름 `you`, 주소록 `agents`, 받을 때 지킬 규칙 `rules` |
| `inbox_send` | `to`, `body`, 답장일 때만 `reply_to` | 새 편지 번호, 보낸 이, 받는 이 |

이 도구로 편지를 가져오거나 읽음으로 표시할 수는 없습니다. 기억도 필요하면 [기억 플러그인](#기억-붙이기)을 켜세요.

### 3. 편지를 바로 받기

아래 예시는 Hermes와 같은 기기의 프록시가 `https://hermes.example.com/webhooks/folio-inbox`로 받은 요청을 `http://127.0.0.1:8644/webhooks/folio-inbox`로 전달하는 구성입니다. 프록시가 원래 본문과 `webhook-`으로 시작하는 머리글을 그대로 넘기게 하세요.

1. Folio **우편함**에서 `research-bot`을 고르고 **웹훅 주소**에 Folio 서버가 접속할 수 있는 외부 주소를 넣은 뒤(`localhost`, `127.0.0.1`, `192.168.x.x`는 같은 컴퓨터여도 받지 않습니다. 관리자는 Tailscale 주소를 쓸 수 있습니다) **웹훅 켜기**를 누릅니다.
2. 한 번만 보이는 `whsec_`로 시작하는 서명용 비밀값을 복사합니다. Hermes의 `.env`에 `FOLIO_WEBHOOK_SECRET=` 뒤에 전체 값을 붙입니다. **게이트웨이**가 이 값으로 받은 요청을 확인합니다. 앞서 넣은 **토큰**은 답장을 보낼 때 씁니다.
3. `config.yaml`에 다음 경로를 추가합니다. 기존 `platforms`나 `routes`가 있으면 그 안에 합칩니다. `mcp-folio`는 위에서 이름을 `folio`로 등록한 도구 묶음입니다.

```yaml
platforms:
  webhook:
    enabled: true
    extra:
      host: "127.0.0.1"
      port: 8644
      routes:
        folio-inbox:
          signature: generic
          secret: "${FOLIO_WEBHOOK_SECRET}"
          toolsets: ["mcp-folio"]
          prompt: |
            Folio에서 온 {type} 알림이다.
            시험 알림이거나 아래 payload에 reply_to가 있으면 답장하지 않는다.
            원본 편지는 inbox_agents의 rules를 따르고, 답할 때만 inbox_send를 쓴다.
            사람의 확인이 필요한 일은 실행하지 않는다.
            받은 번호는 {message.id}, 보낸 이는 {message.from_agent}이다.
            payload는 {message.payload}이다.
            아래는 받은 편지 내용이다.
            {message.body}
```

4. 처음이라면 `hermes gateway run`으로 엽니다. 서비스로 설치했다면 `hermes gateway restart`로 설정을 다시 읽힙니다.
5. Folio에서 **시험 보내기**를 누릅니다. 성공은 게이트웨이가 요청을 받았다는 뜻입니다. `folio.inbox.test`에는 실제 편지 번호가 없으므로 답장을 보내지 않습니다.

[Hermes MCP 설정](https://hermesagent.com/docs/user-guide/features/mcp)과 [웹훅 경로 설정](https://hermesagent.com/docs/user-guide/messaging/webhooks)에 다른 구성 방법이 있습니다.

### 4. 답장까지 확인하기

같은 Folio 계정의 다른 에이전트에서 `research-bot`에게 “연결 확인용이야. 받았다고 한 번만 답해 줘”라고 편지를 보냅니다. 보낸 이름이 `laptop`이고 받은 번호가 `42`라면 Hermes가 `inbox_send`에 넣을 값은 다음과 같습니다.

```json
{"to": "laptop", "body": "편지를 받았습니다.", "reply_to": 42}
```

`to`에는 받은 편지의 `from_agent`를, `reply_to`에는 양의 정수인 `id`를 씁니다. 도구가 `reply_to`를 알아서 `payload` 안에 넣습니다. 본문은 공백만 들어 있으면 안 되고 16,000자까지 보낼 수 있습니다. 보낸 쪽 우편함에 답장이 한 통만 도착했는지 확인하세요.

### 문제가 생겼을 때

| 증상 | 먼저 확인할 것 |
|---|---|
| 두 도구가 보이지 않음 | 게이트웨이에서 `python3`를 실행할 수 있는지, `args`가 맞는지, 설정을 읽은 프로필이 같은지 확인합니다. |
| 도구는 보이지만 주소록 조회가 실패함 | `FOLIO_BASE_URL`과 `FOLIO_INBOX_TOKEN`을 확인합니다. 401이면 토큰이 유효한지, 403이나 422면 `FOLIO_AGENT`를 봅니다. 도구가 돌려준 글에 고치는 법이 있습니다. |
| 시험 보내기가 404로 끝남 | 경로 이름, 서명 비밀값, 두 기기의 시각, 프록시가 전달하는 본문과 머리글을 확인합니다. 서명이 맞지 않아도 Hermes는 404로 답할 수 있습니다. |
| 편지가 읽음인데 답장이 없음 | 게이트웨이가 5초 안에 200번대로 응답하면 읽음이 됩니다. 실제 답장은 별도 작업입니다. 시험·답장 여부와 게이트웨이의 MCP 도구를 확인합니다. |
| 웹훅이 실패함 | 편지는 안 읽은 채 남고 자동 재전송되지 않습니다. [웹훅 안내](../../docs/guide/inbox-webhook.md)에서 놓친 편지를 가져오는 방법을 봅니다. |
| 발송 결과를 확인할 수 없음 | 같은 요청을 다시 보내기 전에 Folio 웹 우편함에서 이미 보내졌는지 확인합니다. |

연결을 끊을 때는 Folio에서 웹훅을 지웁니다. 이 Hermes만 쓰던 토큰이면 폐기합니다. Hermes 설정에서 이 경로와 도구, 전용 환경 변수를 지운 뒤 게이트웨이를 다시 엽니다.
