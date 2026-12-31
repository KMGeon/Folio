"""돌아보기(pages/review.py): 가까운 페이지를 함께 보고 겹치거나 어긋난 곳을 바로잡는다. 모델의 답은 시험이 바꿔 끼운다."""

import dataclasses

import pytest

from folio_memory_server.ingest import episodes
from folio_memory_server.pages import dream, review
from folio_memory_server.providers.llm.schemas import LineEdit, MergeOp, PageFix, PageRef, RenameOp, ReviewOutput, SplitOp, SplitPart
from folio_memory_server.search import reindex as reindex_mod
from folio_memory_server.search import service as search
from folio_memory_server.worker import runner as worker


def page(app, slug, current, type="work", title=None, pinned=False):
    with app.db.raw_tx() as conn:
        pid = conn.execute(
            """insert into memory_pages (account, profile, type, slug, title, summary, current, pinned)
               values ('acct', 'personal', %s, %s, %s, 's', %s, %s) returning id""",
            (type, slug, title or slug, current, pinned),
        ).fetchone()["id"]
    reindex_mod.reindex(app, "acct")
    return pid


def pages(app):
    with app.db.raw_tx() as conn:
        rows = conn.execute("select type, slug, current, status, version, reviewed_at from memory_pages order by id").fetchall()
    return {f"{r['type']}/{r['slug']}": r for r in rows}


def bodies(app):
    return {k: p["current"] for k, p in pages(app).items() if p["status"] != "merged"}


def ref(slug, type="work"):
    return PageRef(type=type, slug=slug)


def answer(**kw):
    return ReviewOutput(**{"fixes": [], "merges": [], "splits": [], "renames": [], "summary": "", **kw})


def reviewing(app, monkeypatch, *answers):
    """모델이 차례로 이 답을 낸다. 받은 페이지 이름을 호출마다 적어 돌려준다."""
    asked = []

    def model(profile, shown, today):
        asked.append([f"{p['type']}/{p['slug']}" for p in shown])
        out = answers[min(len(asked), len(answers)) - 1]
        return (out(shown) if callable(out) else out), None

    monkeypatch.setattr(app.llm, "review", model)
    return asked


def test_two_pages_on_one_topic_become_one_and_no_line_is_lost(app, monkeypatch):
    """각도만 다른 두 페이지를 합친다. 줄은 서버가 옮기므로 하나도 사라지지 않고, 같은 줄은 한 번만 남는다."""
    page(app, "shop-order-deploy", "## 배포\n- 정기 배포는 화요일 오전 10시에 한다.\n- 문제가 생기면 10분 안에 되돌린다.")
    ops = page(
        app,
        "shop-order-deploy-operations",
        "## 배포\n- 문제가 생기면 10분 안에 되돌린다.\n- 배포 담당은 한 주씩 돌아가며 맡는다.\n## 점검\n- 배포 전에 점검표를 채운다.",
    )
    asked = reviewing(
        app,
        monkeypatch,
        answer(merges=[MergeOp(source=ref("shop-order-deploy-operations"), target=ref("shop-order-deploy"), reason="같은 주제")]),
    )
    r = review.run(app, "acct", "personal")
    assert sorted(asked[0]) == ["work/shop-order-deploy", "work/shop-order-deploy-operations"]
    assert (r["pages_seen"], r["pages_changed"], r["cards"]) == (2, 1, 1)
    assert bodies(app) == {
        "work/shop-order-deploy": (
            "## 배포\n- 정기 배포는 화요일 오전 10시에 한다.\n- 문제가 생기면 10분 안에 되돌린다.\n- 배포 담당은 한 주씩 돌아가며 맡는다.\n\n"
            "## 점검\n- 배포 전에 점검표를 채운다."
        )
    }
    with app.db.raw_tx() as conn:
        card = conn.execute("select kind, status, run_id from memory_cards").fetchone()
        assert (card["kind"], card["status"], str(card["run_id"])) == ("page_merge", "applied", r["run_id"])
        assert (
            conn.execute("select count(*) as n from memory_chunks where source_type='page' and source_id=%s", (ops,)).fetchone()["n"] == 0
        )
        assert conn.execute("select kind, status from memory_runs").fetchone() == {"kind": "review", "status": "done"}
    found = search.search(app, account="acct", profiles=["personal"], include_shared=False, query="배포 담당은 한 주씩")["results"]
    assert found and found[0]["page"] == "work/shop-order-deploy"


def test_the_older_of_two_lines_that_disagree_is_fixed_and_the_old_body_is_kept(app, monkeypatch):
    pid = page(app, "shop-payment", "- 결제 타임아웃은 47초다 (2026-09-01 기준).\n- 환불은 3일 안에 한다.")
    page(app, "shop-order", "- 결제 타임아웃을 60초로 늘렸다 (2026-12-01 기준).")
    fix = PageFix(
        page=ref("shop-payment"),
        edits=[
            LineEdit(op="replace", old="- 결제 타임아웃은 47초다 (2026-09-01 기준).", new="- 결제 타임아웃은 60초다 (2026-12-01 기준).")
        ],
        change="47초 → 60초 (shop-order 페이지가 더 새롭다)",
    )
    reviewing(app, monkeypatch, answer(fixes=[fix]))
    r = review.run(app, "acct", "personal")
    assert (r["pages_changed"], r["cards"]) == (1, 0)
    assert bodies(app)["work/shop-payment"] == "- 결제 타임아웃은 60초다 (2026-12-01 기준).\n- 환불은 3일 안에 한다."
    with app.db.raw_tx() as conn:
        h = conn.execute(
            "select change, previous_current, run_id from memory_page_history where page_id=%s and version=2", (pid,)
        ).fetchone()
    assert "47초 → 60초" in h["change"] and "47초다" in h["previous_current"] and str(h["run_id"]) == r["run_id"]
    found = search.search(app, account="acct", profiles=["personal"], include_shared=False, query="결제 타임아웃 60초")["results"]
    assert any("60초다" in x["text"] for x in found)


def test_review_does_not_add_facts_or_touch_pages_it_was_not_shown(app, monkeypatch):
    """돌아보기는 바로잡기만 한다: 새 줄을 더하는 답, 보여 주지 않은 페이지나 고정한 페이지를 건드리는 답, 종류가 다른 페이지를 합치는 답은 버린다."""
    page(app, "a-one", "- 가 줄")
    page(app, "b-two", "- 나 줄", type="playbook")
    page(app, "pinned-one", "- 고정 줄", pinned=True)
    before = bodies(app)
    out = answer(
        fixes=[
            PageFix(page=ref("a-one"), edits=[LineEdit(op="add", new="- 지어낸 줄")], change="x"),
            PageFix(page=ref("pinned-one"), edits=[LineEdit(op="remove", old="- 고정 줄")], change="x"),
            PageFix(page=ref("nowhere"), edits=[LineEdit(op="remove", old="- 가 줄")], change="x"),
        ],
        merges=[
            MergeOp(source=ref("a-one"), target=ref("b-two", "playbook"), reason="x"),
            MergeOp(source=ref("a-one"), target=ref("pinned-one"), reason="x"),
        ],
        renames=[RenameOp(page=ref("pinned-one"), new_slug="renamed", reason="x")],
    )
    asked = reviewing(app, monkeypatch, out)
    r = review.run(app, "acct", "personal")
    assert "work/pinned-one" not in asked[0]  # 고정한 페이지는 보여 주지도 않는다
    assert (r["pages_changed"], r["cards"]) == (0, 0) and bodies(app) == before


def test_a_page_named_after_a_work_folder_is_renamed_or_merged(app, monkeypatch):
    page(app, "bluefin-shop-review", "- 후기는 30일 안에 쓴다.")
    page(app, "shop-payment", "- 결제 타임아웃은 60초다.")
    page(app, "marlin-shop-payment", "- 환불은 3일 안에 한다.")
    out = answer(
        renames=[RenameOp(page=ref("bluefin-shop-review"), new_slug="shop-review", title="쇼핑몰 후기", reason="작업 폴더 이름")],
        merges=[MergeOp(source=ref("marlin-shop-payment"), target=ref("shop-payment"), reason="같은 프로젝트의 같은 주제")],
    )
    reviewing(app, monkeypatch, out)
    r = review.run(app, "acct", "personal")
    assert (r["pages_changed"], r["cards"]) == (2, 2)
    assert bodies(app) == {
        "work/shop-review": "- 후기는 30일 안에 쓴다.",
        "work/shop-payment": "- 결제 타임아웃은 60초다.\n- 환불은 3일 안에 한다.",
    }


def test_a_long_page_is_split_by_sections(app, monkeypatch):
    body = "## 주문\n- 주문 번호는 날짜 8자리다.\n\n## 결제\n- 제한 시간은 30초다.\n\n## 배송\n- 택배사는 세 곳이다."
    page(app, "shop", body)
    part = SplitPart(type="work", slug="shop-payment", title="결제", summary="결제", sections=["## 결제"])
    reviewing(app, monkeypatch, answer(splits=[SplitOp(page=ref("shop"), new_pages=[part], reason="주제가 다르다")]))
    review.run(app, "acct", "personal")
    assert bodies(app) == {
        "work/shop": "## 주문\n- 주문 번호는 날짜 8자리다.\n\n## 배송\n- 택배사는 세 곳이다.",
        "work/shop-payment": "## 결제\n- 제한 시간은 30초다.",
    }


def test_reviewed_pages_are_not_reviewed_again_until_they_change(app, monkeypatch):
    """본 페이지에는 본 때를 남긴다. 다 보면 더 걸지 않고, 드림이 페이지를 고치면 그 페이지부터 다시 본다."""
    for i in range(7):
        page(app, f"topic-{i}", f"- 주제 {i}의 사실")
    asked = reviewing(app, monkeypatch, answer())
    with app.db.raw_tx() as conn:
        conn.execute("delete from memory_jobs")
    assert review.enqueue_due(app) == 1
    done = worker.drain(app)
    assert [d["kind"] for d in done] == ["review"] * len(done) and 2 <= len(done) <= 7  # 한 번에 다섯 장까지 보고, 남으면 바로 이어서
    assert sorted({name for call in asked for name in call}) == sorted(pages(app))
    assert all(p["reviewed_at"] for p in pages(app).values()) and review.enqueue_due(app) == 0
    episodes.add_episode(
        app, account="acct", profile="personal", kind="event", body="[work/topic-3] 새로 들어온 사실", idempotency_key="chg"
    )
    assert review.enqueue_due(app) == 0  # 읽지 않은 노트가 있으면 드림이 먼저다
    dream.run(app, "acct", "personal")
    asked.clear()
    assert review.enqueue_due(app) == 1
    worker.drain(app)
    assert asked[0][0] == "work/topic-3" and review.enqueue_due(app) == 0


def test_review_has_a_daily_limit_and_can_be_turned_off(app, monkeypatch):
    for i in range(12):
        page(app, f"topic-{i}", f"- 주제 {i}의 사실")
    asked = reviewing(app, monkeypatch, answer())
    limited = dataclasses.replace(app, settings=app.settings.model_copy(update={"review_daily_runs": 2}))
    with app.db.raw_tx() as conn:
        conn.execute("delete from memory_jobs")
    assert review.enqueue_due(limited) == 1
    worker.drain(limited)
    assert len(asked) == 2 and review.enqueue_due(limited) == 0  # 오늘 몫을 다 썼다. 볼 페이지가 남아도 더 걸지 않는다
    with app.db.raw_tx() as conn:  # 하루가 지나면 다시 건다
        conn.execute("update memory_runs set started_at = started_at - interval '25 hours'")
    assert review.enqueue_due(limited) == 1
    for off in ({"review_daily_runs": 0}, {"dream_auto_apply": False}):
        assert review.enqueue_due(dataclasses.replace(app, settings=app.settings.model_copy(update=off))) == 0


def test_review_and_dream_do_not_run_together_on_one_profile(app):
    page(app, "a-one", "- 가 줄")
    with app.db.raw_tx() as conn:
        conn.execute("insert into memory_runs (account, profile) values ('acct', 'personal')")  # 드림이 도는 중
    with pytest.raises(dream.Busy):
        review.run(app, "acct", "personal")


def test_stats_show_pages_waiting_for_review(client, app, admin_h, monkeypatch):
    page(app, "a-one", "- 가 줄")
    page(app, "b-two", "- 나 줄")
    s = client.get("/api/memory/stats", headers=admin_h).json()
    assert (s["pages_to_review"], s["last_review_at"]) == (2, None)
    reviewing(app, monkeypatch, answer())
    review.run(app, "acct", "personal")
    s = client.get("/api/memory/stats", headers=admin_h).json()
    assert s["pages_to_review"] == 0 and s["last_review_at"] and s["last_dream_at"] is None
