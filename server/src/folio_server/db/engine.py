"""DB 연결: SQLAlchemy 비동기 엔진(psycopg 3) + 세션. 연결마다 search_path=app,public (CONTRACTS 1장).

- 서비스 코드: `async with db.tx() as s:` → `await s.execute(select(Model)...)` (한 트랜잭션, 성공하면 커밋)
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from folio_server.shared.errors import StoreConflict, StoreUnavailable

SEARCH_PATH = "app,public"


def sqlalchemy_url(url: str) -> str:
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    return url


def connect_args() -> dict:
    return {"options": f"-c search_path={SEARCH_PATH} -c timezone=UTC", "connect_timeout": 5}


class Database:
    def __init__(self, url: str, pool_size: int = 5, max_overflow: int = 10):
        self.url = url
        self.engine = create_async_engine(
            sqlalchemy_url(url),
            pool_size=pool_size,
            max_overflow=max_overflow,
            pool_pre_ping=True,
            pool_timeout=5,
            connect_args=connect_args(),
        )
        self._sessions = async_sessionmaker(self.engine, expire_on_commit=False)

    async def close(self) -> None:
        await self.engine.dispose()

    @asynccontextmanager
    async def tx(self) -> AsyncIterator[AsyncSession]:
        """한 트랜잭션. 예외가 나면 되돌린다.

        유일·외래 키 위반은 StoreConflict, 연결이 안 되는 것은 StoreUnavailable 로 바꾼다.
        그 밖의 DB 오류(열 이름 틀림 같은 코드 실수)는 그대로 올린다.
        """
        try:
            async with self._sessions.begin() as session:
                yield session
        except IntegrityError as e:
            raise StoreConflict(type(e.orig).__name__) from e
        except DBAPIError as e:
            if e.connection_invalidated or _is_connection_error(e):
                raise StoreUnavailable(type(e.orig).__name__) from e
            raise
        except (OSError, TimeoutError) as e:
            raise StoreUnavailable(type(e).__name__) from e


def _is_connection_error(e: DBAPIError) -> bool:
    import psycopg

    return isinstance(e.orig, psycopg.OperationalError | psycopg.InterfaceError)
