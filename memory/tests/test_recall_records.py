"""찾기 기록: 찾을 때마다 한 줄. 찾은 말은 남지 않는다 (CONTRACTS §3 "사용량")."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from folio_memory_server.db.models import Recall
from folio_memory_server.ingest import episodes
from folio_memory_server.privacy import service as privacy
from folio_memory_server.search import recalls


def _as(agent=None):
    """server가 부르는 길: 서비스 키와 에이전트 이름."""
    h = {"X-Folio-Service-Key": "service-test-key", "X-Folio-Account": "acct"}  # allow-secret
    return {**h, "X-Folio-Agent": agent} if agent else h


def _rows(app):
    with app.db.tx() as s:
        return [(r.agent, r.tool, r.auto, r.hits) for r in s.scalars(select(Recall).order_by(Recall.id))]


def test_every_search_leaves_one_line_without_the_question(client, app):
    body = "배포는 태그를 밀면 시작한다"
    episodes.add_episode(app, account="acct", profile="personal", kind="note", body=body, idempotency_key="k1")
    ask = {"query": body}
    client.post("/api/memory/recall", headers=_as("laptop"), json={**ask, "agent": "claude-code", "min_score": 0.01, "session_id": "s1"})
    client.post("/api/memory/recall", headers=_as("laptop"), json={**ask, "agent": "cli"})
    client.post("/api/memory/recall", headers=_as(), json=ask)
    call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "memory_search", "arguments": ask}}
    client.post("/mcp", headers=_as("research-bot"), json=call)
    assert _rows(app) == [
        ("laptop", "claude-code", True, 1),
        ("laptop", "cli", False, 1),
        (None, None, False, 1),
        ("research-bot", "mcp", False, 1),
    ]
    assert set(Recall.__table__.columns.keys()) == {"id", "account", "profile", "agent", "tool", "auto", "hits", "took_ms", "created_at"}


def test_a_search_that_finds_nothing_counts_as_empty(client, app):
    client.post("/api/memory/recall", headers=_as("laptop"), json={"query": "아무것도 없다"})
    assert _rows(app) == [("laptop", None, False, 0)]


def test_search_answers_even_when_the_line_cannot_be_written(client, app, monkeypatch):
    def broken(*_a, **_k):
        raise OperationalError("insert", {}, Exception("disk full"))

    monkeypatch.setattr(recalls, "insert", broken)
    r = client.post("/api/memory/recall", headers=_as("laptop"), json={"query": "배포"})
    assert r.status_code == 200 and r.json()["results"] == []
    assert _rows(app) == []


def test_purging_a_profile_takes_its_search_lines(client, app):
    for profile in ("work", "personal"):
        client.post("/api/memory/recall", headers=_as("laptop"), json={"query": "배포", "profile": profile})
    privacy.purge_profile(app, "acct", "work")
    with app.db.tx() as s:
        assert list(s.scalars(select(Recall.profile))) == ["personal"]
