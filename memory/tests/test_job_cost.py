"""늘 실패하는 입력이 유료 호출을 끝없이 부르지 않는지."""

from types import SimpleNamespace

import anthropic
import pytest

from folio_memory_server.extract import service as extract
from folio_memory_server.ingest import episodes
from folio_memory_server.pages import dream
from folio_memory_server.providers.base import InputTooLong, OutputTruncated, Usage
from folio_memory_server.providers.llm.anthropic import AnthropicLLM
from folio_memory_server.shared import queue as jobs
from folio_memory_server.worker import runner

KEY = "extract:acct:s1"


def _lines(app, n):
    with app.db.raw_tx() as c:
        for i in range(n):
            c.execute(
                "insert into memory_raw_lines (account, profile, session_id, line_uuid, role, text, received_at) "
                "values ('acct','personal','s1',%s,'user',%s, now() - interval '1 minute')",
                (f"u{i}", f"결정 {i}: 배포는 도커 컴포즈로 한다"),
            )


def _wait_hours(app):
    with app.db.raw_tx() as c:
        r = c.execute("select extract(epoch from run_after - now())/3600 as h from memory_jobs where status='queued'").fetchall()
    assert len(r) == 1
    return round(float(r[0]["h"]))


def _fail_queued(app):
    with app.db.raw_tx() as c:
        c.execute("update memory_jobs set status='failed', attempts=5, finished_at=now() where status='queued'")


def test_failed_job_waits_longer_each_time(app):
    _lines(app, 1)
    waits = []
    for _ in range(7):
        runner.schedule(app)
        runner.schedule(app)  # 예약이 여러 번 돌아도 대기 작업은 하나
        waits.append(_wait_hours(app))
        _fail_queued(app)
    assert waits == [0, 1, 2, 4, 8, 16, 24]


def test_new_input_does_not_skip_the_wait_and_success_clears_it(app):
    with app.db.tx() as s:
        jobs.enqueue(s, "acct", "extract", {"session_id": "s1"}, KEY)
    _fail_queued(app)
    with app.db.tx() as s:
        jobs.enqueue(s, "acct", "extract", {"session_id": "s1"}, KEY, 60, push_later=True)
    assert _wait_hours(app) == 1
    with app.db.raw_tx() as c:
        c.execute("update memory_jobs set status='done', finished_at=now() where status='queued'")
    with app.db.tx() as s:
        jobs.enqueue(s, "acct", "extract", {"session_id": "s1"}, KEY)
    assert _wait_hours(app) == 0


def test_a_dream_that_worked_goes_straight_on(app, monkeypatch):
    """오래 쉬다 성공한 드림이 남은 노트를 이어 읽을 때, 옛 실패 때문에 또 하루를 쉬지 않는다."""
    for i in range(3):
        episodes.add_episode(app, account="acct", profile="personal", kind="event", body=f"[work/q{i}] 사실 {i}", idempotency_key=f"q{i}")
    with app.db.raw_tx() as c:
        for _ in range(6):
            c.execute(
                "insert into memory_jobs (account, kind, payload, dedupe_key, status, finished_at) "
                "values ('acct','dream','{\"profile\":\"personal\"}','dream:acct:personal','failed', now())"
            )
        c.execute(
            "insert into memory_jobs (account, kind, payload, dedupe_key) values ('acct','dream','{\"profile\":\"personal\"}','dream:acct:personal')"
        )
    monkeypatch.setattr(dream, "MAX_EPISODES", 1)
    assert len(runner.drain(app)) == 3


def _truncating(real, limit, purpose, size):
    """입력이 limit보다 크면 잘린 답을 흉내 낸다."""
    calls = []

    def call(*a, **kw):
        calls.append(size(a))
        if calls[-1] > limit:
            raise OutputTruncated(purpose, Usage("fake", "m", purpose, 10, 10))
        return real(*a, **kw)

    return call, calls


def _usage_rows(app, purpose):
    with app.db.raw_tx() as c:
        return c.execute("select count(*) as n from memory_usage where purpose=%s", (purpose,)).fetchone()["n"]


def test_truncated_extract_splits_and_keeps_every_line(app, monkeypatch):
    _lines(app, 8)
    call, calls = _truncating(app.llm.extract, 2, "extract", lambda a: len(a[0]))
    monkeypatch.setattr(app.llm, "extract", call)
    assert extract.run(app, "acct", "s1")["notes"] == 8
    assert calls == [8, 4, 2, 2, 4, 2, 2]
    assert _usage_rows(app, "extract") == 7  # 잘린 호출도 돈이 나갔으므로 적는다


def test_input_too_long_for_the_model_splits_and_keeps_every_line(app, monkeypatch):
    """회사가 입력이 길다고 거절하면 같은 크기로 다시 보내지 않고, 반으로 나눠 끝까지 뽑는다."""
    _lines(app, 40)
    real, calls = app.llm.extract, []

    def call(lines, repo, today, **_):
        calls.append(len(lines))
        if len(lines) > 10:  # 줄이 10개를 넘으면 모델의 입력 한도를 넘는다
            raise InputTooLong("fake", 400, "prompt is too long")
        return real(lines, repo, today)

    monkeypatch.setattr(app.llm, "extract", call)
    runner.schedule(app)
    done = runner.drain(app)
    assert (done[0]["kind"], done[0]["result"]["notes"]) == ("extract", 40)  # 작업이 실패로 닫히지 않는다
    assert calls == [40, 20, 10, 10, 20, 10, 10]
    assert _usage_rows(app, "extract") == 4  # 거절된 요청은 돈이 나가지 않아 사용량에 없다


def test_truncated_dream_reads_fewer_notes_and_leaves_the_rest(app, monkeypatch):
    for i in range(4):
        episodes.add_episode(app, account="acct", profile="personal", kind="event", body=f"[work/p{i}] 사실 {i}", idempotency_key=f"e{i}")
    call, calls = _truncating(app.llm.dream, 1, "dream", lambda a: len(a[1]))
    monkeypatch.setattr(app.llm, "dream", call)
    assert dream.run(app, "acct", "personal")["notes_read"] == 1
    assert calls == [4, 2, 1]
    with app.db.raw_tx() as c:
        assert c.execute("select count(*) as n from memory_jobs where kind='dream' and status='queued'").fetchone()["n"] == 1


@pytest.mark.parametrize(
    ("stop", "text"),
    [("max_tokens", '{"notes": [{"bo'), ("max_tokens", '{"notes": []}'), ("model_context_window_exceeded", '{"notes": [{"bo')],
)
def test_anthropic_reports_a_cut_answer(stop, text):
    llm = AnthropicLLM("k", "m1", "m2")
    used = anthropic.types.Usage(input_tokens=5, output_tokens=7)  # SDK의 모양 그대로: 캐시 칸은 있고 비어 있다
    resp = SimpleNamespace(stop_reason=stop, content=[SimpleNamespace(type="text", text=text)], usage=used)
    llm.client = SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: resp))  # pyright: ignore[reportAttributeAccessIssue]
    with pytest.raises(OutputTruncated) as e:
        llm.extract([{"line_uuid": "u", "role": "user", "text": "t"}], None, "2026-01-01")
    assert e.value.usage.output_tokens == 7
    resp.stop_reason, resp.content[0].text = "end_turn", '{"notes": []}'
    assert llm.extract([], None, "2026-01-01")[0].notes == []
