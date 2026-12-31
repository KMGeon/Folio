"""홈 화면의 하루: 스탠드업(가짜 모델)과 시간대별 기억 수."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from folio_memory_server.ingest import episodes

KST = ZoneInfo("Asia/Seoul")


def _add(app, n, body, at, agent="claude-code", profile="personal", account="acct", kind="note"):
    return episodes.add_episode(
        app, account=account, profile=profile, kind=kind, body=body, idempotency_key=f"{account}:{n}", agent=agent, occurred_at=at
    )[0]


def _today_at(hour, days_ago=0):
    d = datetime.now(KST).date() - timedelta(days=days_ago)
    return datetime(d.year, d.month, d.day, hour, 10, tzinfo=KST)


def test_standup_generate_get_and_edit(client, app, make_key):
    y1 = _add(app, 1, "브리프를 공용 칸으로 나눴다 PR #31", _today_at(10, 1))
    _add(app, 2, "R2 결정이 안 나서 막힘", _today_at(15, 1), agent="antigravity")
    t1 = _add(app, 3, "홈 대시보드 목업을 만들기 시작했다", _today_at(0))
    _add(app, 4, "다른 계정 노트", _today_at(10, 1), account="other")
    _add(app, 5, "그저께 일", _today_at(10, 2))
    _add(app, 6, "옮겨 온 기억", _today_at(10, 1), kind="legacy")
    h = make_key()

    assert client.get("/api/memory/standup", headers=h).json()["standup"] is None

    st = client.post("/api/memory/standup/generate", headers=h).json()["standup"]
    assert [i["text"] for i in st["yesterday"]] == ["브리프를 공용 칸으로 나눴다 PR #31"]
    assert st["yesterday"][0]["episode_ids"] == [y1]
    assert st["yesterday"][0]["tags"] == ["claude-code"]
    assert [i["text"] for i in st["today"]] == ["홈 대시보드 목업을 만들기 시작했다"]
    assert st["today"][0]["episode_ids"] == [t1]
    assert [i["text"] for i in st["blockers"]] == ["R2 결정이 안 나서 막힘"]
    assert st["episodes_read"] == 3 and st["edited_at"] is None

    edited = {"yesterday": [{"text": "고친 줄"}], "today": [], "blockers": []}
    st = client.put("/api/memory/standup", json=edited, headers=h).json()["standup"]
    assert st["yesterday"] == [{"text": "고친 줄", "tags": [], "episode_ids": []}]
    assert st["edited_at"] is not None and st["episodes_read"] == 3
    assert client.get("/api/memory/standup", headers=h).json()["standup"]["yesterday"][0]["text"] == "고친 줄"

    usage = client.get("/api/memory/usage", headers=h).json()["usage"]
    assert any(u["purpose"] == "standup" for u in usage)


def test_standup_carries_previous_today(client, app, make_key):
    h = make_key()
    yday = (datetime.now(KST).date() - timedelta(days=1)).isoformat()
    client.put(f"/api/memory/standup?day={yday}", json={"today": [{"text": "R2 결정"}]}, headers=h)
    st = client.post("/api/memory/standup/generate", headers=h).json()["standup"]
    assert [i["text"] for i in st["today"]] == ["R2 결정"]


def test_standup_rules(client, make_key):
    h = make_key()
    future = (datetime.now(KST).date() + timedelta(days=1)).isoformat()
    assert client.get(f"/api/memory/standup?day={future}", headers=h).status_code == 422
    assert client.get("/api/memory/standup?day=bad", headers=h).status_code == 422
    too_long = {"today": [{"text": "가" * 301}]}
    assert client.put("/api/memory/standup", json=too_long, headers=h).status_code == 422
    assert client.get("/api/memory/standup").status_code == 401


def test_standup_profile_lock(client, app, make_key):
    _add(app, 1, "개인 일", _today_at(10, 1), profile="personal")
    _add(app, 2, "회사 일", _today_at(10, 1), profile="work")
    work = make_key(profile="work")
    st = client.post("/api/memory/standup/generate", headers=work).json()["standup"]
    assert [i["text"] for i in st["yesterday"]] == ["회사 일"]
    assert client.get("/api/memory/standup", headers=make_key()).json()["standup"] is None  # 전체 판과 따로


def test_activity_by_agent_and_hour(client, app, make_key):
    _add(app, 1, "a", _today_at(9))
    _add(app, 2, "b", _today_at(9))
    _add(app, 3, "c", _today_at(14), agent="antigravity")
    _add(app, 4, "d", _today_at(23), agent=None)
    _add(app, 5, "어제", _today_at(23, 1))
    _add(app, 6, "옛 기억", _today_at(9), kind="legacy")
    r = client.get("/api/memory/activity", headers=make_key()).json()
    assert r["total"] == 4 and r["timezone"] == "Asia/Seoul"
    by = {a["agent"]: a for a in r["agents"]}
    assert [a["agent"] for a in r["agents"]] == ["claude-code", "(이름 없음)", "antigravity"]
    assert by["claude-code"]["hours"][9] == 2 and by["claude-code"]["total"] == 2
    assert by["antigravity"]["hours"][14] == 1
    assert by["(이름 없음)"]["hours"][23] == 1


def test_trend_fills_empty_days_and_splits_by_agent(client, app, make_key):
    _add(app, 1, "a", _today_at(9))
    _add(app, 2, "b", _today_at(9, 2), agent="antigravity")
    _add(app, 3, "c", _today_at(9, 2), profile="work")
    _add(app, 4, "기간 밖", _today_at(9, 7))
    _add(app, 5, "다른 계정", _today_at(9), account="other")
    _add(app, 6, "옛 기억", _today_at(9, 6), kind="legacy", agent=None)
    h = make_key()
    client.post("/api/memory/recall", headers=h, json={"query": "아무거나"})
    r = client.get("/api/memory/trend?span=7d", headers=h).json()
    today = datetime.now(KST).date()
    assert r["unit"] == "day" and r["buckets"] == [(today - timedelta(days=d)).isoformat() for d in range(6, -1, -1)]
    by = {a["agent"]: a["counts"] for a in r["agents"]}
    assert by == {"claude-code": [0, 0, 0, 0, 1, 0, 1], "antigravity": [0, 0, 0, 0, 1, 0, 0], "(이름 없음)": [1, 0, 0, 0, 0, 0, 0]}
    assert r["total"] == 4 and r["searches"][-1] == 1 and r["searches_total"] == 1

    assert client.get("/api/memory/trend?span=7d&profile=work", headers=h).json()["total"] == 1
    hours = client.get("/api/memory/trend?span=today", headers=h).json()
    assert hours["unit"] == "hour" and len(hours["buckets"]) == 24 and hours["agents"][0]["counts"][9] == 1


def test_trend_all_goes_back_to_the_first_memory(client, app, make_key):
    h = make_key()
    empty = client.get("/api/memory/trend?span=all", headers=h).json()
    assert len(empty["buckets"]) == 1 and empty["total"] == 0
    _add(app, 1, "열흘 전", _today_at(0, 10))
    r = client.get("/api/memory/trend?span=all", headers=h).json()
    assert r["unit"] == "day" and len(r["buckets"]) == 11 and r["agents"][0]["counts"][0] == 1
    _add(app, 2, "오래전", _today_at(0, 400))
    r = client.get("/api/memory/trend?span=all", headers=h).json()
    assert r["unit"] == "month" and r["buckets"][0] == (datetime.now(KST).date() - timedelta(days=400)).isoformat()[:7]
    assert r["buckets"] == sorted(set(r["buckets"])) and r["total"] == 2


def test_trend_rules(client, app, make_key):
    _add(app, 1, "개인", _today_at(0), profile="personal")
    _add(app, 2, "회사", _today_at(0), profile="work")
    locked = make_key(profile="work")
    assert client.get("/api/memory/trend", headers=locked).json()["total"] == 1
    assert client.get("/api/memory/trend?profile=personal", headers=locked).status_code == 403
    assert client.get("/api/memory/trend?span=year", headers=locked).status_code == 422
    assert client.get("/api/memory/trend").status_code == 401
