"""DB 연결: SQLAlchemy 엔진(psycopg 3 드라이버) + 세션.

- 서비스 코드: `with db.tx() as s:` → `s.execute(select(Model)...)` (한 트랜잭션, 성공하면 커밋)
- 테스트·점검용: `with db.raw_tx() as conn:` → psycopg 연결 (dict 행). 서비스 코드에서는 쓰지 않는다.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row, tuple_row
from sqlalchemy import CursorResult, Result, create_engine
from sqlalchemy.orm import Session, sessionmaker


def search_path_options(schema: str | None) -> str | None:
    """연결 옵션: 자기 스키마를 먼저, 확장(vector·pg_bigm)이 있는 public을 뒤에."""
    return f"-c search_path={schema},public" if schema else None


# 연결마다 거는 계획기 설정. 문장마다 SET 을 붙이면 빠뜨린 문장만 조용히 느려지므로 한 곳에 둔다.
# - jit: 이 서버의 문장은 길어야 수십 ms다. 비용이 크게 어림된 문장을 기계어로 바꾸는 데만 수십~수백 ms를 쓴다.
# - random_page_cost: 기본값 4는 회전 디스크 기준이라 색인이 비싸 보인다. 뜻 검색이 HNSW 색인을 두고 벡터를 모두 읽는 까닭이었다.
PLANNER = "-c jit=off -c random_page_cost=1.1"


def connect_args(schema: str | None) -> dict:
    path = search_path_options(schema)
    return {"options": f"{path} {PLANNER}" if path else PLANNER}


def sqlalchemy_url(url: str) -> str:
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    return url


def affected(result: Result[Any]) -> int:
    """INSERT·UPDATE·DELETE가 바꾼 줄 수. Session.execute의 타입은 Result지만 이런 문장의 결과는 늘 CursorResult다."""
    assert isinstance(result, CursorResult)
    return result.rowcount


class Database:
    def __init__(self, url: str, pool_size: int = 5, max_overflow: int = 10, schema: str | None = None):
        self.url, self.schema = url, schema
        self.engine = create_engine(
            sqlalchemy_url(url), pool_size=pool_size, max_overflow=max_overflow, pool_pre_ping=True, connect_args=connect_args(schema)
        )
        self._sessions = sessionmaker(self.engine, expire_on_commit=False)

    def open(self) -> None:
        with self.engine.connect():
            pass

    def close(self) -> None:
        self.engine.dispose()

    @contextmanager
    def tx(self) -> Iterator[Session]:
        """한 트랜잭션. 예외가 나면 되돌린다."""
        with self._sessions.begin() as session:
            yield session

    @contextmanager
    def raw_tx(self) -> Iterator[psycopg.Connection]:
        raw = self.engine.raw_connection()
        conn: psycopg.Connection = raw.driver_connection  # type: ignore[assignment]
        try:
            conn.row_factory = dict_row  # type: ignore[assignment]
            register_vector(conn)
            with conn.transaction():
                yield conn
        finally:
            conn.row_factory = tuple_row  # type: ignore[assignment]
            raw.close()
