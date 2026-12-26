"""원문 → 추출 → 드림 → 검색 전체 흐름 (가짜 모델)."""

from folio_memory_server.extract import service as extract
from folio_memory_server.ingest import episodes
from folio_memory_server.pages import dream
from folio_memory_server.providers.llm.schemas import ExtractedNote
from folio_memory_server.search import service as search
from folio_memory_server.worker import runner as worker


def lines(*texts, start=0):
    return [{"uuid": f"u{start + i}", "role": "user" if i % 2 == 0 else "assistant", "text": t} for i, t in enumerate(texts)]


def q(app, query, profile="personal", **kw):
    return search.search(app, account="acct", profiles=[profile], include_shared=False, query=query, **kw)["results"]


def test_full_flow(client, app, admin_h):
    r = client.post(
        "/api/sessions/s1/lines",
        headers=admin_h,
        json={
            "repo": "folio-ai",
            "lines": lines(
                "[work/folio-deploy] folio 배포는 oracle 서버에서 docker compose로 한다",
                "[entity/me] 사용자님은 한국어 답변을 선호한다",
                "이거 어떻게 하지?",
                "일회성: 어제 빌드 캐시 오류는 재시도로 해결",
                "아마 다음 주에 postgres 17로 올릴 듯",
            ),
        },
    )
    assert r.json() == {"inserted": 5, "duplicates": 0, "profile": "personal"}
    # 같은 줄 재업로드는 중복
    assert (
        client.post(
            "/api/sessions/s1/lines",
            headers=admin_h,
            json={"repo": "folio-ai", "lines": lines("[work/folio-deploy] folio 배포는 oracle 서버에서 docker compose로 한다")},
        ).json()["inserted"]
        == 0
    )

    done = worker.drain(app)
    kinds = [d["kind"] for d in done]
    assert kinds == ["extract", "dream"], done
    ex, dr = done[0]["result"], done[1]["result"]
    assert ex["notes"] == 4  # 질문 1줄은 버림
    assert dr["notes_read"] == 4 and dr["pages_changed"] == 2
    assert (dr["used"], dr["kept"], dr["held"]) == (2, 1, 1)

    with app.db.raw_tx() as conn:
        pages = {f"{p['type']}/{p['slug']}": p for p in conn.execute("select * from memory_pages").fetchall()}
        marks = conn.execute("select outcome, count(*) as n from memory_episode_marks group by 1 order by 1").fetchall()
    assert set(pages) == {"work/folio-deploy", "entity/me"}
    assert pages["work/folio-deploy"]["version"] == 1
    assert {m["outcome"]: m["n"] for m in marks} == {"held": 1, "kept": 1, "used": 2}

    # 기본 검색: 페이지가 나오고, used 노트는 숨김, kept·held 노트는 나옴
    res = q(app, "folio 배포 oracle docker compose")
    assert res[0]["source_type"] == "page" and res[0]["page"] == "work/folio-deploy"
    assert not any(r["source_type"] == "episode" and "docker compose" in r["text"] for r in res)
    assert any(r["include"] for r in [{"include": "근거" not in x["text"]} for x in res])
    evid = q(app, "folio 배포 oracle docker compose", include_evidence=True, top_k=10)
    assert any(r["source_type"] == "episode" and "docker compose" in r["text"] for r in evid)
    kept = q(app, "빌드 캐시 오류 재시도", top_k=10)
    assert any(r["kept"] for r in kept)

    # 추가 세션 → 같은 페이지 version 2, 이전 본문은 history에
    client.post(
        "/api/sessions/s2/lines",
        headers=admin_h,
        json={"repo": "folio-ai", "lines": lines("[work/folio-deploy] folio 배포 전에 alembic upgrade를 먼저 돌린다", start=10)},
    )
    worker.drain(app)
    page = client.get("/api/memory/pages/work/folio-deploy", headers=admin_h).json()
    assert page["page"]["version"] == 2
    assert "alembic" in page["page"]["current"] and "docker compose" in page["page"]["current"]
    hist = client.get(f"/api/memory/pages/{page['page']['id']}/history", headers=admin_h).json()["history"]
    assert [h["version"] for h in hist] == [2, 1]
    assert hist[0]["previous_current"] and "alembic" not in hist[0]["previous_current"]
    assert len(page["evidence"]) == 2

    # held 노트는 다음 드림이 다시 읽는다 (재표시), 확정되면 used로 전환
    with app.db.raw_tx() as conn:
        conn.execute("select episode_id from memory_episode_marks where outcome='held'").fetchone()["episode_id"]
    r2 = dream.run(app, "acct", "personal")
    assert r2["notes_read"] == 1 and r2["held"] == 1


def test_extract_progress_and_idempotency(client, app, admin_h):
    client.post(
        "/api/sessions/s9/lines", headers=admin_h, json={"lines": lines("첫 번째 확정 사실입니다 정말로", "두 번째 확정 사실입니다 정말로")}
    )
    r = extract.run(app, "acct", "s9")
    assert r["notes"] == 2
    assert extract.run(app, "acct", "s9")["notes"] == 0  # 진행 위치 기억
    with app.db.raw_tx() as conn:  # 진행 위치를 잃어도 노트는 다시 안 생김
        conn.execute("delete from memory_session_extracts")
    r = extract.run(app, "acct", "s9")
    assert r["notes"] == 0 and r["skipped"] == 2


def test_worker_records_what_each_job_did(client, app, admin_h, monkeypatch):
    """추출이 버린 노트 수는 작업이 끝나면 어디에도 없었다. 이제 memory_jobs.result에 남고 통계가 읽는다."""
    client.post(
        "/api/sessions/s5/lines", headers=admin_h, json={"lines": lines("첫 번째 확정 사실입니다 정말로", "두 번째 확정 사실입니다 정말로")}
    )
    real = app.llm.extract

    def one_note_cites_a_missing_line(group, repo, today):
        out, usage = real(group, repo, today)
        out.notes.append(ExtractedNote(body="없는 줄을 근거로 댄 노트입니다", line_uuids=["no-such-line"]))
        return out, usage

    monkeypatch.setattr(app.llm, "extract", one_note_cites_a_missing_line)
    assert [d["kind"] for d in worker.drain(app)] == ["extract", "dream"]
    with app.db.raw_tx() as conn:
        did = {j["kind"]: j["result"] for j in conn.execute("select kind, result from memory_jobs").fetchall()}
        run = conn.execute("select id, summary from memory_runs").fetchone()
    assert (did["extract"]["notes"], did["extract"]["skipped"]) == (2, 1)
    assert (did["dream"]["notes_read"], did["dream"]["pages_changed"], did["dream"]["run_id"]) == (2, 1, str(run["id"]))
    # 드림이 쓴 요약 글은 memory_runs에만 둔다. 가리기가 고치는 곳이 거기라, 작업 결과에 복사하면 가린 문구가 남는다
    assert run["summary"] and "summary" not in did["dream"]
    assert client.get("/api/memory/stats", headers=admin_h).json()["skipped_notes_7d"] == 1


def test_quiet_window(client, app, admin_h, settings):
    import dataclasses

    slow = dataclasses.replace(app, settings=settings.model_copy(update={"extract_quiet_seconds": 1800}))
    client.post("/api/sessions/s3/lines", headers=admin_h, json={"lines": lines("아직 진행 중인 세션의 확정 사실")})
    with app.db.raw_tx() as conn:
        conn.execute("delete from memory_jobs")
    assert extract.enqueue_due(slow) == 0  # 30분 안 지남
    assert extract.enqueue_due(app) == 1  # quiet=0
    assert extract.enqueue_due(app) == 1  # 이미 대기 중이면 중복 작업 안 만듦
    with app.db.raw_tx() as conn:
        assert conn.execute("select count(*) as n from memory_jobs where kind='extract'").fetchone()["n"] == 1


def test_dream_skips_changed_page(app):
    """드림 도중 다른 곳이 페이지를 고치면 덮어쓰지 않고 held."""
    episodes.add_episode(app, account="acct", profile="personal", kind="event", body="[work/a-b] 사실 하나 입니다", idempotency_key="e1")
    dream.run(app, "acct", "personal")
    episodes.add_episode(app, account="acct", profile="personal", kind="event", body="[work/a-b] 사실 둘 입니다", idempotency_key="e2")
    orig = app.llm.dream

    def racing(profile, episodes, pages, today, briefs=None):
        out = orig(profile, episodes, pages, today, briefs=briefs)
        with app.db.raw_tx() as conn:
            conn.execute("update memory_pages set version = version + 1")
        return out

    app.llm.dream = racing
    try:
        r = dream.run(app, "acct", "personal")
    finally:
        app.llm.dream = orig
    assert r["pages_changed"] == 0 and r["held"] == 1


def test_embedding_failure_writes_nothing(app):
    episodes.add_episode(
        app, account="acct", profile="personal", kind="event", body="[work/x-y] 임베딩 실패 시험 사실", idempotency_key="f1"
    )
    orig = app.embedder.embed

    def boom(texts, input_type):
        raise RuntimeError("voyage down")

    app.embedder.embed = boom
    try:
        try:
            dream.run(app, "acct", "personal")
            raise AssertionError("should fail")
        except RuntimeError:
            pass
    finally:
        app.embedder.embed = orig
    with app.db.raw_tx() as conn:
        assert conn.execute("select count(*) as n from memory_pages").fetchone()["n"] == 0
        assert conn.execute("select count(*) as n from memory_episode_marks").fetchone()["n"] == 0
        assert conn.execute("select status from memory_runs").fetchone()["status"] == "failed"
    assert dream.run(app, "acct", "personal")["pages_changed"] == 1  # 다음 실행에서 정상 반영
