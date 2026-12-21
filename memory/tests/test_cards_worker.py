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


# ── 자동 반영 (mem0처럼 승인 없이) · 고정 페이지 ──


def _dream_with(app, profile, out_cards, writes=(), kept=(1,)):
    from folio_memory_server.providers.llm.schemas import DreamOutput

    orig = app.llm.dream
    app.llm.dream = lambda *a: (
        DreamOutput(writes=list(writes), already_known=[], kept=list(kept), held=[], summary="", cards=out_cards),
        None,
    )
    try:
        return dream.run(app, "acct", profile)
    finally:
        app.llm.dream = orig


def _card_status(app):
    with app.db.raw_tx() as conn:
        return {r["kind"]: r["status"] for r in conn.execute("select kind, status from memory_cards").fetchall()}


def test_dream_cards_auto_applied(app):
    from folio_memory_server.providers.llm.schemas import CardProposal

    a, b = page(app, "a-one", "A 내용"), page(app, "b-two", "B 내용")
    eid = episodes.add_episode(app, account="acct", profile="personal", kind="event", body="일회성 기록", idempotency_key="m1")[0]
    merge = {"source": {"type": "work", "slug": "a-one"}, "target": {"type": "work", "slug": "b-two"}, "merged_current": "A 내용\nB 내용"}
    r = _dream_with(app, "personal", [CardProposal(kind="page_merge", title="t", reason="r", payload_json=json.dumps(merge))], kept=(eid,))
    assert r["cards"] == 1 and r["auto_applied"] == {"applied": 1}
    with app.db.raw_tx() as conn:
        assert conn.execute("select status from memory_pages where id=%s", (a,)).fetchone()["status"] == "merged"
        assert "A 내용" in conn.execute("select current from memory_pages where id=%s", (b,)).fetchone()["current"]


def test_bad_card_dropped_and_old_bad_card_closed(app):
    from folio_memory_server.providers.llm.schemas import CardProposal

    page(app, "a-one")
    old = card(app, "page_merge", {"from": "a-one", "into": "b-two"})  # 예전 드림이 만든 모양 틀린 카드
    eid = episodes.add_episode(app, account="acct", profile="personal", kind="event", body="일회성 기록", idempotency_key="m2")[0]
    r = _dream_with(app, "personal", [CardProposal(kind="page_edit", title="t", reason="r", payload_json='{"slug":"a-one"}')], kept=(eid,))
    assert r["cards"] == 0  # 새 카드는 모양이 틀려 버림
    assert r["auto_applied"] == {"invalid": 1}
    with app.db.raw_tx() as conn:
        assert conn.execute("select status from memory_cards where id=%s", (old,)).fetchone()["status"] == "invalid"


def test_pinned_page_untouched(app):
    import pytest

    from folio_memory_server.providers.llm.schemas import CardProposal, PageWrite

    pid = page(app, "a-one", "고정 본문")
    with app.db.raw_tx() as conn:
        conn.execute("update memory_pages set pinned=true where id=%s", (pid,))
    eid = episodes.add_episode(app, account="acct", profile="personal", kind="event", body="새 사실", idempotency_key="p1")[0]
    w = PageWrite(type="work", slug="a-one", title="a", summary="s", current="바뀐 본문", change="x", episode_ids=[eid])
    edit = {"page": {"type": "work", "slug": "a-one"}, "new_slug": "a-renamed"}
    r = _dream_with(
        app, "personal", [CardProposal(kind="page_edit", title="t", reason="r", payload_json=json.dumps(edit))], writes=[w], kept=()
    )
    assert r["pages_changed"] == 0 and r["cards"] == 0 and r["kept"] == 1
    with app.db.raw_tx() as conn:
        row = conn.execute("select slug, current, version from memory_pages where id=%s", (pid,)).fetchone()
    assert (row["slug"], row["current"], row["version"]) == ("a-one", "고정 본문", 1)
    cid = card(app, "page_edit", edit, base=1)  # 손으로 승인해도 고정이면 거부
    with pytest.raises(cards.CardError, match="pinned"):
        cards.decide(app, "acct", cid, True)


def test_auto_apply_off(app, monkeypatch):
    from folio_memory_server.providers.llm.schemas import CardProposal

    page(app, "a-one")
    monkeypatch.setattr(app, "settings", app.settings.model_copy(update={"dream_auto_apply": False}))
    eid = episodes.add_episode(app, account="acct", profile="personal", kind="event", body="일회성 기록", idempotency_key="o1")[0]
    edit = {"page": {"type": "work", "slug": "a-one"}, "title": "새 제목"}
    r = _dream_with(app, "personal", [CardProposal(kind="page_edit", title="t", reason="r", payload_json=json.dumps(edit))], kept=(eid,))
    assert r["auto_applied"] == {} and _card_status(app) == {"page_edit": "pending"}


def test_card_on_page_written_same_dream_dropped(app):
    """같은 드림이 B에 새 사실을 쓰면, 쓰기 전 B를 보고 만든 합치기 카드는 버린다 (새 사실을 덮어쓰지 않게)."""
    from folio_memory_server.providers.llm.schemas import CardProposal, PageWrite

    page(app, "a-one", "A 내용")
    b = page(app, "b-two", "B 내용")
    eid = episodes.add_episode(app, account="acct", profile="personal", kind="event", body="B 새 사실", idempotency_key="w2")[0]
    w = PageWrite(type="work", slug="b-two", title="b", summary="s", current="B 내용\nB 새 사실", change="추가", episode_ids=[eid])
    merge = {"source": {"type": "work", "slug": "a-one"}, "target": {"type": "work", "slug": "b-two"}, "merged_current": "A 내용\nB 내용"}
    r = _dream_with(
        app, "personal", [CardProposal(kind="page_merge", title="t", reason="r", payload_json=json.dumps(merge))], writes=[w], kept=()
    )
    assert r["cards"] == 0
    with app.db.raw_tx() as conn:
        assert "B 새 사실" in conn.execute("select current from memory_pages where id=%s", (b,)).fetchone()["current"]


def test_merge_stale_when_target_moved_and_shared_merge_from_model_dropped(app):
    from folio_memory_server.providers.llm.schemas import CardProposal

    page(app, "a-one", "A 내용")
    page(app, "b-two", "B 내용")
    merge = {
        "source": {"type": "work", "slug": "a-one"},
        "target": {"type": "work", "slug": "b-two"},
        "merged_current": "A\nB",
        "target_version": 1,
    }
    cid = card(app, "page_merge", merge, base=1)
    with app.db.raw_tx() as conn:
        conn.execute("update memory_pages set version=2 where slug='b-two'")
    assert cards.decide(app, "acct", cid, True)["status"] == "stale"

    eid = episodes.add_episode(app, account="acct", profile="personal", kind="event", body="일회성", idempotency_key="s1")[0]
    shared = {**merge, "target_profile": "shared"}
    shared.pop("target_version")
    r = _dream_with(app, "personal", [CardProposal(kind="page_merge", title="t", reason="r", payload_json=json.dumps(shared))], kept=(eid,))
    assert r["cards"] == 0


def test_pinned_shared_target_refused(app):
    import pytest

    page(app, "a-one", "A 내용")
    sid = page(app, "a-one", "공용 본문", profile=None)
    with app.db.raw_tx() as conn:
        conn.execute("update memory_pages set pinned=true where id=%s", (sid,))
    merge = {
        "source": {"type": "work", "slug": "a-one"},
        "target": {"type": "work", "slug": "a-one"},
        "target_profile": "shared",
        "merged_current": "x",
    }
    cid = card(app, "page_merge", merge, base=1)
    with pytest.raises(cards.CardError, match="pinned"):
        cards.decide(app, "acct", cid, True)


def test_mark_only_closes_pending(app):
    page(app, "a-one")
    cid = card(app, "page_edit", {"page": {"type": "work", "slug": "a-one"}, "title": "새"}, base=1)
    assert cards.decide(app, "acct", cid, True)["status"] == "applied"
    with app.db.tx() as s:
        assert cards.mark(s, cid, "invalid") is False
    assert _card_status(app) == {"page_edit": "applied"}
