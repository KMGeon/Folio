"""DB 구조 적용: Alembic upgrade head. 여러 copy 가 같이 떠도 advisory lock 으로 한 번만."""

from __future__ import annotations

import pathlib

import psycopg
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

from .engine import SEARCH_PATH, sqlalchemy_url

ALEMBIC_DIR = pathlib.Path(__file__).parent / "alembic"
LOCK_ID = 727301


def alembic_config(url: str) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(ALEMBIC_DIR))
    sep = "&" if "?" in url else "?"
    full = sqlalchemy_url(url) + f"{sep}options=-csearch_path%3D{SEARCH_PATH.replace(',', '%2C')}"
    cfg.set_main_option("sqlalchemy.url", full.replace("%", "%%"))
    return cfg


def migrate(url: str) -> None:
    cfg = alembic_config(url)
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("select pg_advisory_lock(%s)", (LOCK_ID,))
        try:
            command.upgrade(cfg, "head")
        finally:
            conn.execute("select pg_advisory_unlock(%s)", (LOCK_ID,))


def current_revision(url: str) -> str | None:
    """The revision schema app is at, or None before the first migration."""
    with psycopg.connect(url, autocommit=True) as conn:
        if conn.execute("select to_regclass('app.alembic_version')").fetchone() == (None,):
            return None
        row = conn.execute("select version_num from app.alembic_version").fetchone()
        return row[0] if row else None


def head_revision() -> str:
    """The newest revision this code's migrations reach."""
    head = ScriptDirectory(str(ALEMBIC_DIR)).get_current_head()
    assert head is not None
    return head


class SchemaBehind(RuntimeError):
    """schema app is older than this code expects: run `folio-server migrate` first."""


def check_current(url: str) -> None:
    """Refuses to serve on a schema this code's migrations have not reached.

    A revision this code does not know is newer (a later deploy migrated already, expand-only):
    that is fine for the copy still running the older code.
    """
    script = ScriptDirectory(str(ALEMBIC_DIR))
    head = head_revision()
    current = current_revision(url)
    known = {rev.revision for rev in script.walk_revisions()}
    if current == head or (current is not None and current not in known):
        return
    raise SchemaBehind(f"schema app is at {current or 'nothing'}, this code needs {head}: run `folio-server migrate`")
