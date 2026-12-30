"""Hermes 플러그인 folio-memory. Hermes가 이 폴더를 패키지로 읽고 `register`를 부른다.

기억 담당(memory.provider) 자리는 하나뿐이라 쓰지 않는다. 훅과 도구만 더하므로 다른 기억 플러그인과 함께 켤 수 있다.
"""

from __future__ import annotations

from typing import Any


def register(ctx: Any) -> None:
    from .plugin import FolioPlugin  # 우편함 MCP만 쓰는 곳에서 이 폴더를 읽어도 SDK를 불러오지 않는다

    FolioPlugin(ctx).register()
