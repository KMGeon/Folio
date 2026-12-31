# 기억 넣기

플러그인을 붙였다면 대화가 저절로 쌓입니다. 꼭 남겨야 하는 것은 직접 넣으세요. 직접 넣은 기억은 약 5분 뒤 페이지에 정리됩니다.

## 말로 넣기

에이전트에게 "기억해"라고 말합니다.

- "앞으로 커밋 메시지는 한국어로 써. 기억해"
- "결제 타임아웃은 30초로 바꿨어. 카드사 응답이 늦어서야. 기억해"

이유까지 말해 두면 나중에 "왜 그렇게 정했지?"에도 답할 수 있습니다.

## 명령줄로 넣기

플러그인만 설치했다면 `folio-memory` 자리에 [이것](cli.md#플러그인만-설치했다면)을 씁니다.

```bash
folio-memory remember "배포는 금요일에 하지 않는다" --repo shop
```

`--repo`를 적으면 그 저장소에서 일할 때 먼저 나옵니다. 명령으로 넣은 것은 내가 직접 한 말로 남습니다. AI가 정리한 내용이면 `--inferred`를 붙이세요. [나 프로필](brief.md#나-프로필이-바뀌는-방식)이 둘을 다르게 다룹니다.

## 파이썬으로 넣기

```python
from folio_memory import MemoryClient

memory = MemoryClient()
memory.remember("배포는 금요일에 하지 않는다", repo="shop")
```

같은 저장소에 같은 글을 파이썬으로 다시 넣으면 새로 저장하지 않습니다. 명령줄로 넣은 글을 파이썬으로 또 넣으면 둘 다 저장됩니다.

## HTTP로 넣기

```bash
curl -X POST https://folio.example.com/memory/api/memory/episodes \
  -H "Authorization: Bearer <토큰>" \
  -H "Content-Type: application/json" \
  -d '{"body":"배포는 금요일에 하지 않는다","idempotency_key":"rule-no-friday","repo":"shop"}'
```

```json
{ "id": 128, "created": true, "profile": "personal" }
```

`idempotency_key`는 중복을 막는 이름입니다. 같은 키로 다시 보내면 `created`가 `false`로 옵니다.

누가 남긴 기억인지 적으려면 머리글 `X-Agent-Id: <에이전트 이름>`을 더합니다. 꼭 필요하지는 않습니다.

## 지난 대화 올리기

플러그인을 붙이기 전의 대화 기록 파일도 올릴 수 있습니다. Claude Code, Codex, Antigravity의 기록을 읽습니다.

```bash
folio-memory upload <대화 기록 파일>
```

이미 올린 줄은 건너뛰므로 여러 번 돌려도 됩니다. Antigravity는 기록 파일의 이름이 늘 같아 대화가 섞이므로, 대화마다 다른 이름을 붙입니다: `folio-memory upload <대화 기록 파일> --session <대화마다 다른 이름>`

## 잘 남는 문장

| 이렇게 | 이렇게 말고 |
|---|---|
| "shop의 결제 타임아웃은 30초다" | "그거 30초로 했어" |
| 사실 하나에 문장 하나 | 여러 결정을 한 문단에 |
| 이유를 함께 | 결론만 |

비밀번호나 키는 넣지 마세요. 알아볼 수 있는 모양은 가리지만 모두 잡지는 못합니다.
