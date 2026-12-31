"""웹 화면용 읽기 API (CONTRACTS §3)와 저장 상태 점검(doctor)."""

from __future__ import annotations

import dataclasses
import json

from folio_memory_server.admin import doctor
from folio_memory_server.ingest import episodes
from folio_memory_server.shared import state


def _add(app, n, profile="personal", kind="event", body="노트", account="acct"):
    return episodes.add_episode(app, account=account, profile=profile, kind=kind, body=f"{body} {n}", idempotency_key=f"{account}:{n}")[0]


def _hold(app, *episode_ids):
    with app.db.raw_tx() as c:
        for eid in episode_ids:
            c.execute("insert into memory_episode_marks (episode_id, outcome) values (%s, 'held')", (eid,))


def _job(app, kind, status, payload=None, result=None, days_ago=0, account="acct"):
    with app.db.raw_tx() as c:
        c.execute(
            "insert into memory_jobs (account, kind, status, payload, result, finished_at) "
            "values (%s, %s, %s, %s, %s, now() - make_interval(days => %s))",
            (account, kind, status, json.dumps(payload or {}), None if result is None else json.dumps(result), days_ago),
        )


def test_episodes_keyset_pagination(client, app, make_key):
    ids = [_add(app, i) for i in range(7)]
    h = make_key()
    r = client.get("/api/memory/episodes?limit=3", headers=h).json()
    assert [e["id"] for e in r["episodes"]] == ids[::-1][:3]
    assert set(r["episodes"][0]) == {"id", "profile", "kind", "body", "repo", "agent", "tool", "source", "created_at"}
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


def test_episodes_search_ignores_case(client, app, make_key):
    """목록 검색(q)은 대소문자를 가리지 않는다. 이름을 어떻게 적어 찾아도 같은 노트가 나온다."""
    _add(app, 1, body="환경 변수 MEMORY_SERVICE_KEY 설정")
    _add(app, 2, body="재정렬은 VoyageReranker 가 맡는다")
    _add(app, 3, body="오류 코드 zz-1234 기록")
    h = make_key()

    def bodies(q):
        return [e["body"] for e in client.get("/api/memory/episodes", params={"q": q}, headers=h).json()["episodes"]]

    for q in ("MEMORY_SERVICE_KEY", "memory_service_key", "Memory_Service"):
        assert bodies(q) == ["환경 변수 MEMORY_SERVICE_KEY 설정 1"], q
    for q in ("VoyageReranker", "voyagereranker", "VOYAGE"):
        assert bodies(q) == ["재정렬은 VoyageReranker 가 맡는다 2"], q
    assert bodies("ZZ-1234") == ["오류 코드 zz-1234 기록 3"]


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


def test_stats_show_what_background_work_left_behind(client, app, make_key, monkeypatch):
    """보류한 노트(그 가운데 닫힌 것), 추출이 버린 노트, 실패한 작업, 멈춘 드림이 통계에 보인다. 잠긴 키에는 그 칸 것만."""
    closed = _add(app, 1)
    _hold(app, closed, _add(app, 2), _add(app, 3, profile="work"), _add(app, 4, account="other"))
    with app.db.raw_tx() as c:  # 세 번 보류되어 닫힌 노트: 드림이 더는 다시 읽지 않는다
        c.execute("update memory_episode_marks set tries = 3 where episode_id = %s", (closed,))
    _add(app, 5)  # 표시가 없는 노트는 보류가 아니다
    with app.db.raw_tx() as c:
        for session, profile in (("s-personal", "personal"), ("s-work", "work")):
            c.execute(
                "insert into memory_raw_lines (account, profile, session_id, line_uuid, role, text) values ('acct', %s, %s, 'u1', 'user', '줄')",
                (profile, session),
            )
        # 임대(기본 900초)보다 오래 실행 중이면 멈춘 드림이다. 10분 된 것과 이미 끝난 것은 아니다.
        c.execute("insert into memory_runs (account, profile, started_at) values ('acct', 'personal', now() - interval '20 minutes')")
        c.execute("insert into memory_runs (account, profile, started_at) values ('acct', 'work', now() - interval '10 minutes')")
        c.execute("insert into memory_runs (account, profile, started_at) values ('other', 'personal', now() - interval '20 minutes')")
        c.execute(
            "insert into memory_runs (account, profile, status, started_at, finished_at) "
            "values ('acct', 'personal', 'done', now() - interval '2 hours', now())"
        )
    _job(app, "extract", "done", {"session_id": "s-personal"}, {"notes": 3, "skipped": 2, "profiles": ["personal"]})
    _job(app, "extract", "done", {"session_id": "s-work"}, {"notes": 1, "skipped": 4, "profiles": ["work"]})
    _job(app, "extract", "done", {"session_id": "s-personal"})  # 결과를 남기기 전에 끝난 옛 작업은 0으로 친다
    _job(app, "extract", "done", {"session_id": "s-personal"}, {"notes": 0, "skipped": 5, "profiles": ["personal"]}, days_ago=8)
    _job(app, "extract", "done", {"session_id": "s-other"}, {"notes": 0, "skipped": 9, "profiles": ["personal"]}, account="other")
    _job(app, "dream", "failed", {"profile": "personal"})
    _job(app, "extract", "failed", {"session_id": "s-work"})
    _job(app, "reindex", "failed")  # 칸이 없는 작업: 잠기지 않은 키에만 보인다
    _job(app, "dream", "failed", {"profile": "personal"}, account="other")
    _job(app, "dream", "done", {"profile": "personal"}, {"notes_read": 2, "skipped": 7})  # 추출이 아닌 작업의 숫자는 더하지 않는다

    def left_behind(headers):
        s = client.get("/api/memory/stats", headers=headers).json()
        return {k: s[k] for k in ("held_notes", "closed_held_notes", "skipped_notes_7d", "failed_jobs", "stale_dream_runs")}

    def want(held, closed, skipped, failed, stale):
        return {
            "held_notes": held,
            "closed_held_notes": closed,
            "skipped_notes_7d": skipped,
            "failed_jobs": failed,
            "stale_dream_runs": stale,
        }

    assert left_behind(make_key()) == want(3, 1, 6, 3, 1)
    assert left_behind(make_key(profile="personal")) == want(2, 1, 2, 1, 1)
    assert left_behind(make_key(profile="work")) == want(1, 0, 4, 1, 0)
    # 임대를 1시간으로 늘리면 20분 된 드림은 아직 멈춘 것이 아니다
    patient = dataclasses.replace(app, settings=app.settings.model_copy(update={"job_lease_seconds": 3600}))
    monkeypatch.setitem(state.STATE, "app", patient)
    assert left_behind(make_key())["stale_dream_runs"] == 0


def _held_notes(app, profile, n):
    """보류 표시가 붙은 노트 n개. 점검은 표시와 노트만 보므로 색인 없이 표에만 넣는다."""
    with app.db.raw_tx() as c:
        c.execute(
            "with e as (insert into memory_episodes (account, profile, kind, body, idempotency_key, content_hash) "
            "select 'acct', %s, 'note', '보류한 노트', gen_random_uuid()::text, 'h' from generate_series(1, %s) returning id) "
            "insert into memory_episode_marks (episode_id, outcome) select id, 'held' from e",
            (profile, n),
        )


def test_doctor_counts_held_notes_left_past_their_reread_time(app):
    """보류한 노트는 하루 뒤에 다시 읽는다. 이틀 넘게 그대로면 드림이 돌지 않는 것이다. 닫힌 보류와 옛 기억은 다시 읽지 않으니 세지 않는다."""

    def not_reread():
        return {c["name"]: c["bad"] for c in doctor.run(app.db)["checks"]}["held_not_reread"]

    _held_notes(app, "personal", 4)
    assert not_reread() == 0  # 방금 보류했다
    with app.db.raw_tx() as c:
        ids = [r["episode_id"] for r in c.execute("select episode_id from memory_episode_marks order by episode_id").fetchall()]
        c.execute("update memory_episode_marks set marked_at = now() - interval '3 days'")
        c.execute("update memory_episode_marks set tries = 3 where episode_id = %s", (ids[0],))
    assert not_reread() == 3


def test_read_endpoints_need_auth(client):
    for path in ("/api/memory/episodes", "/api/memory/episodes/1", "/api/memory/stats", "/api/memory/profiles"):
        assert client.get(path).status_code == 401
