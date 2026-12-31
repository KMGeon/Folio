"""나 프로필(공용 브리프): 드림이 승인 없이 고치되, 무엇을 올릴지는 코드가 노트의 출처와 세션으로 정한다."""

import json
import threading

import pytest

from folio_memory_server import cli
from folio_memory_server.ingest import episodes
from folio_memory_server.pages import cards, dream, profile_lines, profile_seed
from folio_memory_server.privacy import service as redact
from folio_memory_server.providers.llm.prompting import PromptLLM
from folio_memory_server.providers.llm.schemas import CardProposal, DreamOutput, PageWrite, ProfileOp, ProfileSeed, SeedItem

TABLE = "표로 보고하는 것을 좋아한다"
PROSE = "글로 풀어 보고하는 것을 좋아한다"


# ── 도우미 ──


def note(app, origin="user", session="s1", profile="personal", account="acct", body="노트"):
    with app.db.raw_tx() as conn:
        n = conn.execute("select count(*) as n from memory_episodes").fetchone()["n"]
    return episodes.add_episode(
        app, account=account, profile=profile, kind="note", body=body, idempotency_key=f"n{n}", origin=origin, session_id=session
    )[0]


def late_note(app, days):
    """꺼져 있던 기기가 늦게 올린, 며칠 전에 사용자가 한 말."""
    with app.db.raw_tx() as conn:
        return conn.execute(
            "insert into memory_episodes (account, profile, kind, body, idempotency_key, content_hash, origin, session_id, occurred_at) "
            "values ('acct','personal','note','예전 말','late','h','user','s0', now() - make_interval(days => %s)) returning id",
            (days,),
        ).fetchone()["id"]


def add(body, *ids, section="preference"):
    return ProfileOp(op="add", section=section, body=body, episode_ids=list(ids))


def revise(line, body, *ids):
    return ProfileOp(op="revise", line_ids=[line], body=body, episode_ids=list(ids))


def support(line, *ids):
    return ProfileOp(op="support", line_ids=[line], episode_ids=list(ids))


def merge(body, *lines):
    return ProfileOp(op="merge", line_ids=list(lines), body=body)


def dream_with(app, *ops, held=False, account="acct", profile="personal", during=None, reread_held=False, **out):
    """모델이 이 ops를 냈을 때의 드림 한 번. during: 모델이 답하는 동안 다른 쪽이 하는 일. reread_held: 보류 노트를 기다리지 않고 다시 읽는다."""
    seen = {}

    def model(prof, eps, pages, today, briefs=None, profile_lines=None):
        ids = [e["id"] for e in eps]
        seen["lines"] = profile_lines
        if during:
            during()
        answer = {"writes": [], "already_known": [], "kept": [] if held else ids, "held": ids if held else [], "cards": [], "summary": ""}
        return DreamOutput(**{**answer, "profile_ops": list(ops), **out}), None

    orig, app.llm.dream = app.llm.dream, model
    try:
        return {**dream.run(app, account, profile, reread_held=reread_held), "seen": seen.get("lines")}
    finally:
        app.llm.dream = orig


def shared(app, account="acct"):
    """공용 브리프의 지금 본문과 판 번호."""
    with app.db.raw_tx() as conn:
        r = conn.execute(
            "select body, version from memory_briefs where account=%s and scope='shared' order by version desc limit 1", (account,)
        ).fetchone()
    return (r["body"], r["version"]) if r else ("", 0)


def rows(app, account="acct"):
    with app.db.raw_tx() as conn:
        return conn.execute("select * from memory_profile_lines where account=%s order by id", (account,)).fetchall()


def states(app):
    return {r["body"]: (r["origin"], r["status"]) for r in rows(app)}


def line_id(app, body):
    return next(r["id"] for r in rows(app) if r["body"] == body)


def put_line(app, body, origin="user", days=0, status="active", section="preference"):
    """줄 하나를 표에 바로 넣는다. days: 마지막 근거가 며칠 전인가."""
    with app.db.raw_tx() as conn:
        return conn.execute(
            "insert into memory_profile_lines (account, section, body, origin, status, evidence_at) "
            "values ('acct', %s, %s, %s, %s, now() - make_interval(days => %s)) returning id",
            (section, body, origin, status, days),
        ).fetchone()["id"]


def write_shared(app, body):
    """사람이 공용 칸을 고친다 (웹·API와 같은 길)."""
    from folio_memory_server.pages import briefs

    with app.db.tx() as s:
        cid = briefs.edit_card(s, "acct", "shared", body, agent=None, base_version=None)
    return cards.decide(app, "acct", cid, True)


def big(i):
    """283자 줄. 한 구역에 10줄까지 들어가고 11줄이면 넘친다."""
    return f"{i:02d} " + "가" * 280


# ── 올리기 ──


def test_what_the_user_said_goes_in_right_away(client, app, admin_h):
    r = dream_with(app, add(TABLE, note(app)))
    assert shared(app) == (f"## 선호\n- {TABLE}", 1) and r["profile_changed"]
    listed = client.get("/api/memory/briefs", headers=admin_h).json()["scopes"][0]
    assert (listed["scope"], listed["edited_by"]) == ("shared", "dream")
    assert client.get("/api/memory/cards", headers=admin_h).json()["cards"] == []  # 승인을 기다리는 카드가 없다


def test_a_guess_needs_three_different_sessions(app):
    dream_with(app, add(TABLE, note(app, "inferred", "s1")))
    dream_with(app, support(line_id(app, TABLE), note(app, "inferred", "s2")))
    assert shared(app) == ("", 0) and states(app) == {TABLE: ("inferred", "candidate")}
    dream_with(app, support(line_id(app, TABLE), note(app, "inferred", "s3")))
    assert shared(app) == (f"## 선호\n- {TABLE}", 1) and states(app) == {TABLE: ("inferred", "active")}


@pytest.mark.parametrize("origin, session", [("inferred", "s1"), ("inferred", None), (None, None)])
def test_one_session_or_no_session_never_counts_as_three(app, origin, session):
    dream_with(app, add(TABLE, *[note(app, origin, session) for _ in range(4)]))
    assert shared(app) == ("", 0) and states(app) == {TABLE: ("inferred", "candidate")}


def test_a_note_without_a_session_does_not_make_up_the_third(app):
    dream_with(app, add(TABLE, *[note(app, "inferred", s) for s in ("s1", "s2", None)]))
    assert states(app) == {TABLE: ("inferred", "candidate")}


def test_orders_from_automation_are_not_evidence(app):
    dream_with(app, add(TABLE, *[note(app, "automation", f"s{i}") for i in range(4)]))
    assert rows(app) == [] and shared(app) == ("", 0)


def test_a_note_of_unknown_origin_is_not_the_users_word(app):
    dream_with(app, add(TABLE, note(app, None, "s1")))
    assert states(app) == {TABLE: ("inferred", "candidate")}


def test_the_users_word_lifts_a_guess(app):
    dream_with(app, add(TABLE, note(app, "inferred", "s1")))
    dream_with(app, support(line_id(app, TABLE), note(app, "user", "s1")))
    assert states(app) == {TABLE: ("user", "active")}


def test_a_guess_is_not_lifted_by_the_users_older_words(app):
    """모델이 예전에 읽은 사용자 노트를 새 짐작과 함께 근거로 대도, 새로 나온 것은 짐작뿐이다."""
    said = note(app)
    dream_with(app)
    dream_with(app, add(TABLE, said, note(app, "inferred", "s2")))
    dream_with(app, support(line_id(app, TABLE), said, note(app, "inferred", "s2")))
    assert shared(app) == ("", 0) and states(app) == {TABLE: ("inferred", "candidate")}


def test_notes_it_did_not_read_do_not_count_as_sessions(app):
    """옛 노트의 번호는 페이지마다 보이지만 글은 보이지 않는다. 모델이 그 번호를 섞어도 새 짐작 하나는 하나다."""
    olds = [note(app, "inferred", f"old{i}", body="배포는 수요일") for i in range(3)]
    dream_with(app)
    dream_with(app, add(TABLE, note(app, "inferred", "new"), *olds))
    dream_with(app, support(line_id(app, TABLE), note(app, "inferred", "new2"), *olds))
    assert shared(app) == ("", 0) and states(app) == {TABLE: ("inferred", "candidate")}


def test_the_same_words_are_not_added_twice(app):
    dream_with(app, add(TABLE, note(app)))
    dream_with(app, add(f"  {TABLE} ", note(app)), add(TABLE, note(app)))
    assert len(rows(app)) == 1 and shared(app)[1] == 1


# ── 기억해 ──


def remember(client, headers, body, **kw):
    r = client.post("/api/memory/episodes", headers=headers, json={"body": body, "idempotency_key": body, "profile": "personal", **kw})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_remembered_words_count_as_the_users_when_told_so(client, app, admin_h):
    dream_with(app, add(TABLE, remember(client, admin_h, "보고는 표로 해 줘", origin="user")))
    assert states(app) == {TABLE: ("user", "active")}
    dream_with(app, revise(line_id(app, TABLE), PROSE, remember(client, admin_h, "틀렸어, 이제 글로 풀어 보고해", origin="user")))
    assert shared(app)[0] == f"## 선호\n- {PROSE}"


@pytest.mark.parametrize("sent", [{}, {"origin": None}, {"origin": "inferred"}])
def test_remembered_words_are_a_guess_unless_told_otherwise(client, app, admin_h, sent):
    eid = remember(client, admin_h, "보고는 표로 하는 것 같다", **sent)
    dream_with(app, add(TABLE, eid))
    assert states(app) == {TABLE: ("inferred", "candidate")}
    with app.db.raw_tx() as conn:
        assert conn.execute("select origin from memory_episodes where id=%s", (eid,)).fetchone()["origin"] == sent.get("origin")


def test_a_client_cannot_send_other_origins(client, admin_h):
    r = client.post("/api/memory/episodes", headers=admin_h, json={"body": "x", "idempotency_key": "x", "origin": "automation"})
    assert r.status_code == 422


def mcp(client, headers, name, args):
    msg = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}
    return client.post("/mcp", headers=headers, json=msg).json()["result"]


@pytest.mark.parametrize(
    "sent, origin",
    [({"said_by_user": True}, "user"), ({"said_by_user": False}, "inferred"), ({}, None), ({"said_by_user": "true"}, None)],
)
def test_memory_remember_passes_on_who_said_it(client, app, admin_h, sent, origin):
    assert not mcp(client, admin_h, "memory_remember", {"text": "보고는 표로", **sent})["isError"]
    with app.db.raw_tx() as conn:
        assert conn.execute("select origin from memory_episodes").fetchone()["origin"] == origin


def test_memory_brief_keeps_the_brief_switch_of_the_token(client, app, make_key):
    dream_with(app, add(TABLE, note(app)))
    read = lambda **key: json.loads(mcp(client, make_key(agent="laptop", **key), "memory_brief", {})["content"][0]["text"])  # noqa: E731
    assert read(inject_briefs=False) == {"shared": "", "agent": "laptop", "agent_body": "", "agent_version": 0}
    assert TABLE in read(inject_briefs=True)["shared"]
    assert TABLE in read(inject_briefs=True, profile="work")["shared"]  # 다른 칸에 잠근 토큰도 나 프로필은 받는다


# ── 고치기 ──


def test_revised_words_leave_the_profile_but_stay_in_the_table(app):
    dream_with(app, add(TABLE, note(app)))
    dream_with(app, revise(line_id(app, TABLE), PROSE, note(app)))
    assert shared(app) == (f"## 선호\n- {PROSE}", 2)
    old, new = rows(app)
    assert (old["body"], old["status"], old["replaced_by"]) == (TABLE, "replaced", new["id"])
    with app.db.raw_tx() as conn:  # 이전 판도 남는다
        assert conn.execute("select body from memory_briefs where version=1").fetchone()["body"] == f"## 선호\n- {TABLE}"


def test_replaced_words_do_not_come_back_by_guessing(app):
    dream_with(app, add(TABLE, note(app)))
    dream_with(app, revise(line_id(app, TABLE), PROSE, note(app)))
    dream_with(app, add(TABLE, *[note(app, "inferred", f"g{i}") for i in range(3)]))
    assert shared(app) == (f"## 선호\n- {PROSE}", 2)
    dream_with(app, revise(line_id(app, PROSE), TABLE, note(app)))  # 사용자가 다시 말하면 돌아온다
    assert shared(app) == (f"## 선호\n- {TABLE}", 3)


def test_a_guess_cannot_change_what_the_user_said(app):
    said = note(app)
    dream_with(app, add(TABLE, said))
    lid = line_id(app, TABLE)
    dream_with(app, revise(lid, PROSE, *[note(app, "inferred", f"g{i}") for i in range(4)]))
    dream_with(app, revise(lid, PROSE, said, note(app, "inferred", "g9")))  # 옛말의 근거를 끼워 넣어도 안 된다
    assert shared(app) == (f"## 선호\n- {TABLE}", 1) and states(app) == {TABLE: ("user", "active")}


def test_a_reworded_guess_replaces_the_old_one_only_when_confirmed(app):
    lid = put_line(app, TABLE, "inferred")
    dream_with(app, revise(lid, PROSE, note(app, "inferred", "s1")))
    assert shared(app)[0] == f"## 선호\n- {TABLE}"  # 새 말은 아직 후보라 옛말이 자리를 지킨다
    dream_with(app, support(line_id(app, PROSE), note(app, "inferred", "s2"), note(app, "inferred", "s3")))
    assert shared(app)[0] == f"## 선호\n- {PROSE}" and states(app)[TABLE][1] == "replaced"


def test_a_pending_rewording_gives_way_when_the_user_confirms_the_old_words(app):
    lid = put_line(app, TABLE, "inferred")
    dream_with(app, revise(lid, PROSE, note(app, "inferred", "s1")))
    dream_with(app, support(lid, note(app, "user", "s2")))
    dream_with(app, support(line_id(app, PROSE), note(app, "inferred", "s3"), note(app, "inferred", "s4")))
    dream_with(app, add(PROSE, *[note(app, "inferred", f"s{i}") for i in (5, 6, 7)]))
    assert states(app) == {TABLE: ("user", "active"), PROSE: ("inferred", "replaced")}


def test_a_waiting_rewording_is_closed_when_the_user_says_something_else(app):
    lid = put_line(app, TABLE, "inferred")
    dream_with(app, revise(lid, "보고는 표로", note(app, "inferred", "a")))
    dream_with(app, revise(line_id(app, "보고는 표로"), "보고는 짧은 표로", note(app, "inferred", "a"), note(app, "inferred", "b")))
    dream_with(app, revise(lid, PROSE, note(app)))
    for i, body in enumerate(("보고는 표로", "보고는 짧은 표로")):  # 고치기 전 세션에 짐작 하나가 더해져도 올라가지 않는다
        dream_with(app, support(line_id(app, body), note(app, "inferred", f"c{i}")), add(body, note(app, "inferred", f"d{i}")))
    assert shared(app)[0] == f"## 선호\n- {PROSE}"
    assert {st for body, (_, st) in states(app).items() if body != PROSE} == {"replaced"}


def test_late_old_words_do_not_push_out_what_the_user_confirmed_since(app):
    lid = put_line(app, TABLE, "inferred", days=20)
    dream_with(app, revise(lid, PROSE, note(app, "inferred", "s1")))
    dream_with(app, support(lid, note(app, "user", "s2")))
    late = late_note(app, days=10)
    dream_with(app, support(line_id(app, PROSE), late), add(PROSE, late))
    assert shared(app)[0] == f"## 선호\n- {TABLE}" and states(app)[TABLE] == ("user", "active")


def test_a_waiting_rewording_is_closed_when_the_person_keeps_the_old_line(app):
    lid = put_line(app, TABLE, "inferred")
    dream_with(app, revise(lid, PROSE, note(app, "inferred", "a"), note(app, "inferred", "b")))
    write_shared(app, f"## 선호\n- {TABLE}\n- 사람이 더한 줄")
    dream_with(app, support(line_id(app, PROSE), note(app, "inferred", "c")))
    assert shared(app)[0] == f"## 선호\n- {TABLE}\n- 사람이 더한 줄"


def test_a_later_guess_does_not_shield_the_old_words(app):
    dream_with(app, add(TABLE, note(app)))
    lid = line_id(app, TABLE)
    said, guess = note(app), note(app, "inferred", "s2")  # 고쳐 말한 뒤에 AI가 옛말을 되풀이했다
    dream_with(app, support(lid, guess), revise(lid, PROSE, said))
    assert shared(app)[0] == f"## 선호\n- {PROSE}"


def test_old_words_that_arrive_late_do_not_undo_the_new_ones(app):
    late = late_note(app, days=1)
    lid = put_line(app, TABLE, "user")
    dream_with(app, revise(lid, PROSE, late), add("새 말", late))
    assert states(app) == {TABLE: ("user", "active"), "새 말": ("user", "active")}


def test_a_guess_reworded_twice_still_replaces_the_first(app):
    lid = put_line(app, TABLE, "inferred")
    dream_with(app, revise(lid, "두 번째 말", note(app, "inferred", "s1")))
    dream_with(app, revise(line_id(app, "두 번째 말"), "세 번째 말", *[note(app, "inferred", f"s{i}") for i in (2, 3, 4)]))
    assert shared(app)[0] == "## 선호\n- 세 번째 말"


def test_a_guess_cannot_replace_the_users_words_through_another_line(app):
    lid = put_line(app, TABLE, "inferred")
    put_line(app, "이미 올라간 말", "inferred")
    dream_with(app, revise(lid, PROSE, note(app, "inferred", "s1")))
    dream_with(app, support(lid, note(app, "user", "s2")))
    dream_with(app, revise(line_id(app, PROSE), "이미 올라간 말", note(app, "inferred", "s3")))
    assert states(app)[TABLE] == ("user", "active") and states(app)[PROSE][1] == "replaced"


def test_broken_ops_are_dropped(app):
    n = note(app)
    dream_with(
        app,
        ProfileOp(op="add", body=TABLE, episode_ids=[n]),  # 구역 없음
        add("  ", n),
        add("가" * 301, n),  # 한 줄이 자리를 다 차지하지 못하게
        add(TABLE),  # 근거 없음
        add(TABLE, 99999),  # 없는 노트
        revise(12345, TABLE, n),
        support(12345, n),
    )
    assert rows(app) == [] and shared(app) == ("", 0)


# ── 흔들리지 않기 ──


def test_ten_dreams_without_new_notes_change_nothing(app):
    """보류 노트를 몇 번을 다시 읽혀도, 모델이 매번 다른 op를 내도, 새로 읽는 노트가 없으면 글자 하나 바뀌지 않는다."""
    ids = [note(app), note(app, "inferred", "s2"), note(app, "inferred", "s3")]
    dream_with(app, add(TABLE, ids[0]), add("짐작", ids[1]), held=True)
    before, table = shared(app), rows(app)
    assert before[1] == 1
    lid = line_id(app, TABLE)
    for i in range(10):
        r = dream_with(
            app,
            add(f"또 다른 말 {i}", *ids),
            revise(lid, f"고친 말 {i}", *ids),
            support(line_id(app, "짐작"), *ids),
            merge("합침", lid, lid + 1),
            held=True,
            reread_held=True,
        )
        assert r["notes_read"] == 3 and not r["profile_changed"]
    assert shared(app) == before and rows(app) == table


def test_a_failed_dream_leaves_nothing_and_the_next_one_still_counts_the_note(app, monkeypatch):
    n = note(app)
    write = PageWrite(type="entity", slug="me", title="나", summary="s", current=TABLE, change="추가", episode_ids=[n])
    with monkeypatch.context() as m:
        m.setattr(app.embedder, "embed", lambda *a: (_ for _ in ()).throw(RuntimeError("down")))
        with pytest.raises(RuntimeError):
            dream_with(app, add(TABLE, n), writes=[write], kept=[])
    assert rows(app) == [] and shared(app) == ("", 0)
    dream_with(app, add(TABLE, n), writes=[write], kept=[])
    assert shared(app) == (f"## 선호\n- {TABLE}", 1)
    with app.db.raw_tx() as conn:  # 노트는 2계층 페이지에도 정리된다
        assert conn.execute("select current from memory_pages where slug='me'").fetchone()["current"] == TABLE


# ── 내려간 줄과 지운 줄 ──


def test_a_demoted_line_returns_only_with_new_evidence(app):
    held = note(app, "inferred", "s1")
    dream_with(app, held=True)
    lid = put_line(app, TABLE, "inferred", status="demoted")
    dream_with(app, support(lid, held), held=True)
    assert shared(app) == ("", 0)
    dream_with(app, support(lid, note(app, "inferred", "s2")))
    assert shared(app) == (f"## 선호\n- {TABLE}", 1)


def test_a_line_the_person_removed_returns_only_when_said_again(app):
    said_before = note(app)
    dream_with(app, add(TABLE, note(app)), add(PROSE, note(app)), kept=[])
    late = note(app)  # 지우기 전에 한 말인데 드림이 아직 읽지 않았다
    write_shared(app, f"## 선호\n- {PROSE}")
    lid = line_id(app, TABLE)
    assert states(app)[TABLE][1] == "removed"
    dream_with(app, support(lid, *[note(app, "inferred", f"g{i}") for i in range(3)]))
    dream_with(app, add(TABLE, said_before, late))
    dream_with(app, revise(lid, TABLE + ".", note(app, "inferred", "g5")))
    assert TABLE not in shared(app)[0]
    dream_with(app, support(lid, note(app)))
    assert TABLE in shared(app)[0] and states(app)[TABLE] == ("user", "active")


# ── 본문 만들기 ──


def test_sections_come_in_order_and_empty_ones_are_left_out(app):
    n = note(app)
    dream_with(app, add("끝까지 처리한다", n, section="correction"), add("노트북을 쓴다", n, section="me"))
    assert shared(app)[0] == "## 나\n- 노트북을 쓴다\n## 교정받은 것\n- 끝까지 처리한다"


def test_overflow_drops_old_guesses_then_old_words(app):
    put_line(app, big(0), "user", days=90)
    put_line(app, big(1), "inferred", days=5)
    put_line(app, big(2), "inferred", days=30)
    for i in range(3, 10):
        put_line(app, big(i), "user", days=20)
    dream_with(app, add(big(10), note(app)))
    assert [b for b, (_, st) in states(app).items() if st == "demoted"] == [big(2)]  # 더 오래된 짐작부터
    dream_with(app, add(big(11), note(app)))
    assert {b for b, (_, st) in states(app).items() if st == "demoted"} == {big(1), big(2)}
    dream_with(app, add(big(12), note(app)))  # 짐작이 없으면 가장 오래된 말
    assert {b for b, (_, st) in states(app).items() if st == "demoted"} == {big(0), big(1), big(2)}
    assert len(shared(app)[0]) <= 3000


def test_merge_is_taken_only_when_there_is_no_room(app):
    ids = [put_line(app, big(i), "user", days=i) for i in range(10)]
    joined = "합친 " + "가" * 280
    dream_with(app, merge(joined, ids[0], ids[1]), support(ids[5], note(app)))
    assert joined not in shared(app)[0]  # 아직 자리가 있다
    dream_with(app, add(big(10), note(app)), merge(joined, ids[0], ids[1]))
    got = states(app)
    assert joined in shared(app)[0] and (got[big(0)][1], got[big(1)][1]) == ("replaced", "replaced")
    assert "demoted" not in {st for _, st in got.values()}  # 합쳐서 자리가 나면 내리지 않는다


def test_merge_does_not_mix_a_guess_into_the_users_words(app):
    ids = [put_line(app, big(i), "user" if i else "inferred") for i in range(10)]
    dream_with(app, add(big(10), note(app)), merge("합침", ids[0], ids[1]))
    assert "합침" not in states(app) and states(app)[big(0)] == ("inferred", "demoted")


# ── 사람이 쓴 브리프 지키기 ──


def test_a_brief_written_by_a_person_is_left_alone_until_moved(app):
    write_shared(app, "사용자님. 한국어로 답한다.")
    for i in range(4):  # 짐작이 후보로도 쌓이지 않는다. 쌓이면 다음 드림이 옮긴 것으로 안다
        r = dream_with(app, add(TABLE, note(app)), add(PROSE, note(app, "inferred", f"s{i}")))
        assert r["seen"] is None
    assert shared(app) == ("사용자님. 한국어로 답한다.", 1) and rows(app) == []


def test_a_brief_written_while_the_dream_is_thinking_is_left_alone(app):
    dream_with(app, add(TABLE, note(app)), during=lambda: write_shared(app, "내가 쓴 지침"))
    assert shared(app) == ("내가 쓴 지침", 1) and rows(app) == []


def test_an_empty_brief_lets_the_dream_start(app):
    write_shared(app, "  \n")
    assert dream_with(app, add(TABLE, note(app)))["seen"] == []
    assert shared(app) == (f"## 선호\n- {TABLE}", 2)


def test_auto_apply_off_leaves_the_profile_alone(app, monkeypatch):
    monkeypatch.setattr(app, "settings", app.settings.model_copy(update={"dream_auto_apply": False}))
    assert dream_with(app, add(TABLE, note(app)))["seen"] is None
    assert rows(app) == [] and shared(app) == ("", 0)


def test_the_dream_waits_for_whoever_holds_the_shared_brief(app):
    """사람의 저장이 끝나기 전에 드림이 쓰려 하면 기다렸다가, 그 글을 보고 물러난다."""
    n = note(app)
    waiting = threading.Event()
    done = threading.Thread(target=lambda: dream_with(app, add(TABLE, n), during=waiting.set))
    with app.db.raw_tx() as conn:
        conn.execute("select pg_advisory_xact_lock(hashtextextended('brief:acct:shared', 0))")
        done.start()
        assert waiting.wait(10)
        done.join(0.5)
        assert done.is_alive()
        conn.execute("insert into memory_briefs (account, scope, body, version) values ('acct', 'shared', '내가 쓴 지침', 1)")
    done.join(10)
    assert not done.is_alive() and shared(app) == ("내가 쓴 지침", 1) and rows(app) == []


# ── 사람이 고치기 ──


def test_the_lines_follow_what_the_person_wrote(app):
    n = note(app, "inferred", "s1")
    dream_with(app, add(TABLE, n, note(app, "inferred", "s2"), note(app, "inferred", "s3")), add(PROSE, note(app)))
    r = write_shared(app, f"## 말투\n짧게 쓴다\n\n## 나\n* 노트북을 쓴다\n\n## 선호\n- {TABLE}\n")
    assert r == {"status": "applied", "brief_version": 2}
    assert states(app) == {
        TABLE: ("inferred", "active"),  # 그대로인 줄은 출처와 근거를 지킨다
        PROSE: ("user", "removed"),
        "말투: 짧게 쓴다": ("user", "active"),  # 모르는 제목은 줄 앞에 남긴다
        "노트북을 쓴다": ("user", "active"),
    }
    assert shared(app)[0] == f"## 나\n- 노트북을 쓴다\n## 선호\n- {TABLE}\n- 말투: 짧게 쓴다"
    with app.db.raw_tx() as conn:
        assert (
            conn.execute("select count(*) as n from memory_profile_evidence where line_id=%s", (line_id(app, TABLE),)).fetchone()["n"] == 3
        )
    before = shared(app)
    dream_with(app)
    assert shared(app) == before


def test_a_title_on_top_changes_no_line(app):
    dream_with(app, add(TABLE, *[note(app, "inferred", f"s{i}") for i in range(3)]), add("노트북을 쓴다", note(app), section="me"))
    before, body = states(app), shared(app)[0]
    write_shared(app, f"# 내 프로필\n{body}")
    assert states(app) == before and shared(app)[0] == body


def put(client, headers, body, base=None, scope="shared"):
    return client.put("/api/memory/brief", headers=headers, json={"scope": scope, "body": body, "base_version": base})


@pytest.mark.parametrize("started", ["active", "candidate"])
@pytest.mark.parametrize(
    "text",
    [
        "## 일하는 방식\n" + "\n".join(f"- {i:02d}번 규칙 " + "가" * 80 for i in range(50)),
        "# 나의 작업 지침 모음\n## 코드를 쓸 때 지켜 줄 것\n" + "\n".join(f"- {i:02d} " + "가" * 28 for i in range(80)),  # 3,000자보다 짧다
        "가나다 " * 800,
    ],
    ids=["긴 글", "제목이 붙어 길어지는 글", "긴 한 문단"],
)
def test_text_that_does_not_fit_is_refused_not_cut(client, app, admin_h, started, text):
    put_line(app, TABLE, status=started)
    if started == "active":
        write_shared(app, f"## 선호\n- {TABLE}")
    before, table = shared(app), rows(app)
    r = put(client, admin_h, text, before[1])
    assert r.status_code == 422 and "3,000자" in r.json()["detail"] and "넘" in r.json()["detail"]
    assert shared(app) == before and rows(app) == table
    assert client.get("/api/memory/cards", headers=admin_h).json()["cards"] == []  # 승인을 기다리는 카드로도 남지 않는다


def test_a_person_can_write_while_only_guesses_are_waiting(client, app, admin_h):
    dream_with(app, add(TABLE, note(app, "inferred", "s1")))
    assert put(client, admin_h, "내가 쓴 첫 줄\n## 나\n- 노트북을 쓴다", 0).json() == {"status": "applied", "brief_version": 1}
    assert shared(app)[0] == "## 나\n- 노트북을 쓴다\n## 선호\n- 내가 쓴 첫 줄"
    assert states(app)[TABLE] == ("inferred", "candidate")


def test_each_scope_tells_its_own_limit(client, app, admin_h):
    limits = lambda: {x["scope"]: x["limit"] for x in client.get("/api/memory/briefs", headers=admin_h).json()["scopes"]}  # noqa: E731
    put(client, admin_h, "- 도구", scope="laptop")
    assert limits() == {"shared": 6000, "laptop": 6000}
    assert put(client, admin_h, "가" * 4000).json()["status"] == "applied"  # 옮기기 전에는 예전처럼 쓴 그대로
    dream_with(app, add(TABLE, note(app, account="other")), account="other")
    assert limits()["shared"] == 6000
    write_shared(app, "")
    dream_with(app, add(TABLE, note(app, "inferred")))
    assert limits() == {"shared": 3000, "laptop": 6000}
    assert client.get("/api/memory/briefs", headers=admin_h).json()["limit"] == 6000


def test_an_old_card_that_does_not_fit_keeps_waiting(client, app, admin_h):
    dream_with(app, add(TABLE, note(app)))
    with app.db.raw_tx() as conn:
        cid = conn.execute(
            "insert into memory_cards (account, profile, kind, title, reason, payload) values ('acct','personal','brief_edit','t','r',%s) returning id",
            (json.dumps({"scope": "shared", "body": "가" * 4000}),),
        ).fetchone()["id"]
    r = client.post(f"/api/memory/cards/{cid}/approve", headers=admin_h)
    assert r.status_code == 409 and "3,000자" in r.json()["detail"]
    assert shared(app) == (f"## 선호\n- {TABLE}", 1)
    assert len(client.get("/api/memory/cards", headers=admin_h).json()["cards"]) == 1


def test_an_edit_during_the_dream_keeps_both(app):
    dream_with(app, add(TABLE, note(app)), add(PROSE, note(app)))
    lid = line_id(app, PROSE)
    n = note(app)
    edit = lambda: write_shared(app, f"## 선호\n- {TABLE}\n- 사람이 더한 줄")  # noqa: E731
    dream_with(app, add("드림이 더한 줄", n), support(lid, n), during=edit)
    assert shared(app) == (f"## 선호\n- {TABLE}\n- 사람이 더한 줄\n- 드림이 더한 줄", 3)  # 그사이 지운 줄은 되살리지 않는다


def test_an_old_shared_card_moves_the_lines_when_approved(app):
    dream_with(app, add(TABLE, note(app)))
    with app.db.raw_tx() as conn:
        cid = conn.execute(
            "insert into memory_cards (account, profile, kind, title, reason, payload) values ('acct','personal','brief_edit','t','r',%s) returning id",
            (json.dumps({"scope": "shared", "body": "- 승인한 줄"}),),
        ).fetchone()["id"]
    dream_with(app, held=True)
    assert shared(app)[1] == 1  # 드림은 쌓인 카드를 건드리지 않는다
    assert cards.decide(app, "acct", str(cid), True)["status"] == "applied"
    assert shared(app)[0] == "## 선호\n- 승인한 줄" and states(app)[TABLE][1] == "removed"


def test_the_dream_cannot_make_a_card_for_the_shared_brief(app):
    ids = [note(app, session=f"s{i}") for i in range(5)]
    payload = json.dumps({"scope": "shared", "body": "x", "evidence_episode_ids": ids})
    r = dream_with(app, cards=[CardProposal(kind="brief_edit", title="t", reason="r", payload_json=payload)])
    assert r["cards"] == 0 and shared(app) == ("", 0)


# ── 격리 ──


def test_other_accounts_and_work_notes_do_not_reach_the_profile(app):
    dream_with(app, add(TABLE, note(app)))
    mine = line_id(app, TABLE)
    work, other = note(app, profile="work"), note(app, account="other")
    dream_with(app, add("회사 이야기", work), profile="work")
    dream_with(app, revise(mine, "남이 고침", other), add("남의 말", other), account="other")
    dream_with(app, add("섞인 말", work, other), during=None)  # personal에는 새 노트가 없다
    fresh = note(app, "inferred", "s9")
    dream_with(app, add("짐작", fresh, work, other))  # 남의 노트와 work 노트는 근거로 세지 않는다
    assert shared(app) == (f"## 선호\n- {TABLE}", 1)
    assert states(app) == {TABLE: ("user", "active"), "짐작": ("inferred", "candidate")}
    assert shared(app, "other") == ("## 선호\n- 남의 말", 1)


# ── 옮기기 (profile-seed) ──

BRIEF = "## 호칭\n- 사용자님이라고 부른다\n- 비밀값을 출력하지 않는다\n- 12-21부터 휴가\n- 분류하지 못한 줄"


def seed_ready(app, monkeypatch):
    write_shared(app, BRIEF)
    with app.db.raw_tx() as conn:
        conn.execute(
            "insert into memory_pages (account, profile, type, slug, title, summary, current) "
            "values ('acct','personal','entity','me','나','s','노트북을 쓴다'), ('acct','work','work','x','x','s','회사 일')"
        )
    asked = []

    def model(text):
        asked.append(text)
        return ProfileSeed(
            items=[
                SeedItem(to="profile", section="preference", body="호칭은 사용자님", source_ids=["S1", "S2"]),
                SeedItem(to="profile", section="me", body="노트북을 쓴다", source_ids=["M1"]),
                SeedItem(to="profile", section="me", body="지어낸 말", source_ids=["S99"]),
                SeedItem(to="rule", section=None, body="비밀값 규칙", source_ids=["S3"]),
                SeedItem(to="drop", section=None, body="휴가", source_ids=["S4"]),
            ]
        ), None

    monkeypatch.setattr(app.llm, "seed_profile", model)
    return asked


def test_seed_shows_first_and_writes_only_when_told(app, monkeypatch):
    asked = seed_ready(app, monkeypatch)
    plan = profile_seed.preview(app, "acct")
    r = plan.report
    assert r.body == "## 나\n- 노트북을 쓴다\n## 선호\n- 호칭은 사용자님"
    assert (r.rules, r.dropped, r.left) == (["- 비밀값을 출력하지 않는다"], ["- 12-21부터 휴가"], ["- 분류하지 못한 줄"])
    assert "회사 일" not in asked[0] and "노트북을 쓴다" in asked[0]
    assert shared(app) == (BRIEF, 1) and rows(app) == []

    profile_seed.apply(app, "acct", plan)
    assert shared(app) == (r.body, 2)
    assert states(app) == {"호칭은 사용자님": ("user", "active"), "노트북을 쓴다": ("inferred", "active")}
    with app.db.raw_tx() as conn:  # 이전 판은 그대로 남는다
        assert conn.execute("select body from memory_briefs where version=1").fetchone()["body"] == BRIEF
    with pytest.raises(profile_seed.SeedError, match="이미"):
        profile_seed.preview(app, "acct")
    with pytest.raises(profile_seed.SeedError, match="이미"):
        profile_seed.apply(app, "acct", plan)
    assert len(asked) == 1 and shared(app)[1] == 2  # 반영은 모델을 다시 부르지 않는다

    dream_with(app, add(TABLE, note(app)))  # 옮긴 뒤에는 드림이 고친다
    assert TABLE in shared(app)[0]


@pytest.mark.parametrize("changed", ["brief", "me"])
def test_seed_stops_when_the_source_changed_meanwhile(app, monkeypatch, changed):
    seed_ready(app, monkeypatch)
    plan = profile_seed.preview(app, "acct")
    if changed == "brief":
        write_shared(app, BRIEF)  # 글이 같아도 판이 다르다
    else:
        with app.db.raw_tx() as conn:  # 가리기처럼 판 번호는 그대로고 글만 바뀐다
            conn.execute("update memory_pages set current = '[가림]을 쓴다' where slug = 'me'")
    before = shared(app)
    with pytest.raises(profile_seed.SeedError, match="그사이"):
        profile_seed.apply(app, "acct", plan)
    assert shared(app) == before and rows(app) == []


def test_seed_does_not_empty_the_brief(app, monkeypatch):
    seed_ready(app, monkeypatch)
    monkeypatch.setattr(app.llm, "seed_profile", lambda text: (ProfileSeed(items=[]), None))
    plan = profile_seed.preview(app, "acct")
    assert len(plan.report.left) == 6
    with pytest.raises(profile_seed.SeedError, match="없"):
        profile_seed.apply(app, "acct", plan)
    assert shared(app) == (BRIEF, 1)


def test_seed_accounts_for_rules_written_as_headings(app, monkeypatch):
    write_shared(app, "# 비밀값은 출력하지 않는다\n- 사용자님이라고 부른다\n## 표로 보고한다")
    items = [
        SeedItem(to="profile", section="preference", body="사용자님이라고 부른다", source_ids=["S2"]),
        SeedItem(to="profile", section="preference", body="표로 보고한다", source_ids=["S3"]),
    ]
    monkeypatch.setattr(app.llm, "seed_profile", lambda text: (ProfileSeed(items=items), None))
    r = profile_seed.preview(app, "acct").report
    assert r.body == "## 선호\n- 사용자님이라고 부른다\n- 표로 보고한다" and r.left == ["# 비밀값은 출력하지 않는다"]


@pytest.fixture
def seed_cli(app, monkeypatch):
    monkeypatch.setattr(cli.config, "load", lambda: app.settings)
    monkeypatch.setattr(cli.container, "build", lambda s: app)
    monkeypatch.setattr(app, "close", lambda: None, raising=False)
    return lambda *args: cli.main(["profile-seed", *args])


def test_seed_command_applies_what_it_showed(app, monkeypatch, capsys, seed_cli, tmp_path):
    asked = seed_ready(app, monkeypatch)
    plan = tmp_path / "plan.json"
    plan.write_text("옛 파일")
    plan.chmod(0o644)
    assert seed_cli("--account", "acct", "--plan", str(plan)) == 0
    out = capsys.readouterr().out
    for text in ("미리보기", "호칭은 사용자님", "비밀값을 출력하지 않는다", "12-21부터 휴가", "분류하지 못한 줄", str(plan)):
        assert text in out
    assert shared(app)[1] == 1 and plan.stat().st_mode & 0o777 == 0o600
    assert seed_cli("--account", "other", "--apply", "--plan", str(plan)) == 1  # 다른 계정의 계획
    assert "acct" in capsys.readouterr().err
    assert seed_cli("--account", "acct", "--apply", "--plan", str(plan)) == 0
    assert shared(app)[0] in out and shared(app)[1] == 2 and len(asked) == 1
    assert seed_cli("--account", "acct", "--apply", "--plan", str(plan)) == 1
    assert "이미" in capsys.readouterr().err


def test_seed_command_refuses_without_a_good_plan(app, monkeypatch, capsys, seed_cli, tmp_path):
    seed_ready(app, monkeypatch)
    with pytest.raises(SystemExit):
        seed_cli("--account", "acct", "--apply")
    assert "--plan" in capsys.readouterr().err
    bad = tmp_path / "bad.json"
    bad.write_text("{}")
    for path in (bad, tmp_path / "none.json"):
        assert seed_cli("--account", "acct", "--apply", "--plan", str(path)) == 1
        assert str(path) in capsys.readouterr().err
    assert seed_cli("--account", "acct") == 0  # 파일 없이 보기만 할 수도 있다
    assert shared(app) == (BRIEF, 1) and rows(app) == []


def test_seed_says_which_account_it_looked_at(app, capsys, seed_cli):
    assert seed_cli("--account", "no-such-login") == 1
    assert "no-such-login" in capsys.readouterr().err


# ── 가리기와 지우기 ──


def leaks(app, text):
    tables = ("memory_profile_lines", "memory_briefs", "memory_cards")
    with app.db.raw_tx() as conn:
        return [
            t
            for t in tables
            if conn.execute(f"select count(*) as n from {t} x where to_jsonb(x)::text like %s", (f"%{text}%",)).fetchone()["n"]
        ]


def test_redact_reaches_the_lines_and_every_version(app):
    eid = note(app, body="비번은 hunter2")
    dream_with(app, add("비번은 hunter2", eid))
    dream_with(app, add(TABLE, note(app)))  # 다음 드림의 판과 카드에도 그 줄이 실린다
    dream_with(app, revise(line_id(app, "비번은 hunter2"), "새 비번은 hunter2!", note(app)))
    redact.redact_episode(app, "acct", eid, ["hunter2"], "secret")
    assert leaks(app, "hunter2") == []
    before = shared(app)
    assert before[0] == f"## 선호\n- {TABLE}\n- 새 비번은 [가림]!"
    dream_with(app, add(TABLE, note(app)))
    assert shared(app) == before


def test_redacting_the_whole_note_takes_its_lines_away(app):
    eid = note(app)
    dream_with(app, add("숨길 말", eid), add(TABLE, note(app)))
    redact.redact_episode(app, "acct", eid, [], "통째로")
    assert leaks(app, "숨길 말") == []
    assert shared(app) == (f"## 선호\n- {TABLE}", 2)  # 판 번호가 올라, 가리기 전에 읽은 글로 저장하면 stale이다


def test_a_note_redacted_while_the_dream_is_thinking_is_not_used(app):
    eid = note(app, body="비번은 hunter2")
    dream_with(app, add("비번은 hunter2", eid), during=lambda: redact.redact_episode(app, "acct", eid, ["hunter2"], "secret"))
    assert leaks(app, "hunter2") == [] and rows(app) == []


@pytest.mark.parametrize("phrases", [["hunter2"], []])
def test_a_line_redacted_while_the_dream_is_thinking_is_not_reworded(app, phrases):
    """가리기 전에 본 줄을 다른 노트로 고쳐 쓴 글에는 가린 말이 남는다. 그 op만 버리고 나머지는 받는다."""
    eid = note(app, body="사내 서버는 hunter2")
    dream_with(app, add("사내 서버는 hunter2", eid))
    fresh = note(app)
    dream_with(
        app,
        revise(line_id(app, "사내 서버는 hunter2"), "사내 서버는 hunter2이고 서울에 있다", fresh),
        add(TABLE, fresh),
        during=lambda: redact.redact_episode(app, "acct", eid, phrases, "secret"),
    )
    assert leaks(app, "hunter2") == [] and TABLE in shared(app)[0]


def test_redact_finds_the_phrase_in_lines_that_came_from_elsewhere(app):
    """가리는 노트와 근거로 이어지지 않은 줄도, 노트 뒤에 쓴 판에 실렸으면 가린다. 지금 본문은 줄로 다시 만들기 때문이다."""
    dream_with(app, add("사내 서버는 hunter2", note(app)), add("내려갈 hunter2", note(app)))
    write_shared(app, shared(app)[0] + "\n- 사람이 쓴 hunter2")
    later = note(app, body="hunter2에 배포했다")
    dream_with(app, add(TABLE, later))
    redact.redact_episode(app, "acct", later, ["hunter2"], "secret")
    assert "hunter2" not in shared(app)[0] and "사내 서버는 [가림]" in shared(app)[0]
    dream_with(app, add(PROSE, note(app)))  # 다음 드림이 다시 만들어도 되살아나지 않는다
    assert "hunter2" not in shared(app)[0] and PROSE in shared(app)[0]


@pytest.mark.parametrize("status", ["candidate", "demoted", "removed"])
def test_redact_covers_lines_that_may_come_back(app, status):
    lid = put_line(app, "사내 서버는 hunter2", "inferred", status=status)
    eid = note(app, body="hunter2에 배포했다")
    dream_with(app)
    redact.redact_episode(app, "acct", eid, ["hunter2"], "secret")
    dream_with(app, support(lid, note(app)))
    assert shared(app)[0] == "## 선호\n- 사내 서버는 [가림]"


def test_redact_leaves_older_words_alone(app):
    """노트보다 먼저 쓴 판은 그대로 둔다 (브리프의 규칙). 그 판에만 실린 줄도 같다."""
    dream_with(app, add("서울에서 일한다", note(app)))
    eid = note(app, body="서울 출장")
    dream_with(app)
    redact.redact_episode(app, "acct", eid, ["서울"], "s")
    assert shared(app) == ("## 선호\n- 서울에서 일한다", 1) and states(app) == {"서울에서 일한다": ("user", "active")}

    dream_with(app, revise(line_id(app, "서울에서 일한다"), "부산에서 일한다", note(app)))
    eid = note(app, body="서울 출장 또")
    dream_with(app, add(TABLE, eid))
    redact.redact_episode(app, "acct", eid, ["서울"], "s")
    assert states(app)["서울에서 일한다"] == ("user", "replaced")


def test_text_opened_before_a_redaction_cannot_be_saved(client, app, admin_h):
    eid = note(app, body="비번은 hunter2")
    dream_with(app, add("비번은 hunter2", eid))
    put(client, admin_h, "- 비번은 hunter2", scope="laptop")
    put(client, admin_h, "- 관계없는 칸", scope="home-server")
    text, version = shared(app)
    redact.redact_episode(app, "acct", eid, ["hunter2"], "secret")
    assert put(client, admin_h, f"{text}\n- 사람 줄", version).json() == {"status": "stale"}
    assert put(client, admin_h, "- 비번은 hunter2\n- 더한 줄", 1, "laptop").json() == {"status": "stale"}
    assert leaks(app, "hunter2") == []  # 받지 않은 글을 카드에도 남기지 않는다
    now = {x["scope"]: x for x in client.get("/api/memory/briefs", headers=admin_h).json()["scopes"]}
    assert now["home-server"]["version"] == 1 and now["shared"]["edited_by"] == "dream"
    assert put(client, admin_h, "- 다시 읽고 고침", now["shared"]["version"]).json()["status"] == "applied"


def test_purging_personal_takes_the_profile_with_it(app, monkeypatch):
    seed_ready(app, monkeypatch)
    profile_seed.apply(app, "acct", profile_seed.preview(app, "acct"))
    dream_with(app, add(TABLE, note(app)))
    dream_with(app, add("남의 말", note(app, account="other")), account="other")
    redact.purge_profile(app, "acct", "work")
    assert TABLE in shared(app)[0]
    redact.purge_profile(app, "acct", "personal")
    assert rows(app) == [] and leaks(app, TABLE) == []
    assert shared(app) == (BRIEF, 1)  # 사람이 옮기기 전에 쓴 판은 남는다
    assert shared(app, "other")[0] == "## 선호\n- 남의 말"


# ── 지시문 ──


def test_the_model_is_shown_the_lines_it_may_change(app):
    asked = []

    class Recorder(PromptLLM):
        def _parse(self, model, system, user, schema, purpose, max_tokens):
            asked.append(user)
            return schema(writes=[], already_known=[], kept=[], held=[], cards=[], summary=""), None

    put_line(app, TABLE)
    put_line(app, "짐작", "inferred", status="candidate")
    put_line(app, "옛말", status="replaced")
    note(app)
    note(app, profile="work")
    orig, app.llm = app.llm, Recorder("m", "m")
    try:
        dream.run(app, "acct", "personal")
        dream.run(app, "acct", "work")
    finally:
        app.llm = orig
    personal, work = asked
    assert f"줄 id=1 (preference, active, user): {TABLE}" in personal and "(preference, candidate, inferred): 짐작" in personal
    assert "옛말" not in personal and "프로필을 고칠 수 없다" not in personal
    assert "프로필을 고칠 수 없다" in work and TABLE not in work


# ── 규칙만 (DB 없이) ──


@pytest.mark.parametrize(
    "text",
    [
        "## 나\n- 노트북을 쓴다\n## 선호\n- 표로 보고한다\n- 말투: 짧게",
        "",
    ],
)
def test_reading_back_what_was_made_gives_the_same_text(text):
    lines = [profile_lines.Line(section=s, body=b, origin="user", status="active", evidence_at=None) for s, b in profile_lines.parse(text)]
    assert profile_lines.render(lines) == text


def test_free_text_is_split_without_losing_words():
    text = "머리말 한 줄\n# 문서\n## 말투\n- 존댓말\n  - **짧게**\n---\n## 나\n1. 서울 시간대\n### 기기\n노트북"
    assert profile_lines.parse(text) == [
        ("preference", "머리말 한 줄"),
        ("preference", "문서 > 말투: 존댓말"),
        ("preference", "문서 > 말투: **짧게**"),
        ("me", "1. 서울 시간대"),  # 아는 구역을 감싼 제목은 붙이지 않는다
        ("me", "기기: 노트북"),
    ]


def test_a_heading_with_nothing_under_it_is_a_line():
    text = "# 표로 답한다\n# 문서\n## 말투\n### 존댓말을 쓴다\n# 나\n## 노트북을 쓴다\n# 선호\n# 끝까지 한다"
    assert profile_lines.parse(text) == [
        ("preference", "표로 답한다"),
        ("preference", "문서 > 말투: 존댓말을 쓴다"),
        ("me", "노트북을 쓴다"),
        ("preference", "끝까지 한다"),
    ]
