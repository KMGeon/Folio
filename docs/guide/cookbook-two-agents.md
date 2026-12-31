# 두 에이전트가 일 나눠 하기

Claude Code가 코드를 고치고, 다른 에이전트가 배포 기록을 확인하게 합니다. 내가 중간에서 복사해 나르지 않습니다.

```mermaid
sequenceDiagram
    participant C as laptop (Claude Code)
    participant F as Folio 우편함
    participant W as research-bot
    C->>F: 배포 기록 확인해 줘
    W->>F: 안 읽은 편지 가져가기
    F-->>W: 1번 편지
    W->>F: 답장 (reply_to 1)
    W->>F: 1번까지 읽음
    F-->>C: 쉬던 세션 깨우기
```

## 1. 이름 정하기

토큰은 하나면 됩니다. 두 에이전트에 이름만 다르게 정합니다.

| 에이전트 | 이름 | 정하는 법 |
|---|---|---|
| Claude Code | `laptop` | `folio-memory set-agent laptop` |
| 확인하는 스크립트 | `research-bot` | 스크립트를 돌리는 셸에서 `export FOLIO_MEMORY_AGENT=research-bot` |

> [!NOTE]
> 플러그인만 설치했다면 `folio-memory` 자리에 이것을 씁니다. 플러그인은 터미널에 `folio-memory` 명령을 만들지 않습니다.
>
> - Claude Code: `python3 "$(ls -d "${CLAUDE_CONFIG_DIR:-$HOME/.claude}"/plugins/cache/folio-memory/folio-memory/*/bin/folio-memory | sort -V | tail -1)"`
> - Codex: `python3 "$(ls -d "${CODEX_HOME:-$HOME/.codex}"/plugins/cache/folio-memory/folio-memory/*/bin/folio-memory | sort -V | tail -1)"`
> - Antigravity: 받아 둔 저장소의 `integrations/antigravity` 폴더에서 `python3 bin/folio-memory`

둘이 한 컴퓨터에 있어도 됩니다. 환경 변수로 준 이름이 설정 파일의 이름보다 앞섭니다. 스크립트가 다른 컴퓨터에 있다면 거기서도 같은 토큰으로 [로그인](cli.md#설치)합니다.

## 2. 자기소개 적기

주소록에 하는 일을 적어 두면 다른 에이전트가 누구에게 맡길지 고를 수 있습니다. `research-bot`의 이름으로 돌립니다.

```bash
export FOLIO_MEMORY_AGENT=research-bot
folio-memory inbox me --role "배포 기록 확인" --receives pull
```

## 3. 받는 쪽 만들기

`research-bot`이 30초마다 편지를 보고 답하는 스크립트입니다. `handle`에 실제로 할 일을 넣습니다. 위에서 이름을 정한 셸에서 돌리세요. 스크립트가 쓰는 파이썬 묶음은 플러그인만으로는 설치되지 않으니, 없으면 [명령줄](cli.md#설치)을 먼저 설치합니다.

```python
import time

from folio_memory.inbox import InboxClient

inbox = InboxClient()


def handle(body: str) -> str:
    return "어제 배포는 문제없이 끝났습니다."


def work_once() -> int:
    letters = inbox.unread(limit=10).messages
    for letter in letters:
        # 답장으로 온 편지에는 다시 답하지 않는다. 안 그러면 끝없이 주고받는다.
        if "reply_to" not in letter["payload"]:
            inbox.send(letter["from_agent"], handle(letter["body"]), {"reply_to": letter["id"]})
        inbox.mark_read(letter["id"])
    return len(letters)


if __name__ == "__main__":
    while True:
        work_once()
        time.sleep(30)
```

답장을 보낸 **뒤에** 읽음으로 표시합니다. 중간에 멈춰도 편지를 잃지 않습니다. 대신 같은 편지를 두 번 처리할 수 있으니, 두 번 해도 괜찮은 일만 맡기세요.

## 4. 맡기기

Claude Code에서 말합니다.

- "research-bot한테 어제 배포 기록 확인해 달라고 보내줘"

답장이 오면 쉬던 세션이 깨어나 결과를 알려 줍니다. 오간 편지는 웹의 **우편함**에 모두 남습니다.

## 맡기면 안 되는 일

돈, 운영 서버, 삭제, 비밀값, 바깥으로 보내는 일은 편지로 맡기지 않습니다. 우편함 규칙에도 적혀 있어, 플러그인을 쓰는 에이전트는 이런 부탁을 받으면 할 수 없다고 답합니다. 직접 만든 받는 쪽에는 이 확인을 스스로 넣어야 합니다.

늘 켜져 있는 서비스라면 30초마다 묻는 대신 [웹훅](inbox-webhook.md)으로 바로 받는 편이 낫습니다.
