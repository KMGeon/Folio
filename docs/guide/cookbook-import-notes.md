# 가지고 있던 메모 옮기기

메모 앱이나 폴더에 모아 둔 마크다운 글을 기억으로 옮깁니다. 여러 번 돌려도 같은 글은 한 번만 들어갑니다.

## 옮기기 전에

- **고르세요.** 오래된 할 일과 회의록까지 모두 넣으면 옛 사실이 지금 사실처럼 나옵니다. 아직 맞는 결정과 방법만 고르는 편이 낫습니다.
- **비밀값을 찾으세요.** 알아볼 수 있는 모양은 가리지만 모두 잡지는 못합니다.
- **작게 시작하세요.** 글마다 정리와 색인에 AI 사용료가 듭니다. 열 개쯤 넣고 결과를 본 뒤 나머지를 넣으세요.

## 스크립트

폴더의 `.md` 파일을 문단으로 나누어 넣습니다. 파일을 마지막으로 고친 때를 함께 적어 언제 적 이야기인지 남깁니다.

```python
import hashlib
import sys
from datetime import datetime, timezone
from pathlib import Path

from folio_memory import MemoryClient

MAX = 2000  # 한 번에 넣을 글자 수. 짧을수록 주제별로 잘 나뉜다
memory = MemoryClient()


def pieces(text: str) -> list[str]:
    out, now = [], ""
    for paragraph in text.split("\n\n"):
        paragraph = paragraph.strip()
        if now and len(now) + len(paragraph) > MAX:
            out.append(now)
            now = ""
        now = f"{now}\n\n{paragraph}".strip()
    return [*out, now] if now else out


def import_folder(folder: Path) -> tuple[int, int]:
    new = same = 0
    for path in sorted(folder.rglob("*.md")):
        written = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
        for piece in pieces(path.read_text("utf-8")):
            body = f"{path.stem}\n{piece}"[:20000]
            key = "import:" + hashlib.sha256(body.encode()).hexdigest()[:40]
            saved = memory.remember(body, kind="note", idempotency_key=key, occurred_at=written)
            new, same = new + saved["created"], same + (not saved["created"])
    return new, same


if __name__ == "__main__":
    new, same = import_folder(Path(sys.argv[1]))
    print(f"새로 {new}개, 이미 있던 것 {same}개")
```

```bash
python3 import_notes.py ~/notes
```

## 옮긴 뒤

1. 웹의 **페이지** 화면에서 **1층 · 노트**를 눌러 들어온 글을 봅니다.
2. 30분쯤 뒤 **페이지** 화면에서 주제별로 정리되었는지 봅니다. 한 번에 150개까지 읽고 이어서 돌기 때문에 많으면 더 걸립니다.
3. 한 문단이 20,000자를 넘으면 뒤가 잘립니다. 그런 파일은 먼저 빈 줄로 문단을 나눕니다.
4. 틀린 내용이 보이면 "틀렸어, 이제 X야. 기억해"로 고칩니다.

Claude Code, Codex, Antigravity의 지난 대화는 이 스크립트 대신 `folio-memory upload <대화 기록 파일>`로 올립니다. Antigravity는 `--session <대화마다 다른 이름>`을 붙입니다. 플러그인만 설치했다면 `folio-memory` 자리에 [이것](cli.md#플러그인만-설치했다면)을 씁니다. 대화에서 사실만 뽑아 줍니다.
