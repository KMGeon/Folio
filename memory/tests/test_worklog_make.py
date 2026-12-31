"""대화 원문 → 하루와 주 (worklog/): 무엇을 세고, 무엇을 AI에게 보내고, 답에서 무엇을 믿나."""

from __future__ import annotations

import dataclasses
import uuid
from datetime import date, datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import func, select, update
from test_worklog_llm import Seen

from folio_memory import transcripts
from folio_memory_server.db.models import Job, RawLine, UsageRow, Worklog
from folio_memory_server.providers.base import InputTooLong, OutputTruncated, Usage
from folio_memory_server.providers.llm.prompting import work_piece
from folio_memory_server.providers.llm.schemas import LineSpan, ProjectLine, StepLine, WorkDay, WorkMerge, WorkPiece, WorkPieces, WorkWeek
from folio_memory_server.worklog import clock, day, lines, store, week

KST = ZoneInfo("Asia/Seoul")
DAY = date(2026, 12, 30)  # 수요일
MONDAY = date(2026, 12, 28)
USED = Usage("fake", "m", "worklog", 10, 5)


def at(hour: int, minute: int = 0, on: date = DAY) -> datetime:
    return datetime(on.year, on.month, on.day, hour, minute, tzinfo=KST)


def say(app, session: str, *said: tuple[datetime | None, str, str], **over) -> list[int]:
    """대화 한 토막을 원문 줄로 넣는다: (시각, 말한 쪽, 글)."""
    who = {"account": "acct", "profile": "personal", "tool": "claude-code", "agent": "laptop", "repo": "shop", **over}
    with app.db.tx() as s:
        rows = [RawLine(session_id=session, line_uuid=uuid.uuid4().hex, ts=ts, role=role, text=text, **who) for ts, role, text in said]
        s.add_all(rows)
        s.flush()
        return [r.id for r in rows]


def saved(app, on: date = DAY, profile: str = "personal", span: store.Span = "day") -> Worklog | None:
    with app.db.tx() as s:
        return store.row(s, "acct", profile, span, on)


def body(app, on: date = DAY, profile: str = "personal", span: store.Span = "day") -> dict:
    row = saved(app, on, profile, span)
    assert row is not None and row.body is not None and not row.stale
    return row.body


def titles(app, **kw) -> list[str]:
    return [e["title"] for e in body(app, **kw)["entries"]]


def times(blocks) -> list[tuple[datetime, datetime]]:
    return [(datetime.fromisoformat(a), datetime.fromisoformat(b)) for a, b in blocks]


def piece(title: str, first: int, last: int, **over) -> WorkPiece:
    blank = {"detail": "", "outputs": [], "is_done": True, "steps": [], "todos": [], "decisions": []}
    return WorkPiece(title=title, spans=[LineSpan(first=first, last=last)], **{**blank, **over})


def merge(title: str, *ids: int, **over) -> WorkMerge:
    return WorkMerge(
        title=title, piece_ids=list(ids), **{"detail": "", "outputs": [], "is_done": True, "todos": [], "decisions": [], **over}
    )


@pytest.fixture
def asked(app, monkeypatch):
    """가짜 모델이 받은 것을 모은다."""
    seen = SimpleNamespace(pieces=[], days=[], weeks=[])

    def listen(name: str, into: list):
        real = getattr(app.llm, name)

        def ask(*a):
            into.append(a)
            return real(*a)

        monkeypatch.setattr(app.llm, name, ask)

    listen("work_pieces", seen.pieces)
    listen("work_day", seen.days)
    listen("work_week", seen.weeks)
    return seen


def sent_to(asked) -> list[set[str]]:
    """① 요청마다 어느 대화가 들어갔나."""
    return [{ln["conversation"] for ln in given} for (given,) in asked.pieces]


def small(app, budget: int):
    return dataclasses.replace(app, settings=app.settings.model_copy(update={"extract_input_chars": budget}))


# ── 시각은 근거 줄에서 ──


def test_entry_times_are_the_lines_times(app):
    say(
        app,
        "s1",
        (at(10, 2), "user", "결제 알림을 고쳐 줘"),
        (at(10, 20), "assistant", "원인을 찾았습니다"),
        (at(11, 10), "assistant", "고쳤습니다"),
    )
    late = say(app, "s2", (None, "user", "문서를 고쳐 줘"), (None, "assistant", "고쳤습니다"))
    with app.db.raw_tx() as c:  # 시각이 없는 줄은 받은 때로 친다
        c.execute("alter table memory_raw_lines disable trigger user")
        for n, id in enumerate(late):
            c.execute("update memory_raw_lines set received_at = %s where id = %s", (at(14, n * 7), id))
        c.execute("alter table memory_raw_lines enable trigger user")

    assert day.run(app, "acct", "personal", DAY) == {"conversations_read": 2, "entries": 2}

    first, second = body(app)["entries"]
    assert times(first["blocks"]) == [(at(10, 2), at(10, 20)), (at(11, 10), at(11, 10))]  # 30분 넘게 조용한 틈은 끊는다
    assert [datetime.fromisoformat(s["at"]) for s in first["steps"]] == [at(10, 2)]
    assert times(second["blocks"]) == [(at(14, 0), at(14, 7))]
    row = saved(app)
    assert row is not None and row.model == "fake-extract" and row.generated_at is not None


def test_the_day_ends_at_four_in_the_morning(app):
    say(app, "s1", (at(3, 59), "user", "전날 일"))
    say(app, "s2", (at(4), "user", "그날 일"), (at(3, 59, DAY + timedelta(days=1)), "assistant", "새벽까지 했습니다"))
    day.run(app, "acct", "personal", DAY)
    assert titles(app) == ["그날 일"]
    assert times(body(app)["entries"][0]["blocks"])[-1][1] == at(3, 59, DAY + timedelta(days=1))


# ── 무엇을 읽나 ──


def test_only_changed_conversations_are_read_again(app, asked):
    say(app, "s1", (at(10), "user", "결제 알림을 고쳐 줘"))
    say(app, "s2", (at(11), "user", "검색을 바꿔 줘"))
    day.run(app, "acct", "personal", DAY)
    assert sent_to(asked) == [{"s1", "s2"}]

    say(app, "s2", (at(12), "assistant", "바꿨습니다"))
    asked.pieces.clear()
    assert day.run(app, "acct", "personal", DAY) == {"conversations_read": 1, "entries": 2}
    assert [[ln["text"] for ln in given] for (given,) in asked.pieces] == [["검색을 바꿔 줘", "바꿨습니다"]]  # 그 대화의 그날 줄은 처음부터
    assert titles(app) == ["결제 알림을 고쳐 줘", "검색을 바꿔 줘"]
    assert body(app)["entries"][1]["detail"] == "바꿨습니다"

    asked.pieces.clear(), asked.days.clear()
    assert day.run(app, "acct", "personal", DAY) == {"conversations_read": 0, "entries": 2}
    assert asked.pieces == asked.days == []  # 할 일이 없으면 AI를 부르지 않는다


def test_automation_is_left_out(app, asked):
    assert lines.ORCA_AUTOMATION == transcripts._ORCA_AUTOMATION
    before = DAY - timedelta(days=1)
    say(app, "alone", (at(9), "automation", "매일 아침 점검해 줘"), (at(9, 1), "assistant", "점검했습니다"))
    say(app, "orca", (at(9), "user", f"\n {lines.ORCA_AUTOMATION}\n공고를 모아 줘"), (at(9, 5), "assistant", "모았습니다"))
    say(app, "orca-since-yesterday", (at(9, on=before), "user", f"{lines.ORCA_AUTOMATION} 이어서 해"), (at(9), "user", "계속"))
    say(app, "quoted", (at(10), "user", f"이 문장이 뭐야: {lines.ORCA_AUTOMATION}"))
    last = say(app, "person", (at(11), "user", "배포해 줘"), (at(11, 5), "automation", "빌드가 끝났습니다"))[-1]
    with app.db.tx() as s:
        found = lines.conversations(s, "acct", "personal", DAY, KST)
        start, end = clock.day_range(DAY, KST)
        assert lines.unread_days(s, start, end, "Asia/Seoul") == [("acct", "personal", DAY)]
    assert set(found) == {"quoted", "person"} and found["person"] == last
    day.run(app, "acct", "personal", DAY)
    assert sent_to(asked) == [{"quoted", "person"}]
    assert titles(app)[1] == "배포해 줘"


def test_one_request_holds_one_profile(app, asked):
    say(app, "s1", (at(10), "user", "개인 일입니다"), (at(10, 5), "assistant", "개인 답입니다"))
    say(app, "s1", (at(10, 10), "user", "회사 일입니다"), (at(10, 15), "assistant", "회사 답입니다"), profile="work")
    for profile in ("personal", "work"):
        day.run(app, "acct", profile, DAY)
        week.run(app, "acct", profile, MONDAY)
    assert [[ln["text"] for ln in given] for (given,) in asked.pieces] == [
        ["개인 일입니다", "개인 답입니다"],
        ["회사 일입니다", "회사 답입니다"],
    ]
    for mine, other, seen in zip(("개인", "회사"), ("회사", "개인"), zip(asked.pieces, asked.days, asked.weeks, strict=True), strict=True):
        assert mine in repr(seen) and other not in repr(seen)
    assert titles(app) == ["개인 일입니다"] and titles(app, profile="work") == ["회사 일입니다"]


def test_day_without_countable_talk_makes_no_row(app, asked):
    say(app, "alone", (at(9), "automation", "점검해 줘"), (at(9, 1), "assistant", "점검했습니다"))
    say(app, "other-day", (at(9, on=DAY - timedelta(days=1)), "user", "어제 일"))
    assert day.run(app, "acct", "personal", DAY) == {"conversations_read": 0, "entries": 0}
    assert saved(app) is None and saved(app, MONDAY, span="week") is None and asked.pieces == []


def test_a_hidden_line_of_the_person_still_makes_it_their_talk(app, asked):
    """지시 한 줄로 오래 돈 대화에서 그 줄만 가려도, 그 대화의 일은 하루에 남는다."""
    first, *_ = say(app, "s1", (at(9), "user", "비번은 hunter2, 배포해 줘"), (at(9, 30), "assistant", "배포했습니다"))
    _hide(app, first)
    day.run(app, "acct", "personal", DAY)
    assert titles(app) == ["배포했습니다"] and "hunter2" not in repr(asked.pieces)


# ── 답에서 믿는 것 ──


def _answer(app, monkeypatch, name, out):
    monkeypatch.setattr(app.llm, name, lambda *a: (out(*a) if callable(out) else out, USED))


def test_made_up_pr_number_is_dropped(app, monkeypatch):
    hidden = "정리했습니다 " + "가" * 800 + " https://example.com/shop/pull/31 " + "나" * 800 + " 끝"  # 자른 요청에서는 안 보이는 번호
    say(app, "s1", (at(10), "user", "PR #12 병합해 줘"), (at(10, 5), "assistant", hidden))
    say(app, "s2", (at(12), "user", "이슈 #77을 봐 줘"))
    made_up = ["PR #12 병합", "PR #999 병합", "https://example.com/shop/pull/998", "0.3.0 냄", "PR #31 열기", "이슈 #77 닫음"]
    steps = [StepLine(line=1, text="PR #12 병합"), StepLine(line=2, text="PR #999 병합"), StepLine(line=2, text="PR #31 병합")]
    _answer(
        app,
        monkeypatch,
        "work_pieces",
        WorkPieces(pieces=[piece("병합했다", 1, 2, outputs=made_up, steps=steps), piece("이슈를 봤다", 3, 3)]),
    )
    _answer(app, monkeypatch, "work_day", WorkDay(summary="병합했다", entries=[merge("병합했다", 1, outputs=[*made_up, "PR #1"])]))
    day.run(app, "acct", "personal", DAY)

    row = saved(app)
    assert row is not None and row.pieces[0]["refs"] == ["12", "31"]
    # 다른 대화에만 나온 #77도 이 일의 근거에는 없다
    assert row.pieces[0]["outputs"] == body(app)["entries"][0]["outputs"] == ["PR #12 병합", "0.3.0 냄", "PR #31 열기"]
    assert [s["text"] for s in body(app)["entries"][0]["steps"]] == ["PR #12 병합", "PR #31 병합"]

    # 번호를 적는 꼴이 근거와 답에서 달라도 같은 번호로 본다: (근거, 모델이 적은 것, 남는 것)
    fake = [
        "PR #999 병합",
        "PR 999 병합",
        "PR 999번 병합",
        "999번 PR 병합",
        "PR-999",
        "이슈 999 닫음",
        "PR 12, 999 병합",
        "gh pr merge 999",
    ]
    real = ["PR #12 병합", "PR 12 병합", "12번 PR 병합", "PR-12"]
    counts = ["PR 3개 병합", "PR 2건 검토", "PR 1차 검토", "PR 0.3.0 냄", "Apr 30 배포", "이슈 3가지 정리", "PR 5곳 고침", "PR 3 개"]
    cases = [
        ("PR #12 병합해 줘", [*fake[:4], *real], real),
        ("https://example.com/shop/pull/12 병합해 줘", [*fake[4:], *real], real),
        ("PR 12 병합해 줘", [*fake[:4], *real], real),
        ("12번 PR 병합해 줘", real, real),
        ("gh pr merge 12", real, real),
        ("gh pr merge --squash 12", real, real),
        ("repos/example/shop/pulls/12", real, real),
        ("PR 번호 12 병합해 줘", real, real),
        ("PR 12 개선해 줘", real, real),
        ("PR 12, 13이랑 이슈 14번을 봐 줘", ["PR #13 병합", "이슈 #14 닫음", "PR #15"], ["PR #13 병합", "이슈 #14 닫음"]),
        ("PR 3개를 병합해 줘", [*counts, "PR #3 병합"], counts),  # 개수는 번호가 아니다
    ]
    later = DAY + timedelta(days=1)
    for n, (said, _, _) in enumerate(cases):
        say(app, f"c{n}", (at(6 + n, on=later), "user", said))
    asked = [(f"일 {n}", n, wrote) for n, (_, wrote, _) in enumerate(cases, 1)]
    _answer(app, monkeypatch, "work_pieces", WorkPieces(pieces=[piece(t, n, n, outputs=wrote) for t, n, wrote in asked]))
    _answer(app, monkeypatch, "work_day", WorkDay(summary="", entries=[merge(t, n, outputs=wrote) for t, n, wrote in asked]))
    day.run(app, "acct", "personal", later)
    row = saved(app, later)
    assert row is not None and [p["outputs"] for p in row.pieces] == [kept for _, _, kept in cases]
    assert [e["outputs"] for e in body(app, later)["entries"]] == [kept for _, _, kept in cases]


def test_pieces_the_model_forgot_stay(app, monkeypatch):
    for n, text in enumerate(("결제 알림", "검색", "문서")):
        say(app, f"s{n}", (at(10 + n), "user", text), (at(10 + n, 5), "assistant", f"{text} 끝. PR #{n + 1}"))
    used_twice = [merge("결제와 검색", 1, 2, 2, 99), merge("검색만 다시", 2), merge("없는 조각", 50)]
    _answer(app, monkeypatch, "work_day", WorkDay(summary="", entries=used_twice))
    day.run(app, "acct", "personal", DAY)
    first, second = body(app)["entries"]
    assert (first["title"], set(first["sessions"])) == ("결제와 검색", {"s0", "s1"})
    assert (second["title"], second["outputs"], second["detail"]) == ("문서", ["PR #3"], "문서 끝. PR #3")  # 조각 그대로 한 줄
    assert body(app)["summary"] == "결제와 검색"  # 요약을 빠뜨려도 화면 맨 위가 비지 않는다


def test_a_piece_without_evidence_is_dropped(app, monkeypatch):
    say(app, "s1", (at(10), "user", "하나"), (at(10, 5), "assistant", "둘"))
    say(app, "s2", (at(11), "user", "셋"))
    answer = [
        piece("모르는 줄", 40, 60),
        piece("넘친 구간", 2, 900),
        piece(" ", 1, 1),
        piece("\x00", 1, 1),
        piece("거꾸로 적은 구간", 2, 1),
    ]
    _answer(app, monkeypatch, "work_pieces", WorkPieces(pieces=answer))
    day.run(app, "acct", "personal", DAY)
    row = saved(app)
    found = [(p["title"], p["session"], times(p["blocks"])) for p in row.pieces] if row else []
    assert found == [
        ("넘친 구간", "s1", [(at(10, 5), at(10, 5))]),
        ("거꾸로 적은 구간", "s1", [(at(10), at(10, 5))]),
        ("넘친 구간", "s2", [(at(11), at(11))]),
    ]


def test_a_piece_over_two_conversations_keeps_both(app, monkeypatch):
    """모델이 한 조각에 두 대화의 줄을 넣어도 어느 쪽 시각도 사라지지 않는다. 두 대화 모두 다 읽은 것으로 남기 때문이다."""
    say(app, "s1", (at(10), "user", "결제를 고쳐 줘"), (at(10, 5), "assistant", "고쳤습니다"), (at(10, 10), "assistant", "PR #12 병합"))
    say(app, "s2", (at(15), "user", "마저 해 줘"), (at(15, 20), "assistant", "PR #13 병합"), tool="codex")
    both = piece("결제를 고쳤다", 1, 5, outputs=["PR #12 병합", "PR #13 병합"], steps=[StepLine(line=5, text="PR #13 병합")])
    _answer(app, monkeypatch, "work_pieces", WorkPieces(pieces=[both]))
    day.run(app, "acct", "personal", DAY)
    row = saved(app)
    assert row is not None and [(p["session"], p["outputs"], len(p["steps"])) for p in row.pieces] == [
        ("s1", ["PR #12 병합"], 0),
        ("s2", ["PR #13 병합"], 1),
    ]
    (work,) = body(app)["entries"]  # 하루로 합치면 다시 한 줄이다
    assert times(work["blocks"]) == [(at(10), at(10, 10)), (at(15), at(15, 20))]
    assert work["outputs"] == ["PR #12 병합", "PR #13 병합"] and [x["tool"] for x in work["sources"]] == ["claude-code", "codex"]


def test_two_works_from_the_same_line_keep_their_own_key(app, monkeypatch):
    first, *_ = say(app, "s1", (at(10), "user", "둘 다 해 줘"), (at(10, 5), "assistant", "했습니다"))
    _answer(app, monkeypatch, "work_pieces", WorkPieces(pieces=[piece("하나", 1, 2), piece("다른 하나", 1, 1)]))
    day.run(app, "acct", "personal", DAY)
    assert [e["key"] for e in body(app)["entries"]] == [f"personal-{first}", f"personal-{first}-2"]


def test_long_answers_are_cut(app, monkeypatch):
    say(app, "s1", (at(10), "user", "길게 답해 줘"))
    long = piece("제" * 500, 1, 1, detail="설\n명" * 900, outputs=["나" * 500, *(f"것 {i}" for i in range(20))], todos=["", "남은 일"])
    _answer(app, monkeypatch, "work_pieces", WorkPieces(pieces=[long]))
    _answer(
        app, monkeypatch, "work_day", WorkDay(summary="요" * 900, entries=[merge("제" * 500, 1, detail="설" * 900, outputs=long.outputs)])
    )
    day.run(app, "acct", "personal", DAY)
    row = saved(app)
    assert row is not None and row.pieces[0]["todos"] == ["남은 일"]
    for work in (row.pieces[0], body(app)["entries"][0]):
        assert (len(work["title"]), len(work["detail"]), len(work["outputs"]), len(work["outputs"][0])) == (80, 400, 8, 120)
    assert "\n" not in row.pieces[0]["detail"] and len(body(app)["summary"]) <= 200


def test_same_work_across_conversations_is_one_entry(app):
    say(app, "s1", (at(10), "user", "결제 알림을 고쳐 줘"), (at(10, 20), "assistant", "고쳤습니다. PR #12"))
    say(
        app,
        "s2",
        (at(10, 45), "user", "결제 알림을 고쳐 줘"),
        (at(11, 5), "assistant", "검토했습니다"),
        tool="codex",
        agent="desktop",
        repo=None,
    )
    say(app, "s3", (at(15), "user", "결제 알림을 고쳐 줘"), (at(15, 1), "assistant", "PR #12 병합. 배포는 안 끝났습니다"), repo="pay")
    day.run(app, "acct", "personal", DAY)
    (work,) = body(app)["entries"]
    assert times(work["blocks"]) == [(at(10), at(11, 5)), (at(15), at(15, 1))]  # 25분 틈은 잇고 넓은 틈은 끊는다
    assert work["sources"] == [{"tool": "claude-code", "agent": "laptop"}, {"tool": "codex", "agent": "desktop"}]
    assert (work["repo"], work["outputs"], work["is_done"]) == ("shop", ["PR #12"], False)
    assert set(work["sessions"]) == {"s1", "s2", "s3"} and len(work["steps"]) == 3


def test_line_ranges_hold_only_the_evidence(app, monkeypatch):
    a, b, c, d = say(app, "s1", *((at(10, n), "user", f"{n}") for n in range(4)))
    spans = [LineSpan(first=1, last=2), LineSpan(first=4, last=4)]
    _answer(app, monkeypatch, "work_pieces", WorkPieces(pieces=[piece("띄엄띄엄", 1, 1).model_copy(update={"spans": spans})]))
    day.run(app, "acct", "personal", DAY)
    assert body(app)["entries"][0]["sessions"] == {"s1": [[a, b], [d, d]]} and c not in (a, b, d)


# ── 크기와 잘림 ──


def test_cut_answer_is_asked_again_in_halves(app, monkeypatch):
    for n in range(4):
        say(app, f"s{n}", (at(10 + n), "user", f"일 {n}"), (at(10 + n, 5), "assistant", "했습니다"))
    pieces, merged = app.llm.work_pieces, app.llm.work_day

    def cut(given):
        if len(given) > 2:
            raise OutputTruncated("worklog", USED)
        return pieces(given)

    def refuse(on, given):
        if len(given) > 2:
            raise InputTooLong("fake", 400, "too long")
        return merged(on, given)

    monkeypatch.setattr(app.llm, "work_pieces", cut)
    monkeypatch.setattr(app.llm, "work_day", refuse)
    day.run(app, "acct", "personal", DAY)
    assert titles(app) == ["일 0", "일 1", "일 2", "일 3"] and body(app)["summary"] == "일 0. 일 2"
    with app.db.tx() as s:  # 잘린 답 셋(8줄, 4줄, 4줄)도 돈이 나갔다. 거절된 요청은 사용량이 없다
        assert s.scalar(select(func.count()).where(UsageRow.purpose == "worklog", UsageRow.model == "m")) == 3
        assert s.scalar(select(func.count()).where(UsageRow.purpose == "worklog", UsageRow.model == "fake-extract")) == 4 + 2

    say(app, "s0", (at(20), "user", "한 줄 더"))

    def always(given):
        raise OutputTruncated("worklog", USED)

    monkeypatch.setattr(app.llm, "work_pieces", always)
    with pytest.raises(OutputTruncated):  # 한 줄까지 줄여도 잘리면 그대로 올린다
        day.run(app, "acct", "personal", DAY)


def test_halves_keep_the_work_of_one_repo_together(app, monkeypatch):
    """하루를 반으로 나눠 물어도 아침과 저녁에 한 같은 일은 한 줄이다. 나눈 답끼리는 서로를 보지 못한다."""
    for n, (text, repo) in enumerate((("결제 알림", "shop"), ("글 고치기", "blog"), ("그림 줄이기", "blog"), ("결제 알림", "shop"))):
        say(app, f"s{n}", (at(10 + n), "user", text), (at(10 + n, 5), "assistant", "했습니다"), repo=repo)
    merged = app.llm.work_day

    def cut(on, given):
        if len(given) > 2:
            raise OutputTruncated("worklog", USED)
        return merged(on, given)

    monkeypatch.setattr(app.llm, "work_day", cut)
    day.run(app, "acct", "personal", DAY)
    assert titles(app) == ["결제 알림", "글 고치기", "그림 줄이기"]


def _request_size(given: list[dict]) -> int:
    """실제로 나가는 요청에서 대화 글이 차지하는 글자 수."""
    llm = Seen("small", "big")
    llm.work_pieces(given)
    return len(llm.user.removeprefix("그날의 대화:\n"))


def test_long_day_is_split_by_budget(app, asked):
    say(app, "short-1", (at(9), "user", "짧은 일"), (at(9, 5), "assistant", "가" * 500))
    talk = [
        (at(10, n), "user" if n in (0, 11) else "assistant", f"{'앞쪽 일' if n < 6 else '뒤쪽 일'} {n} " + "나" * 450) for n in range(12)
    ]
    say(app, "long", *talk)
    say(app, "short-2", (at(11), "user", "다른 짧은 일"), (at(11, 5), "assistant", "다" * 500))
    day.run(small(app, 2000), "acct", "personal", DAY)

    given = [lines for (lines,) in asked.pieces]
    assert all(_request_size(x) <= 2000 for x in given) and len(given) > 3
    assert sorted(ln["text"] for x in given for ln in x) == sorted(r for r in _all_texts(app))  # 빠진 줄도 두 번 보낸 줄도 없다
    assert all(sum(bool({"short-1", "short-2"} & {ln["conversation"]}) for ln in x) in (0, 2) for x in given)  # 드는 대화는 쪼개지 않는다
    row = saved(app)
    assert row is not None and set(row.read) == {"short-1", "long", "short-2"}
    found = [p["title"] for p in row.pieces if p["session"] == "long"]
    assert any(t.startswith("앞쪽 일") for t in found) and any(t.startswith("뒤쪽 일") for t in found)
    left = {p["title"] for p in row.pieces} - {e["title"] for e in body(app)["entries"]}
    assert left == set() and all(sum(len(work_piece(p)) + 1 for p in x) <= 2000 for _, x in asked.days)


def _all_texts(app) -> list[str]:
    with app.db.tx() as s:
        return list(s.scalars(select(RawLine.text)))


def test_too_many_pieces_lose_their_detail_first(app, asked):
    for n in range(40):
        say(app, f"s{n}", (at(10, n), "user", f"일 {n} " + "가" * 30), (at(10, n), "assistant", "나" * 300))
    day.run(small(app, 2000), "acct", "personal", DAY)
    ((_, given),) = asked.days
    assert 20 < len(given) < 40 and all(p["detail"] == "" for p in given)
    entries = body(app)["entries"]
    assert len(entries) == 40 and all(e["detail"] for e in entries)  # 못 보낸 조각도 한 줄로 남고, 설명도 남는다


# ── 저장 ──


def test_a_failed_merge_loses_nothing(app, monkeypatch, asked):
    say(app, "s1", (at(10), "user", "아침 일"))
    day.run(app, "acct", "personal", DAY)
    say(app, "s2", (at(15), "user", "오후 일"))
    asked.pieces.clear()

    def down(*_):
        raise RuntimeError("AI가 답하지 않습니다")

    with monkeypatch.context() as broken:
        broken.setattr(app.llm, "work_day", down)
        with pytest.raises(RuntimeError):
            day.run(app, "acct", "personal", DAY)
    row = saved(app)
    assert row is not None and row.stale and [e["title"] for e in (row.body or {})["entries"]] == ["아침 일"]  # 있던 정리는 그대로 보인다
    assert day.run(app, "acct", "personal", DAY) == {"conversations_read": 0, "entries": 2}
    assert sent_to(asked) == [{"s2"}]
    assert titles(app) == ["아침 일", "오후 일"]


def test_a_day_of_greetings_ends_empty(app, monkeypatch, asked):
    """합칠 조각이 없는 날도 끝난 날이다. 끝내지 않으면 예약이 같은 날을 끝없이 다시 넣는다."""
    say(app, "s1", (at(10), "user", "안녕"))
    _answer(app, monkeypatch, "work_pieces", WorkPieces(pieces=[]))
    assert day.run(app, "acct", "personal", DAY) == {"conversations_read": 1, "entries": 0}
    assert body(app) == {"summary": "", "entries": []}
    assert week.run(app, "acct", "personal", MONDAY) == {"days": 1}
    assert body(app, MONDAY, span="week") == {"summary": "", "projects": {}, "closed": []}
    assert asked.days == asked.weeks == []


def _hide(app, *ids: int) -> None:
    with app.db.raw_tx() as c:
        c.execute("set local folio.redact = 'on'")
        c.execute("update memory_raw_lines set text = '[가림]', redacted_at = now() where id = any(%s)", (list(ids),))


def test_a_day_with_nothing_left_to_count_ends_empty(app, asked):
    ids = say(app, "s1", (at(10), "user", "비밀 일"), (at(10, 5), "assistant", "했습니다"))
    day.run(app, "acct", "personal", DAY)
    week.run(app, "acct", "personal", MONDAY)
    _hide(app, *ids)
    with app.db.tx() as s:  # 통째로 가린 뒤의 모양: 정리는 비었고 조각은 아직 남아 있다
        s.execute(update(Worklog).values(body=None, generated_at=None, stale=True))
    asked.days.clear(), asked.weeks.clear()
    assert day.run(app, "acct", "personal", DAY) == {"conversations_read": 0, "entries": 0}
    assert body(app) == {"summary": "", "entries": []}
    row = saved(app)
    assert row is not None and row.pieces == [] and row.read == {}  # 더는 셀 수 없는 대화의 조각은 버린다
    week.run(app, "acct", "personal", MONDAY)
    assert body(app, MONDAY, span="week")["summary"] == "" and asked.days == asked.weeks == []


def test_lines_hidden_while_the_ai_reads_are_not_saved(app, monkeypatch, asked):
    first, *_ = say(app, "s1", (at(10), "user", "비번은 hunter2"), (at(10, 5), "assistant", "넣었습니다"))
    say(app, "s2", (at(11), "user", "다른 일"))
    real = app.llm.work_pieces

    def hide_then_answer(given):
        if len(asked.pieces) == 0:
            _hide(app, first)
        return real(given)

    monkeypatch.setattr(app.llm, "work_pieces", hide_then_answer)
    day.run(app, "acct", "personal", DAY)
    # 함께 보낸 대화도 다시 읽는다: AI가 가린 글을 어느 조각에 적었는지 알 수 없다
    assert sent_to(asked) == [{"s1", "s2"}, {"s1", "s2"}]
    row = saved(app)
    assert row is not None and "hunter2" not in repr((row.pieces, row.body)) and titles(app) == ["넣었습니다", "다른 일"]


def test_a_day_that_keeps_changing_gives_up(app, monkeypatch, asked):
    say(app, "s1", (at(10), "user", "일"))
    real = app.llm.work_day

    def change_then_answer(on, given):
        with app.db.tx() as s:
            s.execute(update(Worklog).where(Worklog.span == "day").values(pieces=[{**given[0], "title": f"{len(asked.days)}"}]))
        return real(on, given)

    monkeypatch.setattr(app.llm, "work_day", change_then_answer)
    with pytest.raises(store.Changed):
        day.run(app, "acct", "personal", DAY)
    row = saved(app)
    assert len(asked.days) == 3 and row is not None and row.stale and row.body is None


def test_a_removed_day_does_not_come_back(app, monkeypatch):
    say(app, "s1", (at(10), "user", "일"))
    real = app.llm.work_day

    def purge_then_answer(*a):
        with app.db.raw_tx() as c:
            c.execute("set local folio.purge = 'on'")
            c.execute("delete from memory_raw_lines")
            c.execute("delete from memory_worklogs")
        return real(*a)

    monkeypatch.setattr(app.llm, "work_day", purge_then_answer)
    assert day.run(app, "acct", "personal", DAY) == {"conversations_read": 1, "entries": 0}
    assert saved(app) is None and saved(app, MONDAY, span="week") is None


def test_dropping_a_talk_does_not_bring_back_a_removed_row(app):
    """버릴 대화만 있는데 그사이 칸을 지워 행이 없어졌으면 새로 만들지 않는다."""
    with app.db.tx() as s:
        store.save_pieces(s, "acct", "personal", DAY, {}, {"s1"})
    assert saved(app) is None


def test_an_older_reading_does_not_undo_a_newer_one(app):
    """같은 날을 두 작업자가 함께 만들 때: 더 많이 읽은 쪽의 조각이 남는다."""
    with app.db.tx() as s:
        store.save_pieces(s, "acct", "personal", DAY, {"s1": (20, [{"session": "s1", "title": "새것"}])}, set())
    with app.db.tx() as s:
        done = {"s1": (10, [{"session": "s1", "title": "옛것"}]), "s2": (15, [{"session": "s2", "title": "다른 것"}])}
        store.save_pieces(s, "acct", "personal", DAY, done, set())
    row = saved(app)
    assert row is not None and row.read == {"s1": 20, "s2": 15} and [p["title"] for p in row.pieces] == ["새것", "다른 것"]


# ── 주 ──


def _two_days(app) -> tuple[date, date]:
    tuesday = DAY - timedelta(days=1)
    say(app, "s1", (at(10, on=tuesday), "user", "결제 알림을 고쳐 줘"), (at(10, 30, on=tuesday), "assistant", "남은 일: PR 병합"))
    say(app, "s2", (at(10), "user", "PR을 병합해 줘"), (at(12), "assistant", "병합했습니다"))
    say(app, "s3", (at(14), "user", "문서를 고쳐 줘"), (at(14, 5), "assistant", "고쳤습니다"), repo="docs")
    say(app, "s4", (at(16), "user", "저장소 없는 일"), repo=None)
    for on in (tuesday, DAY):
        day.run(app, "acct", "personal", on)
    return tuesday, DAY


def test_the_week_is_made_from_its_days(app, monkeypatch, asked):
    tuesday, _ = _two_days(app)
    say(app, "last-week", (at(10, on=MONDAY - timedelta(days=1)), "user", "지난주 일"))
    day.run(app, "acct", "personal", MONDAY - timedelta(days=1))
    out = WorkWeek(
        summary="결제를 고쳤다",
        projects=[ProjectLine(project="shop", text="고쳤다"), ProjectLine(project="없는 것", text="x")],
        closed_todo_ids=[1, 9],
    )
    monkeypatch.setattr(app.llm, "work_week", lambda *a: (asked.weeks.append(a), (out, USED))[1])
    assert week.run(app, "acct", "personal", MONDAY) == {"days": 2}
    ((on, entries, todos, projects),) = asked.weeks
    assert on == "2026-12-28" and [e["title"] for e in entries] == [
        "결제 알림을 고쳐 줘",
        "PR을 병합해 줘",
        "문서를 고쳐 줘",
        "저장소 없는 일",
    ]
    assert [(t["day"], t["text"]) for t in todos] == [(tuesday.isoformat(), "PR 병합")] and projects == ["shop", "docs"]
    assert body(app, MONDAY, span="week") == {
        "summary": "결제를 고쳤다",
        "projects": {"shop": "고쳤다"},
        "closed": [{"day": tuesday.isoformat(), "text": "PR 병합"}],
    }
    row = saved(app, MONDAY, span="week")
    assert row is not None and row.model == "m" and row.generated_at is not None

    asked.weeks.clear()
    assert week.run(app, "acct", "personal", MONDAY) == {"days": 0} and asked.weeks == []  # 그대로면 AI를 부르지 않는다


def test_the_week_waits_for_a_day_that_changed(app, monkeypatch, asked):
    """주를 만드는 사이에 하루가 바뀌거나 새로 생기면 버리고 다시 만든다."""
    _two_days(app)
    real = app.llm.work_week

    def change_then_answer(*a):
        if len(asked.weeks) == 0:
            say(app, "s5", (at(9, on=MONDAY), "user", "월요일 일"))
            day.run(app, "acct", "personal", MONDAY)
        return real(*a)

    monkeypatch.setattr(app.llm, "work_week", change_then_answer)
    assert week.run(app, "acct", "personal", MONDAY) == {"days": 3}
    assert body(app, MONDAY, span="week")["summary"] == "한 일 5개를 했다"


def test_a_week_too_long_for_the_model_is_asked_in_halves(app, monkeypatch, asked):
    for n in range(8):
        said = (at(10, n), "user", f"일 {n}"), (at(10, n), "assistant", f"남은 일: 확인 {n} " + "가" * 300)
        say(app, f"s{n}", *said, repo="shop" if n < 5 else "docs")
    day.run(app, "acct", "personal", DAY)

    def answer(on, entries, todos, projects):
        asked.weeks.append((entries, projects))
        if len(entries) > 4:
            raise InputTooLong("fake", 400, "too long")
        said = [ProjectLine(project=name, text=f"{name} {entries[0]['title']}") for name in projects]
        return WorkWeek(summary=f"{entries[0]['title']}부터 했다.", projects=said, closed_todo_ids=[entries[0]["id"]]), USED

    monkeypatch.setattr(app.llm, "work_week", answer)
    week.run(small(app, 2000), "acct", "personal", MONDAY)
    assert [(len(entries), projects) for entries, projects in asked.weeks] == [(8, ["shop", "docs"]), (4, ["shop"]), (4, ["docs", "shop"])]
    assert all(e["detail"] == "" for entries, _ in asked.weeks for e in entries)  # 예산을 넘으면 설명부터 뺀다
    made = body(app, MONDAY, span="week")
    assert made["summary"] == "일 0부터 했다. 일 4부터 했다"
    assert made["projects"] == {"shop": "shop 일 0 shop 일 4", "docs": "docs 일 4"}
    assert [t["text"][:4] for t in made["closed"]] == ["확인 0", "확인 4"]


def test_saving_a_day_asks_for_its_week(app):
    say(app, "s1", (at(10), "user", "일"))
    day.run(app, "acct", "personal", DAY)
    row = saved(app, MONDAY, span="week")
    assert row is not None and row.stale and row.body is None
    with app.db.tx() as s:
        jobs = [(j.kind, j.payload, j.dedupe_key) for j in s.scalars(select(Job))]
    assert jobs == [("worklog", {"profile": "personal", "week": "2026-12-28"}, "worklog-week:acct:personal:2026-12-28")]


def test_a_broken_letter_in_the_answer_is_dropped(app, monkeypatch):
    """JSONB는 NUL 글자를 담지 못한다. 저장이 실패하면 읽은 대화를 되풀이해 AI에 보낸다."""
    say(app, "s1", (at(10), "user", "결제 알림을 고쳐 줘"))
    _answer(app, monkeypatch, "work_pieces", WorkPieces(pieces=[piece("결제\x00 알림을 고쳤다", 1, 1, todos=["배포\x00"])]))
    _answer(app, monkeypatch, "work_day", WorkDay(summary="고\x00쳤다", entries=[merge("고쳤\x00다", 1)]))
    day.run(app, "acct", "personal", DAY)
    assert (body(app)["summary"], body(app)["entries"][0]["title"]) == ("고쳤다", "고쳤다")
