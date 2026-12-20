import psycopg
import pytest

from folio_memory_server.ingest import episodes


def _ep(app, body="첫 노트 내용입니다", key="k1", profile="personal"):
    return episodes.add_episode(app, account="acct", profile=profile, kind="event", body=body, idempotency_key=key)[0]


def test_episode_append_only(app):
    eid = _ep(app)
    with pytest.raises(psycopg.errors.RaiseException):
        with app.db.raw_tx() as conn:
            conn.execute("update memory_episodes set body='x' where id=%s", (eid,))
    with pytest.raises(psycopg.errors.RaiseException):
        with app.db.raw_tx() as conn:
            conn.execute("delete from memory_episodes where id=%s", (eid,))
    with pytest.raises(psycopg.errors.RaiseException):
        with app.db.raw_tx() as conn:
            conn.execute("truncate memory_episodes cascade")


def test_redact_only_body(app):
    eid = _ep(app)
    with app.db.raw_tx() as conn:
        conn.execute("set local folio.redact='on'")
        conn.execute("update memory_episodes set body='[가림]', redacted_at=now(), redaction_reason='t' where id=%s", (eid,))
    with pytest.raises(psycopg.errors.RaiseException):
        with app.db.raw_tx() as conn:
            conn.execute("set local folio.redact='on'")
            conn.execute("update memory_episodes set body='y', repo='z', redacted_at=now() where id=%s", (eid,))


def test_purge_allows_delete(app):
    eid = _ep(app)
    with app.db.raw_tx() as conn:
        conn.execute("set local folio.purge='on'")
        assert conn.execute("delete from memory_episodes where id=%s", (eid,)).rowcount == 1


def test_key_delete_nulls_key_id(app):
    from folio_memory_server.admin.auth import create_key

    with app.db.tx() as s:
        kid, _ = create_key(s, "acct", "k")
    episodes.add_episode(app, account="acct", profile="personal", kind="event", body="키로 쓴 노트입니다", idempotency_key="kk", key_id=kid)
    with app.db.raw_tx() as conn:
        conn.execute("delete from memory_keys where id=%s", (kid,))
        assert conn.execute("select key_id from memory_episodes where idempotency_key='kk'").fetchone()["key_id"] is None


def test_profile_domain_and_r1(app):
    from sqlalchemy.exc import IntegrityError

    with pytest.raises(IntegrityError) as e:  # 서비스 코드 경로 (SQLAlchemy가 감싼 DB 오류)
        _ep(app, profile="Bad Profile")
    assert isinstance(e.value.orig, psycopg.errors.CheckViolation)
    with pytest.raises(psycopg.errors.CheckViolation):
        with app.db.raw_tx() as conn:
            conn.execute(
                "insert into memory_pages (account, profile, type, slug, title, summary, current) values ('acct','work','entity','kim-mugeon','t','s','c')"
            )
    with pytest.raises(psycopg.errors.CheckViolation):
        with app.db.raw_tx() as conn:
            conn.execute(
                "insert into memory_pages (account, profile, type, slug, title, summary, current) values ('acct',null,'entity','kim-mugeon','t','s','c')"
            )


def test_marks_exclusive(app):
    eid = _ep(app)
    with app.db.raw_tx() as conn:
        pid = conn.execute(
            "insert into memory_pages (account, profile, type, slug, title, summary, current) values ('acct','personal','work','a','t','s','c') returning id"
        ).fetchone()["id"]
        conn.execute("insert into memory_episode_marks (episode_id, outcome) values (%s,'held')", (eid,))
    with pytest.raises(psycopg.errors.RaiseException):
        with app.db.raw_tx() as conn:
            conn.execute("insert into memory_episode_marks (episode_id, outcome, page_id) values (%s,'used',%s)", (eid, pid))


def test_one_running_dream_per_profile(app):
    with app.db.raw_tx() as conn:
        conn.execute("insert into memory_runs (account, profile) values ('acct','personal')")
    with pytest.raises(psycopg.errors.UniqueViolation):
        with app.db.raw_tx() as conn:
            conn.execute("insert into memory_runs (account, profile) values ('acct','personal')")


def test_brief_limit(app):
    with pytest.raises(psycopg.errors.CheckViolation):
        with app.db.raw_tx() as conn:
            conn.execute("insert into memory_briefs (account, kind, body, version) values ('acct','USER',%s,1)", ("가" * 4001,))


def test_idempotent_episode(app):
    a = episodes.add_episode(app, account="acct", profile="personal", kind="event", body="같은 내용", idempotency_key="same")
    b = episodes.add_episode(app, account="acct", profile="personal", kind="event", body="같은 내용", idempotency_key="same")
    assert a[1] is True and b == (a[0], False)
    with app.db.raw_tx() as conn:
        assert conn.execute("select count(*) as n from memory_chunks").fetchone()["n"] == 1
