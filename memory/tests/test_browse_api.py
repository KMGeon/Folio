"""웹 화면용 읽기 API (CONTRACTS §3)와 저장 상태 점검(doctor)."""

from __future__ import annotations

import dataclasses
import json
from datetime import UTC, date, datetime

import pytest

from folio_memory_server.admin import doctor
from folio_memory_server.ingest import episodes
from folio_memory_server.pages import changes, dream, line_diff
from folio_memory_server.providers.llm.schemas import CardProposal, DreamOutput, LineEdit, PageWrite, ProfileOp, UsedRef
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


# ── 드림 기록 (/dream): 드림이 무엇을 바꿨나 ──

DAY = "2026-12-31"  # 시험의 오늘. 시각은 모두 UTC로 적고, 서버 시간대(서울)는 9시간 빠르다


def _today(monkeypatch):
    monkeypatch.setattr(changes, "today", lambda app: date.fromisoformat(DAY))


def _answers(app, monkeypatch, **answer):
    empty = {"writes": [], "already_known": [], "kept": [], "held": [], "cards": [], "summary": ""}
    monkeypatch.setattr(app.llm, "dream", lambda *a, **k: (DreamOutput(**{**empty, **answer}), None))


def _dream(app, monkeypatch, **answer):
    _answers(app, monkeypatch, **answer)
    return dream.run(app, "acct", "personal")


def _new_page(slug, body, *ids, title=None):
    return PageWrite(type="work", slug=slug, title=title or slug, summary="s", current=body, change=f"추가: {slug}", episode_ids=list(ids))


def _edit(slug, change, ids, *edits):
    return PageWrite(type="work", slug=slug, title="배포", summary="s", edits=list(edits), change=change, episode_ids=ids)


def _edited_at(app, slug, *times):
    """그 페이지의 이력을 1판부터 차례로 이 시각(UTC)에 쓴 것으로 맞춘다."""
    with app.db.raw_tx() as c:
        for version, at in enumerate(times, 1):
            c.execute(
                "update memory_page_history set created_at = %s where version = %s and page_id = (select id from memory_pages where slug = %s)",
                (at, version, slug),
            )


def _page_id(app, slug):
    with app.db.raw_tx() as c:
        return c.execute("select id from memory_pages where slug = %s", (slug,)).fetchone()["id"]


def test_a_page_edited_many_times_a_day_is_one_line_with_its_count(client, app, admin_h, monkeypatch):
    """하루는 서버 시간대로 자른다: UTC 15시부터가 서울의 다음 날이다."""
    _today(monkeypatch)
    _dream(app, monkeypatch, writes=[_new_page("deploy", "- 배포는 화요일에 한다", _add(app, 0), title="배포")])
    for i, new in enumerate(["- 되돌리기는 10분 안에 한다", "- 배포 전에 덤프를 만든다", "- 배포 뒤 상태를 본다"], 1):
        _dream(app, monkeypatch, writes=[_edit("deploy", f"추가 {i}", [_add(app, i)], LineEdit(op="add", new=new))])
    _dream(app, monkeypatch, writes=[_new_page("inbox", "- 편지는 지우지 않는다", _add(app, 4))])
    _edited_at(app, "deploy", "2026-12-30T14:59Z", "2026-12-30T15:00Z", "2026-12-31T03:00Z", "2026-12-31T04:00Z")
    _edited_at(app, "inbox", "2026-12-31T01:00Z")

    r = client.get("/api/memory/dream/pages", headers=admin_h).json()
    assert r["next_before"] is None
    today, yesterday = r["days"]
    assert (today["day"], today["edits"], today["created"]) == (DAY, 4, 1)
    assert [(p["slug"], p["edits"], p["created"], p["change"]) for p in today["pages"]] == [
        ("deploy", 3, False, "추가 3"),
        ("inbox", 1, True, "추가: inbox"),
    ]
    assert (yesterday["day"], [(p["title"], p["edits"], p["created"]) for p in yesterday["pages"]]) == (
        "2026-12-30",
        [("배포", 1, True)],
    )
    history = client.get(f"/api/memory/pages/{today['pages'][0]['id']}/history", headers=admin_h).json()["history"]
    assert sum(p["edits"] for d in r["days"] for p in d["pages"] if p["slug"] == "deploy") == len(history) == 4
    assert client.get("/api/memory/dream", headers=admin_h).json()["pages"] == {"changed": 2, "created": 1, "edits": 4}


def test_older_days_come_with_before(client, app, admin_h, monkeypatch):
    """고친 날만 며칠씩 준다. 아무것도 고치지 않은 날은 건너뛴다."""
    for day in (3, 9, 10, 20, 21):
        _dream(app, monkeypatch, writes=[_new_page(f"p{day}", f"- 사실 {day}", _add(app, day))])
        _edited_at(app, f"p{day}", f"2026-12-{day:02d}T03:00Z")
    seen, before = [], None
    while True:
        r = client.get("/api/memory/dream/pages", params={"before": before} if before else {}, headers=admin_h).json()
        seen.append([d["day"] for d in r["days"]])
        before = r["next_before"]
        if before is None:
            break
    assert seen == [["2026-12-21", "2026-12-20", "2026-12-10"], ["2026-12-09", "2026-12-03"]]
    assert client.get("/api/memory/dream/pages?before=yesterday", headers=admin_h).status_code == 422


def test_an_edit_shows_its_lines_and_only_the_notes_it_came_from(client, app, admin_h, monkeypatch):
    """전후 글은 바뀐 줄만. 나중 드림이 '이미 있는 사실'로 넘긴 노트는 그 고침의 근거가 아니다."""
    first, second, known = _add(app, 1), _add(app, 2, body="배포를 목요일로 옮겼다"), _add(app, 3)
    _dream(app, monkeypatch, writes=[_new_page("deploy", "- 배포는 화요일에 한다\n- 태그로 배포한다", first)], held=[second, known])
    with app.db.raw_tx() as c:
        c.execute("delete from memory_episode_marks where outcome = 'held'")
    edits = [
        LineEdit(op="replace", old="- 배포는 화요일에 한다", new="- 배포는 목요일에 한다"),
        LineEdit(op="add", new="- 배포 전에 덤프를 만든다"),
    ]
    _dream(app, monkeypatch, writes=[_edit("deploy", "화요일 → 목요일", [second], *edits)], held=[known])
    with app.db.raw_tx() as c:
        c.execute("delete from memory_episode_marks where outcome = 'held'")
    third = _add(app, 4)
    _dream(
        app,
        monkeypatch,
        writes=[_edit("deploy", "추가: 상태 보기", [third], LineEdit(op="add", new="- 배포 뒤 상태를 본다"))],
        already_known=[UsedRef(episode_id=known, type="work", slug="deploy")],
    )
    _edited_at(app, "deploy", "2026-12-31T01:00Z", "2026-12-31T02:00Z", "2026-12-31T03:00Z")

    r = client.get(f"/api/memory/dream/pages/{_page_id(app, 'deploy')}", params={"day": DAY}, headers=admin_h).json()
    last, new, old = r["edits"]
    assert [n["id"] for n in last["notes"]] == [third]
    assert (new["version"], new["change"], new["by"]) == (2, "화요일 → 목요일", "dream")
    assert new["lines"] == [
        {"before": "- 배포는 화요일에 한다", "after": "- 배포는 목요일에 한다"},
        {"before": None, "after": "- 배포 전에 덤프를 만든다"},
    ]
    assert [(n["id"], n["body"]) for n in new["notes"]] == [(second, "배포를 목요일로 옮겼다 2")]
    assert [x["before"] for x in old["lines"]] == [None, None] and [n["id"] for n in old["notes"]] == [first]
    url = f"/api/memory/dream/pages/{_page_id(app, 'deploy')}"
    assert client.get(url, params={"day": "2026-12-30"}, headers=admin_h).json()["edits"] == []
    assert client.get("/api/memory/dream/pages/999999", params={"day": DAY}, headers=admin_h).status_code == 404


def test_big_changes_are_listed_once_and_not_as_page_edits(client, app, admin_h, monkeypatch):
    """합치기·이름 바꾸기는 까닭과 함께 큰 변경에만 나온다. 그 카드가 쓴 페이지 이력은 고친 페이지로 다시 세지 않는다."""
    ids = [_add(app, i) for i in range(3)]
    _dream(app, monkeypatch, writes=[_new_page("a-one", "- 가", ids[0]), _new_page("b-two", "- 나", ids[1])])
    merge = {"source": {"type": "work", "slug": "a-one"}, "target": {"type": "work", "slug": "b-two"}}
    rename = {"page": {"type": "work", "slug": "b-two"}, "new_slug": "b-new"}
    for n, (kind, payload) in enumerate([("page_merge", merge), ("page_edit", rename)]):
        extra = _add(app, 10 + n)
        proposal = CardProposal(kind=kind, title="t", reason=f"까닭 {n}", payload_json=json.dumps(payload))
        assert _dream(app, monkeypatch, cards=[proposal], kept=[extra])["auto_applied"] == {"applied": 1}
    with app.db.raw_tx() as c:
        c.execute("update memory_cards set decided_at = '2026-12-31T01:00Z' where kind = 'page_merge'")
        c.execute("update memory_cards set decided_at = '2026-12-31T02:00Z' where kind = 'page_edit'")
        c.execute("update memory_page_history set created_at = '2026-12-31T01:00Z'")
        c.execute(
            "insert into memory_cards (account, profile, kind, title, reason, payload) values ('acct','personal','page_split','t','r','{}')"
        )
    _today(monkeypatch)

    (day,) = client.get("/api/memory/dream/cards", headers=admin_h).json()["days"]
    assert [(c["kind"], c["reason"], c["source"]["slug"], [p["slug"] for p in c["targets"]]) for c in day["cards"]] == [
        ("page_edit", "까닭 1", "b-two", ["b-new"]),
        ("page_merge", "까닭 0", "a-one", ["b-two"]),
    ]
    now = client.get("/api/memory/dream", headers=admin_h).json()
    assert now["cards"] == 2 and now["pages"] == {"changed": 2, "created": 2, "edits": 2}
    (pages,) = client.get("/api/memory/dream/pages", headers=admin_h).json()["days"]
    assert [p["edits"] for p in pages["pages"]] == [1, 1]


def test_only_the_dreams_own_brief_edits_are_listed(client, app, admin_h, make_key, monkeypatch):
    """사람이나 에이전트가 직접 고친 판은 목록과 숫자에 없다. 드림이 고친 판은 바로 앞 판과 견준다 (앞 판을 사람이 썼어도)."""
    _today(monkeypatch)
    say = lambda body, eid: ProfileOp(op="add", section="preference", body=body, episode_ids=[eid])  # noqa: E731
    one, two = (
        episodes.add_episode(
            app, account="acct", profile="personal", kind="note", body=f"말 {i}", idempotency_key=f"b{i}", origin="user", session_id=f"s{i}"
        )[0]
        for i in (1, 2)
    )
    _dream(app, monkeypatch, kept=[one], held=[two], profile_ops=[say("표를 좋아한다", one)])
    assert (
        client.put(
            "/api/memory/brief", json={"scope": "shared", "body": "## 선호\n- 표를 좋아한다\n- 사람이 쓴 줄"}, headers=admin_h
        ).json()["status"]
        == "applied"
    )
    own = make_key(agent="laptop")
    assert (
        client.put("/api/memory/brief", json={"scope": "laptop", "body": "- 에이전트가 쓴 줄"}, headers=own).json()["status"] == "applied"
    )
    with app.db.raw_tx() as c:
        c.execute("delete from memory_episode_marks where outcome = 'held'")
    _dream(app, monkeypatch, kept=[two], profile_ops=[say("짧은 답을 좋아한다", two)])
    with app.db.raw_tx() as c:
        c.execute("update memory_briefs set version = version + 5 where scope = 'shared' and version = 3")  # 가리기가 판 번호를 올린 것처럼
        c.execute("update memory_briefs set approved_at = '2026-12-31T01:00Z'::timestamptz + make_interval(mins => version)")

    (day,) = client.get("/api/memory/dream/briefs", headers=admin_h).json()["days"]
    assert [(b["scope"], b["lines"]) for b in day["briefs"]] == [
        ("shared", [{"before": None, "after": "- 짧은 답을 좋아한다"}]),
        ("shared", [{"before": None, "after": "- 표를 좋아한다"}]),
    ]
    assert client.get("/api/memory/dream", headers=admin_h).json()["briefs"] == {"edits": 2, "added": 2, "changed": 0, "removed": 0}


def test_held_notes_say_why_and_when_and_leave_out_the_brought_in_ones(client, app, admin_h):
    unsure, full, closed, old = _add(app, 1), _add(app, 2), _add(app, 3), _add(app, 4, kind="legacy")
    with app.db.raw_tx() as c:
        about = c.execute(
            "insert into memory_pages (account, profile, type, slug, title, summary, current) "
            "values ('acct','personal','work','big','큰 페이지','s','c') returning id"
        ).fetchone()["id"]
        for eid, reason, tries, page in (
            (unsure, "unsure", 1, None),
            (full, "page_full", 2, about),
            (closed, "unsure", 3, None),
            (old, None, 1, None),
        ):
            c.execute(
                "insert into memory_episode_marks (episode_id, outcome, reason, tries, about_page_id, marked_at) "
                "values (%s, 'held', %s, %s, %s, '2026-12-31T01:00Z')",
                (eid, reason, tries, page),
            )
    r = client.get("/api/memory/dream/held", headers=admin_h).json()
    assert r["next_before_id"] is None and r["limit"] == 3
    assert [(n["id"], n["reason"], n["tries"], n["reread"]) for n in r["notes"]] == [
        (closed, "unsure", 3, "never"),
        (full, "page_full", 2, "next_dream"),
        (unsure, "unsure", 1, "after"),
    ]
    assert [n["reread_at"] for n in r["notes"][:2]] == [None, None]
    assert datetime.fromisoformat(r["notes"][2]["reread_at"]) == datetime(2027, 1, 1, 1, tzinfo=UTC)
    assert r["notes"][1]["page"] == {"type": "work", "slug": "big", "title": "큰 페이지", "profile": "personal"}
    assert client.get("/api/memory/dream", headers=admin_h).json()["held"] == {"waiting": 2, "closed": 1}
    first = client.get("/api/memory/dream/held?limit=2", headers=admin_h).json()
    rest = client.get(f"/api/memory/dream/held?limit=2&before_id={first['next_before_id']}", headers=admin_h).json()
    assert [n["id"] for n in first["notes"] + rest["notes"]] == [closed, full, unsure]


def test_the_dream_log_is_for_admins_and_one_account(client, app, admin_h, make_key, monkeypatch):
    eid = _add(app, 1)
    _dream(app, monkeypatch, writes=[_new_page("deploy", "- 배포", eid)])
    pid = _page_id(app, "deploy")
    for path in ("", "/pages", f"/pages/{pid}?day={DAY}", "/cards", "/briefs", "/held"):
        assert client.get(f"/api/memory/dream{path}", headers=make_key()).status_code == 403, path
        assert client.get(f"/api/memory/dream{path}").status_code == 401, path
    with app.db.raw_tx() as c:
        c.execute("update memory_pages set account = 'other'")
    assert client.get("/api/memory/dream/pages", headers=admin_h).json()["days"] == []
    assert client.get(f"/api/memory/dream/pages/{pid}?day={DAY}", headers=admin_h).status_code == 404


@pytest.mark.parametrize(
    ("before", "after", "lines"),
    [
        ("가\n나", "가\n나", []),
        ("", "가\n\n나", [(None, "가"), (None, "나")]),
        ("가\n나", "나", [("가", None)]),
        # 한 줄이 바뀌고 그 앞에 새 줄이 끼어도, 비슷한 줄끼리 짝을 짓는다
        ("- 배포는 화요일 10시에 한다", "- 새 규칙이 생겼다\n- 배포는 목요일 10시에 한다", [(None, "- 새 규칙이 생겼다"), ("- 배포는 화요일 10시에 한다", "- 배포는 목요일 10시에 한다")]),
        # 자리만 옮긴 줄은 바뀐 것이 아니다
        ("가\n나\n다", "나\n다\n가", []),
    ],
    ids=["same", "new", "removed", "paired", "moved"],
)  # fmt: skip
def test_changed_lines(before, after, lines):
    assert [(x["before"], x["after"]) for x in line_diff.changed_lines(before, after)] == lines
