"""사용량: 어림한 비용과 에이전트마다 기억을 쓰는 모습 (CONTRACTS §3 "사용량")."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import func, insert

from folio_memory_server.db.models import EpisodeMark, Page, RawLine, Recall, UsageRow
from folio_memory_server.ingest import episodes

KST = ZoneInfo("Asia/Seoul")
TODAY = "/api/memory/usage/agents?days=7"


def _at(hour, days_ago=0):
    d = datetime.now(KST).date() - timedelta(days=days_ago)
    return datetime(d.year, d.month, d.day, hour, 10, tzinfo=KST)


def _day(days_ago=0):
    return (datetime.now(KST).date() - timedelta(days=days_ago)).isoformat()


def _as(agent=None, **extra):
    """server가 부르는 길: 서비스 키와 에이전트 이름."""
    h = {"X-Folio-Service-Key": "service-test-key", "X-Folio-Account": "acct", **extra}  # allow-secret
    return {**h, "X-Folio-Agent": agent} if agent else h


def _note(app, n, at, agent="laptop", profile="personal", **kw):
    args = {"kind": "note", "body": f"남긴 기억 {n}", "tool": "claude-code", **kw}
    return episodes.add_episode(app, account="acct", profile=profile, idempotency_key=f"k{n}", agent=agent, occurred_at=at, **args)[0]


def _add(app, table, **values):
    with app.db.tx() as s:
        s.execute(insert(table).values(account="acct", **values))


# ── 비용 ──


def _call(app, model, purpose, read, wrote=0, days_ago=0, **kw):
    values = {"provider": "fake", "model": model, "purpose": purpose, "input_tokens": read, "output_tokens": wrote}
    _add(app, UsageRow, created_at=_at(0, days_ago), **values, **kw)


def test_cost_is_the_price_of_each_call(client, app):
    _call(app, "claude-sonnet-5-5", "dream", 1_000_000, 100_000)
    _call(app, "claude-haiku-5-5", "extract", 100_000, 10_000)
    _call(app, "claude-haiku-5-5", "extract", 200_000, 10_000)  # 10만 토큰을 넘은 호출만 비싼 단가다
    _call(app, "claude-haiku-4-5-20251001", "standup", 1_000_000)  # 날짜가 붙은 이름
    _call(app, "voyage-4-lite", "recall_embed", 500_000)
    _call(app, "someone-elses-model", "check", 1_000_000, 1_000_000)
    rows = {r["purpose"]: (r["input_usd"], r["output_usd"]) for r in client.get("/api/memory/usage", headers=_as()).json()["usage"]}
    assert rows["dream"] == pytest.approx((2.0, 1.0))
    assert rows["extract"] == pytest.approx((0.01 + 0.10, 0.005 + 0.025))
    assert rows["standup"] == pytest.approx((1.0, 0.0))
    assert rows["recall_embed"] == pytest.approx((0.01, 0.0))
    assert rows["check"] == (None, None)


def test_cached_input_is_priced_apart(client, app):
    """입력 100만 가운데 60만은 캐시에서 읽고 10만은 캐시에 썼다: 세 몫에 각자의 단가가 붙는다."""
    _call(app, "claude-sonnet-5-5", "dream", 1_000_000, 0, cache_read_tokens=600_000, cache_write_tokens=100_000)
    # 10만을 넘는지는 캐시 몫까지 더한 전체로 본다
    _call(app, "claude-haiku-5-5", "extract", 200_000, 0, cache_read_tokens=150_000, cache_write_tokens=10_000)
    _call(app, "gpt-6-luna", "standup", 200_000, 0, cache_read_tokens=80_000)  # 캐시 단가를 모르는 모델은 보통 단가
    rows = {r["purpose"]: r for r in client.get("/api/memory/usage", headers=_as()).json()["usage"]}
    assert rows["dream"]["input_usd"] == pytest.approx(0.3 * 2 + 0.6 * 0.10 + 0.1 * 4)
    assert [rows["dream"][k] for k in ("input_tokens", "cache_read_tokens", "cache_write_tokens")] == [1_000_000, 600_000, 100_000]
    assert rows["extract"]["input_usd"] == pytest.approx(0.04 * 0.50 + 0.15 * 0.05 + 0.01 * 1.0)
    assert rows["standup"]["input_usd"] == pytest.approx(0.02)


def test_first_day_is_older_than_the_window(client, app):
    assert client.get("/api/memory/usage", headers=_as()).json()["first_day"] is None
    _call(app, "claude-sonnet-5-5", "dream", 10, days_ago=12)
    _call(app, "claude-sonnet-5-5", "dream", 10)
    r = client.get("/api/memory/usage?days=7", headers=_as()).json()
    assert r["first_day"] == _day(12) and [u["day"] for u in r["usage"]] == [_day()]


def test_dream_cost_by_profile_follows_the_lock(client, app):
    _call(app, "claude-sonnet-5-5", "dream", 1_000_000, profile="personal")
    _call(app, "claude-sonnet-5-5", "dream", 2_000_000, profile="work")
    _call(app, "claude-sonnet-5-5", "dream", 2_000_000, profile="work")
    _call(app, "someone-elses-model", "dream", 1, profile="lab")
    _call(app, "claude-haiku-5-5", "extract", 1_000_000, profile="work")
    r = client.get("/api/memory/usage", headers=_as()).json()["dream_by_profile"]
    assert [(d["profile"], d["calls"], d["usd"]) for d in r] == [("work", 2, 8.0), ("personal", 1, 2.0), ("lab", 1, None)]
    locked = client.get("/api/memory/usage", headers=_as(**{"X-Folio-Profile-Lock": "personal"})).json()["dream_by_profile"]
    assert [d["profile"] for d in locked] == ["personal"]


# ── 에이전트 ──


def _recall(app, agent, at, auto=True, hits=1, tool="claude-code", profile="personal"):
    _add(app, Recall, profile=profile, agent=agent, tool=tool, auto=auto, hits=hits, took_ms=5, created_at=at)


def _line(app, agent, session, at, n=0, profile="personal"):
    values = {"line_uuid": f"{session}:{at}:{n}", "role": "user", "text": "말", "ts": at}
    _add(app, RawLine, profile=profile, agent=agent, session_id=session, **values)


def test_agents_without_any_trace(client):
    r = client.get(TODAY, headers=_as()).json()
    assert r == {"timezone": "Asia/Seoul", "days": [_day()], "recalls_since": None, "agents": []}


def test_what_each_agent_does(client, app):
    _recall(app, "laptop", _at(9, 2))
    _recall(app, "laptop", _at(9, 1), hits=0)
    _recall(app, "laptop", _at(9, 1), auto=False, tool="cli")
    _recall(app, None, _at(9, 1), auto=False, tool=None)
    _note(app, 1, _at(14, 1), repo="orchard")
    _note(app, 2, _at(14, 1), repo="orchard")
    _note(app, 3, _at(9, 2), repo="pantry")
    _note(app, 4, _at(9, 2), agent="home-server", tool="codex")
    _note(app, 5, _at(9, 1), kind="legacy")  # 옮겨 온 기억은 그 에이전트가 한 일이 아니다
    _line(app, "laptop", "s1", _at(9, 2))
    _line(app, "laptop", "s1", _at(9, 2), n=1)
    _line(app, "laptop", "s1", _at(9, 1))  # 이틀에 걸친 대화
    _line(app, "laptop", "s2", _at(9, 1))
    r = client.get(TODAY, headers=_as()).json()
    assert r["days"] == [_day(2), _day(1), _day()] and r["recalls_since"] == _day(2)  # 첫 자취보다 앞선 날은 없다
    assert [a["agent"] for a in r["agents"]] == ["laptop", "home-server", None]
    laptop, server, nameless = r["agents"]
    assert laptop["recalls"] == [1, 2, 0] and laptop["recalls_auto"] == 2 and laptop["recalls_found"] == 2
    assert laptop["saved"] == [1, 2, 0] and laptop["repos"] == [{"repo": "orchard", "n": 2}, {"repo": "pantry", "n": 1}]
    assert laptop["sessions"] == [1, 2, 0] and laptop["sessions_total"] == 2
    assert laptop["hours"][9] == 4 and laptop["hours"][14] == 2 and sum(laptop["hours"]) == 6
    assert laptop["tools"] == ["claude-code", "cli"]
    assert server["saved"] == [1, 0, 0] and server["recalls"] == [0, 0, 0] and server["tools"] == ["codex"]
    assert nameless["recalls"] == [0, 1, 0] and nameless["tools"] == []


def test_where_the_saved_memories_went(client, app):
    ids = [_note(app, n, _at(0)) for n in range(5)]
    with app.db.tx() as s:
        pages = [
            s.scalar(
                insert(Page)
                .values(account="acct", profile="personal", type="work", slug=slug, title=slug, summary="요약", current="본문")
                .returning(Page.id)
            )
            for slug in ("one", "two")
        ]
        for page in pages:  # 두 페이지에 들어가도 한 번만 센다
            s.execute(insert(EpisodeMark).values(episode_id=ids[0], outcome="used", page_id=page, page_version=1))
        s.execute(insert(EpisodeMark).values(episode_id=ids[1], outcome="kept"))
        s.execute(insert(EpisodeMark).values(episode_id=ids[2], outcome="held", reason="unsure"))
    (a,) = client.get(TODAY, headers=_as()).json()["agents"]
    assert a["notes"] == {"used": 1, "kept": 1, "held": 1, "unread": 2}


def test_agents_cut_days_and_accounts(client, app):
    _recall(app, "laptop", _at(0, 7))  # 기간 밖
    _recall(app, "laptop", _at(0, 6))
    with app.db.tx() as s:
        s.execute(
            insert(Recall).values(account="other", profile="personal", agent="x", auto=True, hits=1, took_ms=1, created_at=func.now())
        )
    r = client.get(TODAY, headers=_as()).json()
    assert len(r["days"]) == 7 and r["recalls_since"] == _day(7)
    assert [(a["agent"], sum(a["recalls"])) for a in r["agents"]] == [("laptop", 1)]
    assert client.get("/api/memory/usage/agents?days=0", headers=_as()).status_code == 422
    assert client.get("/api/memory/usage/agents").status_code == 401


def test_a_locked_key_sees_only_its_profile(client, app):
    for profile in ("work", "personal"):
        _recall(app, "laptop", _at(0), profile=profile)
        _note(app, profile, _at(0), profile=profile, repo=f"repo-{profile}")
        _line(app, "laptop", f"s-{profile}", _at(0), profile=profile)
    (a,) = client.get(TODAY, headers=_as(**{"X-Folio-Profile-Lock": "work"})).json()["agents"]
    assert sum(a["recalls"]) == 1 and sum(a["saved"]) == 1 and a["sessions_total"] == 1
    assert a["repos"] == [{"repo": "repo-work", "n": 1}]
