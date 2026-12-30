"""API가 쓰는 실행 묶음 보관소. 채우고 닫는 일은 main.lifespan이 한다. 테스트는 STATE["app"]을 미리 넣어 같은 DB를 쓴다."""

from __future__ import annotations

from typing import Any, Protocol

from folio_memory_server.shared.app import App


class Current(Protocol):
    """지금 묶음을 주는 것 (ai.runtime.Runtime). 설정이 바뀌면 새 모델로 갈아 끼운 묶음을 준다."""

    def current(self) -> App: ...


STATE: dict[str, Any] = {}


def A() -> App:
    """지금 묶음. 한 요청 안에서 모델과 벡터를 함께 쓰는 일은 받은 묶음 하나로 끝까지 한다."""
    runtime: Current | None = STATE.get("runtime")
    return runtime.current() if runtime else STATE["app"]
