"""웹 화면용 읽기 API (CONTRACTS §3)."""

from __future__ import annotations

from folio_memory_server.ingest import episodes


def _add(app, n, profile="personal", kind="event", body="노트", account="acct"):
    return episodes.add_episode(app, account=account, profile=profile, kind=kind, body=f"{body} {n}", idempotency_key=f"{account}:{n}")[0]


def test_episodes_keyset_pagination(client, app, make_key):
    ids = [_add(app, i) for i in range(7)]
    h = make_key()
    r = client.get("/api/memory/episodes?limit=3", headers=h).json()
    assert [e["id"] for e in r["episodes"]] == ids[::-1][:3]
    assert set(r["episodes"][0]) == {"id", "profile", "kind", "body", "repo", "agent", "source", "created_at"}
    seen = [e["id"] for e in r["episodes"]]
    while r["next_before_id"]:
        r = client.get(f"/api/memory/episodes?limit=3&before_id={r['next_before_id']}", headers=h).json()
        seen += [e["id"] for e in r["episodes"]]
    assert seen == ids[::-1]
    assert r["next_before_id"] is None


def test_episodes_filters(client, app, make_key):
    _add(app, 1, profile="personal", kind="event", body="사과 이야기")
    _add(app, 2, profile="work", kind="note", body="배포 스크립트 정리")
    _add(app, 3, profile="work", kind="event", body="배포 롤백 방법")
    _add(app, 4, account="other", body="배포 다른 계정")
    h = make_key()

    def bodies(qs):
        return [e["body"] for e in client.get(f"/api/memory/episodes?{qs}", headers=h).json()["episodes"]]

    assert bodies("profile=work") == ["배포 롤백 방법 3", "배포 스크립트 정리 2"]
    assert bodies("kind=note") == ["배포 스크립트 정리 2"]
    assert bodies("q=배포") == ["배포 롤백 방법 3", "배포 스크립트 정리 2"]  # 다른 계정은 안 보인다
    assert bodies("q=롤백&profile=work&kind=event") == ["배포 롤백 방법 3"]
    assert bodies("q=100%") == []  # LIKE 특수문자는 글자 그대로
    assert client.get("/api/memory/episodes?limit=201", headers=h).status_code == 422
    assert client.get("/api/memory/episodes?limit=0", headers=h).status_code == 422
    assert client.get("/api/memory/episodes?kind=bad", headers=h).status_code == 422
    assert client.get("/api/memory/episodes?profile=Bad%20P", headers=h).status_code == 422


def test_episodes_profile_lock(client, app, make_key):
    _add(app, 1, profile="personal")
    w = _add(app, 2, profile="work")
    h = make_key(profile="work")
    assert [e["id"] for e in client.get("/api/memory/episodes", headers=h).json()["episodes"]] == [w]
    assert client.get("/api/memory/episodes?profile=personal", headers=h).status_code == 403
    assert client.get("/api/memory/episodes?profile=work", headers=h).status_code == 200


def test_episode_detail(client, app, make_key, admin_h):
    pid = _add(app, 1, profile="personal", body="비밀 전화번호 010")
    other = _add(app, 2, account="other")
    h = make_key()
    r = client.get(f"/api/memory/episodes/{pid}", headers=h).json()
    assert r["id"] == pid and r["redacted"] is False and r["profile"] == "personal"
    assert client.get(f"/api/memory/episodes/{other}", headers=h).status_code == 404
    assert client.get(f"/api/memory/episodes/{pid}", headers=make_key(profile="work")).status_code == 404
    assert client.get("/api/memory/episodes/999999", headers=h).status_code == 404
    client.post(f"/api/memory/episodes/{pid}/redact", json={"phrases": ["010"], "reason": "t"}, headers=admin_h)
    r = client.get(f"/api/memory/episodes/{pid}", headers=h).json()
    assert r["redacted"] is True and "010" not in r["body"]


def test_stats_and_profiles(client, app, make_key):
    _add(app, 1, profile="personal", kind="event")
    _add(app, 2, profile="work", kind="note")
    _add(app, 3, profile="work", kind="event")
    _add(app, 4, account="other")
    with app.db.raw_tx() as c:
        c.execute(
            "insert into memory_pages (account, profile, type, slug, title, summary, current) values ('acct','work','work','a','t','s','c')"
        )
        c.execute(
            "insert into memory_cards (account, profile, kind, title, reason, payload) values ('acct','work','page_edit','t','r','{}')"
        )
        c.execute("insert into memory_runs (account, profile, status, finished_at) values ('acct','work','done', now())")
    h = make_key()
    s = client.get("/api/memory/stats", headers=h).json()
    assert s["episodes"] == 3 and s["pages"] == 1 and s["pending_cards"] == 1
    assert s["by_profile"] == {"personal": 1, "work": 2}
    assert s["by_kind"] == {"event": 2, "note": 1}
    assert s["last_dream_at"] is not None
    assert client.get("/api/memory/profiles", headers=h).json() == {
        "profiles": [{"name": "personal", "episodes": 1, "pages": 0}, {"name": "work", "episodes": 2, "pages": 1}]
    }
    locked = make_key(profile="personal")
    s = client.get("/api/memory/stats", headers=locked).json()
    assert s["episodes"] == 1 and s["pages"] == 0 and s["pending_cards"] == 0 and s["last_dream_at"] is None
    assert client.get("/api/memory/profiles", headers=locked).json()["profiles"] == [{"name": "personal", "episodes": 1, "pages": 0}]


def test_read_endpoints_need_auth(client):
    for path in ("/api/memory/episodes", "/api/memory/episodes/1", "/api/memory/stats", "/api/memory/profiles"):
        assert client.get(path).status_code == 401
