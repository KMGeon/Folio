import json

from folio_memory_server.ingest import episodes
from folio_memory_server.pages import cards, dream
from folio_memory_server.privacy import service as redact
from folio_memory_server.search import reindex as reindex_mod
from folio_memory_server.worker import queue as jobs
from folio_memory_server.worker import runner as worker


def page(app, slug, current="본문", profile="personal", type="work"):
    with app.db.raw_tx() as conn:
        pid = conn.execute(
            """insert into memory_pages (account, profile, type, slug, title, summary, current)
                              values ('acct', %s, %s, %s, %s, 's', %s) returning id""",
            (profile, type, slug, slug, current),
        ).fetchone()["id"]
    reindex_mod.reindex(app, "acct")
    return pid


def card(app, kind, payload, base=None, profile="personal"):
    with app.db.raw_tx() as conn:
        return str(
            conn.execute(
                """insert into memory_cards (account, profile, kind, title, reason, payload, base_version)
                                   values ('acct', %s, %s, 't', 'r', %s, %s) returning id""",
                (profile, kind, json.dumps(payload), base),
            ).fetchone()["id"]
        )


def page_chunk_count(app, pid):
    with app.db.raw_tx() as conn:
        return conn.execute("select count(*) as n from memory_chunks where source_type='page' and source_id=%s", (pid,)).fetchone()["n"]


def test_merge_card(app):
    a, b = page(app, "a-one", "A 내용"), page(app, "b-two", "B 내용")
    cid = card(
        app,
        "page_merge",
        {"source": {"type": "work", "slug": "a-one"}, "target": {"type": "work", "slug": "b-two"}, "merged_current": "A 내용\nB 내용"},
        base=1,
    )
    assert cards.decide(app, "acct", cid, True)["status"] == "applied"
    with app.db.raw_tx() as conn:
        src = conn.execute("select * from memory_pages where id=%s", (a,)).fetchone()
        tgt = conn.execute("select * from memory_pages where id=%s", (b,)).fetchone()
    assert src["status"] == "merged" and src["merged_into"] == b and page_chunk_count(app, a) == 0
    assert tgt["version"] == 2 and "A 내용" in tgt["current"]
    assert reindex_mod.reindex(app, "acct")["pages"] == 1  # 재색인도 merged 제외


def test_stale_card(app):
    page(app, "a-one")
    cid = card(app, "page_edit", {"page": {"type": "work", "slug": "a-one"}, "new_slug": "a-renamed"}, base=1)
    with app.db.raw_tx() as conn:
        conn.execute("update memory_pages set version=2")
    assert cards.decide(app, "acct", cid, True)["status"] == "stale"


def test_split_card(app):
    src = page(app, "big-page", "x" * 100)
    cid = card(
        app,
        "page_split",
        {
            "page": {"type": "work", "slug": "big-page"},
            "new_pages": [
                {"type": "work", "slug": "big-part1", "title": "p1", "summary": "s", "current": "1부"},
                {"type": "work", "slug": "big-part2", "title": "p2", "summary": "s", "current": "2부"},
            ],
            "hub_current": "허브: part1, part2",
        },
        base=1,
    )
    r = cards.decide(app, "acct", cid, True)
    assert r["status"] == "applied" and len(r["new_pages"]) == 2
    with app.db.raw_tx() as conn:
        assert conn.execute("select current, version from memory_pages where id=%s", (src,)).fetchone() == {
            "current": "허브: part1, part2",
            "version": 2,
        }


def test_promote_rules(app):
    page(app, "kim-mugeon", "개인정보", type="entity")
    cid = card(app, "promote_shared", {"page": {"type": "entity", "slug": "kim-mugeon"}})
    try:
        cards.decide(app, "acct", cid, True)
        raise AssertionError("R1")
    except cards.CardError:
        pass
    page(app, "oracle-ssh", "ssh oracle", type="playbook")
    page(app, "oracle-ssh", "공용 ssh", type="playbook", profile=None)
    cid = card(app, "promote_shared", {"page": {"type": "playbook", "slug": "oracle-ssh"}}, base=1)
    assert cards.decide(app, "acct", cid, True) == {"status": "stale", "replaced_by": "page_merge"}
    page(app, "voyage", "voyage 임베딩", type="entity")
    cid = card(app, "promote_shared", {"page": {"type": "entity", "slug": "voyage"}}, base=1)
    r = cards.decide(app, "acct", cid, True)
    with app.db.raw_tx() as conn:
        shared = conn.execute("select profile from memory_pages where id=%s", (r["shared_page"],)).fetchone()
    assert r["status"] == "applied" and shared["profile"] is None


def test_brief_card_only_personal(app):
    class Out:
        pass

    from folio_memory_server.providers.llm.schemas import CardProposal, DreamOutput

    episodes.add_episode(app, account="acct", profile="work", kind="event", body="일회성 업무 기록", idempotency_key="w1")
    orig = app.llm.dream
    app.llm.dream = lambda *a: (
        DreamOutput(
            writes=[],
            already_known=[],
            kept=[1],
            held=[],
            summary="",
            cards=[CardProposal(kind="brief_edit", title="t", reason="r", payload_json='{"kind":"USER","body":"x"}')],
        ),
        None,
    )
    try:
        r = dream.run(app, "acct", "work")
    finally:
        app.llm.dream = orig
    assert r["cards"] == 0


def test_redact_reaches_pages(app):
    eid = episodes.add_episode(
        app, account="acct", profile="personal", kind="event", body="[work/db-conn] DB 비번은 hunter2 이다", idempotency_key="r1"
    )[0]
    dream.run(app, "acct", "personal")
    episodes.add_episode(app, account="acct", profile="personal", kind="event", body="[work/db-conn] DB 포트는 5432", idempotency_key="r2")
    dream.run(app, "acct", "personal")
    redact.redact_episode(app, "acct", eid, ["hunter2"], "secret")
    with app.db.raw_tx() as conn:
        assert "hunter2" not in conn.execute("select body from memory_episodes where id=%s", (eid,)).fetchone()["body"]
        assert conn.execute("select count(*) as n from memory_chunks where text like '%%hunter2%%'").fetchone()["n"] == 0
        assert conn.execute("select count(*) as n from memory_pages where current like '%%hunter2%%'").fetchone()["n"] == 0
        assert conn.execute("select count(*) as n from memory_page_history where previous_current like '%%hunter2%%'").fetchone()["n"] == 0


def test_purge(app):
    episodes.add_episode(app, account="acct", profile="hermes-x", kind="event", body="[work/h] 헤르메스 기록", idempotency_key="h1")
    dream.run(app, "acct", "hermes-x")
    r = redact.purge_profile(app, "acct", "hermes-x")
    assert r["episodes"] == 1 and r["pages"] == 1


def test_worker_retry_and_busy(app):
    with app.db.tx() as s:
        jobs.enqueue(s, "acct", "extract", {"session_id": "nope"}, "d1")
        jobs.enqueue(s, "acct", "extract", {"session_id": "nope"}, "d1")  # 중복 무시
    with app.db.raw_tx() as conn:
        conn.execute("insert into memory_jobs (account, kind, payload) values ('acct','bogus_kind_fail','{}')") if False else None
        assert conn.execute("select count(*) as n from memory_jobs").fetchone()["n"] == 1
    assert worker.drain(app)[0]["result"]["notes"] == 0
    # 실패하면 늦춰 다시
    with app.db.raw_tx() as conn:
        conn.execute("insert into memory_jobs (account, kind, payload) values ('acct','dream','{\"profile\": \"personal\"}')")
    orig = dream.run
    dream.run = lambda *a: (_ for _ in ()).throw(RuntimeError("boom"))
    try:
        r = worker.tick(app)
    finally:
        dream.run = orig
    assert r["error"] == "boom"
    with app.db.raw_tx() as conn:
        j = conn.execute("select status, attempts, run_after > now() as later from memory_jobs where kind='dream'").fetchone()
    assert j == {"status": "queued", "attempts": 1, "later": True}
    # 같은 프로필 드림이 도는 중이면 Busy → 1분 뒤 다시 (시도 횟수 안 깎음)
    with app.db.raw_tx() as conn:
        conn.execute("update memory_jobs set run_after=now() where kind='dream'")
        conn.execute("insert into memory_runs (account, profile) values ('acct','personal')")
    episodes.add_episode(app, account="acct", profile="personal", kind="event", body="busy 시험", idempotency_key="b1")
    r = worker.tick(app)
    assert r["busy"]
    with app.db.raw_tx() as conn:
        assert conn.execute("select status, attempts from memory_jobs where kind='dream'").fetchone() == {"status": "queued", "attempts": 1}


def test_recover_stale(app):
    with app.db.raw_tx() as conn:
        conn.execute(
            "insert into memory_jobs (account, kind, status, locked_at) values ('acct','reindex','running', now() - interval '1 hour')"
        )
    assert worker.recover_stale(app) == 1
