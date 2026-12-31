from folio_memory_server.ingest import episodes
from folio_memory_server.pages import dream


def test_legacy_not_dreamed(app):
    episodes.add_episode(app, account="acct", profile="personal", kind="legacy", body="[work/x] 옮겨 온 기억", idempotency_key="old:1")
    assert dream.enqueue_due(app) == 0
    assert dream.run(app, "acct", "personal")["notes_read"] == 0
    with app.db.raw_tx() as conn:  # 안 읽은 노트로 세어 드림을 다시 걸지도 않는다
        assert conn.execute("select count(*) as n from memory_jobs where kind='dream'").fetchone()["n"] == 0


def test_imported_memory_is_found_but_not_dreamed(client, app, admin_h):
    """바깥에서 kind=legacy로 옮겨 넣은 기억: 검색에는 나오고 드림은 읽지 않는다. 모르는 종류는 쓰는 법을 알려 주며 거절한다."""
    body = {"body": "창고 비상 열쇠는 관리실에 있다", "idempotency_key": "import:1", "kind": "legacy"}
    assert client.post("/api/memory/episodes", headers=admin_h, json=body).json()["created"]
    found = client.post("/api/memory/recall", headers=admin_h, json={"query": "창고 비상 열쇠"}).json()["results"]
    assert [r["text"] for r in found] == [body["body"]]
    assert dream.enqueue_due(app) == 0 and dream.run(app, "acct", "personal")["notes_read"] == 0
    bad = client.post("/api/memory/episodes", headers=admin_h, json={**body, "idempotency_key": "import:2", "kind": "old"})
    assert bad.status_code == 422 and "legacy" in bad.json()["detail"] and "드림" in bad.json()["detail"]


def test_rereading_held_notes_leaves_legacy_alone(app):
    """dream --held는 닫힌 보류까지 모두 다시 읽지만, 옮겨 온 기억은 보류 표시가 있어도 읽지 않는다."""
    for kind in ("event", "legacy"):
        eid = episodes.add_episode(app, account="acct", profile="personal", kind=kind, body=f"아마 {kind}", idempotency_key=kind)[0]
        with app.db.raw_tx() as conn:
            conn.execute("insert into memory_episode_marks (episode_id, outcome, tries) values (%s, 'held', 3)", (eid,))
    assert dream.run(app, "acct", "personal")["notes_read"] == 0  # 닫힌 보류는 저절로 읽지 않는다
    assert dream.run(app, "acct", "personal", reread_held=True)["notes_read"] == 1


def test_dream_continues_when_batch_full(app):
    for i in range(dream.MAX_EPISODES + 5):
        episodes.add_episode(
            app, account="acct", profile="personal", kind="event", body=f"[work/batch] 사실 번호 {i} 입니다", idempotency_key=f"b{i}"
        )
    with app.db.raw_tx() as conn:
        conn.execute("delete from memory_jobs")
    r = dream.run(app, "acct", "personal")
    assert r["notes_read"] == dream.MAX_EPISODES
    with app.db.raw_tx() as conn:
        assert conn.execute("select count(*) as n from memory_jobs where kind='dream' and status='queued'").fetchone()["n"] == 1
    assert dream.run(app, "acct", "personal")["notes_read"] == 5


def test_dream_does_not_loop_on_held_only(app):
    for i in range(dream.MAX_EPISODES + 3):
        episodes.add_episode(
            app, account="acct", profile="personal", kind="event", body=f"아마 이건 확실하지 않음 {i}", idempotency_key=f"h{i}"
        )
    with app.db.raw_tx() as conn:
        conn.execute("delete from memory_jobs")
    dream.run(app, "acct", "personal")  # 150개 보류, 3개 안 읽음 → 이어서 1번
    with app.db.raw_tx() as conn:
        assert conn.execute("select count(*) as n from memory_jobs where status='queued'").fetchone()["n"] == 1
        conn.execute("delete from memory_jobs")
    dream.run(app, "acct", "personal")  # 이제 전부 보류 → 더 이어 하지 않음
    with app.db.raw_tx() as conn:
        assert conn.execute("select count(*) as n from memory_jobs where status='queued'").fetchone()["n"] == 0


def test_new_notes_not_starved_by_held(app):
    for i in range(dream.MAX_EPISODES):
        episodes.add_episode(app, account="acct", profile="personal", kind="event", body=f"아마 불확실 {i}", idempotency_key=f"s{i}")
    dream.run(app, "acct", "personal")  # 150개 모두 보류
    episodes.add_episode(app, account="acct", profile="personal", kind="event", body="[work/new] 새로 확정된 사실", idempotency_key="new1")
    r = dream.run(app, "acct", "personal")
    assert r["pages_changed"] == 1  # 보류가 150개여도 새 노트가 먼저 처리됨


def test_enqueue_survives_generic_plan(app):
    """같은 문장을 여러 번 실행해도(PostgreSQL 일반 실행 계획) ON CONFLICT가 부분 색인을 찾는다."""
    from folio_memory_server.worker import queue as jobs

    for i in range(12):
        with app.db.tx() as s:
            jobs.enqueue(s, "acct", "dream", {"profile": "personal"}, "dream:acct:personal", push_later=bool(i % 2))
    with app.db.raw_tx() as conn:
        assert conn.execute("select count(*) as n from memory_jobs").fetchone()["n"] == 1
