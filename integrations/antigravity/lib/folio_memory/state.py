"""이 컴퓨터에 남기는 상태(읽은 위치, 알린 편지 등)와 훅 기록 파일."""

from __future__ import annotations

import os
import time
from pathlib import Path


def state_dir() -> Path:
    root = os.environ.get("FOLIO_MEMORY_STATE_DIR") or os.path.join(
        os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state"), "folio-memory"
    )
    p = Path(root)
    p.mkdir(parents=True, exist_ok=True)
    return p


def safe_name(value: str) -> str:
    """파일 이름에 써도 되는 글자만 남긴다."""
    return "".join(c if c.isalnum() or c in "-_." else "_" for c in value)[:120] or "unknown"


def log(msg: str) -> None:
    try:
        with (state_dir() / "hook.log").open("a") as f:
            f.write(time.strftime("%Y-%m-%dT%H:%M:%S ") + msg + "\n")
    except OSError:
        pass
