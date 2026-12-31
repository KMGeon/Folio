"""한 일 읽기와 만들기 API: 저장된 하루들을 화면이 그릴 모양으로 합치고, 언제 다시 만들지 정한다."""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Callable
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import event, func, select, update
from test_worklog_make import DAY, MONDAY, _answer, at, say
from test_worklog_worker import NEXT, _down, _use_up, jobs, queued, since

from folio_memory_server.db.models import Episode, Job, RawLine, Worklog
from folio_memory_server.ingest import episodes
from folio_memory_server.providers.llm.schemas import ProjectLine, WorkWeek
from folio_memory_server.providers.missing import MissingEmbedder, MissingLLM
from folio_memory_server.shared import state
from folio_memory_server.worker import runner
from folio_memory_server.worklog import clock, store

URL = "/api/memory/worklog"


@pytest.fixture(autouse=True)
def turn(app, monkeypatch) -> Callable[[date], None]:
    """오늘을 정한다. 처음에는 DAY이고, 켠 때는 그 주의 월요일이다."""
    real = clock.today

    def to(today: date) -> None:
        monkeypatch.setattr(clock, "today", lambda zone, now=None: real(zone, now) if now else today)

    to(DAY)
    since(app, at(9, on=MONDAY))
    return to


@pytest.fixture
def h(make_key):
    return make_key()


@pytest.fixture
def get(client, h):
    def _get(day: date | None = None, path: str = "", headers=None, **query) -> dict:
        r = client.get(URL + path, params={**({"day": day.isoformat()} if day else {}), **query}, headers=headers or h)
        assert r.status_code == 200, r.text
        return r.json()

    return _get


@pytest.fixture
def ask(client, h):
    def _ask(day: date | None = None, headers=None, **query) -> dict:
        r = client.post(URL + "/generate", params={**({"day": day.isoformat()} if day else {}), **query}, headers=headers or h)
        assert r.status_code == 200, r.text
        return r.json()

    return _ask


@pytest.fixture
def make(app, ask, get):
    """단추를 누르고 작업자를 끝까지 돌린 뒤의 하루."""

    def _make(day: date = DAY, **query) -> dict:
        ask(day, **query)
        runner.drain(app)
        return get(day, **query)

    return _make


def spans(blocks: list[dict]) -> list[tuple[datetime, datetime]]:
    return [(datetime.fromisoformat(b["start"]), datetime.fromisoformat(b["end"])) for b in blocks]


def titles(answer: dict) -> list[str]:
    return [e["title"] for e in answer["entries"]]


def texts(points: list[dict]) -> list[str]:
    return [p["text"] for p in points]


def steadily(start: datetime, minutes: int, *said: str, repo: str | None = "shop") -> list[tuple[datetime, str, str]]:
    """20분마다 한 줄씩, 끊기지 않고 이어진 대화."""
    first, *rest = said
    middle = [(start + timedelta(minutes=n), "assistant", "이어서 합니다") for n in range(20, minutes, 20)]
    return [(start, "user", first), *middle, (start + timedelta(minutes=minutes), "assistant", "\n".join(rest) or "했습니다")]


# ── 하루 ──


def test_finished_day_reads_back(app, get, turn):
    first, *_ = say(
        app,
        "s1",
        (at(10, 2), "user", "결제 알림을 고쳐 줘"),
        (at(10, 20), "assistant", "고쳤습니다. PR #12"),
        (at(10, 41), "assistant", "남은 일: 배포하기\n정함: 알림은 한 번만 보낸다"),
    )
    say(app, "s2", (at(1, 30, on=NEXT), "user", "저장소 없는 일. 안 끝"), repo=None, tool="codex", agent=None)
    turn(NEXT)
    runner.schedule(app)
    runner.drain(app)

    got = get(DAY)
    a, b = got.pop("entries")
    state_ = got.pop("state")
    assert datetime.fromisoformat(state_.pop("generated_at")) and state_ == {
        "making": False,
        "failed": False,
        "is_due": False,
        "unread": 0,
        "conversations": 2,
    }
    assert got == {
        "day": "2026-12-30",
        "today": "2026-12-31",
        "timezone": "Asia/Seoul",
        "starts_at": "2026-12-30T04:00:00+09:00",
        "ends_at": "2026-12-31T04:00:00+09:00",
        "summary": ["결제 알림을 고쳐 줘"],
        "minutes": 39,
        "todos": [{"text": "배포하기", "day": "2026-12-30", "key": f"personal-{first}"}],
        "decisions": [{"text": "알림은 한 번만 보낸다", "day": "2026-12-30", "key": f"personal-{first}"}],
        "colors": ["shop"],
    }
    assert a == {
        "key": f"personal-{first}",
        "profile": "personal",
        "title": "결제 알림을 고쳐 줘",
        "detail": "남은 일: 배포하기 정함: 알림은 한 번만 보낸다",
        "repo": "shop",
        "sources": [{"tool": "claude-code", "agent": "laptop"}],
        "start": "2026-12-30T10:02:00+09:00",
        "end": "2026-12-30T10:41:00+09:00",
        "minutes": 39,
        "blocks": [{"start": "2026-12-30T10:02:00+09:00", "end": "2026-12-30T10:41:00+09:00"}],
        "outputs": ["PR #12"],
        "is_done": True,
        "steps": [{"at": "2026-12-30T10:02:00+09:00", "text": "결제 알림을 고쳐 줘"}],
        "notes": [{"id": 1, "body": "남은 일: 배포하기 정함: 알림은 한 번만 보낸다"}],  # 같은 때에 돈 노트 뽑기가 이 줄에서 뽑았다
    }
    assert (b["repo"], b["sources"], b["is_done"], b["minutes"]) == (None, [{"tool": "codex", "agent": None}], False, 1)
    assert b["start"] == b["end"] == "2026-12-31T01:30:00+09:00"


def test_day_boundary_in_the_answer(app, make, turn):
    before = DAY - timedelta(days=1)
    say(app, "s1", (at(3, 59), "user", "새벽 일"))
    say(app, "s2", (at(4), "user", "아침 일"))
    assert titles(make(before)) == ["새벽 일"] and titles(make(DAY)) == ["아침 일"]


def test_overlap_and_gaps_in_the_answer(app, make):
    say(app, "s1", *steadily(at(10), 120, "첫 일"))
    say(app, "s2", *steadily(at(11), 120, "겹친 일"))
    say(app, "s3", (at(10, 10), "user", "띄엄띄엄 한 일"), (at(10, 20), "assistant", "하는 중"), (at(12, 5), "assistant", "했습니다"))
    got = make()
    assert got["minutes"] == 180
    first, gap, second = got["entries"]
    assert (first["minutes"], second["minutes"]) == (120, 120)
    assert spans(gap["blocks"]) == [(at(10, 10), at(10, 20)), (at(12, 5), at(12, 5))] and gap["minutes"] == 10
    assert datetime.fromisoformat(gap["start"]) == at(10, 10) and datetime.fromisoformat(gap["end"]) == at(12, 5)


# ── 칸과 계정 ──


def test_locked_token_sees_only_its_profile(app, client, ask, get, make, make_key):
    say(app, "s1", *steadily(at(10), 60, "개인 일입니다", "남은 일: 개인 숙제", "정함: 개인 결정"), repo="mine")
    say(app, "s2", (at(11), "user", "회사 일입니다"), (at(11, 5), "assistant", "남은 일: 회사 숙제"), profile="work", repo="ours")
    make()
    say(app, "s3", (at(15), "user", "개인 일이 더 있습니다"))
    say(app, "s4", (at(16), "user", "회사 일이 더 있습니다"), profile="work")
    work = make_key(profile="work")
    for got in (get(DAY, headers=work), get(DAY, headers=work, profile="work"), get(DAY, "/week", headers=work)):
        words = json.dumps(got, ensure_ascii=False)
        assert "회사 일입니다" in words and "개인" not in words and "mine" not in words and "personal" not in words
    got = get(DAY, headers=work)
    assert (got["summary"], texts(got["todos"]), got["colors"]) == (["회사 일입니다"], ["회사 숙제"], ["ours"])
    assert (got["state"]["conversations"], got["state"]["unread"], got["minutes"]) == (2, 1, 5)

    for method, path in (("GET", ""), ("GET", "/week"), ("POST", "/generate")):
        assert client.request(method, URL + path, params={"day": "2026-12-30", "profile": "personal"}, headers=work).status_code == 403
    assert queued(app) == []
    ask(DAY, headers=work)
    assert queued(app) == [{"profile": "work", "day": "2026-12-30"}]


def test_all_profiles_are_joined(app, get, make):
    say(app, "s1", *steadily(at(10), 60, "짧은 개인 일"))
    say(app, "s2", *steadily(at(9, 30), 120, "긴 회사 일"), profile="work")
    say(app, "s3", (at(9), "user", "이른 개인 일"))
    got = make()
    assert titles(got) == ["이른 개인 일", "긴 회사 일", "짧은 개인 일"]
    assert [e["profile"] for e in got["entries"]] == ["personal", "work", "personal"]
    assert got["summary"] == ["긴 회사 일", "이른 개인 일"]  # 활동이 긴 칸부터 한 줄씩
    assert got["minutes"] == 120 and got["state"]["conversations"] == 3
    mine = get(DAY, profile="personal")
    assert (titles(mine), mine["summary"], mine["minutes"]) == (["이른 개인 일", "짧은 개인 일"], ["이른 개인 일"], 60)

    say(app, "s2", (at(12), "user", "회사 일을 더"), profile="work")
    got = get(DAY)
    assert (got["state"]["unread"], get(DAY, profile="personal")["state"]["unread"]) == (1, 0)


def test_joined_state(app, monkeypatch, ask, get, make):
    """칸 하나라도 만드는 중이면 만드는 중이고, 할 일이 남은 칸이 실패했으면 저절로 다시 부르지 않는다."""
    say(app, "s1", (at(10), "user", "개인 일"))
    make()
    say(app, "s2", (at(11), "user", "회사 일"), profile="work")
    assert get(DAY)["state"]["is_due"]  # 회사 칸은 아직 정리한 적이 없다
    assert ask(DAY)["state"]["making"] and queued(app) == [{"profile": "work", "day": "2026-12-30"}]  # 할 일이 있는 칸만
    assert not get(DAY, profile="personal")["state"]["making"]
    monkeypatch.setattr(app.llm, "work_day", _down)
    _use_up(app)
    say(app, "s1", (at(12), "user", "개인 일을 더"))
    _made_ago(app, 31)
    assert get(DAY, profile="personal")["state"]["is_due"]
    both = get(DAY)["state"]
    assert both["failed"] and not both["is_due"] and not both["making"] and both["generated_at"]


def test_an_old_failure_of_a_removed_profile_is_forgotten(app, monkeypatch, ask, get, make):
    """지운 칸의 실패한 작업은 큐에 남는다. 다시 만들 것이 없는 칸이라 단추로도 풀 수 없으므로 세지 않는다."""
    say(app, "s1", (at(10), "user", "개인 일"))
    say(app, "s2", (at(11), "user", "회사 일"), profile="work")
    make(DAY, profile="personal")
    with monkeypatch.context() as broken:
        broken.setattr(app.llm, "work_day", _down)
        ask(DAY)
        _use_up(app)
    assert get(DAY)["state"]["failed"] and get(DAY, profile="work")["state"]["failed"]
    assert not get(DAY, profile="personal")["state"]["failed"]

    with app.db.raw_tx() as c:
        c.execute("set local folio.purge = 'on'")
        for table in ("memory_raw_lines", "memory_worklogs"):
            c.execute(f"delete from {table} where profile = 'work'")
    assert not get(DAY)["state"]["failed"] and not get(DAY, profile="work")["state"]["failed"]
    say(app, "s1", (at(12), "user", "개인 일을 더"))
    _made_ago(app, 31)
    assert get(DAY)["state"]["is_due"]


def test_other_accounts_are_not_seen(app, get, ask):
    say(app, "s1", (at(10), "user", "남의 일"), account="other")
    say(app, "s2", (at(11), "user", "내 일"))
    over = {"account": "other", "profile": "personal"}
    with app.db.tx() as s:
        s.add(Worklog(**over, span="day", day=DAY, body={"summary": "남의 하루", "entries": []}, stale=False))
        s.add(Worklog(**over, span="week", day=MONDAY, body={"summary": "남의 주", "projects": {}, "closed": []}))
        theirs = {"account": "other", "kind": "worklog", "payload": {"profile": "personal", "day": DAY.isoformat()}}
        s.add(Job(**theirs, dedupe_key=store.day_key("other", "personal", DAY), status="failed", finished_at=func.now()))
    state_ = get(DAY)["state"]
    assert not state_["failed"] and state_["is_due"] and (state_["conversations"], state_["unread"]) == (1, 1)
    with app.db.tx() as s:
        store.enqueue(s, "other", "personal", "day", DAY, after_success=True)
    assert not get(DAY)["state"]["making"]

    for got in (get(DAY), ask(DAY)):
        assert got["entries"] == got["summary"] == [] and got["state"]["conversations"] == 1
    assert [j.account for j in jobs(app)] == ["other", "other", "acct"]
    with app.db.raw_tx() as c:
        c.execute("delete from memory_jobs where account = 'acct'")
    got = get(DAY, "/week")
    assert not got["making"] and got["summary"] == [] and not any(d["is_made"] for d in got["days"])
    assert [d["conversations"] for d in got["days"]] == [0, 0, 1]


# ── 상태 ──


def _made_ago(app, minutes: int) -> None:
    with app.db.tx() as s:
        ago = func.now() - timedelta(minutes=minutes)
        s.execute(update(Worklog).where(Worklog.body.is_not(None)).values(generated_at=ago))


def _runs_in(app, minutes: int) -> None:
    with app.db.raw_tx() as c:
        c.execute("update memory_jobs set run_after = now() + make_interval(mins => %s) where status = 'queued'", (minutes,))


def test_state_walks(app, get, ask, turn, monkeypatch):
    def now() -> tuple:
        s = get()["state"]
        return s["conversations"], s["unread"], s["making"], s["is_due"], s["generated_at"] is not None

    assert now() == (0, 0, False, False, False)  # 대화 없음
    say(app, "s1", (at(10), "user", "첫 일"))
    assert now() == (1, 1, False, True, False)  # 정리 전
    assert ask()["state"]["making"]
    assert now() == (1, 1, True, False, False)  # 만드는 중
    _runs_in(app, 9)
    assert now() == (1, 1, True, False, False)
    _runs_in(app, 11)  # 한참 뒤에 돌 작업을 만드는 중이라고 하지 않는다
    assert now() == (1, 1, False, True, False)
    ask()  # 단추는 기다리던 작업을 앞당긴다
    assert now()[2]
    job = runner.claim(app)
    assert job and now() == (1, 1, True, False, False)  # 도는 중
    runner._execute(app, job)
    assert now() == (1, 0, False, False, True)  # 정리됨

    say(app, "s1", (at(11), "assistant", "더 했습니다"))
    assert now() == (1, 1, False, False, True)  # 새 대화 있음. 방금 정리했으니 기다린다
    _made_ago(app, 29)
    assert not now()[3]
    _made_ago(app, 31)
    assert now() == (1, 1, False, True, True)
    with monkeypatch.context() as blind:
        blind.setitem(state.STATE, "app", dataclasses.replace(app, llm=MissingLLM()))
        assert now() == (1, 1, False, False, True)

    turn(NEXT)
    s = get(DAY)["state"]
    assert s["unread"] == 1 and not s["is_due"]  # 지난 날은 저절로 만들지 않는다


def test_an_emptied_day_is_not_made(app, get, make):
    """노트를 통째로 가려 비운 하루는 정리한 적 없는 날로 보인다. 정리할 것이 없던 날과 다르다."""
    say(app, "s1", (at(10), "user", "일"))
    assert make()["state"]["generated_at"]
    with app.db.tx() as s:
        s.execute(update(Worklog).values(body=None, pieces=[], read={}, stale=True))
    got = get(DAY)
    assert got["entries"] == got["summary"] == [] and got["state"]["generated_at"] is None and got["state"]["is_due"]
    assert not get(DAY, "/week")["days"][-1]["is_made"]


def test_failed_day_is_not_due(app, get, ask, turn, monkeypatch):
    say(app, "s1", (at(10), "user", "일"))
    with monkeypatch.context() as broken:
        broken.setattr(app.llm, "work_day", _down)  # 조각은 읽고 합치기만 실패한다
        ask()
        runner.drain(app)
        s = get()["state"]
        assert s["making"] and not s["failed"]  # 한 번 실패하고 곧 다시 돈다
        _use_up(app)
        s = get()["state"]
        assert (s["unread"], s["failed"], s["making"], s["is_due"]) == (0, True, False, False)
        week = get(path="/week")
        assert not week["making"] and week["days"][-1]["conversations"] == 1

        turn(NEXT)
        assert runner.schedule(app)["worklog"] == 1 and len(queued(app)) == 1  # 한 시간쯤 뒤에 돌 작업
        s = get(DAY)["state"]
        assert s["failed"] and not s["making"]

        with app.db.raw_tx() as c:
            c.execute("delete from memory_jobs where status = 'queued'")
        ask(DAY)
        job = runner.claim(app)
        assert job
        with app.db.tx() as tx:  # 예약과 작업자가 엇갈려, 도는 사이에 같은 날이 한 시간 뒤로 또 들어갔다
            store.enqueue(tx, "acct", "personal", "day", DAY)
        runner.finish(app, job, "AI가 답하지 않습니다")  # 대기 중인 작업에 자리를 내주고 끝난 것은 성공이 아니다
        s = get(DAY)["state"]
        assert s["failed"] and not s["making"]

    assert ask(DAY)["state"]["making"]  # 쉬는 중이어도 단추를 누르면 바로 돈다
    runner.drain(app)
    got = get(DAY)
    assert titles(got) == ["일"] and not got["state"]["failed"] and not got["state"]["making"]


def test_generate_without_new_lines_adds_no_job(app, ask, make, turn):
    ask()  # 대화가 없는 날
    say(app, "robot", (at(9), "automation", "점검해 줘"), (at(9, 1), "assistant", "점검했습니다"))
    ask()
    assert jobs(app) == []
    say(app, "s1", (at(10), "user", "일"))
    ask()
    ask()
    assert len(jobs(app)) == 1  # 두 번 눌러도 하나다
    make()
    n = len(jobs(app))
    assert not ask()["state"]["making"] and len(jobs(app)) == n


def test_no_ai_is_503(app, client, h, get, monkeypatch):
    say(app, "s1", (at(10), "user", "일"))
    monkeypatch.setitem(state.STATE, "app", dataclasses.replace(app, llm=MissingLLM()))
    r = client.post(URL + "/generate", headers=h)
    assert r.status_code == 503 and "정리용 AI" in r.json()["detail"] and jobs(app) == []
    assert get()["state"]["unread"] == 1  # 읽기는 된다
    monkeypatch.setitem(state.STATE, "app", dataclasses.replace(app, embedder=MissingEmbedder()))
    assert client.post(URL + "/generate", headers=h).status_code == 200 and len(queued(app)) == 1


def test_bad_days(client, h):
    for method, path in (("GET", ""), ("GET", "/week"), ("POST", "/generate")):

        def status(headers=h, **query) -> int:
            return client.request(method, URL + path, params=query, headers=headers).status_code  # noqa: B023

        assert [status(day=d) for d in ("2026-12-31", "9999-12-31", "1999-12-31", "0001-01-01", "어제")] == [422] * 5
        assert status(profile="Bad Name") == 422 and status(headers={}) == 401
        assert status(day="2000-01-01") == status() == 200


# ── 남은 기억 ──


def test_notes_of_an_entry(app, get, make):
    def uuids(ids: list[int]) -> list[str]:
        with app.db.tx() as s:
            return list(s.scalars(select(RawLine.line_uuid).where(RawLine.id.in_(ids)).order_by(RawLine.id)))

    def note(n: int, body: str, session: str, ids: list[int], profile="personal", kind="note") -> int:
        key = f"n{n}"
        return episodes.add_episode(
            app, account="acct", profile=profile, kind=kind, body=body, idempotency_key=key, session_id=session, line_uuids=uuids(ids)
        )[0]

    yesterday = say(app, "s1", (at(10, on=DAY - timedelta(days=1)), "user", "어제 일"))
    start = say(app, "s1", (at(10), "user", "결제 알림을 고쳐 줘"))
    between = say(app, "s2", (at(10, 1), "user", "다른 일"))
    end = say(app, "s1", (at(10, 20), "assistant", "고쳤습니다"))
    of_work = say(app, "s1", (at(10, 21), "user", "회사 일"), profile="work")

    mine = note(1, "알림은 한 번만 보낸다", "s1", [*yesterday, *end])
    long = note(2, "가" * 300, "s1", start)
    note(3, "어제 정한 것", "s1", yesterday)
    other = note(4, "다른 대화의 기억", "s2", between)
    note(5, "사건", "s1", start, kind="event")
    hidden = note(6, "문구를 가린 기억", "s1", start)
    note(7, "회사 기억", "s1", of_work, profile="work")
    with app.db.raw_tx() as c:
        c.execute("set local folio.redact = 'on'")
        c.execute("update memory_episodes set body = '문구를 [가림] 기억', redacted_at = now() where id = %s", (hidden,))

    make()
    got = get(DAY, profile="personal")["entries"]
    assert titles({"entries": got}) == ["결제 알림을 고쳐 줘", "다른 일"]
    assert got[0]["notes"] == [{"id": mine, "body": "알림은 한 번만 보낸다"}, {"id": long, "body": "가" * 199 + "…"}]
    assert got[1]["notes"] == [{"id": other, "body": "다른 대화의 기억"}]

    more = [note(10 + n, f"기억 {n}", "s1", start) for n in range(4)]
    assert [n["id"] for n in get(DAY)["entries"][0]["notes"]] == [long, *more]  # 넘치면 결과가 나온 뒤쪽을 남긴다
    with app.db.tx() as s:
        assert s.scalar(select(func.count()).select_from(Episode)) == 11


# ── 주 ──


def test_week(app, get, ask, monkeypatch, turn):
    monday, tuesday = MONDAY, MONDAY + timedelta(days=1)
    todos = "남은 일: 문서 쓰기", "남은 일: 배포하기", "정함: 새벽 4시에 바꾼다"
    say(app, "m1", *steadily(at(10, on=monday), 60, "알림을 고쳐 줘", *todos), repo="shop")
    say(app, "m2", (at(11, on=monday), "user", "잠깐 본 일"), repo="tiny")
    say(app, "t1", *steadily(at(10, on=tuesday), 40, "글을 써 줘"), repo="blog")
    say(app, "t2", *steadily(at(10, 20, on=tuesday), 40, "검색을 바꿔 줘"), repo="search")
    say(app, "t3", *steadily(at(12, on=tuesday), 80, "저장소 없는 일"), repo=None)
    say(app, "t4", *steadily(at(15, on=tuesday), 20, "알림을 배포해 줘"), repo="shop")
    say(app, "t5", *steadily(at(16, on=tuesday), 20, "설정을 옮겨 줘"), repo="infra")
    say(app, "w1", (at(9), "user", "오늘 일"), repo="shop")
    out = WorkWeek(summary="알림을 내보냈다", projects=[ProjectLine(project="shop", text="알림을 고치고 배포했다")], closed_todo_ids=[2])
    _answer(app, monkeypatch, "work_week", out)
    ask(monday)
    ask(tuesday)
    assert get(tuesday, "/week")["making"]
    while job := runner.claim(app):
        runner._execute(app, job)
        if job["payload"].get("day") == tuesday.isoformat():
            assert get(tuesday, "/week")["making"]  # 하루가 끝나면 그 주를 이어서 만든다

    got = get(path="/week")
    assert {k: got[k] for k in ("week", "today", "timezone", "making", "summary", "minutes", "count")} == {
        "week": "2026-12-28",
        "today": "2026-12-30",
        "timezone": "Asia/Seoul",
        "making": False,
        "summary": ["알림을 내보냈다"],
        "minutes": 60 + 60 + 80 + 20 + 20,
        "count": 7,
    }
    assert [(d["day"], d["is_made"], d["conversations"], d["count"], d["minutes"], d["summary"]) for d in got["days"]] == [
        ("2026-12-28", True, 2, 2, 60, ["알림을 고쳐 줘"]),
        ("2026-12-29", True, 5, 5, 180, ["글을 써 줘"]),
        ("2026-12-30", False, 1, 0, 0, []),
    ]
    mon, tue, wed = got["days"]
    assert (tue["starts_at"], tue["ends_at"]) == ("2026-12-29T04:00:00+09:00", "2026-12-30T04:00:00+09:00")
    assert mon["repos"] == ["shop", "tiny"] and tue["repos"] == ["blog", "search", "shop", "infra"] and wed["repos"] == wed["bars"] == []
    assert [(b["repo"], *s) for b, s in zip(tue["bars"], spans(tue["bars"]), strict=True)][:3] == [
        ("blog", at(10, on=tuesday), at(10, 40, on=tuesday)),
        ("search", at(10, 20, on=tuesday), at(11, on=tuesday)),
        (None, at(12, on=tuesday), at(13, 20, on=tuesday)),
    ]
    assert [(p["repo"], p["text"], p["minutes"], [(e["day"], e["title"]) for e in p["entries"]]) for p in got["projects"]] == [
        ("shop", "알림을 고치고 배포했다", 80, [("2026-12-28", "알림을 고쳐 줘"), ("2026-12-29", "알림을 배포해 줘")]),
        (None, "", 80, [("2026-12-29", "저장소 없는 일")]),
        ("blog", "", 40, [("2026-12-29", "글을 써 줘")]),
        ("search", "", 40, [("2026-12-29", "검색을 바꿔 줘")]),
        ("infra", "", 20, [("2026-12-29", "설정을 옮겨 줘")]),
        ("tiny", "", 1, [("2026-12-28", "잠깐 본 일")]),
    ]
    assert texts(got["todos"]) == ["문서 쓰기"] and texts(got["decisions"]) == ["새벽 4시에 바꾼다"]  # 그사이 배포했다
    first = get(monday)
    assert got["todos"][0] == {"text": "문서 쓰기", "day": "2026-12-28", "key": first["entries"][0]["key"]}
    assert texts(first["todos"]) == ["문서 쓰기", "배포하기"]  # 그 하루의 끝에는 남아 있었다
    assert got["colors"] == ["shop", "blog", "search", "infra"]  # 많이 쓴 넷을, 처음 나온 차례로
    assert get(monday)["colors"] == get(tuesday)["colors"] == get(DAY)["colors"] == got["colors"]

    turn(MONDAY + timedelta(days=9))  # 지난 주면 일요일까지
    assert [d["day"] for d in get(tuesday, "/week")["days"]] == [(MONDAY + timedelta(days=n)).isoformat() for n in range(7)]


def test_reading_asks_the_database_the_same_number_of_times(app, get, make):
    """화면이 3초마다 읽는다. 칸과 한 일이 늘어도 조회 수는 그대로다."""
    asked: list[str] = []

    def listen(_c, _cur, statement, *_):
        if "memory_keys" not in statement:
            asked.append(statement)

    def reads(path: str) -> int:
        asked.clear()
        get(DAY, path)
        return len(asked)

    event.listen(app.db.engine, "before_cursor_execute", listen)
    try:
        say(app, "s0", (at(9), "user", "일"))
        make()
        one = reads(""), reads("/week")
        for n in range(1, 9):
            say(app, f"s{n}", (at(9 + n, on=MONDAY + timedelta(days=n % 3)), "user", f"일 {n}"), profile=f"p{n % 4}")
        for on in (MONDAY, MONDAY + timedelta(days=1), DAY):
            make(on)
        assert (reads(""), reads("/week")) == one
    finally:
        event.remove(app.db.engine, "before_cursor_execute", listen)
