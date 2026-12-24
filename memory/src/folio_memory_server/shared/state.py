"""API가 쓰는 실행 묶음 보관소. 테스트는 STATE["app"]을 미리 넣어 같은 DB를 쓴다."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI

from folio_memory_server import container
from folio_memory_server.ai.runtime import Runtime

STATE: dict[str, Any] = {}


def A() -> container.App:
    """지금 묶음. 한 요청 안에서 모델과 벡터를 함께 쓰는 일은 받은 묶음 하나로 끝까지 한다."""
    runtime: Runtime | None = STATE.get("runtime")
    return runtime.current() if runtime else STATE["app"]


@asynccontextmanager
async def lifespan(_: FastAPI):
    if "app" not in STATE:
        STATE["app"] = container.build()
        STATE["runtime"] = Runtime(STATE["app"])
    yield
    STATE.pop("runtime", None)
    if STATE.pop("owned", True) and "app" in STATE:
        STATE.pop("app").close()
