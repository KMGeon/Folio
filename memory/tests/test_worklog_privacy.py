"""가리기와 칸 지우기가 한 일까지 닿는다. AI가 답하는 사이에 가려도 가린 글이 되살아나지 않는다."""

from __future__ import annotations

import json
import threading
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select, update
from test_worklog_make import DAY, MONDAY, _answer, _hide, at, body, merge, piece, saved, say, sent_to, small, titles
from test_worklog_make import asked as asked  # 픽스처
from test_worklog_worker import jobs, queued

from folio_memory_server.db.models import Episode, RawLine, Worklog
from folio_memory_server.ingest import episodes
from folio_memory_server.privacy import service as privacy
from folio_memory_server.providers.llm.schemas import ProjectLine, StepLine, WorkDay, WorkPieces, WorkWeek
from folio_memory_server.shared import queue
from folio_memory_server.worker import runner
from folio_memory_server.worklog import clock, day, store, week

SECRET = "hunter2"
BEFORE = DAY - timedelta(days=1)
ASKS = ("work_pieces", "work_day", "work_week")
BOTH_WAYS = pytest.mark.parametrize("phrases", [[SECRET], []], ids=["phrase", "whole"])


@pytest.fixture(autouse=True)
def today(monkeypatch):
    real = clock.today
    monkeypatch.setattr(clock, "today", lambda zone, now=None: real(zone, now) if now else DAY + timedelta(days=1))


@pytest.fixture
def get(client, make_key):
    h = make_key()

    def _get(on: date = DAY, path: str = "") -> dict:
        r = client.get(f"/api/memory/worklog{path}", params={"day": on.isoformat()}, headers=h)
        assert r.status_code == 200, r.text
        return r.json()

    return _get


def note(app, text: str, session: str | None = None, evidence: tuple[int, ...] = ()) -> int:
    """그 줄들에서 나온 노트."""
    with app.db.tx() as s:
        uuids = list(s.scalars(select(RawLine.line_uuid).where(RawLine.id.in_(evidence)).order_by(RawLine.id)))
    key = f"{text}:{session}"
    return episodes.add_episode(
        app, account="acct", profile="personal", kind="note", body=text, idempotency_key=key, session_id=session, line_uuids=uuids
    )[0]


def make(app, account: str = "acct", profile: str = "personal", days: tuple[date, ...] = (DAY,)) -> None:
    for on in days:
        day.run(app, account, profile, on)
    week.run(app, account, profile, MONDAY)


def rows(app) -> dict[tuple[str, str, str, str], tuple]:
    """저장된 정리 전부: (계정, 칸, day·week, 날) → 칸들."""
    with app.db.tx() as s:
        found = s.scalars(select(Worklog).order_by(Worklog.id))
        return {(w.account, w.profile, w.span, w.day.isoformat()): (w.read, w.pieces, w.body, w.stale, w.generated_at) for w in found}


def leaked(app) -> bool:
    return SECRET in json.dumps(list(rows(app).values()), default=str, ensure_ascii=False)


def masked(value):
    return json.loads(json.dumps(value, ensure_ascii=False).replace(SECRET, "[가림]"))


def say_it_everywhere(app, monkeypatch, word: str) -> None:
    """AI가 답의 글마다 그 말을 적는다."""
    rest = {"detail": f"{word} 설명", "outputs": [f"{word} 파일"], "todos": [f"{word} 지우기"], "decisions": [f"{word} 쓰지 않기"]}
    found = piece(f"{word} 넣었다", 1, 9, steps=[StepLine(line=1, text=f"{word} 넣음")], **rest)
    _answer(app, monkeypatch, "work_pieces", WorkPieces(pieces=[found]))
    _answer(app, monkeypatch, "work_day", WorkDay(summary=f"{word} 하루", entries=[merge(f"{word} 넣었다", 1, **rest)]))
    said = [ProjectLine(project="shop", text=f"{word} 문장")]
    _answer(app, monkeypatch, "work_week", WorkWeek(summary=f"{word} 한 주", projects=said, closed_todo_ids=[1]))


# ── 문구로 가리기 ──


def test_phrase_disappears_from_worklogs(app, monkeypatch, get):
    with monkeypatch.context() as told:
        say_it_everywhere(app, told, SECRET)
        for account in ("acct", "other"):
            say(app, "s1", (at(10), "user", f"비번은 {SECRET}"), (at(10, 5), "assistant", "넣었습니다"), account=account)
            make(app, account)
    before = rows(app)
    mine, other = ({k: v for k, v in before.items() if k[0] == account} for account in ("acct", "other"))
    assert len(mine) == len(other) == 2 and get(MONDAY, "/week")["todos"] == []  # 그 주 안에서 끝난 남은 일

    eid = note(app, f"비번은 {SECRET}", "s1")  # 정리를 만든 뒤에 뽑은 노트
    privacy.redact_episode(app, "acct", eid, [SECRET], "secret")

    after = rows(app)
    assert {k: after[k] for k in other} == other
    for k, (read, pieces, made, stale, generated_at) in mine.items():  # 글만 바뀌고 읽은 줄·시각·만든 때는 그대로다
        assert after[k] == (read, masked(pieces), masked(made), stale, generated_at)
        assert SECRET in json.dumps([pieces, made]) and SECRET not in json.dumps(after[k][:3])
    work = body(app)["entries"][0]
    assert (work["title"], work["steps"][0]["text"]) == ("[가림] 넣었다", "[가림] 넣음")
    assert work["blocks"] == [[at(10).astimezone(UTC).isoformat(), at(10, 5).astimezone(UTC).isoformat()]]
    assert get()["summary"] == ["[가림] 하루"]
    seen = get(MONDAY, "/week")
    assert (seen["summary"], seen["projects"][0]["text"], seen["todos"]) == (["[가림] 한 주"], "[가림] 문장", [])


def test_masked_talk_is_read_again_without_the_phrase(app, asked):
    say(app, "s1", (at(10), "user", f"비번은 {SECRET}"), (at(10, 5), "assistant", "넣었습니다"))
    make(app)
    privacy.redact_episode(app, "acct", note(app, f"비번은 {SECRET}", "s1"), [SECRET], "secret")
    say(app, "s1", (at(11), "user", "배포해 줘"))
    asked.pieces.clear()
    make(app)
    assert [[ln["text"] for ln in given] for (given,) in asked.pieces] == [["넣었습니다", "배포해 줘"]]
    assert not leaked(app)


def test_phrase_of_a_note_without_a_talk(app, monkeypatch):
    """대화 id가 없는 노트는 노트보다 나중에 만든 정리에서 찾는다. 아직 합치지 못한 조각도 남기지 않는다."""
    eid = note(app, f"비번은 {SECRET}")
    say_it_everywhere(app, monkeypatch, SECRET)
    for on, session in ((BEFORE, "s1"), (DAY, "s2")):
        say(app, session, (at(10, on=on), "user", "비번을 넣어 줘"))
    day.run(app, "acct", "personal", BEFORE)

    def down(*_):
        raise RuntimeError("AI가 답하지 않습니다")

    with monkeypatch.context() as broken:
        broken.setattr(app.llm, "work_day", down)
        with pytest.raises(RuntimeError):
            day.run(app, "acct", "personal", DAY)
    assert leaked(app)
    privacy.redact_episode(app, "acct", eid, [SECRET], "secret")
    assert not leaked(app) and len(rows(app)) == 3


def test_phrase_like_a_date_keeps_the_times(app, monkeypatch, get):
    say_it_everywhere(app, monkeypatch, "2026")
    say(app, "talk-2026", (at(10), "user", "2026 계획"), (at(10, 40), "assistant", "세웠습니다"), repo="plan-2026")
    make(app)
    was, was_week = get(), get(MONDAY, "/week")
    privacy.redact_episode(app, "acct", note(app, "2026 계획", "talk-2026"), ["2026"], "date")
    now, now_week = get(), get(MONDAY, "/week")

    (a,), (b,) = was.pop("entries"), now.pop("entries")
    assert (b["title"], b["steps"][0]["text"], now["summary"]) == ("[가림] 넣었다", "[가림] 넣음", ["[가림] 하루"])
    same = ("key", "repo", "start", "end", "minutes", "blocks", "sources")
    assert {k: b[k] for k in same} == {k: a[k] for k in same} and b["steps"][0]["at"] == a["steps"][0]["at"]
    assert (now["starts_at"], now["minutes"], now["colors"]) == (was["starts_at"], was["minutes"], ["plan-2026"])
    assert [(d["day"], d["bars"]) for d in now_week["days"]] == [(d["day"], d["bars"]) for d in was_week["days"]]
    row = saved(app)
    assert row is not None and [set(row.read), {row.pieces[0]["session"]}, set(body(app)["entries"][0]["sessions"])] == [{"talk-2026"}] * 3


def test_a_phrase_cut_by_the_limit_is_hidden_too(app, monkeypatch):
    """저장할 때 한도에서 잘린 글에는 문구의 앞부분만 남아 있다."""
    key = "Q7dLm" + "지어낸값" * 12
    cut, whole = f"{'가' * 72} 키 {key}", f"키 {key} 넣음"
    kept = [f"{'나' * 116}Q7d…", "Q7dLm이라는 이름", f"{'다' * 130}"]  # 세 글자만 겹친 꼬리, 잘리지 않은 글, 문구와 상관없이 잘린 글
    _answer(app, monkeypatch, "work_pieces", WorkPieces(pieces=[piece(cut, 1, 1, outputs=[whole], todos=[cut, *kept])]))
    ids = say(app, "s1", (at(10), "user", f"키 {key}"))
    make(app)
    row = saved(app)
    assert row is not None and row.pieces[0]["todos"][0] == f"{'가' * 72} 키 {key[:44]}…"
    eid = note(app, f"키는 {key}", "s1", tuple(ids))
    privacy.redact_episode(app, "acct", eid, ["Q7dL", key], "secret")  # 짧은 문구를 먼저 바꾸면 긴 문구의 꼬리가 남는다
    row = saved(app)
    assert row is not None and row.pieces[0]["outputs"] == ["키 [가림] 넣음"]
    assert row.pieces[0]["todos"] == [f"{'가' * 72} 키 [가림]…", kept[0], "[가림]m이라는 이름", f"{'다' * 119}…"]
    assert row.pieces[0]["title"].endswith(" 키 [가림]…") and key[:4] not in json.dumps([row.pieces, body(app)])


@pytest.mark.parametrize(
    ("phrases", "text", "left"),
    [
        (["1234-5678-1234"], "번호는 1234-5678-1234…", "번호는 [가림]…"),  # 앞과 끝이 같은 문구가 끝에 온전히 남았다
        (["sk-abcdef", "abcdef123456"], "키 sk-abcdef…", "키 [가림]…"),  # 한 문구의 끝이 다른 문구의 앞이다
    ],
)
def test_a_whole_phrase_before_the_cut_is_not_split(phrases, text, left):
    assert store._masker(phrases)(text) == left


def test_a_phrase_with_line_breaks_is_found(app):
    """한 일의 글은 빈칸을 하나로 줄여 적으므로, 줄을 바꿔 적은 문구도 그 꼴로 찾는다. 노트와 원문은 적힌 그대로 찾는다."""
    phrase = "홍길동\n 010-0000-0000"
    ids = say(app, "s1", (at(10), "user", f"연락처: {phrase} 저장해 줘"), (at(10, 5), "assistant", "홍길동 010-0000-0000 저장했습니다"))
    make(app)
    eid = note(app, f"연락처는 {phrase} 이다", "s1", tuple(ids))
    privacy.redact_episode(app, "acct", eid, [phrase], "secret")
    (work,) = body(app)["entries"]
    assert (work["title"], work["detail"]) == ("연락처: [가림] 저장해 줘", "[가림] 저장했습니다")
    with app.db.tx() as s:
        assert s.get_one(Episode, eid).body == "연락처는 [가림] 이다"
        said = list(s.scalars(select(RawLine.text).order_by(RawLine.id)))
    assert said == ["연락처: [가림] 저장해 줘", "홍길동 010-0000-0000 저장했습니다"]


# ── 통째로 가리기 ──


def test_whole_note_is_read_out(app, asked, get):
    said = (at(9, on=BEFORE), "user", "고객 명단을 지워 줘"), (at(9, 5, BEFORE), "assistant", "명단을 지웠습니다")
    asked_for, _, _ = say(app, "s1", *said, (at(9, 30, BEFORE), "assistant", "배포도 했습니다"))
    done = say(app, "s1", (at(10), "user", "명단을 다시 봐 줘"), (at(10, 5), "assistant", "명단이 없습니다"))
    say(app, "s1", (at(10, 10), "user", "문서를 고쳐 줘"))
    say(app, "s2", (at(12), "user", "검색을 바꿔 줘"))
    make(app, days=(BEFORE, DAY))
    runner.drain(app)
    asked.pieces.clear()

    eid = note(app, "고객 명단을 지웠다", "s1", (asked_for, asked_for + 1, *done))
    with app.db.tx() as s:
        queue.enqueue(s, "acct", "redact", {"episode_id": eid, "reason": "고객 정보"}, None)
    assert runner.tick(app) is not None

    # 바로: 그 대화의 한 일이 보이지 않고, 다른 대화의 조각은 남는다
    for on in (BEFORE, DAY):
        seen = get(on)
        assert (seen["entries"], seen["summary"], seen["state"]["making"]) == ([], [], True)
    assert get(MONDAY, "/week")["summary"] == [] and "명단" not in json.dumps(list(rows(app).values()), default=str, ensure_ascii=False)
    row = saved(app)
    assert row is not None and set(row.read) == {"s2"} and [p["session"] for p in row.pieces] == ["s2"]
    assert queued(app) == [{"profile": "personal", "day": on.isoformat()} for on in (BEFORE, DAY)]

    # 다시 만들 때: 근거 줄은 보내지 않고, 그 대화의 나머지와 이미 읽은 대화는 살아 있다
    runner.drain(app)
    assert [[ln["text"] for ln in given] for (given,) in asked.pieces] == [["배포도 했습니다"], ["문서를 고쳐 줘"]]
    assert titles(app, on=BEFORE) == ["배포도 했습니다"] and titles(app) == ["문서를 고쳐 줘", "검색을 바꿔 줘"]
    assert body(app, MONDAY, span="week")["summary"] == "한 일 3개를 했다"
    assert "명단" not in json.dumps([j.result for j in jobs(app)], ensure_ascii=False)


def test_a_day_that_was_all_one_note_ends_empty(app, get):
    ids = say(app, "s1", (at(10), "user", "고객 명단을 지워 줘"), (at(10, 5), "assistant", "지웠습니다"))
    make(app)
    privacy.redact_episode(app, "acct", note(app, "고객 명단을 지웠다", "s1", tuple(ids)), [], "고객 정보")
    runner.drain(app)
    assert body(app) == {"summary": "", "entries": []} and get()["state"]["conversations"] == 0
    assert runner.schedule(app)["worklog"] == 0  # 예약이 세는 것과 하루가 읽는 것이 같아 끝없이 다시 만들지 않는다


def test_a_talk_already_dropped_from_the_day_leaves_with_its_note(app, monkeypatch):
    """줄이 모두 가려져 조각은 버렸는데 합치기에 실패하면, 옛 정리에만 그 대화의 일이 남아 있다."""
    ids = say(app, "s1", (at(10), "user", f"비번은 {SECRET}"))
    say(app, "s2", (at(11), "user", "검색을 바꿔 줘"))
    make(app)
    with app.db.tx() as s:
        store.save_pieces(s, "acct", "personal", DAY, {}, {"s1"})
    assert leaked(app)
    privacy.redact_episode(app, "acct", note(app, "비번을 넣었다", "s1", tuple(ids)), [], "secret")
    assert not leaked(app)


def one_answer_for_all(app, monkeypatch) -> list[list[dict]]:
    """모델이 받은 대화를 모두 답 하나로 묶는다. 그러면 대화마다 생기는 조각에 다른 대화의 글도 담긴다. 물은 것을 모아 준다."""
    seen: list[list[dict]] = []

    def ask(given):
        seen.append(given)
        said = [ln["text"] for ln in given]
        return WorkPieces(pieces=[piece(said[0], 1, len(given), detail=" ".join(said), todos=said)]), None

    monkeypatch.setattr(app.llm, "work_pieces", ask)
    return seen


@BOTH_WAYS
@pytest.mark.parametrize(
    "after, also",
    [
        ("nothing", {"s1": ["s2"], "s2": ["s1"], "s3": None}),
        ("s1 is read again", {"s1": None, "s2": ["s1"], "s3": None}),
        ("s2 is read again", {"s1": ["s2"], "s2": None, "s3": None}),
        ("s1 is dropped", {"s2": ["s1"], "s3": None}),
    ],
)
def test_an_answer_shared_by_two_talks_is_hidden_in_both(app, monkeypatch, after, also, phrases):
    first, second = say(app, "s1", (at(10), "user", f"비번 {SECRET}를 넣어 줘"), (at(10, 5), "assistant", "배포도 했습니다"))
    say(app, "s2", (at(11), "user", "마저 해 줘"))
    with monkeypatch.context() as told:
        one_answer_for_all(app, told)
        make(app)
    say(app, "s3", (at(12), "user", "문서를 고쳐 줘"))  # 따로 물은 대화
    if after == "s1 is dropped":
        _hide(app, first, second)
    elif after != "nothing":
        say(app, after[:2], (at(11, 30), "assistant", "이어서 했습니다"))
    make(app)
    runner.drain(app)
    row = saved(app)
    assert row is not None and leaked(app) and {p["session"]: p.get("also") for p in row.pieces} == also

    eid = note(app, f"비번은 {SECRET}", "s1", (first,))
    seen = one_answer_for_all(app, monkeypatch)
    privacy.redact_episode(app, "acct", eid, phrases, "secret")
    assert not leaked(app)
    runner.drain(app)
    assert SECRET not in repr(seen) and not leaked(app)
    row = saved(app)
    assert row is not None and row.body is not None and not row.stale and {"s2", "s3"} <= set(row.read)
    assert all(ln["conversation"] != "s3" for given in seen for ln in given)  # 답을 나눠 갖지 않은 대화는 다시 보내지 않는다
    assert bool(seen) == (not phrases)


# ── AI가 답하는 사이에 ──


def interrupt(app, monkeypatch, name: str, act, turn: int = 1) -> list:
    """그 물음에 turn번째로 답하기 직전에 act를 돌린다. 답은 그 전에 받은 글로 쓴다. 물은 것을 모아 준다."""
    real = getattr(app.llm, name)
    seen: list = []

    def ask(*given):
        seen.append(given)
        out = real(*given)
        if len(seen) == turn:
            act()
        return out

    monkeypatch.setattr(app.llm, name, ask)
    return seen


def echo_the_week(app, monkeypatch) -> None:
    """가짜 모델의 주에는 한 일의 글이 들어가지 않아, 제목을 그대로 옮겨 적게 한다."""

    def ask(on, entries, todos, projects):
        text = " ".join(e["title"] for e in entries)
        said = [ProjectLine(project=p, text=text) for p in projects]
        return WorkWeek(summary=text, projects=said, closed_todo_ids=[t["id"] for t in todos]), None

    monkeypatch.setattr(app.llm, "work_week", ask)


@BOTH_WAYS
@pytest.mark.parametrize("name", ASKS)
@pytest.mark.parametrize("shared", [False, True], ids=["apart", "one-answer"])
def test_redacted_while_the_ai_answers(app, monkeypatch, shared, name, phrases):
    echo_the_week(app, monkeypatch)
    if shared:
        one_answer_for_all(app, monkeypatch)
    said = (at(10), "user", f"비번 {SECRET}를 넣어 줘"), (at(10, 5), "assistant", f"남은 일: {SECRET} 지우기")
    first, second, _ = say(app, "s1", *said, (at(10, 30), "assistant", "배포도 했습니다"))
    say(app, "s2", (at(12), "user", "검색을 바꿔 줘"))
    eid = note(app, f"비번은 {SECRET}", "s1", (first, second))
    seen = interrupt(app, monkeypatch, name, lambda: privacy.redact_episode(app, "acct", eid, phrases, "secret"))

    make(app)
    assert SECRET in repr(seen[0]) and not leaked(app)  # 가린 글이 든 답이 왔지만 저장하지 않았다
    runner.drain(app)
    assert len(seen) > 1 and SECRET not in repr(seen[1:]) and not leaked(app)
    found = [e["title"] for e in body(app)["entries"]]
    # 문구만 가렸으면 이미 뽑은 조각은 글만 바뀐다. 조각을 뽑는 사이였거나 통째로 가렸으면 남은 줄로 다시 읽는다
    kept = "비번 [가림]를 넣어 줘" if phrases and name != "work_pieces" else "배포도 했습니다"
    assert found == ([kept] if shared else [kept, "검색을 바꿔 줘"])
    assert body(app, MONDAY, span="week")["summary"] == " ".join(found)


@BOTH_WAYS
def test_one_hidden_line_throws_away_the_whole_answer(app, monkeypatch, asked, phrases):
    """AI는 함께 받은 글을 어느 조각에든 적을 수 있다. 여러 묶음에 걸친 긴 대화는 앞 묶음에서 받은 줄까지 본다."""
    say(app, "before", (at(9), "user", "먼저 끝난 일 " + "가" * 300))
    first, *_ = say(
        app,
        "long",
        (at(10), "user", f"비번 {SECRET}를 넣어 줘 " + "나" * 300),
        (at(10, 5), "assistant", "이어서 합니다 " + "다" * 300),
        (at(10, 10), "assistant", "끝냈습니다"),
    )
    say(app, "after", (at(11), "user", "나중 일"))
    eid = note(app, f"비번은 {SECRET}", "long", (first,))
    interrupt(app, monkeypatch, "work_pieces", lambda: privacy.redact_episode(app, "acct", eid, phrases, "secret"), turn=3)
    day.run(small(app, 600), "acct", "personal", DAY)
    assert sent_to(asked) == [{"before"}, {"long"}, {"long", "after"}, {"long", "after"}]  # 이미 저장한 대화는 다시 보내지 않는다
    assert SECRET in repr(asked.pieces[1]) and SECRET not in repr(asked.pieces[3]) and not leaked(app)
    row = saved(app)
    assert row is not None and set(row.read) == {"before", "long", "after"} and len(body(app)["entries"]) == 3


@BOTH_WAYS
def test_saved_while_the_redaction_is_unfinished(app, monkeypatch, phrases):
    """가리기가 원문을 고치고 아직 끝나지 않은 때에 저장한 정리도, 가리기가 잠금을 잡은 뒤에 읽어 마저 고친다."""
    first, _ = say(app, "s1", (at(10), "user", f"비번 {SECRET}를 넣어 줘"), (at(10, 30), "assistant", "배포도 했습니다"))
    eid = note(app, f"비번은 {SECRET}", "s1", (first,))
    real, reached, go = store.lock, threading.Event(), threading.Event()

    def lock(s, account):
        if threading.current_thread() is redacting:
            reached.set()
            assert go.wait(20)
        real(s, account)

    redacting = threading.Thread(target=lambda: privacy.redact_episode(app, "acct", eid, phrases, "secret"))
    monkeypatch.setattr(store, "lock", lock)
    redacting.start()
    try:
        assert reached.wait(20)
        make(app)
        assert leaked(app)
    finally:
        go.set()
        redacting.join(20)
    assert not redacting.is_alive() and not leaked(app)


# ── 칸 지우기 ──


@pytest.mark.parametrize("name", [None, *ASKS])
def test_purge_removes_worklogs(app, monkeypatch, get, name):
    for profile, account in (("personal", "acct"), ("work", "acct"), ("work", "other")):
        say(app, "s1", (at(10), "user", f"{profile} 일"), (at(10, 5), "assistant", "했습니다"), profile=profile, account=account)
        if (profile, account) != ("work", "acct"):
            make(app, account, profile)
    kept = rows(app)

    if name is None:
        make(app, profile="work")
        assert len(rows(app)) == 6 and [e["title"] for e in get()["entries"]] == ["personal 일", "work 일"]
        with app.db.tx() as s:
            queue.enqueue(s, "acct", "purge", {"profile": "work"}, None)
            s.execute(update(queue.Job).where(queue.Job.kind == "worklog").values(status="done", finished_at=datetime.now(UTC)))
        assert runner.tick(app) is not None
    else:
        seen = interrupt(app, monkeypatch, name, lambda: privacy.purge_profile(app, "acct", "work"))
        make(app, profile="work")
        assert len(seen) == 1
    assert rows(app) == kept
    runner.drain(app)
    assert rows(app).keys() == kept.keys() and [e["title"] for e in get()["entries"]] == ["personal 일"]
    assert runner.schedule(app)["worklog"] == 0
