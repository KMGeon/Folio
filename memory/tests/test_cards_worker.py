import json

import pytest

from folio_memory_server.ingest import episodes
from folio_memory_server.pages import cards, dream
from folio_memory_server.privacy import service as redact
from folio_memory_server.providers.base import OutputTruncated, Usage
from folio_memory_server.providers.llm.schemas import CardProposal, DreamOutput, LineEdit, PageWrite, UsedRef
from folio_memory_server.search import reindex as reindex_mod
from folio_memory_server.search import service as search
from folio_memory_server.shared import queue as jobs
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
    page(app, "me", "개인정보", type="entity")
    cid = card(app, "promote_shared", {"page": {"type": "entity", "slug": "me"}})
    try:
        cards.decide(app, "acct", cid, True)
        raise AssertionError("본인 페이지가 공용으로 올라갔다")
    except cards.CardError:
        pass
    page(app, "server-ssh", "ssh main", type="playbook")
    page(app, "server-ssh", "공용 ssh", type="playbook", profile=None)
    cid = card(app, "promote_shared", {"page": {"type": "playbook", "slug": "server-ssh"}}, base=1)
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
    app.llm.dream = lambda *a, **k: (
        DreamOutput(
            writes=[],
            already_known=[],
            kept=[1],
            held=[],
            summary="",
            cards=[CardProposal(kind="brief_edit", title="t", reason="r", payload_json='{"scope":"shared","body":"x"}')],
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
    episodes.add_episode(app, account="acct", profile="bot-x", kind="event", body="[work/h] 봇 기록", idempotency_key="h1")
    dream.run(app, "acct", "bot-x")
    r = redact.purge_profile(app, "acct", "bot-x")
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


# ── 자동 반영 (승인 없이) · 고정 페이지 ──


def _dream_with(app, profile, out_cards, writes=(), kept=(1,)):
    from folio_memory_server.providers.llm.schemas import DreamOutput

    orig = app.llm.dream
    app.llm.dream = lambda *a, **k: (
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
    merge = {"source": {"type": "work", "slug": "a-one"}, "target": {"type": "work", "slug": "b-two"}}  # 본문은 서버가 옮긴다
    r = _dream_with(app, "personal", [CardProposal(kind="page_merge", title="t", reason="r", payload_json=json.dumps(merge))], kept=(eid,))
    assert r["cards"] == 1 and r["auto_applied"] == {"applied": 1}
    with app.db.raw_tx() as conn:
        assert conn.execute("select status from memory_pages where id=%s", (a,)).fetchone()["status"] == "merged"
        assert conn.execute("select current from memory_pages where id=%s", (b,)).fetchone()["current"] == "B 내용\nA 내용"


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
    w = PageWrite(
        type="work",
        slug="a-one",
        title="a",
        summary="s",
        edits=[LineEdit(op="replace", old="고정 본문", new="바뀐 본문")],
        change="x",
        episode_ids=[eid],
    )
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
    w = PageWrite(
        type="work", slug="b-two", title="b", summary="s", edits=[LineEdit(op="add", new="B 새 사실")], change="추가", episode_ids=[eid]
    )
    merge = {"source": {"type": "work", "slug": "a-one"}, "target": {"type": "work", "slug": "b-two"}}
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


def _notes(app, n, key, origin="user"):
    return [
        episodes.add_episode(
            app, account="acct", profile="personal", kind="note", body=f"일회성 기록 {i}", idempotency_key=f"{key}{i}", origin=origin
        )[0]
        for i in range(n)
    ]


def _seen(app, agent, account="acct"):
    from folio_memory_server.pages import briefs

    with app.db.tx() as s:
        briefs.seen(s, account, agent)


def test_agent_scope_brief_card_applied_without_human(app):
    """에이전트 칸 브리프 카드는 바로 반영한다. 공용 칸은 드림이 카드로 고치지 못한다 (test_profile_lines.py)."""
    _seen(app, "home-server")
    ids = _notes(app, 5, "ba")
    r = _dream_with(
        app, "personal", [_brief_card("home-server", "- 집 서버는 24시간 켜 둔다", ids), _brief_card("shared", "- 호칭", ids)], kept=ids
    )
    assert r["cards"] == 1 and r["auto_applied"] == {"applied": 1}
    with app.db.raw_tx() as conn:
        rows = conn.execute("select payload->>'scope' as scope, status from memory_cards order by created_at").fetchall()
        briefs = conn.execute("select scope, body from memory_briefs").fetchall()
    assert {r["scope"]: r["status"] for r in rows} == {"home-server": "applied"}
    assert [(b["scope"], b["body"]) for b in briefs] == [("home-server", "- 집 서버는 24시간 켜 둔다")]


def _brief_card(scope, body, ids):
    from folio_memory_server.providers.llm.schemas import CardProposal

    payload = {"scope": scope, "body": body, "evidence_episode_ids": ids}
    return CardProposal(kind="brief_edit", title="t", reason="r", payload_json=json.dumps(payload))


def test_old_shared_card_waits_for_human(app):
    """예전에 쌓인 공용 칸 카드는 드림이 반영하지 않고 사람을 기다린다. 나머지 카드는 그대로 자동."""
    page(app, "a-one")
    old = card(app, "brief_edit", {"scope": "shared", "body": "- 호칭은 사용자님"}, base=0)
    ids = _notes(app, 1, "bw")
    edit = CardProposal(
        kind="page_edit", title="t", reason="r", payload_json=json.dumps({"page": {"type": "work", "slug": "a-one"}, "title": "새 제목"})
    )
    r = _dream_with(app, "personal", [edit], kept=ids)
    assert r["cards"] == 1 and r["auto_applied"] == {"applied": 1}
    assert _card_status(app) == {"brief_edit": "pending", "page_edit": "applied"}
    with app.db.raw_tx() as conn:
        assert conn.execute("select count(*) as n from memory_briefs").fetchone()["n"] == 0
    assert cards.decide(app, "acct", old, True)["status"] == "applied"  # 사람이 승인하면 반영


def test_brief_card_needs_five_real_notes(app):
    """근거가 4개뿐이거나 없는 id로 채운 브리프 카드는 버린다."""
    _seen(app, "home-server")
    ids = _notes(app, 4, "bf")
    r = _dream_with(app, "personal", [_brief_card("home-server", "x", ids + [999901, 999902])], kept=ids)
    assert r["cards"] == 0 and _card_status(app) == {}


@pytest.mark.parametrize("origin, made", [("user", 1), ("inferred", 1), (None, 1), ("automation", 0)])
def test_agent_brief_does_not_count_automation(app, origin, made):
    """자동 지시는 에이전트 칸에서도 근거가 아니다."""
    _seen(app, "home-server")
    ids = _notes(app, 5, "bo", origin)
    r = _dream_with(app, "personal", [_brief_card("home-server", "x", ids)], kept=ids)
    assert r["cards"] == made


def test_brief_card_from_work_profile_dropped(app):
    _seen(app, "home-server")
    ids = _notes(app, 5, "bp")
    eid = episodes.add_episode(app, account="acct", profile="work", kind="event", body="일회성 업무", idempotency_key="bpw")[0]
    r = _dream_with(app, "work", [_brief_card("home-server", "x", ids)], kept=(eid,))
    assert r["cards"] == 0


def test_brief_card_stale_after_manual_edit(app):
    """카드를 만든 뒤 사람이 브리프를 고쳤으면 승인해도 덮어쓰지 않는다."""
    cid = card(app, "brief_edit", {"scope": "shared", "body": "드림 본문"}, base=0)
    manual = card(app, "brief_edit", {"scope": "shared", "body": "사람 본문"})
    assert cards.decide(app, "acct", manual, True)["status"] == "applied"
    assert cards.decide(app, "acct", cid, True)["status"] == "stale"
    with app.db.raw_tx() as conn:
        assert conn.execute("select body from memory_briefs order by version desc limit 1").fetchone()["body"] == "사람 본문"


def test_dream_sees_briefs_only_in_personal(app):
    """드림은 지금 브리프와 페이지 근거 노트 id를 보고 카드를 쓴다 (안 보면 기존 문장을 지운다). work 드림은 브리프를 안 받는다."""
    manual = card(app, "brief_edit", {"scope": "shared", "body": "기존 지침"})
    cards.decide(app, "acct", manual, True)
    _seen(app, "laptop")
    episodes.add_episode(app, account="acct", profile="personal", kind="event", body="[work/a-b] 사실 하나 입니다", idempotency_key="sb1")
    dream.run(app, "acct", "personal")  # 페이지 a-b에 노트가 쓰인다
    episodes.add_episode(app, account="acct", profile="personal", kind="event", body="[work/a-b] 사실 둘 입니다", idempotency_key="sb2")
    episodes.add_episode(app, account="acct", profile="work", kind="event", body="[work/w-x] 업무 사실 입니다", idempotency_key="sb3")
    seen = {}
    orig = app.llm.dream

    def spy(profile, eps, pages, today, briefs=None, profile_lines=None):
        seen[profile] = (briefs, {p["slug"]: p.get("evidence") for p in pages})
        return orig(profile, eps, pages, today, briefs=briefs)

    app.llm.dream = spy
    try:
        dream.run(app, "acct", "personal")
        dream.run(app, "acct", "work")
    finally:
        app.llm.dream = orig
    briefs, evidence = seen["personal"]
    assert briefs == {"shared": "기존 지침", "laptop": ""}  # 브리프를 받아 간 에이전트 칸
    assert evidence["a-b"] and all(isinstance(i, int) for i in evidence["a-b"])
    assert seen["work"][0] is None


def test_brief_card_unknown_scope_dropped_and_agent_scope_kept(app):
    """드림은 알려진 에이전트 칸에만 브리프 카드를 낸다."""
    ids = _notes(app, 5, "bu")
    _seen(app, "claude-code")
    r = _dream_with(app, "personal", [_brief_card("no-such-agent", "x", ids), _brief_card("claude-code", "- context7", ids)], kept=ids)
    assert r["cards"] == 1
    with app.db.raw_tx() as conn:
        assert conn.execute("select payload->>'scope' as s from memory_cards").fetchone()["s"] == "claude-code"


def test_dream_gets_only_briefs_someone_reads(app, client, admin_h, make_key, monkeypatch):
    """본문이 있어도 30일 안에 아무도 받아 가지 않은 칸은 드림에게 주지 않고, 그 칸의 카드도 버린다. 화면에는 다 보인다."""
    for scope in ("laptop", "home-server", "research-bot"):
        assert cards.decide(app, "acct", card(app, "brief_edit", {"scope": scope, "body": f"{scope} 지침"}), True)["status"] == "applied"
    _seen(app, "laptop")
    _seen(app, "home-server")
    _seen(app, "other-laptop", account="acct2")  # 다른 계정이 받아 간 이름은 섞이지 않는다
    make_key(agent="research-bot")  # 키에 이름만 적혀 있고 받아 간 적은 없다
    with app.db.raw_tx() as conn:
        conn.execute("update memory_brief_agents set last_seen = now() - interval '29 days' where agent = 'laptop'")
        conn.execute("update memory_brief_agents set last_seen = now() - interval '31 days' where agent = 'home-server'")
    ids = _notes(app, 5, "rd")
    given = []
    orig = dream._ask
    monkeypatch.setattr(dream, "_ask", lambda *a: given.append(a[7]) or orig(*a))
    out = [_brief_card(s, f"{s} 새 지침", ids) for s in ("laptop", "home-server", "research-bot")]
    r = _dream_with(app, "personal", out, kept=ids)
    assert given == [{"shared": "", "laptop": "laptop 지침"}]
    assert r["cards"] == 1 and r["auto_applied"] == {"applied": 1}
    shown = {s["scope"]: s["body"] for s in client.get("/api/memory/briefs", headers=admin_h).json()["scopes"]}
    assert shown == {"shared": "", "laptop": "laptop 새 지침", "home-server": "home-server 지침", "research-bot": "research-bot 지침"}


def test_dream_gets_the_brief_a_nameless_token_reads(app, client, make_key, monkeypatch):
    """이름을 밝히지 않은 요청이 ?agent=로 받아 간 칸은 본문이 있으면 드림이 고친다. 이름을 밝힌 요청이 읽은 남의 칸은 받아 간 것이 아니다."""
    for scope in ("claude-code", "home-server"):
        assert cards.decide(app, "acct", card(app, "brief_edit", {"scope": scope, "body": f"{scope} 지침"}), True)["status"] == "applied"
    nameless, laptop = make_key(inject_briefs=True), make_key(inject_briefs=True, agent="laptop")
    read = lambda who, h: client.get(f"/api/memory/brief?agent={who}", headers=h).json()["agent_body"]  # noqa: E731
    assert read("claude-code", nameless) == "claude-code 지침"
    assert read("research-bot", nameless) == ""  # 본문이 없는 칸은 적지 않는다
    assert read("home-server", laptop) == "home-server 지침"
    ids = _notes(app, 5, "nt")
    given = []
    orig = dream._ask
    monkeypatch.setattr(dream, "_ask", lambda *a: given.append(a[7]) or orig(*a))
    _dream_with(app, "personal", [_brief_card("claude-code", "새 지침", ids)], kept=ids)
    assert given == [{"shared": "", "claude-code": "claude-code 지침", "laptop": ""}]
    assert read("claude-code", nameless) == "새 지침"
    listed = client.get("/api/memory/briefs", headers=nameless).json()["scopes"]
    assert [s["scope"] for s in listed] == ["shared", "claude-code", "home-server", "laptop"]


# ── 본문을 보지 못한 페이지: 드림은 한 번에 15장까지만 본문을 보여 준다 ──


def _note(app, body, key):
    return episodes.add_episode(app, account="acct", profile="personal", kind="event", body=body, idempotency_key=key)[0]


def _twenty_pages(app):
    """페이지 20장(p0 ~ p19, 본문 한 줄씩). 드림이 한 번에 본문을 다 보여 줄 수 없는 수다."""
    with app.db.raw_tx() as conn:
        for i in range(20):
            conn.execute(
                """insert into memory_pages (account, profile, type, slug, title, summary, current)
                                  values ('acct', 'personal', 'work', %s, %s, %s, %s)""",
                (f"p{i}", f"p{i}", f"원래사실{i}", f"- 원래사실{i} 값은 {i * 111}"),
            )
    reindex_mod.reindex(app, "acct")
    return {f"p{i}": f"- 원래사실{i} 값은 {i * 111}" for i in range(20)}


def _bodies(app):
    with app.db.raw_tx() as conn:
        return {r["slug"]: r["current"] for r in conn.execute("select slug, current from memory_pages").fetchall()}


def _marks(app, eid):
    with app.db.raw_tx() as conn:
        return [r["outcome"] for r in conn.execute("select outcome from memory_episode_marks where episode_id=%s", (eid,)).fetchall()]


def _add_line(slug, line, ids, title="t"):
    """있는 페이지에 한 줄을 더하는 쓰기 (모델은 고칠 곳만 낸다)."""
    return PageWrite(type="work", slug=slug, title=title, summary="s", edits=[LineEdit(op="add", new=line)], change="추가", episode_ids=ids)


def _answer(**kw):
    return DreamOutput(**{"writes": [], "already_known": [], "kept": [], "held": [], "cards": [], "summary": "", **kw})


def test_dream_over_many_pages_keeps_every_original_line(app, monkeypatch):
    """페이지 20장에 페이지마다 새 노트 1개. 본문을 다 보여 줄 수 없으니 여러 번에 나눠 정리하고, 어느 페이지도 원래 줄을 잃지 않는다."""
    before = _twenty_pages(app)
    for i in range(20):
        _note(app, f"[work/p{i}] 추가사실{i} 값은 {i * 7}", f"new{i}")
    real, shown = app.llm.dream, []

    def watching(profile, eps, pages, today, briefs=None, profile_lines=None):  # 가짜 모델은 그대로 두고, 본문이 몇 장 보였는지만 적는다
        shown.append(sum(1 for p in pages if p["full"]))
        return real(profile, eps, pages, today, briefs=briefs)

    monkeypatch.setattr(app.llm, "dream", watching)
    first = dream.run(app, "acct", "personal")
    assert [slug for slug, body in _bodies(app).items() if before[slug] not in body] == []  # 원래 줄을 잃은 페이지
    assert 0 < first["notes_read"] < 20  # 가까운 페이지를 본문으로 다 보여 줄 수 있는 노트만 읽었다
    worker.drain(app)  # 안 읽은 노트가 남아 이어 걸린 드림을 끝까지 돌린다
    after = _bodies(app)
    for i in range(20):
        old, new = after[f"p{i}"].split("\n")
        assert old == before[f"p{i}"] and new.startswith(f"- 추가사실{i} 값은 {i * 7} (")
    assert max(shown) <= 15
    with app.db.raw_tx() as conn:
        assert conn.execute("select count(*) as n from memory_episode_marks where outcome='used'").fetchone()["n"] == 20


def test_write_to_a_page_shown_as_summary_only_is_dropped(app, monkeypatch):
    """요약만 본 페이지를 고치려는 쓰기는 반영하지 않는다 (보지 못한 본문을 고칠 수는 없다). 다시 물어도 같으면 노트를 보류한다."""
    before = _twenty_pages(app)
    eid = _note(app, "완전히 다른 새 사실 하나", "n1")

    def model(profile, eps, pages, today, briefs=None, profile_lines=None):  # 부를 때마다 본문이 안 보인 페이지를 골라 새 줄만 쓴다
        blind = next(p for p in pages if not p["full"])
        return _answer(writes=[_add_line(blind["slug"], "- 새 사실만", [eid])]), None

    monkeypatch.setattr(app.llm, "dream", model)
    r = dream.run(app, "acct", "personal")
    assert (r["pages_changed"], r["used"], r["held"]) == (0, 0, 1)
    assert _bodies(app) == before and _marks(app, eid) == ["held"]


def test_note_for_a_summary_only_page_is_asked_again_with_the_body(app, monkeypatch):
    """요약만 본 페이지에 쓰려던 노트는 그 페이지를 본문으로 보여 주며 한 번 더 묻고, 그 답이 기존 줄을 살렸으면 반영한다."""
    before = _twenty_pages(app)
    eid = _note(app, "완전히 다른 새 사실 하나", "n1")
    asks = []  # 호출마다 (읽은 노트, 본문이 보인 페이지)

    def model(profile, eps, pages, today, briefs=None, profile_lines=None):
        full = {p["slug"]: p["current"] for p in pages if p["full"]}
        asks.append(([e["id"] for e in eps], full))
        # 첫 답: 요약만 본 페이지에 새 줄을 쓰려 한다. 둘째 답: 이제 보이는 본문에 새 줄을 더한다
        slug = next(p["slug"] for p in pages if not p["full"]) if len(asks) == 1 else next(iter(full))
        return _answer(writes=[_add_line(slug, "- 새 사실 하나", [eid], title=slug)]), None

    monkeypatch.setattr(app.llm, "dream", model)
    r = dream.run(app, "acct", "personal")
    (_, first), (again, second) = asks
    (target,) = second  # 둘째 호출은 그 노트만, 첫 답이 가리킨 페이지 한 장만 본문으로
    assert again == [eid] and target not in first and second == {target: before[target]}
    assert _bodies(app) == {**before, target: before[target] + "\n- 새 사실 하나"}
    assert (r["pages_changed"], r["used"], r["held"]) == (1, 1, 0) and _marks(app, eid) == ["used"]


def test_model_can_ask_for_the_body_of_a_page_it_cannot_see(app, monkeypatch):
    """알맞은 페이지의 본문이 안 보이면 모델은 그 페이지를 가리키기만 한다(need_body). 서버가 본문을 보여 주며 한 번 더 묻고, 그 답을 반영한다."""
    before = _twenty_pages(app)
    eid, lost = _note(app, "완전히 다른 새 사실 하나", "ask1"), _note(app, "없는 페이지를 가리킨 노트", "ask2")
    asked = []

    def model(profile, eps, pages, today, briefs=None, profile_lines=None):
        asked.append({p["slug"] for p in pages if p["full"]})
        blind = next((p for p in pages if not p["full"]), None)
        if len(asked) == 1 and blind:  # 처음에는 본문이 안 보이는 p19를 가리킨다. 없는 페이지를 가리킨 노트는 받지 않는다
            refs = [UsedRef(episode_id=eid, type="work", slug="p19"), UsedRef(episode_id=lost, type="work", slug="nowhere")]
            return _answer(need_body=refs), None
        return _answer(writes=[_add_line("p19", "- 새 사실", [eid], title="p19")]), None

    monkeypatch.setattr(app.llm, "dream", model)
    monkeypatch.setattr(dream, "_near_pages", lambda *a: {})  # 어느 페이지도 가깝지 않다 → 처음에는 모든 본문이 안 보인다
    r = dream.run(app, "acct", "personal")
    assert "p19" not in asked[0] and asked[1] == {"p19"}
    assert (r["pages_changed"], r["used"], r["held"]) == (1, 1, 1)
    assert _bodies(app)["p19"] == before["p19"] + "\n- 새 사실" and _marks(app, eid) == ["used"]
    assert _held_rows(app)[lost][:2] == (1, "missed")


def test_page_keeps_its_place_in_the_dream_list_until_its_line_changes(app, monkeypatch):
    """드림이 받는 페이지 목록은 줄(제목·요약)이 바뀐 지 오래된 것부터다.

    본문만 고친 페이지는 제자리고, 줄이 바뀐 페이지와 새 페이지만 맨 뒤로 간다. 그래야 요청 글의 앞부분이 호출마다 같다."""
    for slug in ("a", "b", "c", "d"):
        page(app, slug, f"- {slug}의 사실")

    def write(slug, ids, **kw):
        return _answer(
            writes=[PageWrite(**{"type": "work", "slug": slug, "title": slug, "summary": "s", "change": "고침", "episode_ids": ids, **kw})]
        )

    steps = [
        lambda ids: write("b", ids, edits=[LineEdit(op="add", new="- 새 줄")]),  # 본문만 (드림은 title과 summary를 늘 다시 적는다)
        lambda ids: write("a", ids, summary="바뀐 요약", edits=[LineEdit(op="add", new="- 새 줄")]),
        lambda ids: write("e", ids, current="- 새 페이지의 사실", edits=[]),
        lambda ids: _answer(kept=ids),
    ]
    listed = []

    def model(profile, eps, pages, today, briefs=None, profile_lines=None):
        listed.append([p["slug"] for p in pages])
        return steps[len(listed) - 1]([e["id"] for e in eps]), None

    monkeypatch.setattr(app.llm, "dream", model)
    for i in range(len(steps)):
        _note(app, f"새로 들은 사실 {i}", f"listed{i}")
        dream.run(app, "acct", "personal")
    assert listed == [list("abcd"), list("abcd"), list("bcda"), list("bcdae")]
    assert _bodies(app)["b"].endswith("- 새 줄")


def test_dream_request_lists_every_page_and_shows_bodies_apart():
    """요청 글은 모든 페이지의 제목과 요약으로 시작한다. 본문은 그 뒤 '본문을 보여 주는 페이지'에만 글자 수와 함께 붙는다.

    모델은 6,000자 한도를 그 글자 수로 셈하고, 그 칸에 없는 페이지는 본문을 못 본 것으로 안다."""
    from folio_memory_server.providers.llm.prompting import PromptLLM

    asked = {}

    def parse(self, model, system, user, schema, purpose, max_tokens):
        asked["user"] = user
        raise RuntimeError("stop")

    llm = type("L", (PromptLLM,), {"_parse": parse})("m", "m")
    pages = [
        {"type": "work", "slug": "a", "version": 3, "title": "가", "summary": "요약 가", "current": "- 줄 하나\n- 줄 둘", "full": True},
        {"type": "work", "slug": "b", "version": 1, "title": "나", "summary": "요약 나", "current": "- 안 보일 줄", "full": False},
    ]
    with pytest.raises(RuntimeError):
        llm.dream("personal", [], pages, "2026-12-31")
    listed, _, rest = asked["user"].partition("오늘: 2026-12-31")
    assert listed == "## 지금 페이지 (제목과 요약)\n### work/a — 가\n요약: 요약 가\n\n### work/b — 나\n요약: 요약 나\n\n"
    assert "## 본문을 보여 주는 페이지\n### work/a v3 — 가 (본문 12자)\n요약: 요약 가\n- 줄 하나\n- 줄 둘\n\n## 새 노트" in rest
    assert "work/b" not in rest and "안 보일 줄" not in asked["user"]


def test_front_of_the_dream_request_stays_the_same_until_a_listed_line_changes():
    """요청 글의 앞부분(지시문 + 페이지 목록)은 본문 · 판 번호 · 본문을 붙일 페이지 · 노트 · 날짜가 달라져도 글자까지 같다.

    회사의 캐시는 글자까지 같은 앞부분만 다시 읽는다. 목록의 줄이 바뀐 페이지는 맨 뒤로 가므로 그 앞에서 끊은 덩어리는 그대로다."""
    from datetime import UTC, datetime

    from folio_memory_server.providers.llm.prompting import PromptLLM

    class Fronts(PromptLLM):
        def _parse(self, model, system, user, schema, purpose, max_tokens):
            raise AssertionError("드림은 앞부분을 따로 넘긴다")

        def _parse_after(self, model, system, front, user, schema, purpose, max_tokens):
            self.system, self.front, self.user = system, list(front), user
            return None, None

    def note(i, body):
        return {
            "id": i,
            "occurred_at": datetime(2026, 12, 30 + i, tzinfo=UTC),
            "received_at": None,
            "kind": "note",
            "repo": None,
            "body": body,
        }

    pages = [
        {
            "type": "work",
            "slug": f"p{i}",
            "version": 1,
            "title": f"제목 {i}",
            "summary": f"요약 {i}",
            "current": f"- 사실 {i}",
            "full": i < 2,
        }
        for i in range(120)
    ]
    llm = Fronts("m", "m")
    llm.dream("personal", [note(0, "처음 들은 사실")], pages, "2026-12-30")
    system, front = llm.system, llm.front
    assert len(front) == 3 and "".join(front).count("### work/") == 120
    assert "처음 들은 사실" in llm.user and "- 사실 1" in llm.user and "- 사실 1" not in "".join(front)

    # 다음 호출: p0은 본문이 늘어 판이 올랐고, 본문으로 보여 주는 페이지와 노트와 날짜와 브리프가 다르다
    later = [{**p, "full": 5 <= i < 9} for i, p in enumerate(pages)]
    later[0] = {**later[0], "version": 2, "current": "- 사실 0\n- 새 줄"}
    llm.dream("personal", [note(1, "다음 날 들은 사실")], later, "2026-12-31", briefs={"shared": "브리프"})
    assert (llm.system, llm.front) == (system, front) and "다음 날 들은 사실" in llm.user

    # 요약이 바뀐 p110은 목록의 맨 뒤로 간다 (pages/dream.py의 순서). 그 앞에서 끊은 두 덩어리는 그대로고 마지막 덩어리만 다르다
    moved = [*later[:110], *later[111:], {**later[110], "summary": "바뀐 요약"}]
    llm.dream("personal", [note(1, "다음 날 들은 사실")], moved, "2026-12-31")
    assert llm.front[:2] == front[:2] and llm.front[2] != front[2] and llm.front[2].endswith("요약: 바뀐 요약\n\n")


def test_dream_page_list_keeps_its_earlier_pieces_when_pages_are_added():
    """목록은 50장마다 끊는다. 페이지가 늘어 50의 배수를 넘어도 앞의 덩어리는 글도 경계도 그대로다.

    캐시는 덩어리의 끝에서 그 앞을 통째로 맞춰 본다. 앞의 덩어리를 합쳐 보내면 글이 같아도 경계가 달라진다."""
    from folio_memory_server.providers.llm.prompting import page_list

    pages = [{"type": "work", "slug": f"p{i}", "title": f"제목 {i}", "summary": f"요약 {i}"} for i in range(151)]
    before, after = page_list(pages[:150]), page_list(pages)
    assert [piece.count("### work/") for piece in before] == [50, 50, 50]
    assert after[:3] == before and after[3].count("### work/") == 1
    assert [piece.count("### work/") for piece in page_list(pages[:30])] == [30]
    assert page_list([]) == ["## 지금 페이지 (제목과 요약)\n(페이지 없음)\n\n"]


def test_already_known_on_a_summary_only_page_does_not_hide_the_note(app, monkeypatch):
    """요약만 보고 "이미 있는 사실"이라고 한 노트는 used로 표시하지 않는다. 표시하면 어느 페이지에도 없는 사실이 기본 검색에서 숨는다."""
    _twenty_pages(app)
    eid = _note(app, "백업 버킷 이름은 zebra-vault-77 이다", "n1")

    def model(profile, eps, pages, today, briefs=None, profile_lines=None):
        blind = next(p for p in pages if not p["full"])
        return _answer(already_known=[UsedRef(episode_id=eid, type="work", slug=blind["slug"])]), None

    monkeypatch.setattr(app.llm, "dream", model)
    r = dream.run(app, "acct", "personal")
    assert (r["used"], r["held"]) == (0, 1) and _marks(app, eid) == ["held"]
    found = search.search(app, account="acct", profiles=["personal"], include_shared=False, query="zebra-vault-77")["results"]
    assert f"episode:{eid}" in [x["id"] for x in found]


def test_card_touching_a_summary_only_page_is_not_made(app, monkeypatch):
    """요약만 본 페이지를 합치는 카드는 만들지 않는다 (보지 못한 본문을 합칠지 정할 수는 없다). 본문을 본 페이지의 카드는 그대로 만든다."""
    before = _twenty_pages(app)
    eid = _note(app, "일회성 기록", "n1")
    seen = {}

    def model(profile, eps, pages, today, briefs=None, profile_lines=None):
        ref = lambda p: {"type": "work", "slug": p["slug"]}  # noqa: E731
        read = next(p for p in pages if p["full"])
        a, b, c = [p for p in pages if not p["full"]][:3]
        seen.update(read=read["slug"])
        payloads = [
            ("page_merge", {"source": ref(a), "target": ref(b)}),
            ("page_merge", {"source": ref(read), "target": ref(c)}),
            ("page_edit", {"page": ref(read), "title": "새 제목"}),
        ]
        out_cards = [CardProposal(kind=kind, title="t", reason="r", payload_json=json.dumps(payload)) for kind, payload in payloads]
        return _answer(kept=[eid], cards=out_cards), None

    monkeypatch.setattr(app.llm, "dream", model)
    r = dream.run(app, "acct", "personal")
    assert r["cards"] == 1 and r["auto_applied"] == {"applied": 1} and _card_status(app) == {"page_edit": "applied"}
    assert _bodies(app) == before
    with app.db.raw_tx() as conn:
        assert conn.execute("select count(*) as n from memory_pages where status='merged'").fetchone()["n"] == 0
        assert conn.execute("select title from memory_pages where slug=%s", (seen["read"],)).fetchone()["title"] == "새 제목"


def test_second_answer_cannot_write_a_page_the_first_answer_writes(app, monkeypatch):
    """한 실행에서 한 페이지는 한 번만 쓴다. 다시 물은 답이 첫 답이 쓰기로 한 페이지를 또 쓰려 하면 그 노트는 보류한다."""
    before = _twenty_pages(app)
    a, b = _note(app, "새 주제의 첫 사실", "n1"), _note(app, "새 주제의 둘째 사실", "n2")
    asks = []

    def model(profile, eps, pages, today, briefs=None, profile_lines=None):
        asks.append([e["id"] for e in eps])
        fresh = lambda current, ids: PageWrite(  # noqa: E731
            type="work", slug="fresh", title="새 주제", summary="s", current=current, change="추가", episode_ids=ids
        )
        if len(asks) == 1:  # 첫 답: a는 새 페이지에, b는 요약만 본 페이지에
            blind = next(p for p in pages if not p["full"])
            return _answer(writes=[fresh("- 첫 사실", [a]), _add_line(blind["slug"], "- 둘째만", [b])]), None
        return _answer(writes=[fresh("- 둘째 사실", [b])]), None  # 둘째 답: b도 그 새 페이지에

    monkeypatch.setattr(app.llm, "dream", model)
    r = dream.run(app, "acct", "personal")
    assert asks == [[a, b], [b]]
    assert _bodies(app) == {**before, "fresh": "- 첫 사실"}
    assert (r["pages_changed"], r["used"], r["held"]) == (1, 1, 1) and (_marks(app, a), _marks(app, b)) == (["used"], ["held"])


@pytest.mark.parametrize(("room", "used"), [(1, 1), (0, 0)], ids=["half", "none"])
def test_second_ask_is_halved_when_cut_and_its_cost_is_recorded(app, monkeypatch, room, used):
    """다시 묻는 호출도 답이 잘리면 노트를 반으로 줄이고, 잘린 호출까지 쓴 양을 적는다. 끝내 묻지 못한 노트는 보류하고 첫 답은 그대로 반영한다."""
    before = _twenty_pages(app)
    a, b, c = (_note(app, f"새 사실 {k}", f"n{k}") for k in "abc")
    cost = Usage("fake", "m", "dream", 10, 10)
    target = {}  # 노트 → 첫 답이 가리킨 (요약만 본) 페이지

    def model(profile, eps, pages, today, briefs=None, profile_lines=None):
        ids = [e["id"] for e in eps]
        if not target:  # 첫 답: a·b는 요약만 본 페이지 두 장에 나눠 쓰고, c는 일회성으로 둔다
            target.update(zip((a, b), [p["slug"] for p in pages if not p["full"]][:2], strict=True))
        elif len(ids) > room:  # 다시 묻는 호출: 노트가 room개보다 많으면 답이 잘린다
            raise OutputTruncated("dream", cost)
        writes = [_add_line(target[i], "- 새 사실", [i]) for i in ids if i in target]
        return _answer(writes=writes, kept=[i for i in ids if i not in target]), cost

    monkeypatch.setattr(app.llm, "dream", model)
    r = dream.run(app, "acct", "personal")
    assert (r["notes_read"], r["used"], r["kept"], r["held"]) == (3, used, 1, 2 - used)
    assert _bodies(app) == ({**before, target[a]: before[target[a]] + "\n- 새 사실"} if used else before)
    assert (_marks(app, a), _marks(app, b), _marks(app, c)) == (["used"] if used else ["held"], ["held"], ["kept"])
    with app.db.raw_tx() as conn:  # 첫 호출 1번 + 다시 묻는 호출 2번 (잘린 것도 돈이 나갔으므로 적는다)
        assert conn.execute("select count(*) as n from memory_usage where purpose='dream'").fetchone()["n"] == 3


def test_held_notes_are_reread_even_when_their_pages_cannot_all_be_shown(app):
    """보류 노트는 가까운 페이지를 본문으로 다 보여 줄 수 없어도 다시 읽는다. 빼면 하루 지난 보류 표시가 남아 예약이 드림을 끝없이 다시 건다."""
    _twenty_pages(app)
    for i in range(20):
        _note(app, f"아마 [work/p{i}] 추가사실{i} 값은 {i * 7}", f"maybe{i}")  # 가짜 모델은 '아마'가 든 노트를 보류한다
    dream.run(app, "acct", "personal")
    worker.drain(app)
    with app.db.raw_tx() as conn:
        assert conn.execute("select count(*) as n from memory_episode_marks where outcome='held'").fetchone()["n"] == 20
        conn.execute("update memory_episode_marks set marked_at = now() - interval '2 days'")
    assert dream.enqueue_due(app) == 1  # 하루 지난 보류가 있다 → 드림 예약
    (done,) = worker.drain(app)
    assert (done["result"]["notes_read"], done["result"]["held"]) == (20, 20)
    assert dream.enqueue_due(app) == 0  # 20개 모두 다시 읽혀 표시가 새로워졌다 → 더 걸지 않는다


# ── 있는 페이지는 고칠 곳만 받는다 ──


def test_dream_changes_only_the_lines_the_model_names(app, monkeypatch):
    """모델은 있는 페이지의 본문을 다시 쓰지 않고 고칠 곳만 낸다. 적지 않은 줄은 그대로 남고, 옛 본문은 이력에 남는다."""
    body = "## 결제\n- 제한 시간은 30초다 (2026-12-01 기준).\n- 실패하면 세 번까지 다시 시도한다.\n\n## 환불\n- 환불은 관리자만 한다."
    pid = page(app, "pay", body)
    a, b, c = (
        _note(app, "제한 시간을 45초로 바꿨다", "e1"),
        _note(app, "카드와 계좌 이체만 받는다", "e2"),
        _note(app, "환불은 3일 안에 한다", "e3"),
    )
    edits = [
        LineEdit(op="replace", old="- 제한 시간은 30초다 (2026-12-01 기준).", new="- 제한 시간은 45초다 (2026-12-30 기준)."),
        LineEdit(op="add", new="- 결제 수단은 카드와 계좌 이체다.", under="## 결제"),
        LineEdit(op="add", new="- 환불은 3일 안에 처리한다.", under="환불"),
        LineEdit(op="add", new="- 영수증은 이메일로 보낸다.", under="## 영수증"),
        LineEdit(op="remove", old="환불은 관리자만 한다."),
    ]
    w = PageWrite(type="work", slug="pay", title="결제", summary="결제와 환불", edits=edits, change="30초 → 45초", episode_ids=[a, b, c])
    monkeypatch.setattr(app.llm, "dream", lambda *x, **k: (_answer(writes=[w]), None))
    r = dream.run(app, "acct", "personal")
    assert (r["pages_changed"], r["used"]) == (1, 3)
    assert _bodies(app)["pay"] == (
        "## 결제\n- 제한 시간은 45초다 (2026-12-30 기준).\n- 실패하면 세 번까지 다시 시도한다.\n- 결제 수단은 카드와 계좌 이체다.\n\n"
        "## 환불\n- 환불은 3일 안에 처리한다.\n\n## 영수증\n- 영수증은 이메일로 보낸다."
    )
    with app.db.raw_tx() as conn:
        assert (
            conn.execute("select previous_current from memory_page_history where page_id=%s and version=2", (pid,)).fetchone()[
                "previous_current"
            ]
            == body
        )


@pytest.mark.parametrize(
    ("write", "why"),
    [
        ({"edits": [LineEdit(op="replace", old="- 본문에 없는 줄", new="- 새 줄")]}, "고칠 줄이 본문에 없다"),
        ({"current": "- 통째로 다시 쓴 본문"}, "있는 페이지를 통째로 다시 썼다"),
        ({"edits": [LineEdit(op="add", new="  ")]}, "새 줄이 비었다"),
    ],
    ids=["missing-line", "rewrite", "empty"],
)
def test_a_write_that_cannot_be_applied_is_dropped_whole(app, monkeypatch, write, why):
    """고칠 곳을 반영할 수 없으면 일부만 반영하지 않는다. 본문은 그대로 두고 그 노트를 까닭과 함께 보류해 바로 다시 묻는다."""
    pid = page(app, "pay", "- 원래 줄 하나\n- 원래 줄 둘")
    eid = _note(app, "새 사실", "bad1")
    good = LineEdit(op="add", new="- 받을 수 있던 줄")
    w = PageWrite(type="work", slug="pay", title="t", summary="s", change="x", episode_ids=[eid], **{"edits": [good], **write})
    if "current" in write:
        w.edits = []
    monkeypatch.setattr(app.llm, "dream", lambda *x, **k: (_answer(writes=[w]), None))
    r = dream.run(app, "acct", "personal")
    assert (r["pages_changed"], r["held"]) == (0, 1), why
    assert _bodies(app)["pay"] == "- 원래 줄 하나\n- 원래 줄 둘" and _held_rows(app)[eid] == (1, "bad_edit", pid)


def test_adding_a_line_that_is_already_there_changes_nothing(app, monkeypatch):
    """더하려던 줄이 이미 있으면 페이지를 고치지 않는다 (버전도 그대로). 노트는 그 페이지에 이미 있는 사실로 잇는다."""
    pid = page(app, "pay", "- 실패하면 세 번까지 다시 시도한다.")
    eid = _note(app, "결제는 세 번까지 다시 시도한다", "same1")
    monkeypatch.setattr(
        app.llm, "dream", lambda *x, **k: (_answer(writes=[_add_line("pay", "-  실패하면 세 번까지   다시 시도한다.", [eid])]), None)
    )
    r = dream.run(app, "acct", "personal")
    assert (r["pages_changed"], r["used"], r["held"]) == (0, 1, 0)
    with app.db.raw_tx() as conn:
        assert conn.execute("select version from memory_pages where id=%s", (pid,)).fetchone()["version"] == 1
        assert conn.execute("select page_id from memory_episode_marks where episode_id=%s", (eid,)).fetchone()["page_id"] == pid


def test_merge_and_split_cards_move_lines_without_the_model_retyping_them(app, monkeypatch):
    """합치기와 나누기 카드에 모델은 본문을 적지 않는다. 서버가 줄을 그대로 옮기므로 한 줄도 사라지지 않고 바뀌지 않는다."""
    big = "## 주문\n- 주문 번호는 날짜 8자리다.\n\n## 결제\n- 제한 시간은 30초다.\n### 카드\n- 할부는 12개월까지다.\n\n## 배송\n- 택배사는 세 곳이다."
    page(app, "shop", big)
    page(app, "shop-pay-notes", "## 결제\n- 제한 시간은 30초다.\n- 실패하면 세 번까지 다시 시도한다.\n- 머리 없는 줄은 없다.")
    eid = _note(app, "일회성 기록", "mv1")
    ref = lambda slug: {"type": "work", "slug": slug}  # noqa: E731
    merge = CardProposal(
        kind="page_merge", title="t", reason="r", payload_json=json.dumps({"source": ref("shop-pay-notes"), "target": ref("shop")})
    )
    monkeypatch.setattr(app.llm, "dream", lambda *a, **k: (_answer(kept=[eid], cards=[merge]), None))
    assert dream.run(app, "acct", "personal")["auto_applied"] == {"applied": 1}
    merged = _bodies(app)["shop"]
    assert merged == big.replace(
        "- 제한 시간은 30초다.", "- 제한 시간은 30초다.\n- 실패하면 세 번까지 다시 시도한다.\n- 머리 없는 줄은 없다."
    ).replace(
        "- 실패하면 세 번까지 다시 시도한다.\n- 머리 없는 줄은 없다.\n### 카드\n- 할부는 12개월까지다.",
        "### 카드\n- 할부는 12개월까지다.\n- 실패하면 세 번까지 다시 시도한다.\n- 머리 없는 줄은 없다.",
    )  # 같은 소제목(## 결제) 구역의 끝에 붙고, 이미 있는 줄은 다시 넣지 않는다
    part = {**ref("shop-pay"), "title": "결제", "summary": "결제", "sections": ["## 결제"]}
    split = CardProposal(kind="page_split", title="t", reason="r", payload_json=json.dumps({"page": ref("shop"), "new_pages": [part]}))
    other = _note(app, "일회성 기록 둘", "mv2")
    monkeypatch.setattr(app.llm, "dream", lambda *a, **k: (_answer(kept=[other], cards=[split]), None))
    assert dream.run(app, "acct", "personal")["auto_applied"] == {"applied": 1}
    after = _bodies(app)
    assert after["shop"] == "## 주문\n- 주문 번호는 날짜 8자리다.\n\n## 배송\n- 택배사는 세 곳이다."
    assert after["shop-pay"].startswith("## 결제\n- 제한 시간은 30초다.") and "### 카드\n- 할부는 12개월까지다." in after["shop-pay"]
    lines = lambda text: sorted(x for x in text.split("\n") if x.strip())  # noqa: E731
    assert lines(after["shop"] + "\n" + after["shop-pay"]) == lines(merged)  # 나눈 뒤에도 줄은 그대로다


@pytest.mark.parametrize(
    ("kind", "payload"),
    [
        ("page_merge", {"source": {"type": "work", "slug": "a-one"}, "target": {"type": "work", "slug": "a-one"}}),
        ("page_merge", {"source": {"type": "work", "slug": "a-one"}, "target": {"type": "work", "slug": "nowhere"}}),
        (
            "page_split",
            {
                "page": {"type": "work", "slug": "a-one"},
                "new_pages": [{"type": "work", "slug": "x", "title": "t", "sections": ["## 없는 소제목"]}],
            },
        ),
        ("page_split", {"page": {"type": "work", "slug": "a-one"}, "new_pages": [{"type": "work", "slug": "x", "title": "t"}]}),
    ],
    ids=["merge-into-itself", "merge-into-nothing", "split-unknown-section", "split-nothing"],
)
def test_a_merge_or_split_that_cannot_be_done_is_not_made(app, monkeypatch, kind, payload):
    page(app, "a-one", "## 가\n- 줄 하나")
    eid = _note(app, "일회성 기록", "nomv")
    proposal = CardProposal(kind=kind, title="t", reason="r", payload_json=json.dumps(payload))
    monkeypatch.setattr(app.llm, "dream", lambda *a, **k: (_answer(kept=[eid], cards=[proposal]), None))
    r = dream.run(app, "acct", "personal")
    assert r["cards"] == 0 and _bodies(app) == {"a-one": "## 가\n- 줄 하나"}


# ── 보류의 끝: 까닭과 횟수를 남기고, 돌아가며 읽고, 세 번이면 닫는다 ──


def _held_rows(app):
    with app.db.raw_tx() as conn:
        rows = conn.execute("select episode_id, tries, reason, about_page_id from memory_episode_marks where outcome='held'").fetchall()
    return {r["episode_id"]: (r["tries"], r["reason"], r["about_page_id"]) for r in rows}


def _a_day_later(app):
    with app.db.raw_tx() as conn:
        conn.execute("update memory_episode_marks set marked_at = marked_at - interval '2 days' where outcome='held'")
        conn.execute("update memory_jobs set run_after = now()")


def test_held_notes_past_the_read_limit_take_turns(app, monkeypatch):
    """보류가 한 번에 읽는 수를 넘어도 오래 안 읽은 것부터 돌아가며 모두 다시 읽고, 다 읽으면 드림을 더 걸지 않는다."""
    monkeypatch.setattr(dream, "MAX_EPISODES", 4)
    ids = [_note(app, f"아마 확실하지 않은 이야기 {i}", f"turn{i}") for i in range(10)]
    worker.drain(app)
    dream.run(app, "acct", "personal")
    worker.drain(app)  # 안 읽은 노트가 남아 이어 걸린 드림까지
    assert set(_held_rows(app)) == set(ids)
    _a_day_later(app)
    real, read = app.llm.dream, []

    def watching(profile, eps, pages, today, briefs=None, profile_lines=None):
        read.append([e["id"] for e in eps])
        return real(profile, eps, pages, today, briefs=briefs)

    monkeypatch.setattr(app.llm, "dream", watching)
    rounds = 0
    while dream.enqueue_due(app):  # 예약이 걸리는 동안 작업자가 돈다
        worker.drain(app)
        rounds += 1
        assert rounds <= 3, "같은 노트로 드림이 끝없이 걸린다"
    assert [len(x) for x in read] == [4, 4, 2] and sorted(i for x in read for i in x) == ids
    assert {tries for tries, _, _ in _held_rows(app).values()} == {2}


def test_a_note_held_three_times_is_closed(app, monkeypatch):
    """세 번 보류된 노트는 닫는다: 모델에 더 보내지 않고 드림도 걸지 않는다. 검색에는 그대로 나오고, 사람이 시키면 다시 읽는다."""
    ids = [_note(app, f"아마 확실하지 않은 이야기 {i}", f"close{i}") for i in range(3)]
    real, calls = app.llm.dream, []
    monkeypatch.setattr(app.llm, "dream", lambda *a, **k: (calls.append(1), real(*a, **k))[1])
    closed = []
    for _day in range(7):
        dream.enqueue_due(app)
        closed += [r["result"]["closed"] for r in worker.drain(app) if r["kind"] == "dream"]
        _a_day_later(app)
    assert len(calls) == 3 and closed == [0, 0, 3]
    assert _held_rows(app) == {i: (3, "unsure", None) for i in ids}
    assert dream.enqueue_due(app) == 0 and dream.run(app, "acct", "personal")["notes_read"] == 0
    found = search.search(app, account="acct", profiles=["personal"], include_shared=False, query="확실하지 않은 이야기")
    assert {r["source_id"] for r in found["results"] if r["source_type"] == "episode"} == set(ids)
    again = dream.run(app, "acct", "personal", reread_held=True)  # folio-memory-server dream personal --held
    assert again["notes_read"] == 3 and len(calls) == 4


def test_hold_keeps_its_reason_and_the_next_dream_is_told(app, monkeypatch):
    """본문이 6,000자를 넘어 보류한 노트는 까닭과 그 페이지를 남긴다. 다음 드림이 하루를 기다리지 않고 다시 읽고, 모델은 왜 보류했는지 본다."""
    pid = page(app, "big", "- 원래 줄")
    eid, maybe = _note(app, "큰 페이지에 넣을 새 사실", "full1"), _note(app, "아마 확실하지 않은 이야기", "full2")
    too_long = _add_line("big", "가" * 6001, [eid])
    monkeypatch.setattr(app.llm, "dream", lambda *a, **k: (_answer(writes=[too_long], held=[maybe]), None))
    assert dream.run(app, "acct", "personal")["held"] == 2
    assert _held_rows(app) == {eid: (1, "page_full", pid), maybe: (1, "unsure", None)}
    seen = []

    def fits(profile, eps, pages, today, briefs=None, profile_lines=None):
        seen.extend(eps)
        return _answer(writes=[_add_line("big", "- 새 사실", [eid])]), None

    monkeypatch.setattr(app.llm, "dream", fits)
    r = dream.run(app, "acct", "personal")  # 확신이 없어 보류한 노트는 하루 뒤에야 다시 읽는다
    assert [e["id"] for e in seen] == [eid] and seen[0]["held_why"] == "쓰면 그 페이지 본문이 6,000자를 넘었다"
    assert (r["used"], r["held"]) == (1, 0) and _marks(app, eid) == ["used"]


def test_notes_waiting_for_a_split_are_written_right_after_it(app, monkeypatch):
    """페이지가 넘칠 때 모델은 나누기 카드를 내고 노트를 보류한다. 그 노트는 나누기가 반영된 바로 다음 드림이 새 페이지에 쓴다."""
    pid = page(app, "big", "- 원래 줄 하나\n- 원래 줄 둘")
    eid, maybe = _note(app, "큰 페이지에 넣을 새 사실", "split1"), _note(app, "아마 확실하지 않은 이야기", "split2")
    part = {"type": "work", "slug": "big-two", "title": "t", "summary": "s", "lines": ["- 원래 줄 둘"]}  # 옮길 줄만 가리킨다
    split = {"page": {"type": "work", "slug": "big"}, "new_pages": [part]}
    card_ = CardProposal(kind="page_split", title="t", reason="r", payload_json=json.dumps(split))
    answers = [
        _answer(cards=[card_], held=[eid, maybe]),
        _answer(writes=[_add_line("big-two", "- 새 사실", [eid])]),
    ]
    asked = []

    def model(profile, eps, pages, today, briefs=None, profile_lines=None):
        asked.append([e["id"] for e in eps])
        return answers[len(asked) - 1], None

    monkeypatch.setattr(app.llm, "dream", model)
    with app.db.raw_tx() as conn:
        conn.execute("delete from memory_jobs")
    first = dream.run(app, "acct", "personal")
    assert first["auto_applied"] == {"applied": 1} and first["held"] == 2
    assert _held_rows(app)[eid] == (1, "waits_split", pid)
    (done,) = worker.drain(app)  # 나누기가 반영됐으니 하루를 기다리지 않고 바로 이어서 돈다
    assert asked == [[eid, maybe], [eid, maybe]] and done["result"]["used"] == 1
    assert _marks(app, eid) == ["used"] and _bodies(app)["big-two"] == "- 원래 줄 둘\n- 새 사실"
    assert _bodies(app)["big"] == "- 원래 줄 하나"  # 옮기지 않은 줄은 원래 페이지에 남는다
    assert worker.drain(app) == []  # 모델이 빠뜨려 다시 보류된 노트로는 더 잇지 않는다


def test_the_model_reads_why_a_note_was_held(app):
    """보류한 까닭은 그 노트 줄에 함께 적혀 모델에 간다. 처음 읽는 노트의 줄은 전과 같다."""
    asked = {}

    class Recording(type(app.llm)):
        def _parse(self, model, system, user, schema, purpose, max_tokens):
            asked["user"] = user
            raise RuntimeError("stop")

    from datetime import UTC, datetime

    from folio_memory_server.providers.llm.prompting import PromptLLM

    note = {"id": 7, "occurred_at": datetime(2026, 12, 30, tzinfo=UTC), "received_at": None, "kind": "note", "repo": "shop", "body": "본문"}
    llm = type("L", (PromptLLM,), {"_parse": Recording._parse})("m", "m")
    for held_why, tail in (("답에서 이 노트를 빠뜨렸다", ", 지난번에 보류함: 답에서 이 노트를 빠뜨렸다"), (None, "")):
        with pytest.raises(RuntimeError):
            llm.dream("personal", [{**note, "held_why": held_why}], [], "2026-12-31")
        assert f"- id=7 (2026-12-30, note, repo=shop, agent=-{tail}): 본문" in asked["user"]


def test_unpinning_a_page_rereads_the_notes_left_out_for_it(client, app, admin_h, monkeypatch):
    """고정한 페이지의 노트는 일회성으로 남는다. 고정을 풀면 그 표시를 지워 다음 드림이 페이지에 넣는다."""
    pid = page(app, "pinned-one", "- 고정 본문")
    with app.db.raw_tx() as conn:
        conn.execute("update memory_pages set pinned=true where id=%s", (pid,))
    eid, other = _note(app, "[work/pinned-one] 고정한 뒤에 나온 사실", "pin1"), _note(app, "일회성 기록 하나", "pin2")
    dream.run(app, "acct", "personal")
    assert _marks(app, eid) == ["kept"] and _marks(app, other) == ["kept"]
    assert client.post(f"/api/memory/pages/{pid}/unpin", headers=admin_h).json() == {"id": pid, "pinned": False}
    assert _marks(app, eid) == [] and _marks(app, other) == ["kept"]  # 정말 일회성인 노트는 그대로다
    assert dream.enqueue_due(app) == 1
    worker.drain(app)
    assert _marks(app, eid) == ["used"] and "고정한 뒤에 나온 사실" in _bodies(app)["pinned-one"]


# ── 가리기: 노트에서 옮겨 간 글을 끝까지 따라간다 ──

SECRET = "hunter2"
# 문구가 남을 수 있는 표 전부. 새 표에 기억의 글을 담으면 여기에도 더한다.
TEXT_TABLES = (
    "memory_raw_lines",
    "memory_episodes",
    "memory_chunks",
    "memory_pages",
    "memory_page_history",
    "memory_cards",
    "memory_runs",
    "memory_briefs",
    "memory_profile_lines",
    "memory_standups",
)


def leaks(app) -> list[str]:
    with app.db.raw_tx() as conn:
        return [
            t
            for t in TEXT_TABLES
            if conn.execute(f"select count(*) as n from {t} x where to_jsonb(x)::text like %s", (f"%{SECRET}%",)).fetchone()["n"]
        ]


def secret_note(app, slug="db-conn", **kw):
    eid = episodes.add_episode(
        app,
        account="acct",
        profile="personal",
        kind="event",
        body=f"[work/{slug}] DB 비번은 {SECRET} 이다",
        idempotency_key=slug,
        **kw,
    )[0]
    dream.run(app, "acct", "personal")
    return eid


def test_redact_reaches_title_summary_and_change_line(app):
    eid = secret_note(app)  # 가짜 드림은 노트 글을 요약과 "무엇이 바뀌었나"에도 옮긴다
    assert {"memory_pages", "memory_page_history", "memory_chunks"} <= set(leaks(app))
    with app.db.raw_tx() as conn:
        conn.execute("update memory_pages set title = title || %s", (f" {SECRET}",))
    redact.redact_episode(app, "acct", eid, [SECRET], "secret")
    assert leaks(app) == []
    with app.db.raw_tx() as conn:
        p = conn.execute("select title, summary from memory_pages").fetchone()
    assert "[가림]" in p["title"] and "[가림]" in p["summary"]


def test_redact_follows_merged_split_and_shared_pages(app):
    eid = secret_note(app)
    body = f"DB 비번은 {SECRET} 이다"
    page(app, "target")
    ref = lambda slug: {"type": "work", "slug": slug}  # noqa: E731
    steps = [
        ("page_merge", {"source": ref("db-conn"), "target": ref("target"), "merged_current": body}),
        (
            "page_split",
            {
                "page": ref("target"),
                "new_pages": [
                    {**ref("part-one"), "title": "p1", "summary": SECRET, "current": body},
                    {**ref("part-two"), "title": "p2", "summary": "s", "current": "비번 없음"},
                ],
                "hub_current": None,
            },
        ),
        ("promote_shared", {"page": ref("part-one")}),
    ]
    for kind, payload in steps:
        assert cards.decide(app, "acct", card(app, kind, payload), True)["status"] == "applied"
    r = redact.redact_episode(app, "acct", eid, [SECRET], "secret")
    assert leaks(app) == []
    assert len(r["pages"]) == 5  # db-conn → target → part-one · part-two → 공용 part-one
    with app.db.raw_tx() as conn:
        merged = conn.execute("select id from memory_pages where status = 'merged'").fetchall()
    assert len(merged) == 3 and all(page_chunk_count(app, m["id"]) == 0 for m in merged)  # 합쳐진 페이지는 검색에 되살아나지 않는다


def test_redact_reaches_what_was_written_from_the_note(app):
    eid = secret_note(app)
    pending = card(app, "page_edit", {"page": {"type": "work", "slug": "db-conn"}, "new_slug": None, "new_type": None, "title": SECRET})
    with app.db.raw_tx() as conn:
        conn.execute("update memory_runs set summary = %s", (SECRET,))
        conn.execute("insert into memory_briefs (account, scope, body, version) values ('acct', 'shared', %s, 1)", (f"비번 {SECRET}",))
        conn.execute(
            "insert into memory_standups (account, day, body) values ('acct', '2026-12-24', %s)",
            (json.dumps({"yesterday": [{"text": f"비번을 {SECRET}로", "tags": [], "episode_ids": [eid]}], "today": [], "blockers": []}),),
        )
    redact.redact_episode(app, "acct", eid, [SECRET], "secret")
    assert leaks(app) == []
    assert cards.decide(app, "acct", pending, True)["status"] == "applied"  # 카드의 모양은 그대로라 반영할 수 있다
    assert leaks(app) == []


def test_redact_leaves_other_pages_and_accounts_alone(app):
    eid = secret_note(app)
    other = page(app, "unrelated", f"다른 이야기 {SECRET}")
    with app.db.raw_tx() as conn:
        conn.execute("insert into memory_briefs (account, scope, body, version) values ('someone', 'shared', %s, 1)", (SECRET,))
    redact.redact_episode(app, "acct", eid, [SECRET], "secret")
    with app.db.raw_tx() as conn:
        assert SECRET in conn.execute("select current from memory_pages where id=%s", (other,)).fetchone()["current"]
        assert conn.execute("select body from memory_briefs where account='someone'").fetchone()["body"] == SECRET


def test_redact_fits_the_limits_and_overlapping_phrases(app):
    eid = secret_note(app)
    with app.db.raw_tx() as conn:
        conn.execute("update memory_pages set current = %s, summary = %s", ("a" * 6000, "a" * 200))
    redact.redact_episode(app, "acct", eid, ["a", "hunter", SECRET], "가리면 글이 길어진다")
    with app.db.raw_tx() as conn:
        p = conn.execute("select current, summary from memory_pages").fetchone()
        note = conn.execute("select body from memory_episodes where id=%s", (eid,)).fetchone()["body"]
    assert len(p["current"]) == 6000 and len(p["summary"]) == 200 and "a" not in p["current"]
    assert note == "[work/db-conn] DB 비번은 [가림] 이다"


def test_redact_without_phrases_covers_the_note_only(app):
    eid = secret_note(app)
    r = redact.redact_episode(app, "acct", eid, [], "통째로")
    with app.db.raw_tx() as conn:
        assert conn.execute("select body from memory_episodes where id=%s", (eid,)).fetchone()["body"] == "[가림]"
    assert r["pages"] == [] and "memory_pages" in leaks(app)


def test_redact_works_on_rows_with_a_tool(app):
    """tool이 적힌 원문 줄과 노트도 가려지고, 꼬리표는 남는다."""
    with app.db.raw_tx() as conn:
        conn.execute(
            """insert into memory_raw_lines (account, profile, agent, tool, session_id, line_uuid, role, text)
               values ('acct', 'personal', 'laptop', 'claude-code', 's1', 'u0', 'user', '비번은 hunter2')"""
        )
    eid = episodes.add_episode(
        app,
        account="acct",
        profile="personal",
        kind="note",
        body="비번은 hunter2",
        idempotency_key="rt",
        agent="laptop",
        tool="claude-code",
        session_id="s1",
        line_uuids=["u0"],
    )[0]
    redact.redact_episode(app, "acct", eid, ["hunter2"], "secret")
    with app.db.raw_tx() as conn:
        line = conn.execute("select text as body, agent, tool, redacted_at from memory_raw_lines").fetchone()
        note = conn.execute("select body, agent, tool, redacted_at from memory_episodes").fetchone()
    for row in (line, note):
        assert (row["body"], row["agent"], row["tool"]) == ("비번은 [가림]", "laptop", "claude-code")
        assert row["redacted_at"] is not None
