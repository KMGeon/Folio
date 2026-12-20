"""DB 행을 옛 PostgREST 답과 같은 모양(dict, 시각은 ISO 문자열, uuid 는 문자열)으로 바꾼다.

jobs·inbox 코드는 행을 dict 로 다루고 시각을 datetime.fromisoformat 으로 읽는다. 그 모양을 그대로 지킨다.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import RowMapping


def plain(value: Any) -> Any:
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, list):
        return [plain(v) for v in value]
    return value


def row_dict(row: RowMapping | dict) -> dict[str, Any]:
    return {k: plain(v) for k, v in dict(row).items()}


def obj_dict(obj: Any) -> dict[str, Any]:
    """ORM 객체 하나를 열 이름 dict 로."""
    return {c.key: plain(getattr(obj, c.key)) for c in obj.__table__.columns}
