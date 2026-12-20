"""API가 쓰는 실행 묶음 보관소. 테스트는 STATE["app"]을 미리 넣어 같은 DB를 쓴다."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI

from folio_memory_server import container

STATE: dict[str, Any] = {}


def A() -> container.App:
    return STATE["app"]


@asynccontextmanager
async def lifespan(_: FastAPI):
    if "app" not in STATE:
        STATE["app"] = container.build()
    yield
    if STATE.pop("owned", True) and "app" in STATE:
        STATE.pop("app").close()
