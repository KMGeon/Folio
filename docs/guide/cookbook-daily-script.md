# 매일 도는 스크립트의 결과 남기기

배포, 백업, 점검처럼 정해진 시간에 도는 일의 결과를 기억에 남깁니다. 다음 날 에이전트에게 "어제 백업 됐어?"라고 물을 수 있습니다.

## 셸 스크립트에서

일이 끝난 뒤 한 줄을 더합니다. 플러그인만 설치했다면 `folio-memory` 자리에 [이것](cli.md#플러그인만-설치했다면)을 씁니다.

```bash
#!/usr/bin/env bash
set -uo pipefail

if ./backup.sh; then
  result="정상으로 끝남"
else
  result="실패함 (종료 코드 $?)"
fi
folio-memory remember "$(date +%F) 밤 백업: $result" --repo my-server --kind note || true
```

- 끝의 `|| true`는 기억 서버가 꺼져 있어도 스크립트를 실패로 만들지 않습니다.
- `--kind note`는 "기억해"만큼 급하지 않은 기록이라는 뜻입니다. 드림이 다음 차례에 읽습니다.
- 매일 같은 기록은 대부분 페이지에 들어가지 않고 노트로 남습니다. 검색에는 나옵니다.

## 파이썬에서

같은 날 스크립트가 두 번 돌아도 한 번만 남게 하려면 `idempotency_key`를 날짜로 정합니다.

```python
from datetime import date

from folio_memory import MemoryClient

today = date.today().isoformat()
saved = MemoryClient().remember(
    f"{today} 새벽 점검: 디스크 62%, 오류 로그 0건",
    repo="my-server",
    kind="note",
    idempotency_key=f"nightly-check-{today}",
)
print("새로 저장함" if saved["created"] else "이미 있음")
```

먼저 들어간 글이 남습니다. 두 번째에 내용이 달라도 고쳐지지 않으니, 결과가 확정된 뒤에 부르세요.

## 무엇을 남기면 좋은가

| 남길 것 | 남기지 않을 것 |
|---|---|
| 날짜, 무엇을, 결과 한 줄 | 로그 전체 |
| 평소와 다른 숫자 | 늘 같은 숫자 여러 개 |
| 실패한 까닭 | 오류 화면을 통째로 |

로그에는 비밀값이 섞이기 쉽습니다. 원문은 서버에 두고 어디 있는지만 적으세요.

## 물어보기

- "어제 백업 됐어?"
- "이번 주에 실패한 점검 있었어?"
