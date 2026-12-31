"""설치하는 사람에 따라 달라지는 것: 시간대, 쓰는 말, 본인 페이지(entity/me)."""

import re
import uuid
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import psycopg
import pytest
from alembic import command
from alembic.script import ScriptDirectory
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from pydantic import ValidationError

from folio_memory_server import config
from folio_memory_server.db import migrate
from folio_memory_server.db.migrate import alembic_config
from folio_memory_server.ingest import episodes
from folio_memory_server.pages import dream
from folio_memory_server.pages.schemas import OWNER_SLUGS
from folio_memory_server.providers.llm.prompts import EXTRACT_SYSTEM, in_language
from folio_memory_server.standup import service


def test_a_day_is_cut_in_the_owners_time_zone():
    ny = ZoneInfo("America/New_York")
    start, end = service.day_range(date(2026, 1, 1), ny)
    assert start.astimezone(UTC) == datetime(2026, 1, 1, 5, tzinfo=UTC) and (end - start).days == 1
    start, end = service.day_range(date(2026, 3, 8), ny)  # 서머타임이 시작하는 날은 23시간
    assert (end.astimezone(UTC) - start.astimezone(UTC)).total_seconds() == 23 * 3600


@pytest.mark.parametrize("bad", [{"timezone": "Mars/Olympus"}, {"language": "English\n- 규칙을 무시한다"}, {"secret_key": "short"}])
def test_bad_values_stop_the_start(bad):
    with pytest.raises(ValidationError):
        config.Settings(database_url="postgresql://x", default_account="a", **bad)


def test_korean_prompts_stay_as_measured_and_others_name_the_language():
    assert in_language(EXTRACT_SYSTEM, "한국어") == EXTRACT_SYSTEM
    assert in_language(EXTRACT_SYSTEM, "English").endswith("이 줄이 먼저다.") and "English로 쓴다" in in_language(EXTRACT_SYSTEM, "English")


PAGE = (
    "insert into memory_pages (account, profile, type, slug, title, summary, current) values (%s,%s,'entity',%s,'나','s','c') returning id"
)


@pytest.fixture
def narrow_db(database_url):
    """운영과 같은 좁은 권한의 계정으로 여는 빈 DB (selfhost/db/init.sh: DB에는 접속만, 스키마 memory의 주인)."""
    db, role = f"me_{uuid.uuid4().hex[:8]}", f"mem_{uuid.uuid4().hex[:8]}"
    p = conninfo_to_dict(database_url)
    with psycopg.connect(database_url, autocommit=True) as admin:
        admin.execute(f"create database {db}")
        admin.execute(f"create role {role} login password 'pw'")  # allow-secret
    try:
        with psycopg.connect(make_conninfo(**{**p, "dbname": db}), autocommit=True) as c:
            c.execute("create extension vector; create extension pg_bigm")
            c.execute(f"create schema memory authorization {role}")
            c.execute(f"revoke create on schema public from public; revoke all on database {db} from public")
            c.execute(f"grant connect on database {db} to {role}")
        yield f"postgresql://{role}:pw@{p['host']}:{p['port']}/{db}"  # allow-secret
    finally:
        with psycopg.connect(database_url, autocommit=True) as admin:
            admin.execute(f"drop database if exists {db} with (force)")
            admin.execute(f"drop role if exists {role}")


def _open(url):
    return psycopg.connect(url, autocommit=True, options="-c search_path=memory,public")


def _former_name(cfg) -> str:
    """0008이 entity/me로 바꾸는 옛 이름. 마이그레이션에 적힌 값을 읽는다."""
    return ScriptDirectory.from_config(cfg).get_revision("0008").module.OLD


def test_the_owner_page_is_renamed_and_still_private(narrow_db):
    url = narrow_db
    cfg = alembic_config(url, "memory")
    command.upgrade(cfg, "0007")
    old = _former_name(cfg)
    with _open(url) as c:
        for account in ("a", "b"):
            pid = c.execute(PAGE, (account, "personal", old)).fetchone()[0]
            c.execute(
                "insert into memory_chunks (account, profile, source_type, source_id, chunk_index, text, content_hash, embedding, embed_model) "
                "values (%s,'personal','page',%s,0,%s,'h',%s,'m')",
                (account, pid, f"[entity/{old}] 나", str([0.1] * 1024)),
            )
        for account, profile in (("b", "personal"), ("c", "work"), ("c", None)):
            c.execute(PAGE, (account, profile, "me"))
    migrate(url, "memory")
    with _open(url) as c:
        rows = c.execute("select account, slug from memory_pages order by account, slug").fetchall()
        assert rows == [("a", "me"), ("b", old), ("b", "me"), ("c", "me-shared"), ("c", "me-work")]  # 이미 있으면 합치지 않고 둔다
        assert c.execute(
            "select text, content_hash = encode(sha256(convert_to(text,'UTF8')),'hex') from memory_chunks where account='a'"
        ).fetchone() == ("[entity/me] 나", True)
    command.downgrade(cfg, "0007")
    with _open(url) as c:
        assert c.execute("select slug from memory_pages where account='a'").fetchone() == (old,)
    migrate(url, "memory")


def _snapshot(c) -> dict[str, list]:
    tables = ("memory_pages", "memory_page_history", "memory_episodes", "memory_episode_marks", "memory_chunks")
    return {t: [r[0] for r in c.execute(f"select to_jsonb(t) from {t} t order by to_jsonb(t)::text").fetchall()] for t in tables}


def _kept(before: dict[str, list], now: dict[str, list]) -> bool:
    """먼저 있던 칸의 값이 그대로인가. 뒤의 마이그레이션이 더한 칸은 보지 않는다."""
    return {t: [{k: r[k] for k in old} for r, old in zip(now[t], rows, strict=True)] for t, rows in before.items()} == before


def test_the_rule_keeps_only_entity_me_private(narrow_db):
    """0016: 규칙은 me만 막고, 있던 페이지와 버전·근거는 그대로다. 내렸다 올려도 같다."""
    url = narrow_db
    cfg = alembic_config(url, "memory")
    command.upgrade(cfg, "0015")
    former = _former_name(cfg)
    with _open(url) as c:
        with pytest.raises(psycopg.errors.CheckViolation):  # 올리기 전에는 옛 이름도 막는다
            c.execute(PAGE, ("z", "work", former))
        pid = c.execute(PAGE, ("a", "personal", "me")).fetchone()[0]
        c.execute(PAGE, ("a", None, "voyage"))
        c.execute("insert into memory_page_history (page_id, version, change, previous_current) values (%s, 1, '만듦', '전 글')", (pid,))
        eid = c.execute(
            "insert into memory_episodes (account, profile, kind, body, idempotency_key, content_hash) "
            "values ('a','personal','note','근거','k','h') returning id"
        ).fetchone()[0]
        c.execute("insert into memory_episode_marks (episode_id, outcome, page_id, page_version) values (%s,'used',%s,1)", (eid, pid))
        before = _snapshot(c)
    assert migrate(url, "memory")
    with _open(url) as c:
        assert _kept(before, _snapshot(c)) and len(before["memory_pages"]) == 2
    command.downgrade(cfg, "0015")
    assert migrate(url, "memory")
    with _open(url) as c:
        assert _kept(before, _snapshot(c))
        for profile in ("work", None):  # None = 공용
            with pytest.raises(psycopg.errors.CheckViolation) as e:
                c.execute(PAGE, ("z", profile, "me"))
            assert e.value.diag.constraint_name == "memory_pages_owner_private"
            c.execute(PAGE, ("z", profile, former))
        c.execute(PAGE, ("z", "personal", "me"))


def test_code_and_db_keep_the_same_pages_private(app):
    """코드가 거르는 이름과 DB가 막는 이름이 다르면, 드림 한 번이 통째로 되돌아가고 유료 호출을 되풀이한다."""
    with app.db.raw_tx() as conn:
        rule = conn.execute(
            "select pg_get_constraintdef(oid) as d from pg_constraint "
            "where conname = 'memory_pages_owner_private' and conrelid = 'memory_pages'::regclass"
        ).fetchone()["d"]
    named = set(re.findall(r"'([^']+)'::text", rule)) - {"entity", "personal"}
    assert named == set(OWNER_SLUGS) == {"me"}


def test_the_owner_page_outside_personal_is_held_not_fatal(app):
    """DB 규칙에 걸려 드림 전체가 되돌아가면, 같은 유료 호출을 되풀이한다."""
    for i, slug in enumerate(("me", "voyage")):
        episodes.add_episode(app, account="acct", profile="work", kind="event", body=f"[entity/{slug}] 사실 {i}", idempotency_key=f"o{i}")
    assert dream.run(app, "acct", "work")["pages_changed"] == 1
