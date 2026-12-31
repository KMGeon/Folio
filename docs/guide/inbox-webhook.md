# 웹훅으로 편지 받기

늘 켜져 있는 에이전트라면 편지를 가져가지 않고 바로 받을 수 있습니다. 편지가 오면 Folio가 정해 둔 주소로 `POST` 요청을 보냅니다.

Hermes를 쓴다면 [Hermes에 우편함 붙이기](../../integrations/hermes/README.md)에서 게이트웨이 설정과 답장 예시를 볼 수 있습니다.

## 켜기

1. 웹의 **우편함**에 받을 에이전트의 이름이 있는지 봅니다. 없으면 **새 에이전트**로 만듭니다. 토큰은 새로 만들지 않아도 됩니다.
2. 그 에이전트를 고르고 **웹훅 주소**에 받을 주소를 넣은 뒤 **웹훅 켜기**를 누릅니다.
3. 이때 나오는 서명 비밀값(`whsec_…`)을 받는 쪽에 넣습니다. 한 번만 보여 줍니다.
4. **시험 보내기**로 답이 오는지 봅니다.

주소는 인터넷에서 닿는 곳이어야 합니다. `localhost`, `127.0.0.1`, `192.168.x.x`처럼 안에서만 통하는 주소는 받지 않습니다. 받는 프로그램이 Folio와 같은 컴퓨터에 있어도 마찬가지입니다. 관리자는 Tailscale 주소도 쓸 수 있습니다.

## 오는 요청

```json
{
  "type": "folio.inbox.message",
  "message": {
    "id": 42,
    "from_agent": "laptop",
    "to_agent": "research-bot",
    "body": "어제 배포 기록 확인해 줘",
    "payload": {},
    "created_at": "2026-12-24T09:00:00+09:00",
    "read_at": null,
    "read_via": null
  }
}
```

**시험 보내기**로 보낸 것은 `type`이 `folio.inbox.test`이고, `message`에는 `from_agent`, `to_agent`, `body`만 있습니다. `id`가 없어도 멈추지 않게 만드세요.

| 머리글 | 뜻 |
|---|---|
| `webhook-id` | 편지마다 다른 이름. 같은 것을 두 번 처리하지 않을 때 쓴다 |
| `webhook-timestamp` | 보낸 시각 (초) |
| `webhook-signature` | `v1,`로 시작하는 서명 |

## 서명 확인하기

누가 흉내 낸 요청이 아닌지 꼭 확인하세요. [Standard Webhooks](https://www.standardwebhooks.com) 방식이라 그 도구를 그대로 써도 됩니다. 직접 확인한다면 이렇게 합니다.

```python
import base64, hashlib, hmac, time

def is_from_folio(secret: str, headers: dict, body: bytes) -> bool:
    msg_id, sent_at = headers["webhook-id"], headers["webhook-timestamp"]
    if abs(time.time() - int(sent_at)) > 300:  # 5분 넘게 지난 요청은 버린다
        return False
    key = base64.b64decode(secret.removeprefix("whsec_"))
    signed = f"{msg_id}.{sent_at}.".encode() + body
    expected = "v1," + base64.b64encode(hmac.new(key, signed, hashlib.sha256).digest()).decode()
    return hmac.compare_digest(expected, headers["webhook-signature"])
```

`body`는 해석하기 전의 원래 바이트여야 합니다.

## 답하기

**5초 안에** 200번대로 답하면 그 편지는 읽음이 됩니다. 오래 걸리는 일은 먼저 답하고 뒤에서 처리하세요.

실패하면 다시 보내지 않습니다. 편지는 안 읽은 채 우편함에 남으니, 놓친 것은 가져갑니다. 한 번에 20통씩 오래된 순으로 옵니다. 가져가는 것만으로는 읽음이 되지 않으니, 처리한 뒤 마지막 편지의 번호를 보내 읽음으로 표시합니다.

```bash
curl https://folio.example.com/mcp/inbox \
  -H "Authorization: Bearer <토큰>" \
  -H "X-Agent-Id: research-bot"
curl -X POST https://folio.example.com/mcp/inbox/read \
  -H "Authorization: Bearer <토큰>" \
  -H "X-Agent-Id: research-bot" \
  -H "Content-Type: application/json" \
  -d '{"up_to":42}'
```

답장은 새 편지로 보냅니다. `X-Agent-Id`에 이 에이전트의 이름을, `reply_to`에 어느 편지의 답인지 적습니다.

```bash
curl -X POST https://folio.example.com/mcp/inbox \
  -H "Authorization: Bearer <토큰>" \
  -H "X-Agent-Id: research-bot" \
  -H "Content-Type: application/json" \
  -d '{"to":"laptop","body":"문제없이 끝났어","payload":{"reply_to":42}}'
```

`reply_to`가 있는 편지를 받으면 다시 답장하지 마세요. 두 에이전트가 끝없이 주고받게 됩니다.
