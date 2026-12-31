"""작업자가 하루와 주를 저절로 정리한다: 무엇을 예약하고, 실패하면 어떻게 돌아오나."""

from __future__ import annotations

import dataclasses
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import select, update
from test_worklog_make import DAY, MONDAY, at, body, saved, say, titles

from folio_memory_server.db.models import Job, Worklog, WorklogSince
from folio_memory_server.providers.llm.schemas import WorkPieces
from folio_memory_server.providers.missing import MissingEmbedder, MissingLLM
from folio_memory_server.worker import runner
from folio_memory_server.worklog import clock, day

NEXT = DAY + timedelta(days=1)


@pytest.fixture
def turn(app, monkeypatch):
    """오늘을 정한다. 처음에는 DAY이고, 켠 때는 그날 아침이다."""
    real = clock.today

    def to(today: date) -> None:
        monkeypatch.setattr(clock, "today", lambda zone, now=None: real(zone, now) if now else today)

    to(DAY)
    since(app, at(9))
    return to


def since(app, when: datetime) -> None:
    with app.db.tx() as s:
        s.execute(update(WorklogSince).values(since=when))


def jobs(app) -> list[Job]:
    with app.db.tx() as s:
        return list(s.scalars(select(Job).where(Job.kind == "worklog").order_by(Job.id)))


def queued(app) -> list[dict]:
    return [j.payload for j in jobs(app) if j.status == "queued"]


def hurry(app) -> None:
    """기다리는 작업을 지금 돌 수 있게."""
    with app.db.raw_tx() as c:
        c.execute("update memory_jobs set run_after = now() where status = 'queued'")


def make(app) -> int:
    """예약을 한 번 돌리고 걸린 일을 다 한다."""
    n = runner.schedule(app)["worklog"]
    runner.drain(app)
    return n


def test_finished_day_is_made_by_the_worker(app, turn):
    say(app, "s1", (at(10), "user", "결제 알림을 고쳐 줘"), (at(10, 20), "assistant", "고쳤습니다"))
    assert make(app) == 0 and saved(app) is None  # 오늘은 화면이 부른다
    turn(NEXT)
    assert make(app) == 1
    assert titles(app) == ["결제 알림을 고쳐 줘"]
    assert body(app, MONDAY, span="week")["summary"] == "한 일 1개를 했다"
    assert [(j.status, j.payload) for j in jobs(app)] == [
        ("done", {"profile": "personal", "day": "2026-12-30"}),
        ("done", {"profile": "personal", "week": "2026-12-28"}),
    ]


def test_a_day_made_at_noon_is_made_again_after_it_ends(app, turn):
    say(app, "s1", (at(11), "user", "아침 일"))
    day.run(app, "acct", "personal", DAY)
    runner.drain(app)
    say(app, "s1", (at(15), "assistant", "이어서 했습니다"))
    say(app, "s2", (at(16), "user", "오후 일"))
    assert make(app) == 0 and titles(app) == ["아침 일"]
    turn(NEXT)
    assert make(app) == 1 and titles(app) == ["아침 일", "오후 일"]
    assert body(app)["entries"][0]["detail"] == "이어서 했습니다"
    assert body(app, MONDAY, span="week")["summary"] == "한 일 2개를 했다"


def test_late_lines_are_picked_up(app, turn):
    """꺼져 있던 컴퓨터의 대화가 이틀 뒤에 올라와도 그날에 들어간다."""
    say(app, "s1", (at(10), "user", "먼저 온 일"))
    turn(NEXT)
    make(app)
    turn(NEXT + timedelta(days=1))
    assert make(app) == 0
    say(app, "s2", (at(9, 30), "user", "늦게 온 일"))
    assert make(app) == 1 and titles(app) == ["늦게 온 일", "먼저 온 일"]


def test_days_before_the_start_are_left_alone(app, turn):
    before = DAY - timedelta(days=1)
    say(app, "old", (at(23, on=before), "user", "켜기 전날 일"), (at(3, 59), "assistant", "새벽까지"))
    say(app, "new", (at(8), "user", "켠 날 아침 일"))
    turn(NEXT)
    assert make(app) == 1 and titles(app) == ["켠 날 아침 일"] and saved(app, before) is None

    since(app, at(9, on=DAY - timedelta(days=60)))  # 켠 지 오래됐어도 이레 전까지만 본다
    edge = NEXT - timedelta(days=7)
    say(app, "week-ago", (at(10, on=edge), "user", "이레 전 일"))
    say(app, "older", (at(10, on=edge - timedelta(days=1)), "user", "여드레 전 일"))
    make(app)
    assert titles(app, on=edge) == ["이레 전 일"] and saved(app, edge - timedelta(days=1)) is None


def test_an_old_day_a_person_asked_for_is_finished(app, turn, monkeypatch):
    """켠 날 전이라도 단추로 시작한 날은 합치기에 실패하면 예약이 이어서 끝낸다. 그 뒤에 늦게 온 줄까지 저절로 읽지는 않는다."""
    old = DAY - timedelta(days=20)
    say(app, "s1", (at(10, on=old), "user", "옛일"))
    with monkeypatch.context() as broken:
        broken.setattr(app.llm, "work_day", _down)
        with pytest.raises(RuntimeError):
            day.run(app, "acct", "personal", old)
    assert make(app) == 1 and titles(app, on=old) == ["옛일"]
    say(app, "s2", (at(11, on=old), "user", "늦게 온 옛일"))
    assert make(app) == 0 and titles(app, on=old) == ["옛일"]


def test_second_schedule_adds_nothing(app, turn, monkeypatch):
    before = DAY - timedelta(days=1)
    since(app, at(9, on=before))
    say(app, "hello", (at(10, on=before), "user", "안녕"))  # 인사뿐인 날
    say(app, "s1", (at(10), "user", "일"))
    say(app, "robot", (at(11), "automation", "점검해 줘"), (at(11, 1), "assistant", "점검했습니다"), profile="work")  # 셀 대화가 없는 칸
    real = app.llm.work_pieces
    monkeypatch.setattr(app.llm, "work_pieces", lambda ls: (WorkPieces(pieces=[]), None) if ls[0]["text"] == "안녕" else real(ls))
    turn(NEXT)
    assert runner.schedule(app)["worklog"] == 2
    runner.schedule(app)
    assert queued(app) == [{"profile": "personal", "day": d.isoformat()} for d in (before, DAY)]  # 돌기 전에 또 예약해도 하나씩이다
    runner.drain(app)
    n = len(jobs(app))
    assert runner.schedule(app)["worklog"] == 0 and queued(app) == [] and len(jobs(app)) == n
    assert body(app, before) == {"summary": "", "entries": []} and titles(app) == ["일"]

    with app.db.tx() as s:  # 통째로 가려 빈 날도 한 번이면 끝난다
        s.execute(update(Worklog).where(Worklog.day == before).values(read={}, pieces=[], body=None, generated_at=None, stale=True))
    with app.db.raw_tx() as c:
        c.execute("set local folio.redact = 'on'")
        c.execute("update memory_raw_lines set redacted_at = now() where session_id = 'hello'")
    assert make(app) == 1 and body(app, before) == {"summary": "", "entries": []}
    assert make(app) == 0 and queued(app) == []


def _down(*_):
    raise RuntimeError("AI가 답하지 않습니다")


def _use_up(app) -> None:
    """기다리는 작업이 시도를 다 쓸 때까지 돌린다."""
    for _ in range(10):
        hurry(app)
        if not runner.drain(app, max_jobs=1):
            return
    raise AssertionError("실패한 작업이 끝나지 않는다")


def test_failed_days_and_weeks_come_back(app, turn, monkeypatch):
    say(app, "s1", (at(10), "user", "첫 일"))
    turn(NEXT)
    make(app)
    say(app, "s2", (at(12), "user", "늦게 온 일"))

    with monkeypatch.context() as broken:
        broken.setattr(app.llm, "work_day", _down)
        runner.schedule(app)
        _use_up(app)
        last = jobs(app)[-1]
        assert (last.status, last.attempts, last.payload) == ("failed", 5, {"profile": "personal", "day": "2026-12-30"})
        assert runner.schedule(app)["worklog"] == 1  # 새 조각은 읽어 두었고 합치기만 남았다
    assert _rests(app) and runner.drain(app) == []
    hurry(app)
    with monkeypatch.context() as broken:
        broken.setattr(app.llm, "work_week", _down)
        runner.drain(app)
        assert titles(app) == ["첫 일", "늦게 온 일"]
        _use_up(app)
        last = jobs(app)[-1]
        assert (last.status, last.payload) == ("failed", {"profile": "personal", "week": "2026-12-28"})
        assert runner.schedule(app)["worklog"] == 1
    assert _rests(app)
    row = saved(app, MONDAY, span="week")
    assert row is not None and row.stale and (row.body or {})["summary"] == "한 일 1개를 했다"  # 있던 주는 그대로 보인다
    hurry(app)
    runner.drain(app)
    assert body(app, MONDAY, span="week")["summary"] == "한 일 2개를 했다"
    assert make(app) == 0


def _rests(app) -> bool:
    """예약이 다시 넣은 작업이 한 시간쯤 뒤로 밀려 있나."""
    with app.db.raw_tx() as c:
        rows = c.execute("select run_after > now() + interval '55 minutes' as rests from memory_jobs where status = 'queued'").fetchall()
    return [r["rests"] for r in rows] == [True]


def test_a_running_day_or_week_is_not_added_again(app, turn, monkeypatch):
    """작업자가 둘이면 한쪽이 만드는 사이에 다른 쪽이 예약을 돌린다. 그때 또 넣으면 실패한 작업이 새 작업에 자리를 내주고 끝나, 쉬지 않고 AI를 부른다."""
    say(app, "s1", (at(10), "user", "일"))
    turn(NEXT)
    seen = []

    def other_worker_then(answer):
        def ask(*a):
            seen.append(runner.schedule(app)["worklog"])
            return answer(*a)

        return ask

    for name, kind in (("work_pieces", "day"), ("work_week", "week")):
        with monkeypatch.context() as broken:
            broken.setattr(app.llm, name, other_worker_then(_down))
            runner.schedule(app)
            _use_up(app)
        last = jobs(app)[-1]
        assert (last.status, last.attempts, kind in last.payload) == ("failed", 5, True)
        assert seen == [0] * 5
        seen.clear()
        assert runner.schedule(app)["worklog"] == 1 and _rests(app)  # 끝난 뒤에는 쉬는 시간을 두고 다시 넣는다
        hurry(app)
        if kind == "day":
            with monkeypatch.context() as broken:  # 하루가 되고 이어서 주를 만들 차례
                broken.setattr(app.llm, "work_week", other_worker_then(_down))
                runner.drain(app)
            assert titles(app) == ["일"] and seen == [0]
            seen.clear()
            with app.db.raw_tx() as c:
                c.execute("delete from memory_jobs")
    runner.drain(app)
    assert body(app, MONDAY, span="week")["summary"] == "한 일 1개를 했다"


def test_scheduled_days_wait_until_the_lines_are_in(app, turn):
    """쌓인 줄이 한꺼번에 올라오는 동안 거듭 만들지 않게 조금 늦춘다."""
    say(app, "s1", (at(10), "user", "일"))
    turn(NEXT)
    slow = dataclasses.replace(app, settings=app.settings.model_copy(update={"extract_quiet_seconds": 300}))
    assert runner.schedule(slow)["worklog"] == 1 and runner.drain(slow) == []
    first = jobs(app)[0].run_after
    say(app, "s2", (at(11), "user", "그사이 올라온 일"))
    runner.schedule(slow)
    assert [j.run_after for j in jobs(app)] == [first]  # 예약이 돌 때마다 미뤄지면 끝내 돌지 않는다


def test_waits_without_ai(app, turn):
    say(app, "s1", (at(10), "user", "일"))
    turn(NEXT)
    blind = dataclasses.replace(app, llm=MissingLLM())
    assert runner.schedule(blind)["worklog"] == 1 and runner.drain(blind) == []
    assert [(j.status, j.attempts) for j in jobs(app)] == [("queued", 0)]  # 실패로 치지 않고 기다린다
    assert runner.drain(dataclasses.replace(blind, embedder=MissingEmbedder())) == []
    no_search = dataclasses.replace(app, embedder=MissingEmbedder())
    runner.drain(no_search)
    assert titles(app) == ["일"] and body(app, MONDAY, span="week")["summary"] == "한 일 1개를 했다"


def test_job_result_holds_no_words_from_the_talk(app, turn):
    say(app, "s1", (at(10), "user", "비밀스러운 일"), (at(10, 5), "assistant", "비밀스러운 답"))
    turn(NEXT)
    make(app)
    assert [j.result for j in jobs(app)] == [{"conversations_read": 1, "entries": 1}, {"days": 1}]
